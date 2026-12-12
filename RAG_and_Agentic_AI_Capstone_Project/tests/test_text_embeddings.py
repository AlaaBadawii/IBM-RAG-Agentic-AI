from unittest.mock import MagicMock

import numpy as np
import pytest

from src.retrieval import text_embeddings


@pytest.fixture
def mock_text_model(monkeypatch):
    """Replace the real text embedding model with a mock."""
    mock_model = MagicMock()
    mock_model.encode.return_value = np.array([0.6, 0.8])
    monkeypatch.setattr(text_embeddings, "get_text_embedding_model", lambda: mock_model)

    return mock_model

@pytest.fixture
def mock_model_constructor(monkeypatch):
    """Replace the model constructor and isolate its cache."""

    text_embeddings.get_text_embedding_model.cache_clear()

    mock_constructor = MagicMock()

    monkeypatch.setattr(
        text_embeddings,
        "SentenceTransformer",
        mock_constructor,
    )

    yield mock_constructor

    text_embeddings.get_text_embedding_model.cache_clear()

def test_embed_text_returns_embedding(mock_text_model):
    text = "Pasta with cheese"
    embedded_text = text_embeddings.embed_text(text)

    assert isinstance(embedded_text, list)
    assert embedded_text == [0.6, 0.8]
    mock_text_model.encode.assert_called_once_with(
        text, normalize_embeddings=True, convert_to_numpy=True
    )


@pytest.mark.parametrize("text", ["", "   ", "\t", "\n"])
def test_embed_text_rejects_empty_input(mock_text_model, text):
    with pytest.raises(ValueError):
        text_embeddings.embed_text(text)

    mock_text_model.encode.assert_not_called()


def test_embed_texts_returns_embeddings(mock_text_model):
    texts = ["Pasta", "Pizza", "Salmon"]

    expected_value = [
        [0.6, 0.8],
        [0.8, 0.6],
        [1.0, 0.0],
    ]

    mock_text_model.encode.return_value = np.array(expected_value)

    embeddings = text_embeddings.embed_texts(
        texts,
        batch_size=2
    )

    assert isinstance(embeddings, list)
    assert len(embeddings) == len(texts)
    assert embeddings == expected_value

    mock_text_model.encode.assert_called_once_with(
        texts,
        batch_size=2,
        normalize_embeddings=True,
        convert_to_numpy=True,
    )

def test_embed_texts_empty_input(mock_text_model):
    embeddings = text_embeddings.embed_texts([])

    assert embeddings == []
    mock_text_model.encode.assert_not_called()

@pytest.mark.parametrize(
    "texts",
    [
        [""],
        ["   "],
        ["Pasta", ""],
        ["Pasta", "   ", "Pizza"],
        ["\t", "Pizza"],
        ["Pasta", "\n"],
    ],
)
def test_embed_texts_rejects_invalid_texts(
    mock_text_model,
    texts,
):
    # Act & Assert
    with pytest.raises(ValueError):
        text_embeddings.embed_texts(texts)

    mock_text_model.encode.assert_not_called()

@pytest.mark.parametrize("batch_size", [0, -1, -32])
def test_embed_texts_rejects_invalid_batch_size(
    mock_text_model,
    batch_size,
):
    # Arrange
    texts = ["Pasta", "Pizza"]

    # Act & Assert
    with pytest.raises(ValueError):
        text_embeddings.embed_texts(
            texts,
            batch_size=batch_size,
        )

    mock_text_model.encode.assert_not_called()

def test_embed_texts_uses_default_batch_size(mock_text_model):
    # Arrange
    texts = ["Pasta", "Pizza"]

    mock_text_model.encode.return_value = np.array(
        [
            [0.6, 0.8],
            [0.8, 0.6],
        ]
    )

    # Act
    text_embeddings.embed_texts(texts)

    # Assert
    mock_text_model.encode.assert_called_once_with(
        texts,
        batch_size=32,
        normalize_embeddings=True,
        convert_to_numpy=True,
    )


def test_get_text_embedding_model_initializes_model(
    mock_model_constructor,
):
    # Act
    result = text_embeddings.get_text_embedding_model()

    # Assert
    assert result is mock_model_constructor.return_value

    mock_model_constructor.assert_called_once_with(
        text_embeddings.TEXT_EMBEDDING_MODEL,
    )


def test_get_text_embedding_model_reuses_cached_instance(
    mock_model_constructor,
):
    # Act
    first_model = text_embeddings.get_text_embedding_model()
    second_model = text_embeddings.get_text_embedding_model()
    third_model = text_embeddings.get_text_embedding_model()

    # Assert
    assert first_model is second_model
    assert second_model is third_model

    mock_model_constructor.assert_called_once_with(
        text_embeddings.TEXT_EMBEDDING_MODEL,
    )


def test_get_text_embedding_model_uses_configured_model_name(
    mock_model_constructor,
    monkeypatch,
):
    # Arrange
    custom_model_name = "custom-embedding-model"

    monkeypatch.setattr(
        text_embeddings,
        "TEXT_EMBEDDING_MODEL",
        custom_model_name,
    )

    # Act
    text_embeddings.get_text_embedding_model()

    # Assert
    mock_model_constructor.assert_called_once_with(
        custom_model_name,
    )

def test_embed_text_propagates_model_error(mock_text_model):
    # Arrange
    mock_text_model.encode.side_effect = RuntimeError("Model inference failed.")

    # Act & Assert
    with pytest.raises(
        RuntimeError,
        match="Model inference failed",
    ):
        text_embeddings.embed_text("Pasta")


def test_embed_texts_propagates_model_error(mock_text_model):
    # Arrange
    mock_text_model.encode.side_effect = RuntimeError("Batch inference failed.")

    # Act & Assert
    with pytest.raises(
        RuntimeError,
        match="Batch inference failed",
    ):
        text_embeddings.embed_texts(["Pasta", "Pizza"])

def test_invalid_single_text_does_not_load_model(monkeypatch):
    mock_getter = MagicMock()

    monkeypatch.setattr(
        text_embeddings,
        "get_text_embedding_model",
        mock_getter,
    )

    with pytest.raises(ValueError):
        text_embeddings.embed_text("")

    mock_getter.assert_not_called()


def test_empty_batch_does_not_load_model(monkeypatch):
    mock_getter = MagicMock()

    monkeypatch.setattr(
        text_embeddings,
        "get_text_embedding_model",
        mock_getter,
    )

    result = text_embeddings.embed_texts([])

    assert result == []
    mock_getter.assert_not_called()


def test_invalid_batch_does_not_load_model(monkeypatch):
    mock_getter = MagicMock()

    monkeypatch.setattr(
        text_embeddings,
        "get_text_embedding_model",
        mock_getter,
    )

    with pytest.raises(ValueError):
        text_embeddings.embed_texts(["Pasta", ""])

    mock_getter.assert_not_called()
