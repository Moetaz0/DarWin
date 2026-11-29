import io
from functools import lru_cache

import torch
from PIL import Image, UnidentifiedImageError
from transformers import pipeline


MODEL_ID = "aaronkantrowitz/ai-image-detection"


@lru_cache(maxsize=1)
def load_detector():
    device = 0 if torch.cuda.is_available() else -1
    return pipeline("image-classification", model=MODEL_ID, device=device)


def analyze_fake_image(image_bytes: bytes) -> dict:
    try:
        with Image.open(io.BytesIO(image_bytes)) as image:
            image = image.convert("RGB")
            if image.width < 32 or image.height < 32:
                raise ValueError("Image is too small to analyze.")
    except (UnidentifiedImageError, OSError) as exc:
        raise ValueError("Invalid image file.") from exc

    predictions = load_detector()(image)
    scores = {
        item["label"].strip().upper(): float(item["score"])
        for item in predictions
    }
    fake_score = scores.get("FAKE")
    if fake_score is None:
        fake_score = scores.get("AI-GENERATED")
    if fake_score is None:
        raise RuntimeError(f"Unexpected model labels: {list(scores.keys())}")

    if fake_score >= 0.80:
        result = "potentially_ai_generated"
    elif fake_score <= 0.20:
        result = "likely_real"
    else:
        result = "uncertain"

    return {
        "screening_result": result,
        "ai_score": round(fake_score, 4),
        "requires_manual_review": result != "likely_real",
        "model": MODEL_ID,
        "warning": (
            "Experimental AI-image screening only. "
            "This score does not establish image authenticity."
        ),
    }
