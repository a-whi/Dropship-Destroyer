# Dropship-Destroyer
Drop Ship Destroyer stops you from paying 300% markups on rebranded goods. Paste the URL of any product you suspect is dropshipped, and we'll scan AliExpress for the closest match—cutting out the middleman so you can buy directly from the source.

## How It Works

1. **Submit a URL:** The user pastes a product link into the web interface.
2. **Extract Metadata:** The backend fetches the page and pulls the product title and image URLs.
3. **Reverse Search via API:** Using the product info and images, the backend queries the AliExpress Affiliate Portals API for matching listings.
4. **Return Ranked Matches:** Results are filtered/ranked for relevance and buyer reviews, giving the user direct links to check out closer to the source.

## Architecture

* **Frontend:** Static HTML/CSS/JS hosted on **Vercel**.
* **Backend:** **Python** service handling URL parsing, metadata/image extraction, and AliExpress Affiliate Portals API requests.

## Project Structure

```text
drop-ship-destroyer/
├── frontend/          # Static HTML/CSS/JS deployed to Vercel
├── backend/           # Python API / scraper & AliExpress Affiliate integration
└── README.md

backend/
├── app/
│   ├── __init__.py
│   ├── main.py          # FastAPI endpoints + request validation
│   ├── models.py        # Pydantic schemas (clean JSON contract)
│   ├── scraper.py       # URL safety checks, timeouts, HTML/JSON-LD extraction
│   ├── text_cleaner.py  # Title cleaning, spec preservation, multi-tier queries
│   ├── aliexpress.py    # AliExpress Affiliate API client + mock fallback
│   └── ranker.py        # Top-10 slice, review/sales filter, ratio & picks
├── requirements.txt
└── .env.example
