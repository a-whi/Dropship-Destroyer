from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from app.aliexpress import search_aliexpress_products
from app.models import PicksResponse, SearchRequest, SourceProduct
from app.ranker import select_picks
from app.scraper import ScrapeError, scrape_product_page
from app.text_cleaner import build_fallback_queries

"""
This is the main FastAPI application file for the Drop Ship Destroyer API.
It defines the API endpoints, request/response models, and orchestrates
the workflow of scraping product data, cleaning titles, searching for matches,
and selecting the best candidate products based on value and ratings.
The API supports searching by product URL or manual product name, and returns
a structured response with the best value, highest rated, and cheapest options.
"""

load_dotenv()

app = FastAPI(title="Drop Ship Destroyer API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "https://dropship-destroyer-frontend.vercel.app",
        "https://dropship-destroyer-frontend-git-main-a-whi.vercel.app",
        "http://127.0.0.1:5500",
        "http://localhost:5500",
    ],
    allow_origin_regex=r"https://.*\.vercel\.app",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/health")
async def health_check() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/find-matches", response_model=PicksResponse)
async def find_matches(payload: SearchRequest) -> PicksResponse:
    currency = payload.normalized_currency()
    raw_url = (payload.url or "").strip()
    manual_name = (payload.product_name or "").strip()

    if not raw_url and not manual_name:
        raise HTTPException(
            status_code=400,
            detail="Provide either a product 'url' or a 'product_name'.",
        )

    notes: list[str] = []

    if raw_url:
        try:
            scraped = await scrape_product_page(raw_url)
        except ScrapeError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        raw_title = scraped["title"]
        queries = build_fallback_queries(raw_title)
        source_info = SourceProduct(
            source_type="url",
            raw_title=raw_title,
            cleaned_queries=queries,
            price=scraped.get("price"),
            currency=scraped.get("currency"),
            image_url=scraped.get("image_url"),
            source_url=scraped.get("source_url"),
        )
    else:
        queries = build_fallback_queries(manual_name)
        notes.append("Searched by manual product name; URL-based matching is typically more specific.")
        source_info = SourceProduct(
            source_type="manual_name",
            raw_title=manual_name,
            cleaned_queries=queries,
        )

    matched_items = []
    used_query = queries[0] if queries else ""
    for q in queries:
        results = await search_aliexpress_products(keywords=q, currency=currency, page_size=10)
        if results:
            matched_items = results
            used_query = q
            break

    if used_query and queries and used_query != queries[0]:
        notes.append(f"Used fallback search query: '{used_query}'.")

    best_value, highest_rated, cheapest, ranker_notes, evaluated_count = select_picks(
        raw_items=matched_items,
        target_currency=currency,
    )
    notes.extend(ranker_notes)

    return PicksResponse(
        currency=currency,
        source_product=source_info,
        best_value=best_value,
        highest_rated=highest_rated,
        cheapest=cheapest,
        evaluated_count=evaluated_count,
        notes=notes,
    )