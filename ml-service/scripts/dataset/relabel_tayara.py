"""Relabel downloaded Tayara images using the trained image classifier."""

import csv
import shutil
from pathlib import Path

import torch
from PIL import Image

from darwin_ml.inference.classifier import CLASSES, DEVICE, image_transform, model


ROOT = Path(__file__).resolve().parents[2]
MANIFEST_PATH = ROOT / "dataset" / "tayara_manifest.csv"
MIN_CONFIDENCE = 0.50


def predict_label(path: Path) -> tuple[str, float]:
    with Image.open(path) as image:
        tensor = image_transform(image.convert("RGB")).unsqueeze(0).to(DEVICE)
    with torch.inference_mode():
        scores = torch.softmax(model(tensor), dim=1)[0]
    index = int(scores.argmax().item())
    return CLASSES[index], float(scores[index].item())


def main() -> None:
    with MANIFEST_PATH.open(encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))

    for row in rows:
        if row["status"] != "accepted":
            continue

        source = ROOT / row["image_path"]
        if not source.exists():
            row["status"] = "rejected"
            row["reason"] = "missing_file"
            continue

        label, confidence = predict_label(source)
        row["label"] = label
        row["model_confidence"] = f"{confidence:.4f}"
        if confidence < MIN_CONFIDENCE:
            row["status"] = "rejected"
            row["reason"] = "low_model_confidence"
            source.unlink()
            continue

        target = ROOT / "dataset" / "raw" / "tayara" / label / source.name
        target.parent.mkdir(parents=True, exist_ok=True)
        if source != target:
            shutil.move(str(source), str(target))
        row["image_path"] = target.relative_to(ROOT).as_posix()

    fields = list(rows[0].keys()) if rows else []
    if "model_confidence" not in fields:
        fields.append("model_confidence")
    with MANIFEST_PATH.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
