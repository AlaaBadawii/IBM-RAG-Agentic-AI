"""Tests for the multimodal vector index construction pipeline."""

import json
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pytest
from PIL import Image

from src.retrieval.index_builder import (
    build_food_image_index,
    build_multimodal_index,
    build_restaurant_index,
    load_recipes,
)
from src.retrieval.vector_store import (
    get_food_image_collection,
    get_restaurant_collection,
    get_vector_store_client,
)

# ============================================================
# Fixtures and helpers
# ============================================================


def write_json(file_path, data):
    file_path.write_text(
        json.dumps(data),
        encoding="utf-8",
    )
    return file_path


@pytest.fixture
def client(tmp_path):
    return get_vector_store_client(tmp_path / "vector_store")


@pytest.fixture
def restaurant_records():
    return [
        {
            "itemId": 1000001 + i,
            "name": f"Restaurant {i}",
            "location": "California",
            "type": "Bistro",
            "food_style": "Italian",
            "rating": 4.5,
            "price_range": 3,
            "signatures": ["Pasta"],
            "vibe": "Casual",
            "environment": "Indoor",
            "shortcomings": [],
        }
        for i in range(5)
    ]


@pytest.fixture
def recipe_records():
    return [
        {
            "id": i + 1,
            "name": f"Recipe {i}",
            "cuisine": "Italian",
            "image_description": f"Description of recipe {i}",
        }
        for i in range(5)
    ]


@pytest.fixture
def restaurant_file(tmp_path, restaurant_records):
    return write_json(
        tmp_path / "restaurants.json",
        restaurant_records,
    )


@pytest.fixture
def recipe_file(tmp_path, recipe_records):
    return write_json(
        tmp_path / "recipes.json",
        recipe_records,
    )


@pytest.fixture
def images_dir(tmp_path, recipe_records):
    directory = tmp_path / "images"
    directory.mkdir()

    for recipe in recipe_records:
        image = Image.new(
            "RGB",
            (32, 32),
            color="red",
        )
        image.save(directory / f"recipe{recipe['id']}.png")

    return directory


@pytest.fixture
def mock_embed_texts():
    def generate_embeddings(texts, batch_size=32):
        return [[1.0] + [0.0] * 383 for _ in texts]

    with patch(
        "src.retrieval.index_builder.embed_texts",
        side_effect=generate_embeddings,
    ) as mock:
        yield mock


@pytest.fixture
def mock_embed_images():
    def generate_embeddings(image_paths, batch_size=32):
        return [[1.0] + [0.0] * 511 for _ in image_paths]

    with patch(
        "src.retrieval.index_builder.embed_images",
        side_effect=generate_embeddings,
    ) as mock:
        yield mock


# ============================================================
# Recipe loader
# ============================================================


def test_load_recipes(recipe_file, recipe_records):
    assert load_recipes(recipe_file) == recipe_records


def test_load_recipes_missing_file(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_recipes(tmp_path / "missing.json")


def test_load_recipes_invalid_json(tmp_path):
    file_path = tmp_path / "invalid.json"
    file_path.write_text("invalid JSON", encoding="utf-8")

    with pytest.raises(json.JSONDecodeError):
        load_recipes(file_path)


def test_load_recipes_empty_dataset(tmp_path):
    file_path = write_json(tmp_path / "recipes.json", [])

    assert load_recipes(file_path) == []


@pytest.mark.parametrize(
    "invalid_root",
    [
        {},
        "recipes",
        123,
        None,
    ],
)
def test_load_recipes_rejects_invalid_root(tmp_path, invalid_root):
    file_path = write_json(
        tmp_path / "recipes.json",
        invalid_root,
    )

    with pytest.raises(TypeError):
        load_recipes(file_path)


@pytest.mark.parametrize(
    "invalid_record",
    [
        "recipe",
        123,
        None,
        [],
    ],
)
def test_load_recipes_rejects_invalid_record(tmp_path, invalid_record):
    file_path = write_json(
        tmp_path / "recipes.json",
        [invalid_record],
    )

    with pytest.raises(TypeError):
        load_recipes(file_path)


@pytest.mark.parametrize(
    "field",
    [
        "id",
        "name",
        "cuisine",
        "image_description",
    ],
)
def test_load_recipes_rejects_missing_fields(tmp_path, recipe_records, field):
    del recipe_records[0][field]

    file_path = write_json(
        tmp_path / "recipes.json",
        recipe_records,
    )

    with pytest.raises(ValueError):
        load_recipes(file_path)


@pytest.mark.parametrize(
    "invalid_id",
    [
        None,
        "",
        "1",
        0,
        -1,
        1.5,
        True,
        False,
        [],
        {},
    ],
)
def test_load_recipes_rejects_invalid_ids(tmp_path, recipe_records, invalid_id):
    recipe_records[0]["id"] = invalid_id

    file_path = write_json(
        tmp_path / "recipes.json",
        recipe_records,
    )

    with pytest.raises(ValueError):
        load_recipes(file_path)


@pytest.mark.parametrize(
    "field",
    [
        "name",
        "cuisine",
        "image_description",
    ],
)
@pytest.mark.parametrize(
    "invalid_value",
    [
        None,
        "",
        "   ",
        123,
    ],
)
def test_load_recipes_rejects_invalid_text_fields(
    tmp_path, recipe_records, field, invalid_value
):
    recipe_records[0][field] = invalid_value

    file_path = write_json(
        tmp_path / "recipes.json",
        recipe_records,
    )

    with pytest.raises(ValueError):
        load_recipes(file_path)


def test_load_recipes_rejects_duplicate_ids(tmp_path, recipe_records):
    recipe_records[1]["id"] = recipe_records[0]["id"]

    file_path = write_json(
        tmp_path / "recipes.json",
        recipe_records,
    )

    with pytest.raises(ValueError, match="Duplicate"):
        load_recipes(file_path)


# ============================================================
# Restaurant indexing
# ============================================================


def test_build_restaurant_index(client, restaurant_file, mock_embed_texts):
    count = build_restaurant_index(
        client,
        file_path=restaurant_file,
    )

    collection = get_restaurant_collection(client)

    assert count == 5
    assert collection.count() == 5


def test_restaurant_index_embedding_dimensions(
    client, restaurant_file, mock_embed_texts
):
    build_restaurant_index(client, restaurant_file)

    result = get_restaurant_collection(client).get(include=["embeddings"])
    embeddings = np.asarray(result["embeddings"])

    assert embeddings.shape == (5, 384)


def test_restaurant_index_embedding_norms(client, restaurant_file, mock_embed_texts):
    build_restaurant_index(client, restaurant_file)

    result = get_restaurant_collection(client).get(include=["embeddings"])
    embeddings = np.asarray(result["embeddings"])

    norms = np.linalg.norm(
        embeddings,
        axis=1,
    )

    np.testing.assert_allclose(
        norms,
        np.ones(5),
        atol=1e-6,
    )


def test_restaurant_index_preserves_ids(
    client,
    restaurant_file,
    restaurant_records,
    mock_embed_texts,
):
    build_restaurant_index(client, restaurant_file)

    result = get_restaurant_collection(client).get(include=[])

    expected_ids = {str(record["itemId"]) for record in restaurant_records}

    assert set(result["ids"]) == expected_ids


def test_restaurant_index_preserves_metadata(client, restaurant_file, mock_embed_texts):
    build_restaurant_index(client, restaurant_file)

    result = get_restaurant_collection(client).get(
        ids=["1000001"],
        include=["metadatas"],
    )

    metadatas = result["metadatas"]
    assert metadatas is not None
    metadata = metadatas[0]

    assert metadata["name"] == "Restaurant 0"
    assert metadata["food_style"] == "Italian"
    assert metadata["location"] == "California"


def test_restaurant_index_batches(client, restaurant_file, mock_embed_texts):
    build_restaurant_index(
        client,
        restaurant_file,
        batch_size=2,
    )

    assert mock_embed_texts.call_count == 3

    batch_lengths = [len(call.args[0]) for call in mock_embed_texts.call_args_list]

    assert batch_lengths == [2, 2, 1]

    for call in mock_embed_texts.call_args_list:
        assert call.kwargs["batch_size"] == 2


def test_restaurant_index_preserves_batch_order(
    client, restaurant_file, mock_embed_texts
):
    build_restaurant_index(
        client,
        restaurant_file,
        batch_size=2,
    )

    texts = [text for call in mock_embed_texts.call_args_list for text in call.args[0]]

    for index, text in enumerate(texts):
        assert f"Restaurant {index}" in text


@pytest.mark.parametrize("batch_size", [0, -1, -32])
def test_restaurant_index_rejects_invalid_batch_size(
    client, restaurant_file, batch_size
):
    with pytest.raises(ValueError):
        build_restaurant_index(
            client,
            restaurant_file,
            batch_size=batch_size,
        )


def test_restaurant_index_missing_file(client, tmp_path, mock_embed_texts):
    with pytest.raises(FileNotFoundError):
        build_restaurant_index(
            client,
            tmp_path / "missing.json",
        )

    mock_embed_texts.assert_not_called()


def test_restaurant_index_empty_dataset(client, tmp_path, mock_embed_texts):
    file_path = write_json(
        tmp_path / "restaurants.json",
        [],
    )

    count = build_restaurant_index(client, file_path)

    assert count == 0
    assert get_restaurant_collection(client).count() == 0

    mock_embed_texts.assert_not_called()


# ============================================================
# Food image indexing
# ============================================================


def test_build_food_image_index(client, recipe_file, images_dir, mock_embed_images):
    count = build_food_image_index(
        client,
        recipe_file,
        images_dir,
    )

    assert count == 5
    assert get_food_image_collection(client).count() == 5


def test_food_image_index_embedding_dimensions(
    client, recipe_file, images_dir, mock_embed_images
):
    build_food_image_index(
        client,
        recipe_file,
        images_dir,
    )

    result = get_food_image_collection(client).get(include=["embeddings"])

    embeddings = result["embeddings"]
    assert embeddings is not None
    assert np.asarray(embeddings).shape == (5, 512)


def test_food_image_index_embedding_norms(
    client, recipe_file, images_dir, mock_embed_images
):
    build_food_image_index(
        client,
        recipe_file,
        images_dir,
    )

    result = get_food_image_collection(client).get(include=["embeddings"])

    embeddings = result["embeddings"]
    assert embeddings is not None

    norms = np.linalg.norm(
        np.asarray(embeddings),
        axis=1,
    )

    np.testing.assert_allclose(
        norms,
        np.ones(5),
        atol=1e-6,
    )


def test_food_image_index_preserves_ids(
    client, recipe_file, images_dir, mock_embed_images
):
    build_food_image_index(
        client,
        recipe_file,
        images_dir,
    )

    result = get_food_image_collection(client).get(include=[])

    assert set(result["ids"]) == {"1", "2", "3", "4", "5"}


def test_food_image_index_preserves_metadata(
    client, recipe_file, images_dir, mock_embed_images
):
    build_food_image_index(
        client,
        recipe_file,
        images_dir,
    )

    result = get_food_image_collection(client).get(
        ids=["1"],
        include=["metadatas"],
    )

    metadatas = result["metadatas"]
    assert metadatas is not None
    metadata = metadatas[0]

    assert metadata["recipe_id"] == 1
    assert metadata["name"] == "Recipe 0"
    assert metadata["cuisine"] == "Italian"

    image_path = metadata["image_path"]
    assert isinstance(image_path, str)
    assert Path(image_path) == (images_dir / "recipe1.png")


def test_food_image_index_batches(client, recipe_file, images_dir, mock_embed_images):
    build_food_image_index(
        client,
        recipe_file,
        images_dir,
        batch_size=2,
    )

    assert mock_embed_images.call_count == 3

    batch_lengths = [len(call.args[0]) for call in mock_embed_images.call_args_list]

    assert batch_lengths == [2, 2, 1]

    for call in mock_embed_images.call_args_list:
        assert call.kwargs["batch_size"] == 2


def test_food_image_index_uses_path_objects(
    client, recipe_file, images_dir, mock_embed_images
):
    build_food_image_index(
        client,
        recipe_file,
        images_dir,
        batch_size=2,
    )

    for call in mock_embed_images.call_args_list:
        assert all(isinstance(path, Path) for path in call.args[0])


def test_food_image_index_preserves_batch_order(
    client, recipe_file, images_dir, mock_embed_images
):
    build_food_image_index(
        client,
        recipe_file,
        images_dir,
        batch_size=2,
    )

    paths = [path for call in mock_embed_images.call_args_list for path in call.args[0]]

    assert paths == [images_dir / f"recipe{i}.png" for i in range(1, 6)]


@pytest.mark.parametrize("batch_size", [0, -1, -32])
def test_food_image_index_rejects_invalid_batch_size(
    client, recipe_file, images_dir, batch_size
):
    with pytest.raises(ValueError):
        build_food_image_index(
            client,
            recipe_file,
            images_dir,
            batch_size=batch_size,
        )


def test_food_image_index_missing_directory(
    client, recipe_file, tmp_path, mock_embed_images
):
    with pytest.raises(FileNotFoundError):
        build_food_image_index(
            client,
            recipe_file,
            tmp_path / "missing_images",
        )

    mock_embed_images.assert_not_called()


def test_food_image_index_missing_recipe_file(
    client, images_dir, tmp_path, mock_embed_images
):
    with pytest.raises(FileNotFoundError):
        build_food_image_index(
            client,
            tmp_path / "missing_recipes.json",
            images_dir,
        )

    mock_embed_images.assert_not_called()


def test_food_image_index_missing_image(
    client, recipe_file, images_dir, mock_embed_images
):
    (images_dir / "recipe3.png").unlink()

    with pytest.raises(FileNotFoundError):
        build_food_image_index(
            client,
            recipe_file,
            images_dir,
        )

    mock_embed_images.assert_not_called()


def test_food_image_index_empty_dataset(
    client, tmp_path, images_dir, mock_embed_images
):
    file_path = write_json(
        tmp_path / "empty_recipes.json",
        [],
    )

    count = build_food_image_index(
        client,
        file_path,
        images_dir,
    )

    assert count == 0
    assert get_food_image_collection(client).count() == 0

    mock_embed_images.assert_not_called()


# ============================================================
# Index synchronization
# ============================================================


def test_restaurant_reindexing_is_idempotent(client, restaurant_file, mock_embed_texts):
    for _ in range(3):
        build_restaurant_index(
            client,
            restaurant_file,
        )

    assert get_restaurant_collection(client).count() == 5


def test_food_image_reindexing_is_idempotent(
    client, recipe_file, images_dir, mock_embed_images
):
    for _ in range(3):
        build_food_image_index(
            client,
            recipe_file,
            images_dir,
        )

    assert get_food_image_collection(client).count() == 5


def test_restaurant_index_removes_stale_records(
    client,
    restaurant_file,
    restaurant_records,
    mock_embed_texts,
):
    build_restaurant_index(client, restaurant_file)

    restaurant_records.pop()
    write_json(restaurant_file, restaurant_records)

    count = build_restaurant_index(
        client,
        restaurant_file,
        batch_size=2,
    )

    collection = get_restaurant_collection(client)

    assert count == 4
    assert collection.count() == 4
    assert "1000005" not in collection.get(include=[])["ids"]


def test_food_image_index_removes_stale_records(
    client,
    recipe_file,
    recipe_records,
    images_dir,
    mock_embed_images,
):
    build_food_image_index(
        client,
        recipe_file,
        images_dir,
    )

    recipe_records.pop()
    write_json(recipe_file, recipe_records)

    count = build_food_image_index(
        client,
        recipe_file,
        images_dir,
        batch_size=2,
    )

    collection = get_food_image_collection(client)

    assert count == 4
    assert collection.count() == 4
    assert "5" not in collection.get(include=[])["ids"]


def test_restaurant_index_updates_existing_records(
    client,
    restaurant_file,
    restaurant_records,
    mock_embed_texts,
):
    build_restaurant_index(client, restaurant_file)

    restaurant_records[0]["name"] = "Updated Restaurant"
    write_json(restaurant_file, restaurant_records)

    build_restaurant_index(client, restaurant_file)

    collection = get_restaurant_collection(client)

    result = collection.get(
        ids=["1000001"],
        include=["documents", "metadatas"],
    )

    assert collection.count() == 5
    assert result["documents"] is not None
    assert "Updated Restaurant" in result["documents"][0]
    assert result["metadatas"] is not None
    assert result["metadatas"][0]["name"] == "Updated Restaurant"


def test_food_image_index_updates_existing_records(
    client,
    recipe_file,
    recipe_records,
    images_dir,
    mock_embed_images,
):
    build_food_image_index(
        client,
        recipe_file,
        images_dir,
    )

    recipe_records[0]["name"] = "Updated Recipe"
    write_json(recipe_file, recipe_records)

    build_food_image_index(
        client,
        recipe_file,
        images_dir,
    )

    collection = get_food_image_collection(client)

    result = collection.get(
        ids=["1"],
        include=["documents", "metadatas"],
    )

    assert collection.count() == 5
    assert result["documents"] is not None
    assert "Updated Recipe" in result["documents"][0]
    assert result["metadatas"] is not None
    assert result["metadatas"][0]["name"] == "Updated Recipe"


def test_empty_restaurant_source_clears_index(
    client, restaurant_file, mock_embed_texts
):
    build_restaurant_index(client, restaurant_file)

    write_json(restaurant_file, [])

    count = build_restaurant_index(
        client,
        restaurant_file,
    )

    assert count == 0
    assert get_restaurant_collection(client).count() == 0


def test_empty_recipe_source_clears_index(
    client, recipe_file, images_dir, mock_embed_images
):
    build_food_image_index(
        client,
        recipe_file,
        images_dir,
    )

    write_json(recipe_file, [])

    count = build_food_image_index(
        client,
        recipe_file,
        images_dir,
    )

    assert count == 0
    assert get_food_image_collection(client).count() == 0


# ============================================================
# Failure handling
# ============================================================


def test_restaurant_embedding_failure_preserves_stale_records(
    client,
    restaurant_file,
    restaurant_records,
    mock_embed_texts,
):
    build_restaurant_index(client, restaurant_file)

    restaurant_records.pop()
    write_json(restaurant_file, restaurant_records)

    mock_embed_texts.side_effect = RuntimeError("Embedding generation failed")

    with pytest.raises(RuntimeError):
        build_restaurant_index(
            client,
            restaurant_file,
        )

    collection = get_restaurant_collection(client)

    assert collection.count() == 5
    assert "1000005" in collection.get(include=[])["ids"]


def test_food_image_embedding_failure_preserves_stale_records(
    client,
    recipe_file,
    recipe_records,
    images_dir,
    mock_embed_images,
):
    build_food_image_index(
        client,
        recipe_file,
        images_dir,
    )

    recipe_records.pop()
    write_json(recipe_file, recipe_records)

    mock_embed_images.side_effect = RuntimeError("Image embedding generation failed")

    with pytest.raises(RuntimeError):
        build_food_image_index(
            client,
            recipe_file,
            images_dir,
        )

    collection = get_food_image_collection(client)

    assert collection.count() == 5
    assert "5" in collection.get(include=[])["ids"]


def test_restaurant_later_batch_failure_skips_synchronization(
    client,
    restaurant_file,
    restaurant_records,
    mock_embed_texts,
):
    build_restaurant_index(client, restaurant_file)

    restaurant_records.pop()
    write_json(restaurant_file, restaurant_records)

    mock_embed_texts.side_effect = [
        [[1.0] + [0.0] * 383] * 2,
        RuntimeError("Second batch failed"),
    ]

    with patch("src.retrieval.index_builder.remove_stale_documents") as mock_remove:
        with pytest.raises(RuntimeError):
            build_restaurant_index(
                client,
                restaurant_file,
                batch_size=2,
            )

        mock_remove.assert_not_called()

    assert get_restaurant_collection(client).count() == 5


def test_food_image_later_batch_failure_skips_synchronization(
    client,
    recipe_file,
    recipe_records,
    images_dir,
    mock_embed_images,
):
    build_food_image_index(
        client,
        recipe_file,
        images_dir,
    )

    recipe_records.pop()
    write_json(recipe_file, recipe_records)

    mock_embed_images.side_effect = [
        [[1.0] + [0.0] * 511] * 2,
        RuntimeError("Second batch failed"),
    ]

    with patch("src.retrieval.index_builder.remove_stale_documents") as mock_remove:
        with pytest.raises(RuntimeError):
            build_food_image_index(
                client,
                recipe_file,
                images_dir,
                batch_size=2,
            )

        mock_remove.assert_not_called()

    assert get_food_image_collection(client).count() == 5


def test_missing_restaurant_file_does_not_clear_existing_index(
    client, restaurant_file, mock_embed_texts
):
    build_restaurant_index(client, restaurant_file)

    restaurant_file.unlink()

    with pytest.raises(FileNotFoundError):
        build_restaurant_index(client, restaurant_file)

    assert get_restaurant_collection(client).count() == 5


def test_invalid_recipe_data_does_not_clear_existing_index(
    client, recipe_file, images_dir, mock_embed_images
):
    build_food_image_index(
        client,
        recipe_file,
        images_dir,
    )

    write_json(recipe_file, [{"id": 1}])

    with pytest.raises(ValueError):
        build_food_image_index(
            client,
            recipe_file,
            images_dir,
        )

    assert get_food_image_collection(client).count() == 5


@pytest.mark.parametrize(
    "modality",
    [
        "restaurants",
        "food_images",
    ],
)
def test_upsert_failure_skips_synchronization(
    client,
    restaurant_file,
    recipe_file,
    images_dir,
    mock_embed_texts,
    mock_embed_images,
    modality,
):
    with (
        patch(
            "src.retrieval.index_builder.upsert_documents",
            side_effect=RuntimeError("Upsert failed"),
        ),
        patch("src.retrieval.index_builder.remove_stale_documents") as mock_remove,
    ):
        with pytest.raises(RuntimeError):
            if modality == "restaurants":
                build_restaurant_index(
                    client,
                    restaurant_file,
                )
            else:
                build_food_image_index(
                    client,
                    recipe_file,
                    images_dir,
                )

        mock_remove.assert_not_called()


# ============================================================
# Unified multimodal index
# ============================================================


def test_build_multimodal_index(
    tmp_path,
    restaurant_file,
    recipe_file,
    images_dir,
    mock_embed_texts,
    mock_embed_images,
):
    persist_directory = tmp_path / "multimodal"

    results = build_multimodal_index(
        restaurant_file=restaurant_file,
        recipe_file=recipe_file,
        images_dir=images_dir,
        persist_directory=persist_directory,
        batch_size=2,
    )

    assert results == {
        "restaurant_documents": 5,
        "food_image_documents": 5,
    }

    client = get_vector_store_client(persist_directory)

    assert get_restaurant_collection(client).count() == 5
    assert get_food_image_collection(client).count() == 5


def test_multimodal_index_forwards_batch_size(
    tmp_path,
    restaurant_file,
    recipe_file,
    images_dir,
    mock_embed_texts,
    mock_embed_images,
):
    build_multimodal_index(
        restaurant_file=restaurant_file,
        recipe_file=recipe_file,
        images_dir=images_dir,
        persist_directory=tmp_path / "multimodal",
        batch_size=2,
    )

    assert mock_embed_texts.call_count == 3
    assert mock_embed_images.call_count == 3

    for call in mock_embed_texts.call_args_list:
        assert call.kwargs["batch_size"] == 2

    for call in mock_embed_images.call_args_list:
        assert call.kwargs["batch_size"] == 2


@pytest.mark.parametrize("batch_size", [0, -1, -32])
def test_multimodal_index_rejects_invalid_batch_size(tmp_path, batch_size):
    with patch("src.retrieval.index_builder.get_vector_store_client") as mock_client:
        with pytest.raises(ValueError):
            build_multimodal_index(
                persist_directory=tmp_path / "multimodal",
                batch_size=batch_size,
            )

        mock_client.assert_not_called()


def test_multimodal_index_initializes_single_client(
    tmp_path,
    restaurant_file,
    recipe_file,
    images_dir,
    mock_embed_texts,
    mock_embed_images,
):
    with patch(
        "src.retrieval.index_builder.get_vector_store_client",
        wraps=get_vector_store_client,
    ) as mock_client:
        build_multimodal_index(
            restaurant_file=restaurant_file,
            recipe_file=recipe_file,
            images_dir=images_dir,
            persist_directory=tmp_path / "multimodal",
        )

        mock_client.assert_called_once()


def test_multimodal_restaurant_failure_skips_image_index(
    tmp_path,
    restaurant_file,
    recipe_file,
    images_dir,
    mock_embed_texts,
    mock_embed_images,
):
    mock_embed_texts.side_effect = RuntimeError("Restaurant indexing failed")

    with pytest.raises(RuntimeError):
        build_multimodal_index(
            restaurant_file=restaurant_file,
            recipe_file=recipe_file,
            images_dir=images_dir,
            persist_directory=tmp_path / "multimodal",
        )

    mock_embed_images.assert_not_called()


def test_multimodal_image_failure_preserves_restaurant_index(
    tmp_path,
    restaurant_file,
    recipe_file,
    images_dir,
    mock_embed_texts,
    mock_embed_images,
):
    persist_directory = tmp_path / "multimodal"

    mock_embed_images.side_effect = RuntimeError("Food image indexing failed")

    with pytest.raises(RuntimeError):
        build_multimodal_index(
            restaurant_file=restaurant_file,
            recipe_file=recipe_file,
            images_dir=images_dir,
            persist_directory=persist_directory,
        )

    client = get_vector_store_client(persist_directory)

    assert get_restaurant_collection(client).count() == 5
