# Shelf Intelligence App

A lightweight Python web app for supermarket shelf monitoring:

- Upload shelf photos per market location.
- Extract product names and prices from each image (demo extractor included).
- Auto-categorize products.
- Store observations in a SQLite market database.
- Compare product pricing by market and category.

## Quick start

```bash
python app.py
```

Open http://localhost:5000

## Notes

- This version uses a placeholder extraction function (`extract_products_from_image`).
- Update that function to integrate your preferred vision model/API.
- Database file: `market_data.db`
- Uploaded images: `uploads/`
