import math


def to_similarity(distances: list[float]) -> list[float]:
    """Convert cosine distances into cosine similarity scores."""
    return [1 - distance for distance in distances]

def minmax_normalize(scores: list[float]) -> list[float]:
    """Normalize similarity scores to the range [0, 1]."""
    if not scores:
        return []

    min_score = min(scores)
    max_score = max(scores)
    score_range = max_score - min_score

    if score_range < 1e-8:
        return [1.0 for _ in scores]

    return [(score - min_score) / score_range for score in scores]

def fuse_rank(
    article_results: list[dict],
    image_results: list[dict],
    w_text: float = 0.6,
    w_img: float = 0.4,
    top_n: int | None = 5,
    *,
    images_pre_scored: bool = False,
) -> list[dict]:
    """Combine and rank article and image retrieval results."""

    # Validate weights
    if not math.isfinite(w_text) or not math.isfinite(w_img):
        raise ValueError("Weights must be finite.")

    if w_text < 0 or w_img < 0:
        raise ValueError("Weights must be non-negative.")

    if not math.isclose(w_text + w_img, 1.0, abs_tol=1e-8):
        raise ValueError("Weights must sum to 1.")

    # Validate top_n
    if top_n is not None and (type(top_n) is not int or top_n < 0):
        raise ValueError("top_n must be a non-negative integer or None.")

    # Prepare article scores
    text_distances = [result["distance"] for result in article_results]

    normalized_text_scores = minmax_normalize(to_similarity(text_distances))

    # Prepare image scores
    if images_pre_scored:
        normalized_image_scores = [result["merged_score"] for result in image_results]
    else:
        image_distances = [result["distance"] for result in image_results]

        normalized_image_scores = minmax_normalize(to_similarity(image_distances))

    fused_results = []

    # Score article candidates
    for result, score in zip(article_results, normalized_text_scores):
        fused_results.append(
            {
                **result,
                "modality": "article",
                "normalized_score": score,
                "fused_score": w_text * score,
            }
        )

    # Score image candidates
    for result, score in zip(image_results, normalized_image_scores):
        fused_results.append(
            {
                **result,
                "modality": "image",
                "normalized_score": score,
                "fused_score": w_img * score,
            }
        )

    # Rank candidates by fused score
    fused_results.sort(
        key=lambda result: result["fused_score"],
        reverse=True,
    )

    return fused_results[:top_n]


def merge_image_results(
    text_image_results: list[dict],
    visual_image_results: list[dict],
    w_text: float = 0.5,
    w_visual: float = 0.5,
) -> list[dict]:
    """Merge image candidates retrieved through text and visual queries."""

    # Validate weights
    if not math.isfinite(w_text) or not math.isfinite(w_visual):
        raise ValueError("Weights must be finite.")

    if w_text < 0 or w_visual < 0:
        raise ValueError("Weights must be non-negative.")

    if not math.isclose(w_text + w_visual, 1.0, abs_tol=1e-8):
        raise ValueError("Weights must sum to 1.")

    # Handle empty candidate pools
    if not text_image_results and not visual_image_results:
        return []

    if not text_image_results:
        w_text, w_visual = 0.0, 1.0

    elif not visual_image_results:
        w_text, w_visual = 1.0, 0.0

    # Extract distances
    text_distances = [result["distance"] for result in text_image_results]
    visual_distances = [result["distance"] for result in visual_image_results]

    # Convert distances and normalize scores
    normalized_text_scores = minmax_normalize(to_similarity(text_distances))
    normalized_visual_scores = minmax_normalize(to_similarity(visual_distances))

    # Store unique candidates by ID
    merged_results = {}

    # Add text-to-image candidates
    for result, score in zip(text_image_results, normalized_text_scores):
        merged_results[result["id"]] = {
            **result,
            "modality": "image",
            "text_score": score,
            "visual_score": 0.0,
        }

    # Add or update image-to-image candidates
    for result, score in zip(visual_image_results, normalized_visual_scores):
        result_id = result["id"]

        if result_id in merged_results:
            merged_results[result_id]["visual_score"] = score

        else:
            merged_results[result_id] = {
                **result,
                "modality": "image",
                "text_score": 0.0,
                "visual_score": score,
            }

    # Calculate combined scores
    for result in merged_results.values():
        result["merged_score"] = (
            w_text * result["text_score"] + w_visual * result["visual_score"]
        )

    # Convert dictionary values to a list
    results = list(merged_results.values())

    # Rank candidates by combined score
    results.sort(
        key=lambda result: result["merged_score"],
        reverse=True,
    )

    return results

