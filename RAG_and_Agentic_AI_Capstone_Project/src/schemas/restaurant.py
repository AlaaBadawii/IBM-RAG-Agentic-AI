"""Pydantic models describing a restaurant record."""

from pydantic import BaseModel, Field


class Restaurant(BaseModel):
    """Pydantic schema for Restaurant expected data"""

    name: str = Field(description="Restaurant Name")
    location: str = Field(description="Restaurant Location")
    type: str = Field(description="Restaurant Cuisine")
    food_style: str = Field(description="Restaraunt food style")
    rating: float | None = Field(description="Restaurant rating", default=None, ge=0, le=5)
    price_range: int | None = Field(description="Restaurant Price range", default=None, gt=0)
    signatures: list[str] = Field(description="list of restaurant signatures", default_factory=list)
    vibe: str | None = Field(description="Restaurant atmosphere", default=None)
    environment: str = Field(description="Restaurant Environment")
    shortcomings: list[str] = Field(
        description="list of shortcomings", default_factory=list
    )



class RestaurantRecord(Restaurant):
    itemId: int = Field(description="Item ID", gt=0)
