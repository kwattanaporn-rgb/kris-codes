import html
import io
import json
import os
import sqlite3
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from uuid import uuid4
import cgi

BASE_DIR = Path(__file__).parent
DB_PATH = BASE_DIR / "market_data.db"
UPLOAD_DIR = BASE_DIR / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True)


def db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = db_connection()
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS markets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL,
            created_at TEXT NOT NULL
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            category TEXT NOT NULL,
            UNIQUE(name, category)
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS observations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            market_id INTEGER NOT NULL,
            product_id INTEGER NOT NULL,
            image_path TEXT NOT NULL,
            price REAL,
            confidence REAL,
            seen_at TEXT NOT NULL,
            FOREIGN KEY(market_id) REFERENCES markets(id),
            FOREIGN KEY(product_id) REFERENCES products(id)
        )
        """
    )
    conn.commit()
    conn.close()


def categorize_product(name: str) -> str:
    lowered = name.lower()
    categories = {
        "Dairy": ["milk", "yogurt", "cheese", "butter"],
        "Beverages": ["juice", "soda", "water", "coffee", "tea", "coke"],
        "Snacks": ["chips", "cracker", "cookie", "nuts"],
        "Produce": ["apple", "banana", "orange", "lettuce", "tomato"],
        "Household": ["detergent", "soap", "cleaner", "towel", "paper"],
    }
    for category, keywords in categories.items():
        if any(keyword in lowered for keyword in keywords):
            return category
    return "General"


def extract_products_from_image(_image_path: Path):
    return [
        {"name": "Coca-Cola Zero 12oz", "price": 1.99, "confidence": 0.41},
        {"name": "Lay's Classic Chips", "price": 3.49, "confidence": 0.37},
    ], "AI extraction placeholder active (set up model integration in extract_products_from_image)."


def get_or_create_market(conn, name: str) -> int:
    cur = conn.cursor()
    cur.execute("SELECT id FROM markets WHERE name = ?", (name,))
    row = cur.fetchone()
    if row:
        return row["id"]
    cur.execute("INSERT INTO markets (name, created_at) VALUES (?, ?)", (name, datetime.utcnow().isoformat()))
    conn.commit()
    return cur.lastrowid


def get_or_create_product(conn, name: str, category: str) -> int:
    cur = conn.cursor()
    cur.execute("SELECT id FROM products WHERE name = ? AND category = ?", (name, category))
    row = cur.fetchone()
    if row:
        return row["id"]
    cur.execute("INSERT INTO products (name, category) VALUES (?, ?)", (name, category))
    conn.commit()
    return cur.lastrowid


def read_dashboard_data():
    conn = db_connection()
    markets = conn.execute("SELECT * FROM markets ORDER BY name").fetchall()
    summary = conn.execute(
        """
        SELECT m.name AS market_name, p.category, p.name AS product_name,
               ROUND(AVG(o.price), 2) AS avg_price,
               COUNT(*) AS sightings
        FROM observations o
        JOIN markets m ON m.id = o.market_id
        JOIN products p ON p.id = o.product_id
        GROUP BY m.name, p.category, p.name
        ORDER BY m.name, p.category, p.name
        """
    ).fetchall()
    conn.close()
    return markets, summary


def render_html(warning: str | None):
    markets, summary = read_dashboard_data()
    market_items = "".join(f"<li>{html.escape(row['name'])}</li>" for row in markets) or "<p>No market locations added yet.</p>"

    summary_rows = "".join(
        "<tr>"
        f"<td>{html.escape(row['market_name'])}</td>"
        f"<td>{html.escape(row['category'])}</td>"
        f"<td>{html.escape(row['product_name'])}</td>"
        f"<td>{row['avg_price'] if row['avg_price'] is not None else 'N/A'}</td>"
        f"<td>{row['sightings']}</td>"
        "</tr>"
        for row in summary
    )

    warning_html = f'<p class="warning">{html.escape(warning)}</p>' if warning else ""
    table_html = (
        "<table><thead><tr><th>Market</th><th>Category</th><th>Product</th><th>Average Price ($)</th><th>Sightings</th></tr></thead>"
        f"<tbody>{summary_rows}</tbody></table>"
        if summary
        else "<p>No observations yet. Upload a shelf image to start building your dataset.</p>"
    )

    return f"""<!DOCTYPE html>
<html lang='en'>
<head>
  <meta charset='UTF-8'/>
  <meta name='viewport' content='width=device-width, initial-scale=1.0'/>
  <title>Shelf Scanner</title>
  <style>
    body {{ font-family: Arial, sans-serif; margin: 2rem; background: #f8fafc; color: #0f172a; }}
    .card {{ background: white; border-radius: 12px; padding: 1.2rem; margin-bottom: 1rem; box-shadow: 0 2px 8px rgba(0,0,0,.06); }}
    input, button {{ padding: .6rem; border-radius: 8px; border: 1px solid #cbd5e1; }}
    button {{ background: #2563eb; color: white; border: none; cursor: pointer; }}
    table {{ width: 100%; border-collapse: collapse; }}
    th, td {{ border-bottom: 1px solid #e2e8f0; text-align: left; padding: .55rem; }}
    th {{ background: #f1f5f9; }}
    .warning {{ color: #92400e; background: #fef3c7; padding: .6rem; border-radius: 8px; }}
  </style>
</head>
<body>
  <h1>Supermarket Shelf Intelligence</h1>
  <p>Upload shelf photos to extract products, prices, categories, and build a market-level database.</p>
  {warning_html}
  <div class='card'>
    <h2>Upload shelf photo</h2>
    <form action='/upload' method='POST' enctype='multipart/form-data'>
      <label>Market location name:</label><br />
      <input type='text' name='location' placeholder='Downtown Store #14' required />
      <br /><br />
      <label>Shelf photo:</label><br />
      <input type='file' name='shelf_photo' accept='image/*' required />
      <br /><br />
      <button type='submit'>Analyze shelf</button>
    </form>
  </div>

  <div class='card'><h2>Known market locations</h2><ul>{market_items}</ul></div>
  <div class='card'><h2>Product and price comparison</h2>{table_html}</div>
</body></html>"""


class ShelfHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path != "/":
            self.send_response(404)
            self.end_headers()
            return

        warning = parse_qs(parsed.query).get("warning", [None])[0]
        content = render_html(warning).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def do_POST(self):
        if self.path != "/upload":
            self.send_response(404)
            self.end_headers()
            return

        form = cgi.FieldStorage(
            fp=self.rfile,
            headers=self.headers,
            environ={"REQUEST_METHOD": "POST", "CONTENT_TYPE": self.headers.get("Content-Type")},
        )

        location = form.getvalue("location", "").strip()
        shelf_photo = form["shelf_photo"] if "shelf_photo" in form else None

        if not location or shelf_photo is None or not shelf_photo.file:
            self._redirect("/")
            return

        extension = Path(shelf_photo.filename or "upload.jpg").suffix or ".jpg"
        file_name = f"{uuid4().hex}{extension}"
        saved_path = UPLOAD_DIR / file_name

        with saved_path.open("wb") as f:
            f.write(shelf_photo.file.read())

        products, warning = extract_products_from_image(saved_path)

        conn = db_connection()
        market_id = get_or_create_market(conn, location)
        now = datetime.utcnow().isoformat()
        for item in products:
            product_name = str(item.get("name", "Unknown product")).strip()
            product_id = get_or_create_product(conn, product_name, categorize_product(product_name))
            conn.execute(
                """
                INSERT INTO observations (market_id, product_id, image_path, price, confidence, seen_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    market_id,
                    product_id,
                    str(saved_path.relative_to(BASE_DIR)),
                    item.get("price"),
                    item.get("confidence", 0.0),
                    now,
                ),
            )

        conn.commit()
        conn.close()

        query = f"?warning={warning.replace(' ', '+')}" if warning else ""
        self._redirect(f"/{query}")

    def _redirect(self, target):
        self.send_response(303)
        self.send_header("Location", target)
        self.end_headers()


if __name__ == "__main__":
    init_db()
    server = HTTPServer(("0.0.0.0", 5000), ShelfHandler)
    print("Serving on http://0.0.0.0:5000")
    server.serve_forever()
