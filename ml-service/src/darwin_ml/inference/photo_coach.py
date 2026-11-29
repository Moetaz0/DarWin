import base64
import io

from PIL import Image, ImageFilter, ImageStat, UnidentifiedImageError


def assess_photo_quality(image_bytes: bytes) -> dict:
    try:
        with Image.open(io.BytesIO(image_bytes)) as source:
            image = source.convert("RGB")
            if image.width < 32 or image.height < 32:
                raise ValueError("Image is too small to analyze.")
            image.thumbnail((1024, 1024))
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise ValueError("Invalid or unsupported image.") from exc

    grayscale = image.convert("L")
    brightness = ImageStat.Stat(grayscale).mean[0] / 255
    edge_strength = (
        ImageStat.Stat(grayscale.filter(ImageFilter.FIND_EDGES)).stddev[0] / 255
    )
    shortest_side = min(image.size)

    exposure_score = max(0.0, 1 - abs(brightness - 0.55) / 0.55)
    sharpness_score = min(edge_strength / 0.15, 1.0)
    resolution_score = min(shortest_side / 720, 1.0)
    quality_score = (
        0.55 * exposure_score
        + 0.30 * sharpness_score
        + 0.15 * resolution_score
    )

    warnings = []
    if brightness < 0.25:
        warnings.append("too_dark")
    elif brightness > 0.85:
        warnings.append("overexposed")
    if edge_strength < 0.035:
        warnings.append("possibly_blurry")
    if shortest_side < 640:
        warnings.append("low_resolution")

    return {
        "brightness": round(brightness, 4),
        "quality_score": round(quality_score, 4),
        "quality_warnings": warnings,
    }


def analyze_photo(image_bytes: bytes, include_grad_cam: bool = False) -> dict:
    from darwin_ml.inference.classifier import (
        extract_image_embeddings,
        generate_grad_cam,
        predict_image,
    )
    from PIL import Image, UnidentifiedImageError

    prediction = predict_image(image_bytes)
    quality = assess_photo_quality(image_bytes)
    try:
        with Image.open(io.BytesIO(image_bytes)) as source:
            image = source.convert("RGB")
            if image.width < 32 or image.height < 32:
                raise ValueError("Image is too small to analyze.")
            image.thumbnail((1024, 1024))
            embedding = extract_image_embeddings([image])[0]
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise ValueError("Invalid or unsupported image.") from exc

    result = {
        "room_category": prediction["predicted_category"],
        "room_confidence": prediction["model_score"],
        "image_embedding": embedding,
        **quality,
    }
    if include_grad_cam:
        image = generate_grad_cam(image_bytes, prediction["predicted_category"])
        result["grad_cam"] = {
            "method": "Grad-CAM",
            "target_category": prediction["predicted_category"],
            "image": "data:image/png;base64,"
            + base64.b64encode(image).decode("ascii"),
        }
    return result
