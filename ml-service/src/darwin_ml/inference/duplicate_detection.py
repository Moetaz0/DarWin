import hashlib
import io
from math import sqrt


NEAR_DUPLICATE_THRESHOLD = 0.92
POSSIBLE_MATCH_THRESHOLD = 0.82
CROP_SCALES = (0.8, 0.65)


def _image_views(image):
    views = [image]
    width, height = image.size
    for scale in CROP_SCALES:
        crop_width = max(1, round(width * scale))
        crop_height = max(1, round(height * scale))
        left_positions = {0, (width - crop_width) // 2, width - crop_width}
        top_positions = {0, (height - crop_height) // 2, height - crop_height}
        for left in sorted(left_positions):
            for top in sorted(top_positions):
                views.append(
                    image.crop(
                        (left, top, left + crop_width, top + crop_height)
                    )
                )
    return views


def fingerprint_image(image_bytes: bytes) -> dict:
    """Calculate an exact hash and multi-view neural image embeddings."""
    from PIL import Image, UnidentifiedImageError

    sha256 = hashlib.sha256(image_bytes).hexdigest()
    try:
        with Image.open(io.BytesIO(image_bytes)) as source:
            source.verify()
        with Image.open(io.BytesIO(image_bytes)) as source:
            image = source.convert("RGB")
            if image.width < 32 or image.height < 32:
                raise ValueError("Image is too small to analyze.")
            image.thumbnail((1024, 1024))
            views = _image_views(image)
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise ValueError("Invalid or unsupported image.") from exc

    from darwin_ml.inference.classifier import extract_image_embeddings

    return {
        "sha256": sha256,
        "embeddings": extract_image_embeddings(views),
    }


def compare_fingerprints(uploaded: dict, existing: dict) -> dict:
    """Compare exact hashes and multi-view embeddings."""
    if uploaded["sha256"] == existing["sha256"]:
        return {
            "match_type": "exact_duplicate",
            "similarity_score": 1.0,
            "review_recommended": True,
        }

    uploaded_embeddings = uploaded["embeddings"]
    existing_embeddings = existing["embeddings"]
    similarity = max(
        _cosine_similarity(uploaded_embedding, existing_embedding)
        for uploaded_embedding in uploaded_embeddings
        for existing_embedding in existing_embeddings
    )

    if similarity >= NEAR_DUPLICATE_THRESHOLD:
        match_type = "near_duplicate"
    elif similarity >= POSSIBLE_MATCH_THRESHOLD:
        match_type = "possible_match"
    else:
        match_type = "no_match"

    return {
        "match_type": match_type,
        "similarity_score": round(similarity, 4),
        "review_recommended": match_type != "no_match",
    }


def _cosine_similarity(first: list[float], second: list[float]) -> float:
    dot_product = sum(a * b for a, b in zip(first, second))
    first_norm = sqrt(sum(value * value for value in first))
    second_norm = sqrt(sum(value * value for value in second))
    if not first_norm or not second_norm:
        return 0.0
    return max(-1.0, min(1.0, dot_product / (first_norm * second_norm)))
