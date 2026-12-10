from pathlib import Path

from langchain_core.documents import Document

from src.schemas.restaurant import RestaurantRecord


def build_restaurant_document(
    restaurant: RestaurantRecord,
) -> Document:
    """Convert a restaurant record into a searchable document."""
    # Your implementation
    restaurant_content = ""
    for key, value in restaurant.model_dump().items():
        if key == "itemId":
            continue  # Skip itemId in the content
        key = key.replace("_", " ")
        if isinstance(value, list):
            if not value:
                continue  # Skip empty lists
            restaurant_content += f"{key}: {', '.join(value)}\n"
        else:
            if value is not None:
                restaurant_content += f"{key}: {value!s}\n"

    metadata = {
        "itemId": restaurant.itemId,
        "name": restaurant.name,
        "location": restaurant.location,
        "type": restaurant.type,
        "food_style": restaurant.food_style,
    }

    if restaurant.rating is not None:
        metadata["rating"] = restaurant.rating
    if restaurant.price_range is not None:
        metadata["price_range"] = restaurant.price_range


    return Document(page_content=restaurant_content, metadata=metadata, id=str(restaurant.itemId))

def build_restaurant_documents(
    restaurants: list[RestaurantRecord],
) -> list[Document]:
    """Convert restaurant records into searchable documents."""
    return [
        build_restaurant_document(restaurant)
        for restaurant in restaurants
    ]



def build_food_image_document(
    recipe: dict,
    images_dir: Path,
) -> Document:
    """Convert a recipe record into a searchable image document."""
    page_content = (
        f"Recipe: {recipe['name']}\nImage description: {recipe['image_description']}"
    )

    image_path = images_dir / f"recipe{recipe['id']}.png"
    if not image_path.is_file():
        raise FileNotFoundError(f"Recipe image not found: {image_path}")

    metadata = {
        "recipe_id": recipe["id"],
        "name": recipe["name"],
        "cuisine": recipe["cuisine"],
        "image_path": str(image_path),
        "source": "synthetic_recipe_images",
    }

    return Document(page_content=page_content.strip(), metadata=metadata, id=str(recipe["id"]))


def build_food_image_documents(
    recipes: list[dict],
    images_dir: Path,
) -> list[Document]:
    """Convert recipe records into searchable image documents."""
    return [
        build_food_image_document(recipe, images_dir)
        for recipe in recipes
    ]