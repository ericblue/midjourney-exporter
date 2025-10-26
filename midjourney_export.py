#!/usr/bin/env python3
"""
midjourney_export.py

Correlate Midjourney imagine API entries with prompts (full_command) and images.
- Loads a JSON file exported from Midjourney imagine API (e.g., "data.json").
- Normalizes items with flexible field names (prompt vs full_command, id vs jobId, etc.).
- Explodes multi-image jobs into per-image rows.
- Attempts to match local images (optional) by looking for job IDs or known hashes inside filenames.
- Computes batch & timestamp correlations (e.g., 4-up grids, same-second timestamps).
- Exports a CSV and JSON with one row per image containing: image_url/local_path, prompt, created, type, job_id, parent_job_id, index, batch_size, batch_inferred, correlation_notes.

Usage:
    python midjourney_export.py --data data.json [--images-dir /path/to/images] [--out out.csv]

Notes:
- The script tries to be schema-tolerant. If your payload uses different keys, tweak KEY_CANDIDATES below.
- If your JSON is an array of items, that's fine. If it's an object with "items" or "results", that's also fine.
"""

import argparse
import csv
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

# ---- candidate keys for flexible schemas ----
KEY_CANDIDATES = {
    "items": [["items"], ["results"], ["data"], []],
    "job_id": [["id"], ["jobId"], ["nonce"], ["hash"], ["job_id"], ["uuid"]],
    "parent_job_id": [["parentJobId"], ["parent_id"], ["rootJobId"], ["originatingJobId"]],
    "type": [["job_type"], ["type"], ["jobType"], ["event_type"], ["mode"], ["action"]],
    "prompt": [["full_command"], ["prompt"], ["meta", "prompt"], ["params", "prompt"], ["job", "prompt"]],
    "created": [["enqueue_time"], ["created_at"], ["createdAt"], ["timestamp"], ["ctime"], ["created"], ["time"]],
    "image_url_single": [["imageUrl"], ["image_url"], ["image"], ["url"]],
    "image_urls": [["image_urls"], ["images"], ["attachments"], ["assets"], ["urls", "images"]],
    "image_id_array": [["image_ids"], ["imageIds"]],
    "index": [["index"], ["grid_num"], ["slot"], ["position"]],
    "batch_size": [["batch_size"], ["batchSize"], ["grid_size"], ["n_images"], ["images_count"]],
}

# known patterns inside filenames/urls that may carry IDs/hashes
JOBID_RE = re.compile(r'([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})', re.I)
HASH_RE = re.compile(r'([0-9a-f]{16,64})', re.I)  # loose: prefer long hex chunks

def get_nested(d: Dict[str, Any], path: List[str]) -> Any:
    cur = d
    try:
        for p in path:
            if isinstance(cur, dict) and p in cur:
                cur = cur[p]
            else:
                return None
        return cur
    except Exception:
        return None

def find_first(d: Dict[str, Any], candidates: List[List[str]]) -> Any:
    for path in candidates:
        if not path:  # top-level array case for "items"
            if isinstance(d, list):
                return d
            continue
        v = get_nested(d, path)
        if v is not None:
            return v
    return None

def coerce_ts(ts: Any) -> Optional[datetime]:
    """Try to parse timestamps in common formats; return aware UTC datetime when possible."""
    if ts is None:
        return None
    if isinstance(ts, (int, float)):
        # seconds or milliseconds epoch
        if ts > 3_000_000_000:  # ms threshold ~ year 2065
            ts /= 1000.0
        try:
            return datetime.fromtimestamp(ts, tz=timezone.utc)
        except Exception:
            return None
    if isinstance(ts, str):
        s = ts.strip()
        # Try ISO-like
        fmts = [
            "%Y-%m-%dT%H:%M:%S.%fZ",
            "%Y-%m-%dT%H:%M:%SZ",
            "%Y-%m-%d %H:%M:%S",
            "%Y-%m-%dT%H:%M:%S.%f%z",
            "%Y-%m-%dT%H:%M:%S%z",
            "%Y-%m-%d",
        ]
        for f in fmts:
            try:
                dt = datetime.strptime(s, f)
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                return dt.astimezone(timezone.utc)
            except Exception:
                pass
        # try to parse trailing Z without colon tz
        try:
            if s.endswith("Z"):
                s2 = s[:-1]
                dt = datetime.fromisoformat(s2)
                return dt.replace(tzinfo=timezone.utc)
            else:
                dt = datetime.fromisoformat(s)
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                return dt.astimezone(timezone.utc)
        except Exception:
            return None
    return None

def ensure_list(x: Any) -> List[Any]:
    if x is None:
        return []
    if isinstance(x, list):
        return x
    return [x]

def sha1_short(s: str) -> str:
    return hashlib.sha1(s.encode("utf-8", errors="ignore")).hexdigest()[:10]

def normalize_item(raw: Dict[str, Any]) -> Dict[str, Any]:
    """Normalize one job-like item into a consistent shape."""
    job_id = find_first(raw, KEY_CANDIDATES["job_id"])
    parent_job_id = find_first(raw, KEY_CANDIDATES["parent_job_id"])
    type_ = find_first(raw, KEY_CANDIDATES["type"])
    prompt = find_first(raw, KEY_CANDIDATES["prompt"]) or ""
    created_raw = find_first(raw, KEY_CANDIDATES["created"])
    created = coerce_ts(created_raw)
    index = find_first(raw, KEY_CANDIDATES["index"])
    batch_size = find_first(raw, KEY_CANDIDATES["batch_size"])

    # Image URLs (single + arrays + attachments)
    image_urls = []
    img_single = find_first(raw, KEY_CANDIDATES["image_url_single"])
    if isinstance(img_single, dict) and "url" in img_single:
        image_urls.append(img_single["url"])
    elif isinstance(img_single, str):
        image_urls.append(img_single)

    imgs = find_first(raw, KEY_CANDIDATES["image_urls"])
    if isinstance(imgs, list):
        # could be strings or objects with a 'url'
        for v in imgs:
            if isinstance(v, str):
                image_urls.append(v)
            elif isinstance(v, dict) and "url" in v:
                image_urls.append(v["url"])

    # Some payloads nest urls under urls.image or similar
    url_image = get_nested(raw, ["urls", "image"])
    if isinstance(url_image, str):
        image_urls.append(url_image)

    # Optional per-image IDs array
    image_id_array = find_first(raw, KEY_CANDIDATES["image_id_array"])
    if not isinstance(image_id_array, list):
        image_id_array = []

    # Stringify for CSV
    created_iso = created.isoformat() if created else ""
    return {
        "job_id": str(job_id) if job_id is not None else "",
        "parent_job_id": str(parent_job_id) if parent_job_id is not None else "",
        "type": str(type_) if type_ is not None else "",
        "prompt": str(prompt) if prompt is not None else "",
        "created": created_iso,
        "created_dt": created,
        "index": index if isinstance(index, int) else (int(index) if isinstance(index, str) and index.isdigit() else None),
        "batch_size": batch_size if isinstance(batch_size, int) else (int(batch_size) if isinstance(batch_size, str) and batch_size.isdigit() else None),
        "image_urls": list(dict.fromkeys([u for u in image_urls if isinstance(u, str) and u])),
        "image_id_array": image_id_array,
        "raw": raw,
    }

def explode_to_image_rows(item: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Produce one row per concrete image from a normalized item."""
    rows = []
    urls = item["image_urls"]
    # If there are no explicit URLs, still emit a placeholder row so we retain prompt → job linkage
    if not urls:
        rows.append({
            "image_key": item["job_id"] or sha1_short(json.dumps(item["raw"])[:1024]),
            "local_path": "",
            "job_id": item["job_id"],
            "parent_job_id": item["parent_job_id"],
            "type": item["type"],
            "created": item["created"],
            "prompt": item["prompt"],
            "index": item["index"] if item["index"] is not None else 0,
            "batch_size": item["batch_size"],
            "batch_inferred": None,
            "correlation_notes": "no_explicit_image_urls",
        })
        return rows

    for i, url in enumerate(urls):
        idx = item["index"] if item["index"] is not None else i
        img_id = None
        if i < len(item["image_id_array"]):
            img_id = str(item["image_id_array"][i])
        image_key = img_id or f"{item['job_id']}:{idx}" if item["job_id"] else sha1_short(url)
        rows.append({
            "image_key": image_key,
            "local_path": "",
            "job_id": item["job_id"],
            "parent_job_id": item["parent_job_id"],
            "type": item["type"],
            "created": item["created"],
            "prompt": item["prompt"],
            "index": idx,
            "batch_size": item["batch_size"],
            "batch_inferred": None,
            "correlation_notes": "",
        })
    return rows

def scan_local_images(images_dir: Optional[str]) -> Dict[str, Path]:
    """Return a map of possible id/hash -> file path for quick matching by substring."""
    mapping = {}
    if not images_dir:
        return mapping
    p = Path(images_dir)
    if not p.is_dir():
        return mapping
    for fp in p.rglob("*"):
        if not fp.is_file():
            continue
        name = fp.name
        # index by potential IDs/hashes found in the filename
        for m in JOBID_RE.finditer(name):
            mapping[m.group(1).lower()] = fp
        for m in HASH_RE.finditer(name):
            if len(m.group(1)) >= 24:
                mapping[m.group(1).lower()] = fp
    return mapping

def try_match_local(row: Dict[str, Any], id_map: Dict[str, Path]) -> Optional[Path]:
    """Attempt to match a row to a local file based on job_id / url content substrings."""
    # Prefer explicit job_id
    for key in [row.get("job_id", ""), row.get("parent_job_id", "")]:
        if key:
            k = str(key).lower()
            if k in id_map:
                return id_map[k]
            # search for uuid inside mapping keys
            for m in JOBID_RE.finditer(k):
                cand = m.group(1).lower()
                if cand in id_map:
                    return id_map[cand]
    # Try to extract hash from URL
    url = row.get("image_url", "") or ""
    for m in JOBID_RE.finditer(url):
        cand = m.group(1).lower()
        if cand in id_map:
            return id_map[cand]
    for m in HASH_RE.finditer(url):
        cand = m.group(1).lower()
        if cand in id_map:
            return id_map[cand]
    return None

def infer_batches(rows: List[Dict[str, Any]]) -> None:
    """Set batch_inferred and correlation_notes using timestamps & parent linkage.

    Heuristics:
    - For rows with same parent_job_id, assign batch_inferred = count per parent.
    - Else, rows with identical second-level timestamp and same type 'grid' => likely 4-up batch.
    """
    # by parent
    by_parent: Dict[str, List[Dict[str, Any]]] = {}
    for r in rows:
        pid = r.get("parent_job_id") or ""
        if pid:
            by_parent.setdefault(pid, []).append(r)
    for pid, group in by_parent.items():
        n = len(group)
        for r in group:
            r["batch_inferred"] = n
            note = r.get("correlation_notes", "")
            r["correlation_notes"] = (note + ("; " if note else "") + f"parent_group_size={n}")

    # by created second for potential grid
    by_second: Dict[str, List[Dict[str, Any]]] = {}
    for r in rows:
        created = r.get("created") or ""
        if created:
            try:
                dt = datetime.fromisoformat(created.replace("Z","+00:00"))
                key = dt.replace(microsecond=0).isoformat()
                by_second.setdefault(key, []).append(r)
            except Exception:
                pass
    for key, group in by_second.items():
        # If group has same type and looks like a grid, mark if not already set
        # This is weak heuristic; we append info without overwriting parent-based inference.
        if len(group) in (2, 4) or any("grid" in (r.get("type") or "").lower() for r in group):
            for r in group:
                if r["batch_inferred"] is None:
                    r["batch_inferred"] = len(group)
                note = r.get("correlation_notes", "")
                r["correlation_notes"] = (note + ("; " if note else "") + f"same_second_group={len(group)}")

def main():
    ap = argparse.ArgumentParser(description="Match Midjourney images to prompts and correlate batches/timestamps.")
    ap.add_argument("--data", required=True, help="Path to data.json from the imagine API")
    ap.add_argument("--images-dir", help="Optional: directory of downloaded images to match by ID/hash in filenames")
    ap.add_argument("--out", default="images_with_prompts.csv", help="Output CSV path")
    ap.add_argument("--out-json", default="images_with_prompts.json", help="Output JSON path")
    args = ap.parse_args()

    # Load JSON
    with open(args.data, "r", encoding="utf-8") as f:
        payload = json.load(f)

    # Extract items flexibly
    items = None
    if isinstance(payload, list):
        items = payload
    else:
        for key_paths in KEY_CANDIDATES["items"]:
            if not key_paths:
                continue
            v = get_nested(payload, key_paths)
            if isinstance(v, list):
                items = v
                break
        if items is None:
            # maybe the payload itself is a page object with a single item?
            items = [payload]

    normalized = [normalize_item(it) for it in items]
    rows = []
    for it in normalized:
        rows.extend(explode_to_image_rows(it))

    # Optional: match local images
    id_map = scan_local_images(args.images_dir) if args.images_dir else {}
    if id_map:
        for r in rows:
            match = try_match_local(r, id_map)
            if match:
                r["local_path"] = str(match)

    # Inference & correlation
    infer_batches(rows)

    # Write CSV
    out_csv = args.out
    fieldnames = ["image_key","local_path","job_id","parent_job_id","type","created","prompt","index","batch_size","batch_inferred","correlation_notes"]
    with open(out_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in fieldnames})

    # Write JSON
    out_json = args.out_json
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False, indent=2)

    # Simple summary
    total_jobs = len(normalized)
    total_rows = len(rows)
    with_parent = sum(1 for r in rows if r.get("parent_job_id"))
    grids = sum(1 for r in rows if "grid" in (r.get("type") or "").lower())
    print(f"[midjourney_export] Jobs parsed: {total_jobs}")
    print(f"[midjourney_export] Image-rows exported: {total_rows}")
    print(f"[midjourney_export] Rows with parent_job_id: {with_parent}")
    print(f"[midjourney_export] Rows typed grid: {grids}")
    print(f"[midjourney_export] CSV: {out_csv}")
    print(f"[midjourney_export] JSON: {out_json}")

if __name__ == "__main__":
    main()
