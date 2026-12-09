"""Interactive terminal interface for the restaurant dataset."""

from pathlib import Path

from src.config import (
    GEMINI_TEXT_MODEL, GEMINI_TEXT_THINKING_LEVEL, PROCESSED_DATA_FILE,
    RESTAURANT_BACKUP_PATH,
)
from src.llm.client import LLMClient
from src.management.restaurant_manager import (
    add_restaurant, delete_restaurant, get_restaurant, load_data, update_restaurant,
)
from src.pipelines.loader import load_and_split_raw_data
from src.schemas.restaurant import RestaurantRecord

MENU = """Restaurant Data Management

1. Browse restaurant names
2. View restaurant details
3. Add a new restaurant
4. Edit an existing restaurant
5. Delete a restaurant
6. Exit"""


def show_restaurant_card(restaurant: RestaurantRecord) -> None:
    """Display a restaurant record in a readable format."""
    for field, value in restaurant.model_dump().items():
        label = "Item ID" if field == "itemId" else field.replace("_", " ").capitalize()
        if value is None:
            value = "N/A"
        elif field == "price_range":
            value = "$" * value
        elif field == "rating":
            value = f"{value:g}/5"
        elif isinstance(value, list):
            value = ", ".join(value) or "None"
        print(f"{label}: {value}")


def _edit(record: RestaurantRecord, idx: int, path: Path, backup: Path) -> None:
    print("Enter a new value or press Enter to keep the current value.")
    updates = {}
    for field, current in record.model_dump().items():
        if field == "itemId":
            continue
        hint = " (comma-separated)" if isinstance(current, list) else ""
        value = input(f"{field}{hint}: ").strip()
        if not value:
            continue
        if isinstance(current, list):
            updates[field] = [part.strip() for part in value.split(",") if part.strip()]
        elif field == "rating":
            updates[field] = float(value)
        elif field == "price_range":
            updates[field] = int(value)
        else:
            updates[field] = value
    if updates:
        show_restaurant_card(update_restaurant(idx, updates, path, backup))


def _confirmed(prompt: str) -> bool:
    return input(f"{prompt} [y/N] ").strip().lower() in {"y", "yes"}


def manage_restaurants(
    file_path: Path = PROCESSED_DATA_FILE, backup_path: Path = RESTAURANT_BACKUP_PATH
) -> None:
    """Run the management menu until the user exits."""
    while True:
        try:
            print(MENU)
            choice = input("Choice: ").strip()
            if choice == "6":
                return
            if choice == "3":
                paragraph = input("Restaurant description: ").strip()
                if not paragraph:
                    raise ValueError("Enter a restaurant description.")
                if _confirmed("Extract and save this restaurant?"):
                    client = LLMClient(model=GEMINI_TEXT_MODEL,
                                       thinking_level=GEMINI_TEXT_THINKING_LEVEL)
                    examples = load_and_split_raw_data()
                    if len(examples) < 2:
                        raise ValueError("Missing the Lab 1 example paragraph.")
                    show_restaurant_card(add_restaurant(
                        paragraph, examples[1], client, file_path, backup_path
                    ))
                continue
            if choice not in {"1", "2", "4", "5"}:
                print("Invalid menu choice.")
                continue
            records = load_data(file_path)
            if not records:
                print("No restaurants available.")
                continue
            for number, record in enumerate(records, start=1):
                print(f"{number}. {record.name}")
            if choice == "1":
                continue
            idx = int(input("Restaurant number: ")) - 1
            selected = get_restaurant(records, idx)
            show_restaurant_card(selected)
            if choice == "4":
                _edit(selected, idx, file_path, backup_path)
            elif choice == "5" and _confirmed(f"Delete {selected.name}?"):
                removed = delete_restaurant(idx, file_path, backup_path)
                print(f"Deleted {removed.name}.")
        except (ValueError, TypeError, IndexError, OSError, RuntimeError) as exc:
            print(f"Operation failed: {exc}")
        except (EOFError, KeyboardInterrupt):
            print()
            return
