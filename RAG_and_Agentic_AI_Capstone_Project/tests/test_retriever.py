
"""Integration tests for restaurant and food image retrieval."""

from pathlib import Path

import pytest
from chromadb.errors import NotFoundError
from langchain_core.documents import Document

from src.retrieval import retriever
from src.retrieval.retriever import (
    retrieve_articles,
    retrieve_images_by_image,
)
from src.retrieval.vector_store import (
    get_food_image_collection,
    get_restaurant_collection,
    get_vector_store_client,
    upsert_documents,
)


# ============================================================
# Fixtures
# ============================================================


@pytest.fixture
def database_path(tmp_path):
    return tmp_path / "vector_store"


@pytest.fixture
def client(database_path):
    return get_vector_store_client(database_path)


@pytest.fixture
def restaurant_collection(client):
    collection = get_restaurant_collection(client)

    documents = [
        Document(
            id="1000001",
            page_content="Italian restaurant serving pizza.",
            metadata={
                "name": "Italian Restaurant",
                "location": "Pasadena",
                "food_style": "Italian",
            },
        ),
        Document(
            id="1000002",
            page_content="Japanese restaurant serving sushi.",
            metadata={
                "name": "Japanese Restaurant",
                "location": "Los Angeles",
                "food_style": "Japanese",
            },
        ),
        Document(
            id="1000003",
            page_content="French restaurant serving pastries.",
            metadata={
                "name": "French Restaurant",
                "location": "Pasadena",
                "food_style": "French",
            },
        ),
    ]

    embeddings = [
        [1.0, 0.0],
        [0.8, 0.6],
        [0.0, 1.0],
    ]

    upsert_documents(collection, documents, embeddings)

    return collection


@pytest.fixture
def food_image_collection(client):
    collection = get_food_image_collection(client)

    documents = [
        Document(
            id="1",
            page_content="Image of an Italian pizza.",
            metadata={
                "name": "Pizza",
                "cuisine": "Italian",
                "image_path": "recipe1.png",
            },
        ),
        Document(
            id="2",
            page_content="Image of Japanese sushi.",
            metadata={
                "name": "Sushi",
                "cuisine": "Japanese",
                "image_path": "recipe2.png",
            },
        ),
        Document(
            id="3",
            page_content="Image of French pastries.",
            metadata={
                "name": "Croissant",
                "cuisine": "French",
                "image_path": "recipe3.png",
            },
        ),
    ]

    embeddings = [
        [1.0, 0.0, 0.0],
        [0.8, 0.6, 0.0],
        [0.0, 0.0, 1.0],
    ]

    upsert_documents(collection, documents, embeddings)

    return collection


@pytest.fixture
def populated_database(
    database_path,
    restaurant_collection,
    food_image_collection,
):
    return database_path


@pytest.fixture
def mock_text_embedding(monkeypatch):
    monkeypatch.setattr(
        retriever,
        "embed_text",
        lambda query: [1.0, 0.0],
    )


@pytest.fixture
def mock_image_embedding(monkeypatch):
    monkeypatch.setattr(
        retriever,
        "embed_image",
        lambda image_path: [1.0, 0.0, 0.0],
    )


# ============================================================
# Article retrieval
# ============================================================


def test_retrieve_articles(
    populated_database,
    mock_text_embedding,
):
    results = retrieve_articles(
        query="Italian pizza",
        top_k=3,
        persist_directory=populated_database,
    )

    assert [result["id"] for result in results] == [
        "1000001",
        "1000002",
        "1000003",
    ]

    assert results[0]["distance"] == pytest.approx(
        0.0, abs=1e-6
    )


@pytest.mark.parametrize("top_k", [1, 2, 3, 10])
def test_retrieve_articles_respects_top_k(
    populated_database,
    mock_text_embedding,
    top_k,
):
    results = retrieve_articles(
        query="Restaurant",
        top_k=top_k,
        persist_directory=populated_database,
    )

    assert len(results) == min(top_k, 3)


def test_retrieve_articles_filters_by_location(
    populated_database,
    mock_text_embedding,
):
    results = retrieve_articles(
        query="Restaurant",
        top_k=3,
        where_filter={"location": "Pasadena"},
        persist_directory=populated_database,
    )

    assert [result["id"] for result in results] == [
        "1000001",
        "1000003",
    ]

    assert all(
        result["metadata"]["location"] == "Pasadena"
        for result in results
    )


def test_retrieve_articles_filters_by_food_style(
    populated_database,
    mock_text_embedding,
):
    results = retrieve_articles(
        query="Restaurant",
        where_filter={"food_style": "Japanese"},
        persist_directory=populated_database,
    )

    assert len(results) == 1
    assert results[0]["id"] == "1000002"


def test_retrieve_articles_no_matching_records(
    populated_database,
    mock_text_embedding,
):
    results = retrieve_articles(
        query="Restaurant",
        where_filter={"location": "Cairo"},
        persist_directory=populated_database,
    )

    assert results == []


# ============================================================
# Image retrieval
# ============================================================


def test_retrieve_images_by_image(
    populated_database,
    mock_image_embedding,
):
    results = retrieve_images_by_image(
        image_path=Path("query.png"),
        top_k=3,
        persist_directory=populated_database,
    )

    assert [result["id"] for result in results] == [
        "1",
        "2",
        "3",
    ]

    assert results[0]["distance"] == pytest.approx(
        0.0, abs=1e-6
    )


@pytest.mark.parametrize("top_k", [1, 2, 3, 10])
def test_retrieve_images_respects_top_k(
    populated_database,
    mock_image_embedding,
    top_k,
):
    results = retrieve_images_by_image(
        image_path=Path("query.png"),
        top_k=top_k,
        persist_directory=populated_database,
    )

    assert len(results) == min(top_k, 3)


def test_retrieve_images_filters_by_cuisine(
    populated_database,
    mock_image_embedding,
):
    results = retrieve_images_by_image(
        image_path=Path("query.png"),
        where_filter={"cuisine": "Japanese"},
        persist_directory=populated_database,
    )

    assert len(results) == 1
    assert results[0]["id"] == "2"
    assert results[0]["metadata"]["cuisine"] == "Japanese"


def test_retrieve_images_no_matching_records(
    populated_database,
    mock_image_embedding,
):
    results = retrieve_images_by_image(
        image_path=Path("query.png"),
        where_filter={"cuisine": "Egyptian"},
        persist_directory=populated_database,
    )

    assert results == []


# ============================================================
# Collection selection
# ============================================================


def test_retrievers_use_correct_collections(
    populated_database,
    mock_text_embedding,
    mock_image_embedding,
):
    articles = retrieve_articles(
        query="Pizza",
        persist_directory=populated_database,
    )

    images = retrieve_images_by_image(
        image_path=Path("query.png"),
        persist_directory=populated_database,
    )

    assert {result["id"] for result in articles} == {
        "1000001",
        "1000002",
        "1000003",
    }

    assert {result["id"] for result in images} == {
        "1",
        "2",
        "3",
    }


# ============================================================
# Missing database and collections
# ============================================================


@pytest.mark.parametrize(
    "retrieve, query",
    [
        (retrieve_articles, "Restaurant"),
        (retrieve_images_by_image, Path("query.png")),
    ],
)
def test_retrieval_rejects_missing_database(
    tmp_path,
    retrieve,
    query,
):
    missing_path = tmp_path / "missing_database"

    with pytest.raises(FileNotFoundError):
        retrieve(
            query,
            persist_directory=missing_path,
        )

    assert not missing_path.exists()


def test_retrieve_articles_rejects_missing_collection(
    client,
    database_path,
    mock_text_embedding,
):
    with pytest.raises(NotFoundError):
        retrieve_articles(
            query="Restaurant",
            persist_directory=database_path,
        )

    assert len(client.list_collections()) == 0


def test_retrieve_images_rejects_missing_collection(
    client,
    database_path,
    mock_image_embedding,
):
    with pytest.raises(NotFoundError):
        retrieve_images_by_image(
            image_path=Path("query.png"),
            persist_directory=database_path,
        )

    assert len(client.list_collections()) == 0


# ============================================================
# Empty collections
# ============================================================


def test_retrieve_articles_from_empty_collection(
    client,
    database_path,
    mock_text_embedding,
):
    get_restaurant_collection(client)

    results = retrieve_articles(
        query="Restaurant",
        persist_directory=database_path,
    )

    assert results == []


def test_retrieve_images_from_empty_collection(
    client,
    database_path,
    mock_image_embedding,
):
    get_food_image_collection(client)

    results = retrieve_images_by_image(
        image_path=Path("query.png"),
        persist_directory=database_path,
    )

    assert results == []


# ============================================================
# Embedding failure handling
# ============================================================


def test_retrieve_articles_propagates_embedding_error(
    populated_database,
    monkeypatch,
):
    def failing_embedding(query):
        raise RuntimeError("Text embedding failed.")

    monkeypatch.setattr(
        retriever,
        "embed_text",
        failing_embedding,
    )

    with pytest.raises(
        RuntimeError, match="Text embedding failed"
    ):
        retrieve_articles(
            query="Restaurant",
            persist_directory=populated_database,
        )


def test_retrieve_images_propagates_embedding_error(
    populated_database,
    monkeypatch,
):
    def failing_embedding(image_path):
        raise RuntimeError("Image embedding failed.")

    monkeypatch.setattr(
        retriever,
        "embed_image",
        failing_embedding,
    )

    with pytest.raises(
        RuntimeError, match="Image embedding failed"
    ):
        retrieve_images_by_image(
            image_path=Path("query.png"),
            persist_directory=populated_database,
        )


# ============================================================
# Input validation
# ============================================================


@pytest.mark.parametrize(
    "top_k",
    [0, -1, 1.5, "5", True, None],
)
def test_retrieve_articles_rejects_invalid_top_k(
    populated_database,
    mock_text_embedding,
    top_k,
):
    with pytest.raises(ValueError, match="top_k"):
        retrieve_articles(
            query="Restaurant",
            top_k=top_k,
            persist_directory=populated_database,
        )


@pytest.mark.parametrize(
    "top_k",
    [0, -1, 1.5, "5", True, None],
)
def test_retrieve_images_rejects_invalid_top_k(
    populated_database,
    mock_image_embedding,
    top_k,
):
    with pytest.raises(ValueError, match="top_k"):
        retrieve_images_by_image(
            image_path=Path("query.png"),
            top_k=top_k,
            persist_directory=populated_database,
        )


# ============================================================
# Result structure
# ============================================================


def test_retrieve_articles_result_structure(
    populated_database,
    mock_text_embedding,
):
    results = retrieve_articles(
        query="Pizza",
        top_k=1,
        persist_directory=populated_database,
    )

    assert len(results) == 1

    result = results[0]

    assert set(result) == {
        "id",
        "document",
        "metadata",
        "distance",
    }

    assert result["id"] == "1000001"
    assert result["document"] == (
        "Italian restaurant serving pizza."
    )
    assert result["metadata"]["food_style"] == "Italian"
    assert isinstance(result["distance"], float)


def test_retrieve_images_result_structure(
    populated_database,
    mock_image_embedding,
):
    results = retrieve_images_by_image(
        image_path=Path("query.png"),
        top_k=1,
        persist_directory=populated_database,
    )

    assert len(results) == 1

    result = results[0]

    assert set(result) == {
        "id",
        "document",
        "metadata",
        "distance",
    }

    assert result["id"] == "1"
    assert result["document"] == (
        "Image of an Italian pizza."
    )
    assert result["metadata"]["cuisine"] == "Italian"
    assert result["metadata"]["image_path"] == "recipe1.png"
    assert isinstance(result["distance"], float)

# ============================================================
# Text-to-Image Retrieval
# ============================================================


@pytest.fixture
def mock_clip_text_embedding(monkeypatch):
    monkeypatch.setattr(
        retriever,
        "embed_clip_text",
        lambda query: [1.0, 0.0, 0.0],
    )


def test_retrieve_images_by_text(
    populated_database,
    mock_clip_text_embedding,
):
    results = retriever.retrieve_images_by_text(
        query="Italian pizza",
        top_k=3,
        persist_directory=populated_database,
    )

    assert [result["id"] for result in results] == ["1", "2", "3"]

    assert results[0]["distance"] == pytest.approx(0.0, abs=1e-6)


@pytest.mark.parametrize("top_k", [1, 2, 3, 10])
def test_retrieve_images_by_text_respects_top_k(
    populated_database,
    mock_clip_text_embedding,
    top_k,
):
    results = retriever.retrieve_images_by_text(
        query="Pizza",
        top_k=top_k,
        persist_directory=populated_database,
    )

    assert len(results) == min(top_k, 3)


def test_retrieve_images_by_text_filters_by_cuisine(
    populated_database,
    mock_clip_text_embedding,
):
    results = retriever.retrieve_images_by_text(
        query="Sushi",
        where_filter={"cuisine": "Japanese"},
        persist_directory=populated_database,
    )

    assert len(results) == 1
    assert results[0]["id"] == "2"
    assert results[0]["metadata"]["cuisine"] == "Japanese"


def test_retrieve_images_by_text_no_matching_records(
    populated_database,
    mock_clip_text_embedding,
):
    results = retriever.retrieve_images_by_text(
        query="Pizza",
        where_filter={"cuisine": "Egyptian"},
        persist_directory=populated_database,
    )

    assert results == []


def test_retrieve_images_by_text_rejects_missing_database(
    tmp_path,
):
    missing_path = tmp_path / "missing_database"

    with pytest.raises(FileNotFoundError):
        retriever.retrieve_images_by_text(
            query="Pizza",
            persist_directory=missing_path,
        )

    assert not missing_path.exists()


def test_retrieve_images_by_text_rejects_missing_collection(
    client,
    database_path,
    mock_clip_text_embedding,
):
    with pytest.raises(NotFoundError):
        retriever.retrieve_images_by_text(
            query="Pizza",
            persist_directory=database_path,
        )

    assert len(client.list_collections()) == 0


def test_retrieve_images_by_text_empty_collection(
    client,
    database_path,
    mock_clip_text_embedding,
):
    get_food_image_collection(client)

    results = retriever.retrieve_images_by_text(
        query="Pizza",
        persist_directory=database_path,
    )

    assert results == []


@pytest.mark.parametrize(
    "top_k",
    [0, -1, 1.5, "5", True, None],
)
def test_retrieve_images_by_text_rejects_invalid_top_k(
    populated_database,
    mock_clip_text_embedding,
    top_k,
):
    with pytest.raises(ValueError, match="top_k"):
        retriever.retrieve_images_by_text(
            query="Pizza",
            top_k=top_k,
            persist_directory=populated_database,
        )


def test_retrieve_images_by_text_propagates_embedding_error(
    populated_database,
    monkeypatch,
):
    def failing_embedding(query):
        raise RuntimeError("CLIP text embedding failed.")

    monkeypatch.setattr(
        retriever,
        "embed_clip_text",
        failing_embedding,
    )

    with pytest.raises(
        RuntimeError,
        match="CLIP text embedding failed",
    ):
        retriever.retrieve_images_by_text(
            query="Pizza",
            persist_directory=populated_database,
        )


def test_retrieve_images_by_text_result_structure(
    populated_database,
    mock_clip_text_embedding,
):
    results = retriever.retrieve_images_by_text(
        query="Pizza",
        top_k=1,
        persist_directory=populated_database,
    )

    result = results[0]

    assert set(result) == {
        "id",
        "document",
        "metadata",
        "distance",
    }

    assert result["id"] == "1"
    assert result["metadata"]["cuisine"] == "Italian"
    assert isinstance(result["distance"], float)


# ============================================================
# Multimodal Retrieval Integration
# ============================================================


@pytest.fixture
def mock_multimodal_embeddings(
    mock_text_embedding,
    mock_clip_text_embedding,
    mock_image_embedding,
):
    """Mock all embedding paths while retaining real ChromaDB."""


def test_retrieve_multimodal_text_only(
    populated_database,
    mock_multimodal_embeddings,
):
    results = retriever.retrieve_multimodal(
        query="Italian pizza",
        top_n=None,
        persist_directory=populated_database,
    )

    assert len(results) == 6

    assert {r["modality"] for r in results} == {
        "article",
        "image",
    }

    assert results[0]["id"] == "1000001"
    assert results[0]["fused_score"] == pytest.approx(0.6)


def test_retrieve_multimodal_image_only(
    populated_database,
    mock_multimodal_embeddings,
):
    results = retriever.retrieve_multimodal(
        image_path=Path("query.png"),
        top_n=None,
        persist_directory=populated_database,
    )

    assert len(results) == 3
    assert all(r["modality"] == "image" for r in results)

    assert results[0]["id"] == "1"
    assert results[0]["fused_score"] == pytest.approx(1.0)

    assert all("merged_score" not in r for r in results)


def test_retrieve_multimodal_combined_input(
    populated_database,
    mock_multimodal_embeddings,
):
    results = retriever.retrieve_multimodal(
        query="Pizza",
        image_path=Path("query.png"),
        top_n=None,
        persist_directory=populated_database,
    )

    assert len(results) == 6

    images = [r for r in results if r["modality"] == "image"]

    assert len(images) == 3
    assert len({r["id"] for r in images}) == 3

    assert images[0]["id"] == "1"
    assert images[0]["text_score"] == pytest.approx(1.0)
    assert images[0]["visual_score"] == pytest.approx(1.0)
    assert images[0]["merged_score"] == pytest.approx(1.0)
    assert images[0]["fused_score"] == pytest.approx(0.4)


@pytest.mark.parametrize(
    "top_n, expected_count",
    [
        (0, 0),
        (1, 1),
        (3, 3),
        (5, 5),
        (10, 6),
        (None, 6),
    ],
)
def test_retrieve_multimodal_respects_top_n(
    populated_database,
    mock_multimodal_embeddings,
    top_n,
    expected_count,
):
    results = retriever.retrieve_multimodal(
        query="Pizza",
        top_n=top_n,
        persist_directory=populated_database,
    )

    assert len(results) == expected_count


def test_retrieve_multimodal_respects_candidate_limits(
    populated_database,
    mock_multimodal_embeddings,
):
    results = retriever.retrieve_multimodal(
        query="Pizza",
        k_text=1,
        k_img=2,
        top_n=None,
        persist_directory=populated_database,
    )

    articles = [r for r in results if r["modality"] == "article"]

    images = [r for r in results if r["modality"] == "image"]

    assert len(articles) == 1
    assert len(images) == 2


def test_retrieve_multimodal_applies_independent_filters(
    populated_database,
    mock_multimodal_embeddings,
):
    results = retriever.retrieve_multimodal(
        query="Pizza",
        where_text={"location": "Pasadena"},
        where_img={"cuisine": "Japanese"},
        top_n=None,
        persist_directory=populated_database,
    )

    articles = [r for r in results if r["modality"] == "article"]

    images = [r for r in results if r["modality"] == "image"]

    assert len(articles) == 2
    assert len(images) == 1

    assert all(r["metadata"]["location"] == "Pasadena" for r in articles)

    assert images[0]["metadata"]["cuisine"] == "Japanese"


def test_retrieve_multimodal_combined_metadata_filters(
    populated_database,
    mock_multimodal_embeddings,
):
    results = retriever.retrieve_multimodal(
        query="Sushi",
        image_path=Path("query.png"),
        where_text={"location": "Los Angeles"},
        where_img={"cuisine": "Japanese"},
        top_n=None,
        persist_directory=populated_database,
    )

    assert len(results) == 2

    articles = [r for r in results if r["modality"] == "article"]

    images = [r for r in results if r["modality"] == "image"]

    assert articles[0]["id"] == "1000002"
    assert images[0]["id"] == "2"

    assert images[0]["merged_score"] == pytest.approx(1.0)


@pytest.mark.parametrize(
    "w_text, w_img, expected_modality",
    [
        (0.8, 0.2, "article"),
        (0.6, 0.4, "article"),
        (0.3, 0.7, "image"),
        (0.0, 1.0, "image"),
        (1.0, 0.0, "article"),
    ],
)
def test_retrieve_multimodal_weight_tuning(
    populated_database,
    mock_multimodal_embeddings,
    w_text,
    w_img,
    expected_modality,
):
    results = retriever.retrieve_multimodal(
        query="Pizza",
        w_text=w_text,
        w_img=w_img,
        persist_directory=populated_database,
    )

    assert results[0]["modality"] == expected_modality


@pytest.mark.parametrize(
    "w_text_image, w_visual_image, expected_id",
    [
        (0.8, 0.2, "1"),
        (0.2, 0.8, "3"),
    ],
)
def test_retrieve_multimodal_image_signal_weights(
    populated_database,
    mock_multimodal_embeddings,
    monkeypatch,
    w_text_image,
    w_visual_image,
    expected_id,
):
    # The text query favors pizza.
    # The visual query favors pastries.
    monkeypatch.setattr(
        retriever,
        "embed_image",
        lambda image_path: [0.0, 0.0, 1.0],
    )

    results = retriever.retrieve_multimodal(
        query="Pizza",
        image_path=Path("query.png"),
        w_text_image=w_text_image,
        w_visual_image=w_visual_image,
        top_n=None,
        persist_directory=populated_database,
    )

    images = [r for r in results if r["modality"] == "image"]

    assert images[0]["id"] == expected_id


def test_retrieve_multimodal_no_matching_articles(
    populated_database,
    mock_multimodal_embeddings,
):
    results = retriever.retrieve_multimodal(
        query="Pizza",
        where_text={"location": "Cairo"},
        top_n=None,
        persist_directory=populated_database,
    )

    assert len(results) == 3
    assert all(r["modality"] == "image" for r in results)

    # Preserve configured image weight.
    assert results[0]["fused_score"] == pytest.approx(0.4)


def test_retrieve_multimodal_no_matching_images(
    populated_database,
    mock_multimodal_embeddings,
):
    results = retriever.retrieve_multimodal(
        query="Pizza",
        where_img={"cuisine": "Egyptian"},
        top_n=None,
        persist_directory=populated_database,
    )

    assert len(results) == 3
    assert all(r["modality"] == "article" for r in results)


def test_retrieve_multimodal_no_matching_candidates(
    populated_database,
    mock_multimodal_embeddings,
):
    results = retriever.retrieve_multimodal(
        query="Pizza",
        where_text={"location": "Cairo"},
        where_img={"cuisine": "Egyptian"},
        persist_directory=populated_database,
    )

    assert results == []


def test_retrieve_multimodal_combined_no_matching_images(
    populated_database,
    mock_multimodal_embeddings,
):
    results = retriever.retrieve_multimodal(
        query="Pizza",
        image_path=Path("query.png"),
        where_img={"cuisine": "Egyptian"},
        top_n=None,
        persist_directory=populated_database,
    )

    assert len(results) == 3
    assert all(r["modality"] == "article" for r in results)


def test_retrieve_multimodal_scores_are_descending(
    populated_database,
    mock_multimodal_embeddings,
):
    results = retriever.retrieve_multimodal(
        query="Pizza",
        image_path=Path("query.png"),
        top_n=None,
        persist_directory=populated_database,
    )

    scores = [r["fused_score"] for r in results]

    assert scores == sorted(scores, reverse=True)


# ============================================================
# Multimodal Input Validation
# ============================================================


def test_retrieve_multimodal_rejects_missing_inputs():
    with pytest.raises(ValueError):
        retriever.retrieve_multimodal()


@pytest.mark.parametrize(
    "query",
    ["", " ", "\n", "\t", 123, True, [], {}],
)
def test_retrieve_multimodal_rejects_invalid_query(query):
    with pytest.raises(ValueError):
        retriever.retrieve_multimodal(query=query)


def test_retrieve_multimodal_rejects_blank_query_with_image():
    with pytest.raises(ValueError):
        retriever.retrieve_multimodal(
            query="   ",
            image_path=Path("query.png"),
        )


@pytest.mark.parametrize(
    "top_n",
    [-1, 1.5, "5", True],
)
def test_retrieve_multimodal_rejects_invalid_top_n(
    populated_database,
    mock_multimodal_embeddings,
    top_n,
):
    with pytest.raises(ValueError):
        retriever.retrieve_multimodal(
            query="Pizza",
            top_n=top_n,
            persist_directory=populated_database,
        )


@pytest.mark.parametrize(
    "w_text, w_img",
    [
        (-0.2, 1.2),
        (0.5, 0.6),
        (float("nan"), 0.5),
        (0.5, float("inf")),
    ],
)
def test_retrieve_multimodal_rejects_invalid_weights(
    populated_database,
    mock_multimodal_embeddings,
    w_text,
    w_img,
):
    with pytest.raises(ValueError):
        retriever.retrieve_multimodal(
            query="Pizza",
            w_text=w_text,
            w_img=w_img,
            persist_directory=populated_database,
        )


def test_retrieve_multimodal_rejects_invalid_image_signal_weights(
    populated_database,
    mock_multimodal_embeddings,
):
    with pytest.raises(ValueError):
        retriever.retrieve_multimodal(
            query="Pizza",
            image_path=Path("query.png"),
            w_text_image=0.8,
            w_visual_image=0.8,
            persist_directory=populated_database,
        )


# ============================================================
# Multimodal Retrieval Routing
# ============================================================


@pytest.fixture
def mocked_retrieval_paths(monkeypatch):
    """Record which retrieval paths are executed."""

    calls = []

    def fake_articles(**kwargs):
        calls.append(("articles", kwargs))
        return []

    def fake_text_images(**kwargs):
        calls.append(("text_images", kwargs))
        return []

    def fake_visual_images(**kwargs):
        calls.append(("visual_images", kwargs))
        return []

    monkeypatch.setattr(
        retriever,
        "retrieve_articles",
        fake_articles,
    )

    monkeypatch.setattr(
        retriever,
        "retrieve_images_by_text",
        fake_text_images,
    )

    monkeypatch.setattr(
        retriever,
        "retrieve_images_by_image",
        fake_visual_images,
    )

    return calls


def test_retrieve_multimodal_text_only_routing(
    mocked_retrieval_paths,
):
    retriever.retrieve_multimodal(query="Pizza")

    assert [name for name, _ in mocked_retrieval_paths] == [
        "articles",
        "text_images",
    ]


def test_retrieve_multimodal_image_only_routing(
    mocked_retrieval_paths,
):
    retriever.retrieve_multimodal(
        image_path=Path("query.png"),
    )

    assert [name for name, _ in mocked_retrieval_paths] == [
        "visual_images",
    ]


def test_retrieve_multimodal_combined_routing(
    mocked_retrieval_paths,
):
    retriever.retrieve_multimodal(
        query="Pizza",
        image_path=Path("query.png"),
    )

    assert [name for name, _ in mocked_retrieval_paths] == [
        "articles",
        "text_images",
        "visual_images",
    ]


def test_retrieve_multimodal_propagates_parameters(
    mocked_retrieval_paths,
    tmp_path,
):
    database_path = tmp_path / "custom_database"
    image_path = Path("query.png")

    retriever.retrieve_multimodal(
        query="Pizza",
        image_path=image_path,
        k_text=3,
        k_img=7,
        where_text={"location": "Pasadena"},
        where_img={"cuisine": "Italian"},
        persist_directory=database_path,
    )

    calls = dict(mocked_retrieval_paths)

    assert calls["articles"] == {
        "query": "Pizza",
        "top_k": 3,
        "where_filter": {"location": "Pasadena"},
        "persist_directory": database_path,
    }

    assert calls["text_images"] == {
        "query": "Pizza",
        "top_k": 7,
        "where_filter": {"cuisine": "Italian"},
        "persist_directory": database_path,
    }

    assert calls["visual_images"] == {
        "image_path": image_path,
        "top_k": 7,
        "where_filter": {"cuisine": "Italian"},
        "persist_directory": database_path,
    }


def test_retrieve_multimodal_invalid_query_skips_retrieval(
    mocked_retrieval_paths,
):
    with pytest.raises(ValueError):
        retriever.retrieve_multimodal(query="   ")

    assert mocked_retrieval_paths == []


def test_retrieve_multimodal_missing_inputs_skips_retrieval(
    mocked_retrieval_paths,
):
    with pytest.raises(ValueError):
        retriever.retrieve_multimodal()

    assert mocked_retrieval_paths == []
