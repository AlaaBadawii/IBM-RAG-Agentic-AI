"""Tests for restaurant and food image document construction."""

import json
from copy import deepcopy
from pathlib import Path

import pytest
from langchain_core.documents import Document

from src.management.restaurant_manager import load_data
from src.retrieval.documents import (
    build_food_image_document,
    build_food_image_documents,
    build_restaurant_document,
    build_restaurant_documents,
)
from src.schemas.restaurant import RestaurantRecord

# ============================================================
# Fixtures
# ============================================================


@pytest.fixture
def sample_restaurant() -> RestaurantRecord:
    return RestaurantRecord(
        itemId=1000001,
        name="The Gilded Artichoke",
        location="Silver Lake",
        type="upscale bistro",
        food_style="Farm-to-Table Californian",
        rating=4.5,
        price_range=4,
        signatures=[
            "lavender-rubbed roasted chicken",
            "heirloom tomato tarts",
        ],
        vibe="bohemian chic",
        environment="A high-end greenhouse",
        shortcomings=[],
    )


@pytest.fixture
def sample_recipe() -> dict:
    return {
        "id": 85,
        "name": "Simple Garlic Herb Salmon",
        "cuisine": "American",
        "servings": 2,
        "ingredients": ["Salmon", "Garlic", "Herbs"],
        "image_description": ("Two salmon fillets cooked with garlic and herbs."),
    }


@pytest.fixture
def images_dir(
    tmp_path: Path,
    sample_recipe: dict,
) -> Path:
    image_path = tmp_path / f"recipe{sample_recipe['id']}.png"
    image_path.touch()

    return tmp_path


# ============================================================
# Single Restaurant Document Tests
# ============================================================


def test_build_restaurant_document_id(
    sample_restaurant: RestaurantRecord,
):
    result = build_restaurant_document(sample_restaurant)

    assert isinstance(result, Document)
    assert result.id == str(sample_restaurant.itemId)


def test_build_restaurant_document_content(
    sample_restaurant: RestaurantRecord,
):
    result = build_restaurant_document(sample_restaurant)

    assert sample_restaurant.name in result.page_content
    assert sample_restaurant.location in result.page_content
    assert sample_restaurant.food_style in result.page_content
    assert sample_restaurant.type in result.page_content
    assert sample_restaurant.vibe is not None
    assert sample_restaurant.vibe in result.page_content
    assert sample_restaurant.environment in result.page_content

    assert f"rating: {sample_restaurant.rating}" in result.page_content
    assert f"price range: {sample_restaurant.price_range}" in result.page_content

    for signature in sample_restaurant.signatures:
        assert signature in result.page_content

    assert "itemId:" not in result.page_content


def test_build_restaurant_document_excludes_empty_values(
    sample_restaurant: RestaurantRecord,
):
    # Arrange
    sample_restaurant.vibe = None
    sample_restaurant.shortcomings = []

    # Act
    result = build_restaurant_document(sample_restaurant)

    # Assert
    assert "vibe:" not in result.page_content
    assert "shortcomings:" not in result.page_content


def test_build_restaurant_document_metadata(
    sample_restaurant: RestaurantRecord,
):
    # Act
    result = build_restaurant_document(sample_restaurant)

    # Assert
    expected_metadata = {
        "itemId": sample_restaurant.itemId,
        "name": sample_restaurant.name,
        "location": sample_restaurant.location,
        "type": sample_restaurant.type,
        "food_style": sample_restaurant.food_style,
        "rating": sample_restaurant.rating,
        "price_range": sample_restaurant.price_range,
    }

    assert result.metadata == expected_metadata


def test_build_restaurant_document_preserves_original(
    sample_restaurant: RestaurantRecord,
):
    # Arrange
    original = sample_restaurant.model_copy(deep=True)

    # Act
    build_restaurant_document(sample_restaurant)

    # Assert
    assert sample_restaurant == original


def test_build_restaurant_document_excludes_optional_metadata(
    sample_restaurant: RestaurantRecord,
):
    # Arrange
    sample_restaurant.rating = None
    sample_restaurant.price_range = None

    # Act
    result = build_restaurant_document(sample_restaurant)

    # Assert
    assert "rating" not in result.metadata
    assert "price_range" not in result.metadata


# ============================================================
# Batch Restaurant Document Tests
# ============================================================


def test_build_restaurant_documents_count_and_order(
    sample_restaurant: RestaurantRecord,
):
    # Arrange
    second_restaurant = sample_restaurant.model_copy(
        deep=True,
        update={"itemId": 1000002},
    )

    restaurants = [sample_restaurant, second_restaurant]

    # Act
    results = build_restaurant_documents(restaurants)

    # Assert
    assert len(results) == 2
    assert all(isinstance(doc, Document) for doc in results)

    assert [doc.id for doc in results] == [
        str(sample_restaurant.itemId),
        str(second_restaurant.itemId),
    ]


def test_build_restaurant_documents_empty_input():
    result = build_restaurant_documents([])

    assert result == []


# ============================================================
# Single Food Image Document Tests
# ============================================================


def test_build_food_image_document_id(
    sample_recipe: dict,
    images_dir: Path,
):
    result = build_food_image_document(
        sample_recipe,
        images_dir,
    )

    assert isinstance(result, Document)
    assert result.id == str(sample_recipe["id"])


def test_build_food_image_document_content(
    sample_recipe: dict,
    images_dir: Path,
):
    result = build_food_image_document(
        sample_recipe,
        images_dir,
    )

    expected_content = (
        f"Recipe: {sample_recipe['name']}\n"
        f"Image description: {sample_recipe['image_description']}"
    )

    assert result.page_content == expected_content


def test_build_food_image_document_metadata(
    sample_recipe: dict,
    images_dir: Path,
):
    result = build_food_image_document(
        sample_recipe,
        images_dir,
    )

    expected_metadata = {
        "recipe_id": sample_recipe["id"],
        "name": sample_recipe["name"],
        "cuisine": sample_recipe["cuisine"],
        "image_path": str(images_dir / f"recipe{sample_recipe['id']}.png"),
        "source": "synthetic_recipe_images",
    }

    assert result.metadata == expected_metadata


def test_build_food_image_document_missing_image(
    sample_recipe: dict,
    tmp_path: Path,
):
    with pytest.raises(
        FileNotFoundError,
        match="Recipe image not found",
    ):
        build_food_image_document(
            sample_recipe,
            tmp_path,
        )


def test_build_food_image_document_preserves_original(
    sample_recipe: dict,
    images_dir: Path,
):
    # Arrange
    original = deepcopy(sample_recipe)

    # Act
    build_food_image_document(
        sample_recipe,
        images_dir,
    )

    # Assert
    assert sample_recipe == original


# ============================================================
# Batch Food Image Document Tests
# ============================================================


def test_build_food_image_documents_count_and_order(
    sample_recipe: dict,
    images_dir: Path,
):
    # Arrange
    second_recipe = deepcopy(sample_recipe)
    second_recipe["id"] = 86

    (images_dir / "recipe86.png").touch()

    recipes = [sample_recipe, second_recipe]

    # Act
    results = build_food_image_documents(
        recipes,
        images_dir,
    )

    # Assert
    assert len(results) == 2
    assert all(isinstance(doc, Document) for doc in results)
    assert [doc.id for doc in results] == ["85", "86"]


def test_build_food_image_documents_empty_input(
    tmp_path: Path,
):
    result = build_food_image_documents([], tmp_path)

    assert result == []


def test_build_food_image_documents_propagates_missing_image(
    sample_recipe: dict,
    images_dir: Path,
):
    # Arrange
    second_recipe = deepcopy(sample_recipe)
    second_recipe["id"] = 86

    recipes = [sample_recipe, second_recipe]

    # Act & Assert
    with pytest.raises(
        FileNotFoundError,
        match="recipe86.png",
    ):
        build_food_image_documents(
            recipes,
            images_dir,
        )


# ============================================================
# Restaurant Dataset Integrity Tests
# ============================================================


def test_load_data_rejects_duplicate_restaurant_ids(
    sample_restaurant: RestaurantRecord,
    tmp_path: Path,
):
    # Arrange
    file_path = tmp_path / "restaurants.json"

    records = [
        sample_restaurant.model_dump(mode="json"),
        sample_restaurant.model_dump(mode="json"),
    ]

    file_path.write_text(
        json.dumps(records),
        encoding="utf-8",
    )

    # Act & Assert
    with pytest.raises(
        ValueError,
        match="Duplicate restaurant ID",
    ):
        load_data(file_path)
