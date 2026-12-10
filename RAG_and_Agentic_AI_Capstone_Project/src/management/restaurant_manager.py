"""Manage restaurant persistence, validation, and CRUD operations."""
import json
import shutil
from pathlib import Path
from tempfile import NamedTemporaryFile

from pydantic import ValidationError

from src.llm.client import LLMClient
from src.pipelines.structurer import structure_restaurant
from src.schemas.restaurant import RestaurantRecord


def load_data(file_path: Path) -> list[RestaurantRecord]:
    """Load and validate restaurant records from JSON file."""
    if not file_path.exists():
        return []

    file_content = file_path.read_text(encoding="utf-8")
    restaurant_list = json.loads(file_content)

    if not isinstance(restaurant_list, list):
        raise TypeError("Expected a JSON array of restaurant records.")

    validated_list = []
    seen_ids: set[int] = set()
    for index, restaurant in enumerate(restaurant_list):
        try:
            validated_restaurant = RestaurantRecord.model_validate(restaurant)
        except ValidationError as e:
            raise ValueError(
                f"Invalid restaurant record at index {index}: {e}"
            ) from e

        item_id = validated_restaurant.itemId
        if item_id in seen_ids:
            raise ValueError(f"Duplicate restaurant ID {item_id} at index {index}.")

        seen_ids.add(item_id)
        validated_list.append(validated_restaurant)

    return validated_list

def save_data(
    data: list[RestaurantRecord],
    file_path: Path,
    backup_path: Path
):
    """Back up existing restaurant data and save updated records."""
    restaurant_list = [
        record.model_dump() for record in data
    ]

    json_content = json.dumps(
        restaurant_list,
        indent=2,
        ensure_ascii=False
    )

    file_path.parent.mkdir(parents=True, exist_ok=True)

    if file_path.exists():
        backup_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(file_path, backup_path)

    with NamedTemporaryFile(dir=file_path.parent, delete=False) as temp:
        pending = Path(temp.name)
    try:
        pending.write_text(json_content, encoding="utf-8")
        pending.replace(file_path)
    finally:
        pending.unlink(missing_ok=True)

def get_restaurant(data: list[RestaurantRecord], idx: int) -> RestaurantRecord:
    """Retrieve a restaurant record by its index"""
    if isinstance(idx, bool) or not isinstance(idx, int):
        raise TypeError("Restaurant index must be an integer.")
    if not 0 <= idx < len(data):
        raise IndexError(f"Index {idx} is out of range.")
    
    return data[idx]


def new_data_entry_process(
    paragraph: str,
    item_id: int,
    example_paragraph: str,
    client: LLMClient,
) -> RestaurantRecord:
    """Extract and validate a new restaurant record."""
    restaurant= structure_restaurant(paragraph, example_paragraph, client)

    restaurant_data = restaurant.model_dump()

    restaurant_data["itemId"] = item_id

    validated_restaurant = RestaurantRecord.model_validate(restaurant_data)

    return validated_restaurant


def add_restaurant(
    paragraph: str,
    example_paragraph: str,
    client: LLMClient,
    file_path: Path,
    backup_path: Path,
) -> RestaurantRecord:
    """Add a new restaurant to the dataset."""
    all_restaurants_data = load_data(file_path)

    item_id = max(
            (restaurant.itemId for restaurant in all_restaurants_data),
            default=1_000_000,
        ) + 1

    restaurant_data = new_data_entry_process(paragraph, item_id, example_paragraph, client)
    all_restaurants_data.append(restaurant_data)

    save_data(all_restaurants_data, file_path, backup_path)

    return restaurant_data


def update_restaurant(
    idx: int,
    updates: dict,
    file_path: Path,
    backup_path: Path,
) -> RestaurantRecord:
    """Update an existing restaurant record."""
    all_restaurants_data = load_data(file_path)
    restaurant_to_update = get_restaurant(all_restaurants_data, idx)

    if "itemId" in updates:
        raise ValueError("Restaurant itemId cannot be modified.")

    updated_data = restaurant_to_update.model_dump()
    unknown_fields = set(updates) - set(updated_data)

    if unknown_fields:
        raise ValueError(f"Unknown fields: {unknown_fields}")

    updated_data.update(updates)
    validated_updated_restaurant = RestaurantRecord.model_validate(updated_data)
    all_restaurants_data[idx] = validated_updated_restaurant
    save_data(all_restaurants_data, file_path, backup_path)

    return validated_updated_restaurant

def delete_restaurant(
    idx: int,
    file_path: Path,
    backup_path: Path,
) -> RestaurantRecord:
    """Delete a restaurant record by its index."""
    all_restaurants_data = load_data(file_path)
    restaurant_to_delete = get_restaurant(all_restaurants_data, idx)

    del all_restaurants_data[idx]
    save_data(all_restaurants_data, file_path, backup_path)

    return restaurant_to_delete
