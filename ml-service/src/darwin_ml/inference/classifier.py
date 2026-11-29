import io
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
from PIL import Image, UnidentifiedImageError
from torchvision import models, transforms

from darwin_ml.settings import MODEL_DIR


MODEL_PATH = MODEL_DIR / "mobilenetv3_small_places365_tayara_best.pth"
CLASSES = [
    "balcony",
    "bathroom",
    "bedroom",
    "exterior",
    "kitchen",
    "living_room",
    "other",
]
EMBEDDING_DIMENSIONS = 576
DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")


def load_model():
    if not MODEL_PATH.exists():
        raise RuntimeError(f"Model checkpoint not found: {MODEL_PATH}")

    model = models.mobilenet_v3_small(weights=None)
    model.classifier[-1] = nn.Linear(
        model.classifier[-1].in_features,
        len(CLASSES),
    )
    checkpoint = torch.load(
        MODEL_PATH,
        map_location=DEVICE,
        weights_only=True,
    )
    model.load_state_dict(checkpoint["model_state_dict"])
    model.to(DEVICE)
    model.eval()
    return model


model = load_model()
image_weights = models.MobileNet_V3_Small_Weights.DEFAULT
image_transform = transforms.Compose([
    transforms.Resize(256),
    transforms.CenterCrop(224),
    transforms.ToTensor(),
    transforms.Normalize(
        mean=image_weights.transforms().mean,
        std=image_weights.transforms().std,
    ),
])
display_transform = transforms.Compose([
    transforms.Resize(256),
    transforms.CenterCrop(224),
])


def extract_image_embeddings(images) -> list[list[float]]:
    tensors = torch.stack([image_transform(image) for image in images]).to(DEVICE)
    with torch.inference_mode():
        features = model.features(tensors)
        embeddings = torch.nn.functional.adaptive_avg_pool2d(
            features,
            1,
        ).flatten(1)
        embeddings = torch.nn.functional.normalize(embeddings, p=2, dim=1)
    return embeddings.cpu().tolist()


def predict_image(image_bytes: bytes) -> dict:
    try:
        with Image.open(io.BytesIO(image_bytes)) as image:
            image = image.convert("RGB")
            tensor = image_transform(image).unsqueeze(0).to(DEVICE)
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise ValueError("Invalid image file.") from exc

    with torch.inference_mode():
        scores = torch.softmax(model(tensor), dim=1)[0]

    values, indices = torch.topk(scores, k=3)
    candidates = [
        {
            "category": CLASSES[index.item()],
            "score": round(value.item(), 4),
        }
        for value, index in zip(values, indices)
    ]
    return {
        "predicted_category": candidates[0]["category"],
        "model_score": candidates[0]["score"],
        "top_candidates": candidates,
        "requires_owner_confirmation": True,
    }


def generate_grad_cam(image_bytes: bytes, target_category: str) -> bytes:
    if target_category not in CLASSES:
        raise ValueError(f"Unknown room category: {target_category}")

    try:
        with Image.open(io.BytesIO(image_bytes)) as source:
            image = source.convert("RGB")
            if image.width < 32 or image.height < 32:
                raise ValueError("Image is too small to analyze.")
            tensor = image_transform(image).unsqueeze(0).to(DEVICE)
            display_image = display_transform(image)
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise ValueError("Invalid image file.") from exc

    captured = {}

    def capture_activations(_module, _inputs, output):
        captured["activations"] = output
        output.register_hook(
            lambda gradient: captured.__setitem__("gradients", gradient)
        )

    target_layer = model.features[-1]
    hook = target_layer.register_forward_hook(capture_activations)
    try:
        model.zero_grad(set_to_none=True)
        with torch.enable_grad():
            logits = model(tensor)
            logits[0, CLASSES.index(target_category)].backward()

        activations = captured.get("activations")
        gradients = captured.get("gradients")
        if activations is None or gradients is None:
            raise RuntimeError("Grad-CAM could not capture model activations.")

        weights = gradients.mean(dim=(2, 3), keepdim=True)
        cam = torch.relu((weights * activations).sum(dim=1, keepdim=True))
        cam = torch.nn.functional.interpolate(
            cam,
            size=(224, 224),
            mode="bilinear",
            align_corners=False,
        )[0, 0].detach().cpu().numpy()
    finally:
        hook.remove()
        model.zero_grad(set_to_none=True)

    minimum = float(cam.min())
    maximum = float(cam.max())
    if maximum > minimum:
        cam = (cam - minimum) / (maximum - minimum)
    else:
        cam = np.zeros_like(cam)

    red = np.clip(1.5 - np.abs(4 * cam - 3), 0, 1)
    green = np.clip(1.5 - np.abs(4 * cam - 2), 0, 1)
    blue = np.clip(1.5 - np.abs(4 * cam - 1), 0, 1)
    heatmap = np.stack((red, green, blue), axis=-1) * 255
    alpha = (cam * 0.55)[..., None]
    original = np.asarray(display_image, dtype=np.float32)
    overlay = np.clip(original * (1 - alpha) + heatmap * alpha, 0, 255)

    output = io.BytesIO()
    Image.fromarray(overlay.astype(np.uint8)).save(output, format="PNG")
    return output.getvalue()
