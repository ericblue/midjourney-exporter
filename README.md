# midjourney-export

A Python tool to reconstruct your complete Midjourney creative history by associating images with their prompts, even when Midjourney's web UI and API don't provide direct exports.

Match your bulk-downloaded Midjourney images with their prompts and metadata to create a searchable, organized archive of your creative work.

## Overview

**The Problem**: Midjourney's web interface doesn't offer a simple "export all prompts with images" feature. While you can [bulk download images](https://docs.midjourney.com/hc/en-us/articles/33329462451469-Organizing-Your-Creations) officially from midjourney.com, there's no built-in CSV/JSON export of prompts for your whole history. When you download images in bulk, you get image files named with UUIDs and prompts, but no way to systematically link them back to the metadata from the API.

**The Solution**: `midjourney-export` takes:
- Your exported Midjourney images (from bulk download)
- API data exported from the Midjourney "imagine" endpoint (via browser console)

And produces a complete, searchable dataset that links every image to its prompt, timestamp, job metadata, and more.

### Important Note: Manual Steps Required

This is **not a fully automated script**. You still need to:

1. **Manually bulk export images** from Midjourney's web interface (using the official bulk download feature)
2. **Manually extract API data** using browser developer tools to get the JSON data containing job metadata and prompts

The script then processes these manually exported files to associate images with their prompts.

**Why this approach?** This design was intentional due to:
- Time constraints — wanting to build a working solution quickly
- Avoiding ToS violations — using official Midjourney APIs and features only
- Maintainability — no API keys or authentication to manage

## What It Does

1. **Parses flexible JSON schemas** - Handles various field name variations (jobId, id, full_command, prompt, etc.) and normalizes them
2. **Explodes multi-image jobs** - Splits grid jobs (4-up generations) into individual image rows
3. **Matches local images** - Automatically matches downloaded image files to their prompts by scanning filenames for job IDs
4. **Infers batch relationships** - Uses parent_job_id, timestamps, and known patterns to correlate related images
5. **Exports structured data** - Produces both CSV (Excel-friendly) and JSON (programmatic) formats

## Requirements

- Python 3.7+
- No external dependencies (uses only Python standard library)

## Example Data

The `examples/` directory contains sample data to help you understand the expected format:
- `examples/data.json` - Sample input (10 job entries)
- `examples/images_with_prompts.csv` - Example CSV output
- `examples/images_with_prompts.json` - Example JSON output

Run the script with example data to see how it works:

```bash
python midjourney_export.py --data examples/data.json --out examples/output.csv --out-json examples/output.json
```

## Quick Start

### 1. Export Your Midjourney Data

First, get your prompts/metadata from Midjourney:

**Option A: Browser Network Tab**

1. Open [midjourney.com](https://midjourney.com)
2. Open browser Developer Tools (F12)
3. Go to the Network tab
4. Navigate to your gallery/page - you'll see an `imagine` API request
5. Click on the `imagine` request to see details
6. In the Response tab, copy the JSON response
7. Save it as `data.json`

**Option B: Console Fetch Command**

Open the browser console (F12 → Console tab) and run:

```javascript
// Get your user_id from the Network tab when you see an imagine API call
const user_id = 'c479ee24-435c-4379-b8a5-5a605f348f93'; // Replace with YOUR user_id

// Fetch with maximum page size (adjust page_size as needed)
fetch(`https://www.midjourney.com/api/imagine?user_id=${user_id}&page_size=1000`)
  .then(r => r.json())
  .then(d => {
    console.log(JSON.stringify(d, null, 2));
    // Copy the output and save to data.json
  });
```

**Option C: Multiple Pages**

If you have more than 1000 entries, you'll need to paginate:

```javascript
const user_id = 'YOUR_USER_ID';
const page_size = 1000;
let all_data = [];
let cursor = null;

async function fetchAll() {
  while (true) {
    const url = `https://www.midjourney.com/api/imagine?user_id=${user_id}&page_size=${page_size}${cursor ? '&cursor=' + cursor : ''}`;
    const response = await fetch(url);
    const data = await response.json();
    
    all_data.push(...data.data);
    
    if (!data.cursor || all_data.length >= 10000) break;
    cursor = data.cursor;
    console.log(`Fetched ${all_data.length} entries...`);
  }
  
  console.log(JSON.stringify({ data: all_data }, null, 2));
}

fetchAll();
```

**Note**: Look at any Network request to `imagine` to find your `user_id` parameter.

### 2. Download Your Images

Official (safe) way — bulk download from midjourney.com:

1. Log in to [midjourney.com](https://www.midjourney.com)
2. Go to **Organize** (or **Create**) section
3. Use **Bulk Actions** to select images:
   - **Click and drag** to select multiple images at once
   - **Shift + click** to select ranges of images
   - **Click the + icon** next to any date to select all images generated on that day
   - Keep scrolling and selecting until you've covered all your images
4. After selecting images, a **bulk actions pop-up** will appear at the bottom of your screen showing the number of images selected
5. Click **Download** to get all selected images as a ZIP file
6. Extract the ZIP contents into a single directory (e.g., `./images/`)

**Note**: You may need to repeat this process for different date ranges or pages to download your entire history. The bulk actions menu also includes a "More" button with additional options like adding to folders, publishing/unpublishing, hiding, and liking images. See the [official Midjourney documentation](https://docs.midjourney.com/hc/en-us/articles/33329462451469-Organizing-Your-Creations) for more details on organizing and downloading your creations.

### 3. Run the Script

```bash
python midjourney_export.py --data data.json --images-dir ./images --out results.csv
```

Or without local images (just match prompts to job IDs):

```bash
python midjourney_export.py --data data.json --out results.csv
```

## Output Format

The script generates two files:

### `images_with_prompts.csv`

A CSV with the following columns:

| Column | Description |
|--------|-------------|
| `image_key` | Unique identifier for the image |
| `local_path` | Local file path (if matched from downloaded images) |
| `job_id` | Unique job identifier |
| `parent_job_id` | Parent job for variations/upscales |
| `type` | Job type from API (e.g., `v6_diffusion`, `v6_virtual_upsample`) |
| `created` | Timestamp from API - when the job was enqueued (ISO format) |
| `prompt` | The full command/prompt text |
| `index` | Image position in batch (0-3 for 4-up grids) |
| `batch_size` | Number of images in this batch |
| `batch_inferred` | Detected batch size from correlations |
| `correlation_notes` | Heuristics used for matching |

### `images_with_prompts.json`

Same data in structured JSON format, suitable for programmatic use, database imports, or further processing.

## Usage Details

### Command-Line Options

```bash
python midjourney_export.py --data data.json [OPTIONS]
```

**Required:**
- `--data` - Path to your JSON export from the imagine API

**Optional:**
- `--images-dir` - Directory containing downloaded Midjourney images (for matching)
- `--out` - Output CSV path (default: `images_with_prompts.csv`)
- `--out-json` - Output JSON path (default: `images_with_prompts.json`)

### Schema Flexibility

The script is designed to handle various API response formats. It automatically detects these common field variations:

- **Job ID**: `id`, `jobId`, `nonce`, `hash`, `uuid`
- **Prompt**: `full_command`, `prompt`, `meta.prompt`, `params.prompt`
- **Timestamp**: `created_at`, `createdAt`, `timestamp`, `enqueue_time`
- **Images**: `imageUrl`, `image_url`, `images`, `attachments`, `urls.image`

If your schema uses different field names, edit `KEY_CANDIDATES` in the script.

## How Matching Works

### 1. Image-to-Prompt Matching

The script matches local images to API data by:
- Extracting UUIDs from filenames (e.g., `prompt-name-abc123-uuid-image_0.png`)
- Finding matching `id` or `parent_id` fields in the JSON
- Scanning both filenames and URLs for hash fragments

### 2. Batch Inference

When API data is incomplete, the script infers relationships by:
- **Parent linkage**: Images with the same `parent_job_id` are grouped
- **Timestamp clustering**: Images created in the same second are likely related
- **Type patterns**: Grid-type jobs typically produce 4 images
- **Known layouts**: Recognizes 2-image and 4-image grid patterns

## Directory Structure

```
midjourney-export/
├── midjourney_export.py    # Main script
├── data.json               # Your API export
├── images/                 # Your downloaded images
│   ├── prompt-abc123-image_0.png
│   └── prompt-xyz789-image_1.png
├── images_with_prompts.csv # Output CSV
└── images_with_prompts.json # Output JSON
```

## Use Cases

Once you have your matched data:

- **Search your history**: "When did I create that dragon image?"
- **Analyze patterns**: What prompts work best? Which dates were most active?
- **Build a gallery**: Create your own searchable archive
- **Backup**: Independent archive that survives Midjourney UI changes
- **Reproducibility**: Track what prompts produced which images

## Troubleshooting

### "No images matched"
- Check that your `data.json` contains the expected job IDs
- Verify image filenames contain UUIDs (check a few manually)
- Try running without `--images-dir` to see if prompts are at least extracted

### "Jobs parsed: 0"
- Your JSON structure might not match expected patterns
- Open `data.json` and check the top-level structure
- Try different key paths in `KEY_CANDIDATES` (line 32-44)

### "About half the images"
- Midjourney's API pagination is limited to ~10,000 entries
- You may need to run multiple exports with different cursors/pages
- The script handles what it receives; missing entries won't be matched

## Advanced Usage

### Multiple Data Files

If you exported data in chunks (e.g., `data1.json`, `data2.json`):

```python
# Combine them first
import json
import glob

all_data = []
for f in glob.glob("data*.json"):
    with open(f) as file:
        data = json.load(file)
        if isinstance(data, dict) and "data" in data:
            all_data.extend(data["data"])
        elif isinstance(data, list):
            all_data.extend(data)

with open("combined_data.json", "w") as out:
    json.dump(all_data, out, indent=2)
```

### Custom Field Mapping

Edit the `KEY_CANDIDATES` dictionary (lines 32-44) to add your schema variations:

```python
KEY_CANDIDATES = {
    "job_id": [["id"], ["jobId"], ["your_custom_id_field"]],
    "prompt": [["full_command"], ["your_custom_prompt_field"]],
    # ...
}
```

## Notes

- The script preserves all original metadata in the `raw` field of normalized items
- Timestamps are normalized to UTC for consistency
- Image URLs are deduplicated automatically
- The script is read-only and won't modify your original files

## Contributing

Found a schema pattern the script doesn't handle? Submit an issue or PR. The goal is to be as schema-tolerant as possible.

## License

MIT - see LICENSE file

## Version History

0.1 - 10/26/25 - Initial release

## About

Export and organize your Midjourney creative history by matching images with their prompts.

This tool is a work in progress. You can contribute to the project on GitHub with your feedback and suggestions.

Created by Eric Blue (https://eric-blue.com).
