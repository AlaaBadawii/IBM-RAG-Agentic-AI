"""Tests for multimodal similarity fusion and ranking."""

from copy import deepcopy

import pytest

from src.retrieval.fusion import (
    to_similarity,
    minmax_normalize,
    fuse_rank,
    merge_image_results,
)


# ============================================================
# Fixtures
# ============================================================


@pytest.fixture
def article_results():
    return [
        {
            "id": "article_1",
            "document": "Japanese sushi restaurant",
            "metadata": {"location": "Oakland"},
            "distance": 0.2,
        },
        {
            "id": "article_2",
            "document": "Seafood restaurant",
            "metadata": {"location": "Pasadena"},
            "distance": 0.4,
        },
        {
            "id": "article_3",
            "document": "Italian restaurant",
            "metadata": {"location": "Oakland"},
            "distance": 0.6,
        },
    ]


@pytest.fixture
def image_results():
    return [
        {
            "id": "img_1",
            "document": "Fresh sushi",
            "metadata": {"cuisine": "Japanese"},
            "distance": 0.3,
        },
        {
            "id": "img_2",
            "document": "Grilled salmon",
            "metadata": {"cuisine": "Nordic"},
            "distance": 0.5,
        },
        {
            "id": "img_3",
            "document": "Pasta",
            "metadata": {"cuisine": "Italian"},
            "distance": 0.7,
        },
    ]


@pytest.fixture
def visual_image_results():
    return [
        {
            "id": "img_2",
            "document": "Grilled salmon",
            "metadata": {"cuisine": "Nordic"},
            "distance": 0.1,
        },
        {
            "id": "img_4",
            "document": "Rice paper rolls",
            "metadata": {"cuisine": "Vietnamese"},
            "distance": 0.3,
        },
        {
            "id": "img_5",
            "document": "Noodles",
            "metadata": {"cuisine": "Chinese"},
            "distance": 0.5,
        },
    ]


# ============================================================
# Distance-to-similarity conversion
# ============================================================


@pytest.mark.parametrize(
    "distances, expected",
    [
        ([0.2, 0.5, 0.8], [0.8, 0.5, 0.2]),
        ([0.0, 1.0, 2.0], [1.0, 0.0, -1.0]),
        ([1.2, 1.5], [-0.2, -0.5]),
        ([0.3], [0.7]),
        ([], []),
    ],
)
def test_to_similarity(distances, expected):
    assert to_similarity(distances) == pytest.approx(expected)


def test_to_similarity_preserves_input():
    distances = [0.2, 0.4, 0.6]
    original = distances.copy()

    results = to_similarity(distances)

    assert distances == original
    assert results is not distances


# ============================================================
# Min-max normalization
# ============================================================


@pytest.mark.parametrize(
    "scores, expected",
    [
        ([0.8, 0.6, 0.4], [1.0, 0.5, 0.0]),
        ([0.4, 0.6, 0.8], [0.0, 0.5, 1.0]),
        ([-0.5, 0.0, 0.5], [0.0, 0.5, 1.0]),
        ([-0.9, -0.5, -0.1], [0.0, 0.5, 1.0]),
        ([0.5, 0.5, 0.5], [1.0, 1.0, 1.0]),
        ([0.0, 0.0], [1.0, 1.0]),
        ([-0.5, -0.5], [1.0, 1.0]),
        ([0.7], [1.0]),
        ([0.5, 0.5 + 1e-10], [1.0, 1.0]),
        ([], []),
    ],
)
def test_minmax_normalize(scores, expected):
    assert minmax_normalize(scores) == pytest.approx(expected)


def test_minmax_normalize_preserves_input():
    scores = [0.8, 0.5, 0.2]
    original = scores.copy()

    results = minmax_normalize(scores)

    assert scores == original
    assert results is not scores


def test_minmax_normalize_preserves_order():
    scores = [0.3, 0.9, 0.5]

    normalized = minmax_normalize(scores)

    assert normalized[1] > normalized[2] > normalized[0]


def test_minmax_normalize_output_range():
    scores = [-10.0, -2.0, 0.0, 5.0, 10.0]

    normalized = minmax_normalize(scores)

    assert all(0.0 <= score <= 1.0 for score in normalized)


def test_minmax_normalize_small_nonconstant_range():
    scores = [0.5, 0.5 + 1e-6]

    assert minmax_normalize(scores) == pytest.approx([0.0, 1.0])


# ============================================================
# Weighted multimodal fusion
# ============================================================


def test_fuse_rank_returns_expected_order(
    article_results,
    image_results,
):
    results = fuse_rank(
        article_results,
        image_results,
        w_text=0.6,
        w_img=0.4,
        top_n=None,
    )

    assert [result["id"] for result in results] == [
        "article_1",
        "img_1",
        "article_2",
        "img_2",
        "article_3",
        "img_3",
    ]

    assert [result["fused_score"] for result in results] == pytest.approx(
        [
            0.6,
            0.4,
            0.3,
            0.2,
            0.0,
            0.0,
        ]
    )


@pytest.mark.parametrize(
    "w_text, w_img, expected_modality",
    [
        (0.8, 0.2, "article"),
        (0.6, 0.4, "article"),
        (0.3, 0.7, "image"),
        (0.2, 0.8, "image"),
        (1.0, 0.0, "article"),
        (0.0, 1.0, "image"),
    ],
)
def test_fuse_rank_weight_tuning(
    article_results,
    image_results,
    w_text,
    w_img,
    expected_modality,
):
    results = fuse_rank(
        article_results,
        image_results,
        w_text=w_text,
        w_img=w_img,
    )

    assert results[0]["modality"] == expected_modality


@pytest.mark.parametrize(
    "top_n, expected_count",
    [
        (0, 0),
        (1, 1),
        (3, 3),
        (5, 5),
        (6, 6),
        (100, 6),
        (None, 6),
    ],
)
def test_fuse_rank_top_n(
    article_results,
    image_results,
    top_n,
    expected_count,
):
    results = fuse_rank(
        article_results,
        image_results,
        top_n=top_n,
    )

    assert len(results) == expected_count


@pytest.mark.parametrize(
    "w_text, w_img",
    [
        (-0.2, 1.2),
        (1.2, -0.2),
        (0.5, 0.6),
        (0.2, 0.2),
        (0.0, 0.0),
        (float("nan"), 0.5),
        (0.5, float("nan")),
        (float("inf"), 0.5),
        (0.5, float("inf")),
        (float("-inf"), 0.5),
    ],
)
def test_fuse_rank_rejects_invalid_weights(
    article_results,
    image_results,
    w_text,
    w_img,
):
    with pytest.raises(ValueError):
        fuse_rank(
            article_results,
            image_results,
            w_text=w_text,
            w_img=w_img,
        )


@pytest.mark.parametrize(
    "top_n",
    [-1, -5, 1.5, "5", True, False],
)
def test_fuse_rank_rejects_invalid_top_n(
    article_results,
    image_results,
    top_n,
):
    with pytest.raises(ValueError):
        fuse_rank(
            article_results,
            image_results,
            top_n=top_n,
        )


def test_fuse_rank_accepts_weight_tolerance(
    article_results,
    image_results,
):
    results = fuse_rank(
        article_results,
        image_results,
        w_text=0.6,
        w_img=0.400000001,
    )

    assert results


def test_fuse_rank_empty_inputs():
    assert fuse_rank([], []) == []


def test_fuse_rank_validates_weights_with_empty_inputs():
    with pytest.raises(ValueError):
        fuse_rank([], [], w_text=0.2, w_img=0.2)


def test_fuse_rank_only_articles(article_results):
    results = fuse_rank(
        article_results,
        [],
        top_n=None,
    )

    assert len(results) == 3
    assert all(result["modality"] == "article" for result in results)

    assert results[0]["normalized_score"] == pytest.approx(1.0)
    assert results[0]["fused_score"] == pytest.approx(0.6)


def test_fuse_rank_only_images(image_results):
    results = fuse_rank(
        [],
        image_results,
        w_text=0.0,
        w_img=1.0,
        top_n=None,
    )

    assert len(results) == 3
    assert all(result["modality"] == "image" for result in results)

    assert results[0]["fused_score"] == pytest.approx(1.0)


def test_fuse_rank_single_candidate(article_results):
    results = fuse_rank(
        article_results[:1],
        [],
    )

    assert len(results) == 1
    assert results[0]["normalized_score"] == pytest.approx(1.0)
    assert results[0]["fused_score"] == pytest.approx(0.6)


def test_fuse_rank_preserves_inputs(
    article_results,
    image_results,
):
    original_articles = deepcopy(article_results)
    original_images = deepcopy(image_results)

    results = fuse_rank(article_results, image_results)

    assert article_results == original_articles
    assert image_results == original_images
    assert results[0] is not article_results[0]


def test_fuse_rank_preserves_candidate_fields(
    article_results,
    image_results,
):
    results = fuse_rank(
        article_results,
        image_results,
        top_n=None,
    )

    original_candidates = {
        **{r["id"]: r for r in article_results},
        **{r["id"]: r for r in image_results},
    }

    for result in results:
        original = original_candidates[result["id"]]

        for field in ("id", "document", "metadata", "distance"):
            assert result[field] == original[field]

        assert "modality" in result
        assert "normalized_score" in result
        assert "fused_score" in result


def test_fuse_rank_scores_are_descending(
    article_results,
    image_results,
):
    results = fuse_rank(
        article_results,
        image_results,
        top_n=None,
    )

    scores = [result["fused_score"] for result in results]

    assert scores == sorted(scores, reverse=True)


def test_fuse_rank_stable_ties(
    article_results,
    image_results,
):
    results = fuse_rank(
        article_results[:1],
        image_results[:1],
        w_text=0.5,
        w_img=0.5,
        top_n=None,
    )

    assert results[0]["fused_score"] == pytest.approx(0.5)
    assert results[1]["fused_score"] == pytest.approx(0.5)

    assert results[0]["modality"] == "article"
    assert results[1]["modality"] == "image"


# ============================================================
# Pre-scored image fusion
# ============================================================


def test_fuse_rank_uses_pre_scored_images(article_results):
    images = [
        {
            "id": "img_1",
            "distance": 0.9,
            "merged_score": 0.8,
        },
        {
            "id": "img_2",
            "distance": 0.1,
            "merged_score": 0.4,
        },
    ]

    results = fuse_rank(
        article_results,
        images,
        images_pre_scored=True,
        top_n=None,
    )

    image_hits = [result for result in results if result["modality"] == "image"]

    assert [r["id"] for r in image_hits] == [
        "img_1",
        "img_2",
    ]

    assert [r["normalized_score"] for r in image_hits] == pytest.approx([0.8, 0.4])

    assert [r["fused_score"] for r in image_hits] == pytest.approx([0.32, 0.16])


def test_fuse_rank_pre_scored_empty_images(article_results):
    results = fuse_rank(
        article_results,
        [],
        images_pre_scored=True,
    )

    assert len(results) == 3
    assert all(r["modality"] == "article" for r in results)


def test_fuse_rank_pre_scored_preserves_signal_fields():
    images = [
        {
            "id": "img_1",
            "distance": 0.3,
            "text_score": 0.8,
            "visual_score": 0.6,
            "merged_score": 0.7,
        }
    ]

    results = fuse_rank(
        [],
        images,
        images_pre_scored=True,
    )

    result = results[0]

    assert result["text_score"] == pytest.approx(0.8)
    assert result["visual_score"] == pytest.approx(0.6)
    assert result["merged_score"] == pytest.approx(0.7)
    assert result["normalized_score"] == pytest.approx(0.7)
    assert result["fused_score"] == pytest.approx(0.28)


def test_fuse_rank_pre_scored_does_not_normalize_again():
    images = [
        {"id": "img_1", "merged_score": 0.3},
        {"id": "img_2", "merged_score": 0.2},
    ]

    results = fuse_rank(
        [],
        images,
        w_text=0.0,
        w_img=1.0,
        images_pre_scored=True,
        top_n=None,
    )

    assert [r["fused_score"] for r in results] == pytest.approx([0.3, 0.2])


# ============================================================
# Image candidate merging
# ============================================================


def test_merge_image_results_deduplicates_candidates(
    image_results,
    visual_image_results,
):
    results = merge_image_results(
        image_results,
        visual_image_results,
    )

    ids = [result["id"] for result in results]

    assert len(ids) == 5
    assert len(ids) == len(set(ids))

    assert set(ids) == {
        "img_1",
        "img_2",
        "img_3",
        "img_4",
        "img_5",
    }


def test_merge_image_results_combines_overlapping_scores(
    image_results,
    visual_image_results,
):
    results = merge_image_results(
        image_results,
        visual_image_results,
    )

    overlapping_result = next(result for result in results if result["id"] == "img_2")

    assert overlapping_result["text_score"] == pytest.approx(0.5)
    assert overlapping_result["visual_score"] == pytest.approx(1.0)
    assert overlapping_result["merged_score"] == pytest.approx(0.75)


def test_merge_image_results_expected_order(
    image_results,
    visual_image_results,
):
    results = merge_image_results(
        image_results,
        visual_image_results,
    )

    assert [result["id"] for result in results] == [
        "img_2",
        "img_1",
        "img_4",
        "img_3",
        "img_5",
    ]

    assert [result["merged_score"] for result in results] == pytest.approx(
        [
            0.75,
            0.5,
            0.25,
            0.0,
            0.0,
        ]
    )


def test_merge_image_results_missing_signal(
    image_results,
    visual_image_results,
):
    results = merge_image_results(
        image_results,
        visual_image_results,
    )

    by_id = {result["id"]: result for result in results}

    assert by_id["img_1"]["text_score"] == pytest.approx(1.0)
    assert by_id["img_1"]["visual_score"] == pytest.approx(0.0)
    assert by_id["img_1"]["merged_score"] == pytest.approx(0.5)

    assert by_id["img_4"]["text_score"] == pytest.approx(0.0)
    assert by_id["img_4"]["visual_score"] == pytest.approx(0.5)
    assert by_id["img_4"]["merged_score"] == pytest.approx(0.25)


def test_merge_image_results_without_overlap(
    image_results,
    visual_image_results,
):
    results = merge_image_results(
        image_results[:1],
        visual_image_results[:1],
    )

    assert len(results) == 2

    assert [r["merged_score"] for r in results] == pytest.approx([0.5, 0.5])


def test_merge_image_results_complete_overlap(image_results):
    results = merge_image_results(
        image_results,
        deepcopy(image_results),
    )

    assert len(results) == len(image_results)

    assert [result["merged_score"] for result in results] == pytest.approx(
        [1.0, 0.5, 0.0]
    )


def test_merge_image_results_custom_weights(
    image_results,
    visual_image_results,
):
    results = merge_image_results(
        image_results,
        visual_image_results,
        w_text=0.8,
        w_visual=0.2,
    )

    by_id = {result["id"]: result for result in results}

    assert by_id["img_1"]["merged_score"] == pytest.approx(0.8)
    assert by_id["img_2"]["merged_score"] == pytest.approx(0.6)

    assert results[0]["id"] == "img_1"


@pytest.mark.parametrize(
    "w_text, w_visual, expected_id",
    [
        (1.0, 0.0, "img_1"),
        (0.0, 1.0, "img_2"),
        (0.9, 0.1, "img_1"),
        (0.1, 0.9, "img_2"),
    ],
)
def test_merge_image_results_weight_tuning(
    image_results,
    visual_image_results,
    w_text,
    w_visual,
    expected_id,
):
    results = merge_image_results(
        image_results,
        visual_image_results,
        w_text=w_text,
        w_visual=w_visual,
    )

    assert results[0]["id"] == expected_id


@pytest.mark.parametrize(
    "w_text, w_visual",
    [
        (-0.1, 1.1),
        (1.1, -0.1),
        (0.2, 0.2),
        (0.8, 0.8),
        (0.0, 0.0),
        (float("nan"), 0.5),
        (0.5, float("nan")),
        (float("inf"), 0.5),
        (0.5, float("inf")),
    ],
)
def test_merge_image_results_invalid_weights(
    image_results,
    visual_image_results,
    w_text,
    w_visual,
):
    with pytest.raises(ValueError):
        merge_image_results(
            image_results,
            visual_image_results,
            w_text=w_text,
            w_visual=w_visual,
        )


def test_merge_image_results_empty_inputs():
    assert merge_image_results([], []) == []


def test_merge_image_results_validates_empty_inputs():
    with pytest.raises(ValueError):
        merge_image_results(
            [],
            [],
            w_text=0.2,
            w_visual=0.2,
        )


def test_merge_image_results_only_text(image_results):
    results = merge_image_results(
        image_results,
        [],
    )

    assert len(results) == len(image_results)

    assert [r["merged_score"] for r in results] == pytest.approx([1.0, 0.5, 0.0])

    assert all(r["visual_score"] == 0.0 for r in results)


def test_merge_image_results_only_visual(visual_image_results):
    results = merge_image_results(
        [],
        visual_image_results,
    )

    assert len(results) == len(visual_image_results)

    assert [r["merged_score"] for r in results] == pytest.approx([1.0, 0.5, 0.0])

    assert all(r["text_score"] == 0.0 for r in results)


def test_merge_image_results_single_candidate(image_results):
    results = merge_image_results(
        image_results[:1],
        [],
    )

    assert len(results) == 1
    assert results[0]["merged_score"] == pytest.approx(1.0)


def test_merge_image_results_preserves_inputs(
    image_results,
    visual_image_results,
):
    original_text = deepcopy(image_results)
    original_visual = deepcopy(visual_image_results)

    merge_image_results(
        image_results,
        visual_image_results,
    )

    assert image_results == original_text
    assert visual_image_results == original_visual


def test_merge_image_results_preserves_candidate_fields(
    image_results,
    visual_image_results,
):
    results = merge_image_results(
        image_results,
        visual_image_results,
    )

    for result in results:
        assert "id" in result
        assert "document" in result
        assert "metadata" in result
        assert "distance" in result
        assert "text_score" in result
        assert "visual_score" in result
        assert "merged_score" in result

        assert result["modality"] == "image"


def test_merge_image_results_scores_are_descending(
    image_results,
    visual_image_results,
):
    results = merge_image_results(
        image_results,
        visual_image_results,
    )

    scores = [result["merged_score"] for result in results]

    assert scores == sorted(scores, reverse=True)


def test_merge_image_results_score_range(
    image_results,
    visual_image_results,
):
    results = merge_image_results(
        image_results,
        visual_image_results,
    )

    for result in results:
        assert 0.0 <= result["text_score"] <= 1.0
        assert 0.0 <= result["visual_score"] <= 1.0
        assert 0.0 <= result["merged_score"] <= 1.0


# ============================================================
# Fusion layer integration
# ============================================================


def test_merge_and_fuse_integration(
    article_results,
    image_results,
    visual_image_results,
):
    merged_images = merge_image_results(
        image_results,
        visual_image_results,
    )

    results = fuse_rank(
        article_results,
        merged_images,
        w_text=0.6,
        w_img=0.4,
        images_pre_scored=True,
        top_n=None,
    )

    assert len(results) == 8

    assert results[0]["id"] == "article_1"
    assert results[0]["fused_score"] == pytest.approx(0.6)

    overlapping_image = next(result for result in results if result["id"] == "img_2")

    assert overlapping_image["merged_score"] == pytest.approx(0.75)
    assert overlapping_image["normalized_score"] == pytest.approx(0.75)
    assert overlapping_image["fused_score"] == pytest.approx(0.3)

    scores = [result["fused_score"] for result in results]

    assert scores == sorted(scores, reverse=True)


def test_merge_and_fuse_top_n(
    article_results,
    image_results,
    visual_image_results,
):
    merged_images = merge_image_results(
        image_results,
        visual_image_results,
    )

    results = fuse_rank(
        article_results,
        merged_images,
        images_pre_scored=True,
        top_n=3,
    )

    assert len(results) == 3


def test_merge_and_fuse_no_duplicate_images(
    article_results,
    image_results,
    visual_image_results,
):
    merged_images = merge_image_results(
        image_results,
        visual_image_results,
    )

    results = fuse_rank(
        article_results,
        merged_images,
        images_pre_scored=True,
        top_n=None,
    )

    image_ids = [result["id"] for result in results if result["modality"] == "image"]

    assert len(image_ids) == len(set(image_ids))


def test_merge_and_fuse_empty_inputs():
    merged_images = merge_image_results([], [])

    results = fuse_rank(
        [],
        merged_images,
        images_pre_scored=True,
    )

    assert results == []
