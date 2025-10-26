# Example Data

This directory contains example files to demonstrate the `midjourney_export` workflow.

## Files

- **`data.json`** - Sample input data from Midjourney's API showing 10 job entries with generic example prompts
- **`images_with_prompts.csv`** - Example CSV output (10 rows)
- **`images_with_prompts.json`** - Example JSON output

## Example Data Structure

The sample `data.json` includes:
- A mix of `v6_diffusion` and `v6_virtual_upsample` job types
- Some jobs with `parent_id` relationships (showing upscales)
- Generic example prompts (no personal data)
- Various timestamps to demonstrate the workflow
- Batch sizes of 1 or 4 (representing single upscales vs 4-up grids)

### Example Prompt Patterns

The data shows common Midjourney patterns:
- Standard diffusion jobs with batch_size=4 (4-up grids)
- Upsample jobs with batch_size=1 (single upscales)
- Parent/child job relationships
- Various prompts with different styles and parameters

### Expected Image Filenames

When you download images from Midjourney, they typically look like:

```
a_majestic_mountain_landscape_with_a_rainbow_11111111-1111-1111-1111-111111111111_0.png
a_majestic_mountain_landscape_with_a_rainbow_11111111-1111-1111-1111-111111111111_1.png
a_majestic_mountain_landscape_with_a_rainbow_11111111-1111-1111-1111-111111111111_2.png
a_majestic_mountain_landscape_with_a_rainbow_11111111-1111-1111-1111-111111111111_3.png
```

The script matches these filenames to the job IDs in `data.json` to populate the `local_path` field in the output files.

## Running with Example Data

To test the script with this example data:

```bash
python midjourney_export.py --data examples/data.json --out examples/output.csv --out-json examples/output.json
```

## Output Format

The CSV/JSON output includes:
- `image_key` - Unique identifier (matches job_id when no image URLs exist)
- `local_path` - File path (empty in this example, would be populated if you had matching image files)
- `job_id` - Job identifier from API
- `parent_job_id` - Parent job for variations/upscales
- `type` - Job type from API (`v6_diffusion`, `v6_virtual_upsample`)
- `created` - Timestamp when job was enqueued
- `prompt` - Full command text from the API
- `index` - Position in batch (0-3 for 4-up grids)
- `batch_size` - Number of images in batch from API
- `batch_inferred` - Detected batch size from correlations
- `correlation_notes` - Heuristics used (e.g., "parent_group_size=1")

## Notes

- The example prompts are generic and do not contain personal data
- The job IDs are simplified for clarity (11111111-..., 22222222-..., etc.)
- Parent/child relationships demonstrate how upscales relate to original jobs
- Batch inference shows how the script groups related images
