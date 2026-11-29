import base64
import sys
from io import BytesIO
from types import ModuleType

from PIL import Image

from darwin_ml.inference.photo_coach import analyze_photo, assess_photo_quality


def _image_bytes(color: tuple[int, int, int]) -> bytes:
    buffer = BytesIO()
    Image.new("RGB", (800, 800), color=color).save(buffer, format="PNG")
    return buffer.getvalue()


def test_dark_image_gets_darkness_warning():
    result = assess_photo_quality(_image_bytes((20, 20, 20)))

    assert result["brightness"] < 0.25
    assert "too_dark" in result["quality_warnings"]


def test_overexposed_image_gets_warning():
    result = assess_photo_quality(_image_bytes((255, 255, 255)))

    assert result["brightness"] > 0.85
    assert "overexposed" in result["quality_warnings"]


def test_analyze_photo_includes_grad_cam_only_when_requested(monkeypatch):
    classifier = ModuleType("darwin_ml.inference.classifier")
    classifier.predict_image = lambda _image: {
        "predicted_category": "bedroom",
        "model_score": 0.9,
    }
    classifier.extract_image_embeddings = lambda _images: [[0.1] * 576]
    classifier.generate_grad_cam = lambda _image, _category: b"png-data"
    monkeypatch.setitem(sys.modules, classifier.__name__, classifier)
    image = _image_bytes((120, 100, 80))

    without_explanation = analyze_photo(image)
    with_explanation = analyze_photo(image, include_grad_cam=True)

    assert "grad_cam" not in without_explanation
    assert with_explanation["grad_cam"]["method"] == "Grad-CAM"
    assert with_explanation["grad_cam"]["target_category"] == "bedroom"
    assert base64.b64decode(
        with_explanation["grad_cam"]["image"].removeprefix("data:image/png;base64,")
    ) == b"png-data"
