"""Sort Tayara candidate images with the existing room-classification CNN."""

import argparse
import csv
import shutil
from pathlib import Path

import torch
from PIL import Image, UnidentifiedImageError

from darwin_ml.inference.classifier import (
    CLASSES,
    DEVICE,
    image_transform,
    model,
)


ROOT = Path(__file__).resolve().parents[2]
SOURCE_DIR = ROOT / "dataset" / "candidates" / "tayara"
OUTPUT_DIR = ROOT / "dataset" / "candidates" / "tayara_cnn"
MANIFEST_PATH = ROOT / "dataset" / "tayara_cnn_manifest.csv"
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}


def sort_images(batch_size: int) -> None:
    source_files = sorted(
        path
        for path in SOURCE_DIR.rglob("*")
        if path.is_file() and path.suffix.lower() in IMAGE_EXTENSIONS
    )
    if not source_files:
        raise RuntimeError(f"No candidate images found in {SOURCE_DIR}")

    for label in CLASSES:
        (OUTPUT_DIR / label).mkdir(parents=True, exist_ok=True)

    rows = []
    model.eval()
    for start in range(0, len(source_files), batch_size):
        batch_paths = source_files[start:start + batch_size]
        valid_paths = []
        tensors = []
        errors = {}
        for path in batch_paths:
            try:
                with Image.open(path) as image:
                    tensors.append(image_transform(image.convert("RGB")))
                valid_paths.append(path)
            except (UnidentifiedImageError, OSError, ValueError) as exc:
                errors[path] = type(exc).__name__

        if tensors:
            inputs = torch.stack(tensors).to(DEVICE)
            with torch.inference_mode():
                probabilities = torch.softmax(model(inputs), dim=1)

            for path, scores in zip(valid_paths, probabilities):
                index = int(scores.argmax().item())
                label = CLASSES[index]
                confidence = float(scores[index].item())
                target = OUTPUT_DIR / label / path.name
                shutil.copy2(path, target)
                rows.append({
                    "status": "sorted",
                    "source_path": path.relative_to(ROOT).as_posix(),
                    "sorted_path": target.relative_to(ROOT).as_posix(),
                    "predicted_label": label,
                    "confidence": f"{confidence:.4f}",
                    "error": "",
                })

        for path, error in errors.items():
            rows.append({
                "status": "rejected",
                "source_path": path.relative_to(ROOT).as_posix(),
                "sorted_path": "",
                "predicted_label": "",
                "confidence": "",
                "error": error,
            })

        print(f"Processed {min(start + batch_size, len(source_files))}/{len(source_files)}")

    with MANIFEST_PATH.open("w", encoding="utf-8", newline="") as file:
        fields = [
            "status",
            "source_path",
            "sorted_path",
            "predicted_label",
            "confidence",
            "error",
        ]
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

    print(f"Sorted images: {sum(row['status'] == 'sorted' for row in rows)}")
    print(f"Manifest: {MANIFEST_PATH}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--batch-size", type=int, default=32)
    args = parser.parse_args()
    sort_images(args.batch_size)


if __name__ == "__main__":
    main()
