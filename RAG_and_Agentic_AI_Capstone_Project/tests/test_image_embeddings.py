"""Tests for the CLIP image embedding pipeline."""

from pathlib import Path
from unittest.mock import MagicMock, call

import pytest
import torch
from PIL import Image, UnidentifiedImageError

from src.retrieval import image_embeddings


# ============================================================
# Fixtures
# ============================================================


@pytest.fixture
def sample_image_path(tmp_path: Path) -> Path:
    """Create a temporary RGBA image for testing."""
    image_path = tmp_path / "sample.png"

    with Image.new(
        mode="RGBA",
        size=(64, 64),
        color=(255, 0, 0, 128),
    ) as image:
        image.save(image_path)

    return image_path


@pytest.fixture
def mock_model_constructor(monkeypatch):
    """Mock CLIP model initialization and isolate the cache."""
    image_embeddings.get_image_embedding_model.cache_clear()

    mock_constructor = MagicMock()
    mock_model = mock_constructor.return_value

    # PyTorch's eval() returns the model itself.
    mock_model.eval.return_value = mock_model

    monkeypatch.setattr(
        image_embeddings.CLIPModel,
        "from_pretrained",
        mock_constructor,
    )

    yield mock_constructor

    image_embeddings.get_image_embedding_model.cache_clear()


@pytest.fixture
def mock_processor_constructor(monkeypatch):
    """Mock CLIP processor initialization and isolate the cache."""
    image_embeddings.get_image_processor.cache_clear()

    mock_constructor = MagicMock()

    monkeypatch.setattr(
        image_embeddings.CLIPProcessor,
        "from_pretrained",
        mock_constructor,
    )

    yield mock_constructor

    image_embeddings.get_image_processor.cache_clear()


@pytest.fixture
def mock_image_processor(monkeypatch):
    """Replace the real processor with a mock."""
    mock_processor = MagicMock()

    mock_processor.return_value = {"pixel_values": torch.zeros(1, 3, 224, 224)}

    monkeypatch.setattr(
        image_embeddings,
        "get_image_processor",
        lambda: mock_processor,
    )

    return mock_processor


@pytest.fixture
def mock_image_model(monkeypatch):
    """Replace the real CLIP model with a mock."""
    mock_model = MagicMock()

    mock_model.get_image_features.return_value = torch.tensor(
        [
            [3.0, 4.0],
        ]
    )

    monkeypatch.setattr(
        image_embeddings,
        "get_image_embedding_model",
        lambda: mock_model,
    )

    return mock_model


@pytest.fixture
def mock_embedding_pipeline(monkeypatch):
    """Mock individual image embedding pipeline components."""
    mock_load = MagicMock()
    mock_preprocess = MagicMock()
    mock_extract = MagicMock()
    mock_normalize = MagicMock()

    mock_preprocess.return_value = torch.zeros(1, 3, 224, 224)

    mock_extract.return_value = torch.tensor(
        [
            [3.0, 4.0],
        ]
    )

    mock_normalize.return_value = torch.tensor(
        [
            [0.6, 0.8],
        ]
    )

    monkeypatch.setattr(
        image_embeddings,
        "load_image",
        mock_load,
    )

    monkeypatch.setattr(
        image_embeddings,
        "preprocess_images",
        mock_preprocess,
    )

    monkeypatch.setattr(
        image_embeddings,
        "extract_image_features",
        mock_extract,
    )

    monkeypatch.setattr(
        image_embeddings,
        "normalize_features",
        mock_normalize,
    )

    return {
        "load": mock_load,
        "preprocess": mock_preprocess,
        "extract": mock_extract,
        "normalize": mock_normalize,
    }


# ============================================================
# Model Initialization and Caching Tests
# ============================================================


def test_get_image_embedding_model_initializes_model(
    mock_model_constructor,
):
    result = image_embeddings.get_image_embedding_model()

    assert result is mock_model_constructor.return_value

    mock_model_constructor.assert_called_once_with(
        image_embeddings.IMAGE_EMBEDDING_MODEL,
    )


def test_get_image_embedding_model_uses_evaluation_mode(
    mock_model_constructor,
):
    model = image_embeddings.get_image_embedding_model()

    model.eval.assert_called_once_with()


def test_get_image_embedding_model_reuses_cached_instance(
    mock_model_constructor,
):
    first_model = image_embeddings.get_image_embedding_model()
    second_model = image_embeddings.get_image_embedding_model()

    assert first_model is second_model

    mock_model_constructor.assert_called_once()


def test_get_image_embedding_model_uses_configured_name(
    mock_model_constructor,
    monkeypatch,
):
    monkeypatch.setattr(
        image_embeddings,
        "IMAGE_EMBEDDING_MODEL",
        "custom-clip-model",
    )

    image_embeddings.get_image_embedding_model()

    mock_model_constructor.assert_called_once_with(
        "custom-clip-model",
    )


# ============================================================
# Processor Initialization and Caching Tests
# ============================================================


def test_get_image_processor_initializes_processor(
    mock_processor_constructor,
):
    result = image_embeddings.get_image_processor()

    assert result is mock_processor_constructor.return_value

    mock_processor_constructor.assert_called_once_with(
        image_embeddings.IMAGE_EMBEDDING_MODEL,
        use_fast=False,
    )


def test_get_image_processor_reuses_cached_instance(
    mock_processor_constructor,
):
    first_processor = image_embeddings.get_image_processor()
    second_processor = image_embeddings.get_image_processor()

    assert first_processor is second_processor

    mock_processor_constructor.assert_called_once()


def test_get_image_processor_uses_configured_name(
    mock_processor_constructor,
    monkeypatch,
):
    monkeypatch.setattr(
        image_embeddings,
        "IMAGE_EMBEDDING_MODEL",
        "custom-clip-model",
    )

    image_embeddings.get_image_processor()

    mock_processor_constructor.assert_called_once_with(
        "custom-clip-model",
        use_fast=False,
    )


# ============================================================
# Image Loading Tests
# ============================================================


def test_load_image_returns_pillow_image(sample_image_path):
    result = image_embeddings.load_image(sample_image_path)

    assert isinstance(result, Image.Image)


def test_load_image_converts_to_rgb(sample_image_path):
    result = image_embeddings.load_image(sample_image_path)

    assert result.mode == "RGB"


def test_load_image_preserves_dimensions(sample_image_path):
    result = image_embeddings.load_image(sample_image_path)

    assert result.size == (64, 64)


def test_load_image_remains_readable_after_file_is_closed(
    sample_image_path,
):
    result = image_embeddings.load_image(sample_image_path)

    assert result.getpixel((0, 0)) == (255, 0, 0)


def test_load_image_rejects_missing_file(tmp_path):
    missing_path = tmp_path / "missing.png"

    with pytest.raises(
        FileNotFoundError,
        match="missing.png",
    ):
        image_embeddings.load_image(missing_path)


def test_load_image_rejects_directory(tmp_path):
    with pytest.raises(FileNotFoundError):
        image_embeddings.load_image(tmp_path)


def test_load_image_rejects_corrupted_image(tmp_path):
    corrupted_path = tmp_path / "corrupted.png"

    corrupted_path.write_bytes(b"Invalid image content")

    with pytest.raises(UnidentifiedImageError):
        image_embeddings.load_image(corrupted_path)


# ============================================================
# Image Preprocessing Tests
# ============================================================


def test_preprocess_images_returns_tensor(mock_image_processor):
    images = [Image.new("RGB", (64, 64))]

    result = image_embeddings.preprocess_images(images)

    assert isinstance(result, torch.Tensor)
    assert result.shape == (1, 3, 224, 224)

    mock_image_processor.assert_called_once_with(
        images=images,
        return_tensors="pt",
    )


def test_preprocess_images_supports_multiple_images(
    mock_image_processor,
):
    images = [
        Image.new("RGB", (64, 64)),
        Image.new("RGB", (128, 128)),
        Image.new("RGB", (32, 32)),
    ]

    expected_tensor = torch.zeros(3, 3, 224, 224)

    mock_image_processor.return_value = {
        "pixel_values": expected_tensor,
    }

    result = image_embeddings.preprocess_images(images)

    assert result.shape == (3, 3, 224, 224)
    assert torch.equal(result, expected_tensor)

    mock_image_processor.assert_called_once_with(
        images=images,
        return_tensors="pt",
    )


def test_preprocess_images_rejects_empty_input(
    mock_image_processor,
):
    with pytest.raises(ValueError):
        image_embeddings.preprocess_images([])

    mock_image_processor.assert_not_called()


def test_preprocess_empty_input_does_not_load_processor(
    monkeypatch,
):
    mock_getter = MagicMock()

    monkeypatch.setattr(
        image_embeddings,
        "get_image_processor",
        mock_getter,
    )

    with pytest.raises(ValueError):
        image_embeddings.preprocess_images([])

    mock_getter.assert_not_called()


# ============================================================
# Image Feature Extraction Tests
# ============================================================


def test_extract_image_features_returns_tensor(mock_image_model):
    pixel_values = torch.zeros(1, 3, 224, 224)

    result = image_embeddings.extract_image_features(
        pixel_values,
    )

    expected = torch.tensor([[3.0, 4.0]])

    assert isinstance(result, torch.Tensor)
    assert torch.equal(result, expected)

    mock_image_model.get_image_features.assert_called_once_with(
        pixel_values=pixel_values,
    )


def test_extract_image_features_disables_gradients(
    mock_image_model,
):
    pixel_values = torch.ones(
        1,
        3,
        224,
        224,
        requires_grad=True,
    )

    def fake_inference(pixel_values):
        assert not torch.is_grad_enabled()

        return pixel_values.mean(
            dim=(2, 3),
        )

    mock_image_model.get_image_features.side_effect = fake_inference

    with torch.enable_grad():
        result = image_embeddings.extract_image_features(
            pixel_values,
        )

        assert torch.is_grad_enabled()

    assert result.requires_grad is False


def test_extract_image_features_propagates_model_error(
    mock_image_model,
):
    mock_image_model.get_image_features.side_effect = RuntimeError(
        "Image inference failed."
    )

    pixel_values = torch.zeros(1, 3, 224, 224)

    with pytest.raises(
        RuntimeError,
        match="Image inference failed",
    ):
        image_embeddings.extract_image_features(
            pixel_values,
        )


# ============================================================
# L2 Normalization Tests
# ============================================================


def test_normalize_features_single_embedding():
    features = torch.tensor(
        [
            [3.0, 4.0],
        ]
    )

    result = image_embeddings.normalize_features(features)

    expected = torch.tensor(
        [
            [0.6, 0.8],
        ]
    )

    assert torch.allclose(result, expected)


def test_normalize_features_multiple_embeddings():
    features = torch.tensor(
        [
            [3.0, 4.0],
            [5.0, 12.0],
            [8.0, 15.0],
        ]
    )

    result = image_embeddings.normalize_features(features)

    expected = torch.tensor(
        [
            [3.0 / 5.0, 4.0 / 5.0],
            [5.0 / 13.0, 12.0 / 13.0],
            [8.0 / 17.0, 15.0 / 17.0],
        ]
    )

    assert torch.allclose(result, expected)


def test_normalize_features_produces_unit_magnitudes():
    features = torch.tensor(
        [
            [3.0, 4.0],
            [5.0, 12.0],
            [8.0, 15.0],
        ]
    )

    result = image_embeddings.normalize_features(features)

    norms = result.norm(p=2, dim=1)

    assert torch.allclose(
        norms,
        torch.ones(3),
    )


@pytest.mark.parametrize(
    "shape",
    [
        (1, 2),
        (3, 2),
        (1, 512),
        (5, 512),
    ],
)
def test_normalize_features_preserves_shape(shape):
    features = torch.ones(shape)

    result = image_embeddings.normalize_features(features)

    assert result.shape == features.shape


@pytest.mark.parametrize(
    "values",
    [
        [[0.0, 0.0]],
        [[3.0, 4.0], [0.0, 0.0]],
        [[0.0, 0.0], [5.0, 12.0]],
    ],
)
def test_normalize_features_rejects_zero_vectors(values):
    features = torch.tensor(values)

    with pytest.raises(ValueError):
        image_embeddings.normalize_features(features)


def test_normalize_features_preserves_original_tensor():
    features = torch.tensor(
        [
            [3.0, 4.0],
            [5.0, 12.0],
        ]
    )

    original = features.clone()

    image_embeddings.normalize_features(features)

    assert torch.equal(features, original)


def test_normalize_features_supports_negative_values():
    features = torch.tensor(
        [
            [-3.0, 4.0],
        ]
    )

    result = image_embeddings.normalize_features(features)

    expected = torch.tensor(
        [
            [-0.6, 0.8],
        ]
    )

    assert torch.allclose(result, expected)


# ============================================================
# Single Image Embedding Tests
# ============================================================


def test_embed_image_returns_embedding(
    mock_embedding_pipeline,
    sample_image_path,
):
    result = image_embeddings.embed_image(sample_image_path)

    assert isinstance(result, list)
    assert len(result) == 2
    assert result == pytest.approx([0.6, 0.8])


def test_embed_image_calls_pipeline_components(
    mock_embedding_pipeline,
    sample_image_path,
):
    mocks = mock_embedding_pipeline

    image_embeddings.embed_image(sample_image_path)

    mocks["load"].assert_called_once_with(sample_image_path)

    mocks["preprocess"].assert_called_once_with(
        [
            mocks["load"].return_value,
        ]
    )

    mocks["extract"].assert_called_once_with(
        mocks["preprocess"].return_value,
    )

    mocks["normalize"].assert_called_once_with(
        mocks["extract"].return_value,
    )


def test_embed_image_propagates_loading_error(
    mock_embedding_pipeline,
    tmp_path,
):
    mocks = mock_embedding_pipeline

    mocks["load"].side_effect = FileNotFoundError("Image not found.")

    with pytest.raises(FileNotFoundError):
        image_embeddings.embed_image(
            tmp_path / "missing.png",
        )

    mocks["preprocess"].assert_not_called()
    mocks["extract"].assert_not_called()
    mocks["normalize"].assert_not_called()


# ============================================================
# Batch Image Embedding Tests
# ============================================================


def test_embed_images_returns_embeddings(
    mock_embedding_pipeline,
    tmp_path,
):
    mocks = mock_embedding_pipeline

    paths = [
        tmp_path / "image1.png",
        tmp_path / "image2.png",
    ]

    mocks["normalize"].return_value = torch.tensor(
        [
            [0.6, 0.8],
            [0.8, 0.6],
        ]
    )

    result = image_embeddings.embed_images(
        paths,
        batch_size=2,
    )

    assert isinstance(result, list)
    assert len(result) == 2

    assert result[0] == pytest.approx([0.6, 0.8])
    assert result[1] == pytest.approx([0.8, 0.6])


def test_embed_images_empty_input(mock_embedding_pipeline):
    result = image_embeddings.embed_images([])

    assert result == []

    for mock_component in mock_embedding_pipeline.values():
        mock_component.assert_not_called()


@pytest.mark.parametrize(
    "batch_size",
    [0, -1, -32],
)
def test_embed_images_rejects_invalid_batch_size(
    mock_embedding_pipeline,
    tmp_path,
    batch_size,
):
    paths = [tmp_path / "image1.png"]

    with pytest.raises(ValueError):
        image_embeddings.embed_images(
            paths,
            batch_size=batch_size,
        )

    for mock_component in mock_embedding_pipeline.values():
        mock_component.assert_not_called()


def test_embed_images_rejects_invalid_batch_size_when_empty(
    mock_embedding_pipeline,
):
    with pytest.raises(ValueError):
        image_embeddings.embed_images(
            [],
            batch_size=0,
        )

    for mock_component in mock_embedding_pipeline.values():
        mock_component.assert_not_called()


def test_embed_images_processes_correct_number_of_batches(
    mock_embedding_pipeline,
    tmp_path,
):
    mocks = mock_embedding_pipeline

    paths = [tmp_path / f"image{i}.png" for i in range(5)]

    mocks["normalize"].side_effect = [
        torch.tensor(
            [
                [0.6, 0.8],
                [0.8, 0.6],
            ]
        ),
        torch.tensor(
            [
                [1.0, 0.0],
                [0.0, 1.0],
            ]
        ),
        torch.tensor(
            [
                [-0.6, 0.8],
            ]
        ),
    ]

    result = image_embeddings.embed_images(
        paths,
        batch_size=2,
    )

    assert len(result) == 5

    assert mocks["load"].call_count == 5
    assert mocks["preprocess"].call_count == 3
    assert mocks["extract"].call_count == 3
    assert mocks["normalize"].call_count == 3


def test_embed_images_preserves_input_order(
    mock_embedding_pipeline,
    tmp_path,
):
    mocks = mock_embedding_pipeline

    paths = [tmp_path / f"image{i}.png" for i in range(5)]

    images = [MagicMock() for _ in paths]

    mocks["load"].side_effect = images

    mocks["normalize"].side_effect = [
        torch.tensor(
            [
                [0.6, 0.8],
                [0.8, 0.6],
            ]
        ),
        torch.tensor(
            [
                [1.0, 0.0],
                [0.0, 1.0],
            ]
        ),
        torch.tensor(
            [
                [-0.6, 0.8],
            ]
        ),
    ]

    result = image_embeddings.embed_images(
        paths,
        batch_size=2,
    )

    expected = [
        [0.6, 0.8],
        [0.8, 0.6],
        [1.0, 0.0],
        [0.0, 1.0],
        [-0.6, 0.8],
    ]

    assert torch.allclose(
        torch.tensor(result),
        torch.tensor(expected),
    )

    assert mocks["load"].call_args_list == [call(path) for path in paths]

    assert mocks["preprocess"].call_args_list == [
        call(images[0:2]),
        call(images[2:4]),
        call(images[4:5]),
    ]


def test_embed_images_loads_only_current_batch(
    mock_embedding_pipeline,
    tmp_path,
):
    mocks = mock_embedding_pipeline

    paths = [tmp_path / f"image{i}.png" for i in range(5)]

    loaded_counts = []

    def fake_preprocess(images):
        loaded_counts.append(mocks["load"].call_count)

        return torch.zeros(len(images), 3, 224, 224)

    def fake_extract(pixel_values):
        return torch.ones(pixel_values.shape[0], 2)

    mocks["preprocess"].side_effect = fake_preprocess
    mocks["extract"].side_effect = fake_extract

    mocks["normalize"].side_effect = lambda features: (
        features / features.norm(p=2, dim=1, keepdim=True)
    )

    result = image_embeddings.embed_images(
        paths,
        batch_size=2,
    )

    assert loaded_counts == [2, 4, 5]
    assert len(result) == 5


def test_embed_images_propagates_missing_image_error(
    mock_embedding_pipeline,
    tmp_path,
):
    mocks = mock_embedding_pipeline

    paths = [
        tmp_path / "image1.png",
        tmp_path / "missing.png",
    ]

    mocks["load"].side_effect = [
        MagicMock(),
        FileNotFoundError("Missing image."),
    ]

    with pytest.raises(
        FileNotFoundError,
        match="Missing image",
    ):
        image_embeddings.embed_images(
            paths,
            batch_size=2,
        )

    mocks["preprocess"].assert_not_called()
    mocks["extract"].assert_not_called()
    mocks["normalize"].assert_not_called()


# ============================================================
# CLIP Text Embedding Tests
# ============================================================


@pytest.fixture
def mock_clip_text_pipeline(
    mock_image_processor,
    mock_image_model,
):
    """Configure existing CLIP mocks for text embedding."""

    mock_image_processor.return_value = {
        "input_ids": torch.tensor([[1, 2, 3]]),
        "attention_mask": torch.tensor([[1, 1, 1]]),
    }

    mock_image_model.get_text_features.return_value = torch.tensor([[3.0, 4.0]])

    return mock_image_processor, mock_image_model


def test_embed_clip_text_returns_normalized_embedding(
    mock_clip_text_pipeline,
):
    result = image_embeddings.embed_clip_text("fresh sushi")

    assert isinstance(result, list)
    assert len(result) == 2
    assert result == pytest.approx([0.6, 0.8])
    assert all(isinstance(value, float) for value in result)


def test_embed_clip_text_returns_512_dimensions(
    mock_clip_text_pipeline,
):
    _, model = mock_clip_text_pipeline

    model.get_text_features.return_value = torch.ones(1, 512)

    result = image_embeddings.embed_clip_text("fresh sushi")

    assert isinstance(result, list)
    assert len(result) == 512


def test_embed_clip_text_produces_unit_magnitude(
    mock_clip_text_pipeline,
):
    _, model = mock_clip_text_pipeline

    model.get_text_features.return_value = torch.arange(
        1, 513, dtype=torch.float32
    ).reshape(1, 512)

    result = image_embeddings.embed_clip_text("fresh sushi")

    magnitude = torch.tensor(result).norm(p=2).item()

    assert magnitude == pytest.approx(1.0)


def test_embed_clip_text_calls_processor_correctly(
    mock_clip_text_pipeline,
):
    processor, _ = mock_clip_text_pipeline

    image_embeddings.embed_clip_text("fresh sushi")

    processor.assert_called_once_with(
        text="fresh sushi",
        return_tensors="pt",
        padding=True,
        truncation=True,
    )


def test_embed_clip_text_calls_text_encoder(
    mock_clip_text_pipeline,
):
    processor, model = mock_clip_text_pipeline

    image_embeddings.embed_clip_text("fresh sushi")

    model.get_text_features.assert_called_once_with(**processor.return_value)

    model.get_image_features.assert_not_called()


def test_embed_clip_text_disables_gradients(
    mock_clip_text_pipeline,
):
    _, model = mock_clip_text_pipeline

    def fake_inference(**kwargs):
        assert not torch.is_grad_enabled()

        return torch.tensor([[3.0, 4.0]])

    model.get_text_features.side_effect = fake_inference

    with torch.enable_grad():
        result = image_embeddings.embed_clip_text("fresh sushi")

        assert torch.is_grad_enabled()

    assert result == pytest.approx([0.6, 0.8])


@pytest.mark.parametrize(
    "query",
    [
        "",
        " ",
        "   ",
        "\n",
        "\t",
        None,
        123,
        True,
        [],
        ["fresh sushi"],
        {},
    ],
)
def test_embed_clip_text_rejects_invalid_query(
    query,
    mock_clip_text_pipeline,
):
    processor, model = mock_clip_text_pipeline

    with pytest.raises(ValueError):
        image_embeddings.embed_clip_text(query)

    processor.assert_not_called()
    model.get_text_features.assert_not_called()


@pytest.mark.parametrize(
    "query",
    [
        "sushi",
        "Fresh sushi and minimalist presentation",
        "寿司",
        "سوشي طازج",
        "fresh sushi " * 100,
    ],
)
def test_embed_clip_text_accepts_valid_queries(
    query,
    mock_clip_text_pipeline,
):
    processor, _ = mock_clip_text_pipeline

    result = image_embeddings.embed_clip_text(query)

    assert result == pytest.approx([0.6, 0.8])

    processor.assert_called_once_with(
        text=query,
        return_tensors="pt",
        padding=True,
        truncation=True,
    )


def test_embed_clip_text_rejects_zero_features(
    mock_clip_text_pipeline,
):
    _, model = mock_clip_text_pipeline

    model.get_text_features.return_value = torch.zeros(1, 512)

    with pytest.raises(ValueError):
        image_embeddings.embed_clip_text("fresh sushi")


def test_embed_clip_text_supports_negative_features(
    mock_clip_text_pipeline,
):
    _, model = mock_clip_text_pipeline

    model.get_text_features.return_value = torch.tensor([[-3.0, 4.0]])

    result = image_embeddings.embed_clip_text("fresh sushi")

    assert result == pytest.approx([-0.6, 0.8])


def test_embed_clip_text_propagates_processor_error(
    mock_clip_text_pipeline,
):
    processor, model = mock_clip_text_pipeline

    processor.side_effect = RuntimeError("Tokenization failed.")

    with pytest.raises(RuntimeError, match="Tokenization failed"):
        image_embeddings.embed_clip_text("fresh sushi")

    model.get_text_features.assert_not_called()


def test_embed_clip_text_propagates_model_error(
    mock_clip_text_pipeline,
):
    _, model = mock_clip_text_pipeline

    model.get_text_features.side_effect = RuntimeError("Text inference failed.")

    with pytest.raises(RuntimeError, match="Text inference failed"):
        image_embeddings.embed_clip_text("fresh sushi")


def test_embed_clip_text_invalid_query_does_not_load_models(
    monkeypatch,
):
    processor_getter = MagicMock()
    model_getter = MagicMock()

    monkeypatch.setattr(
        image_embeddings,
        "get_image_processor",
        processor_getter,
    )

    monkeypatch.setattr(
        image_embeddings,
        "get_image_embedding_model",
        model_getter,
    )

    with pytest.raises(ValueError):
        image_embeddings.embed_clip_text("   ")

    processor_getter.assert_not_called()
    model_getter.assert_not_called()
