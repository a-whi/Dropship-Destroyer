from typing import Literal, Optional
from pydantic import BaseModel, Field

"""
This file defines the data models used in the application, including 
request and response schemas for product searches, as well as candidate 
product representations.
"""

class SearchRequest(BaseModel):
    url: Optional[str] = None
    product_name: Optional[str] = None
    currency: str = Field(default="AUD", min_length=3, max_length=3)

    def normalized_currency(self) -> str:
        return self.currency.strip().upper()


class SourceProduct(BaseModel):
    source_type: Literal["url", "manual_name"]
    raw_title: str
    cleaned_queries: list[str]
    price: Optional[float] = None
    currency: Optional[str] = None
    image_url: Optional[str] = None
    source_url: Optional[str] = None


class CandidateProduct(BaseModel):
    product_id: str
    title: str
    price: float
    currency: str
    image_url: Optional[str] = None
    affiliate_url: str
    rating_score: Optional[float] = None      # Normalized 0.0 - 5.0 scale
    raw_rating: Optional[str] = None
    orders_count: int = 0
    value_score: Optional[float] = None       # Higher is better price-to-rating value


class PicksResponse(BaseModel):
    currency: str
    source_product: SourceProduct
    best_value: Optional[CandidateProduct] = None
    highest_rated: Optional[CandidateProduct] = None
    cheapest: Optional[CandidateProduct] = None
    evaluated_count: int = 0
    notes: list[str] = []
    aliexpress_search_url: str | None = None