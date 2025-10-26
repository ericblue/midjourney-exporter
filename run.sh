# 1) Put data.json next to the script (or pass an absolute path)
# 2) (Optional) If you have images downloaded locally, pass --images-dir to match files by ID/hash.

python midjourney_export.py --data data.json \
  --images-dir ./images \
  --out images_with_prompts.csv \
  --out-json images_with_prompts.json

