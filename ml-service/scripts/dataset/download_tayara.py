"""Download strictly labelled, text-free Tayara house images.

Tesseract OCR must be installed separately and available on PATH.
"""

import argparse
import csv
import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from PIL import Image, UnidentifiedImageError
import pytesseract
import torch

from darwin_ml.inference.classifier import CLASSES, DEVICE, image_transform, model


ROOT = Path(__file__).resolve().parents[2]
SOURCE_JSON = ROOT / "TayaraDataDetailed (1).json"
OUTPUT_DIR = ROOT / "dataset" / "raw" / "tayara"
MANIFEST_PATH = ROOT / "dataset" / "tayara_manifest.csv"
CLASSES = (
    "balcony",
    "bathroom",
    "bedroom",
    "exterior",
    "kitchen",
    "living_room",
    "other",
)

KEYWORDS = {
    "balcony": ("balcon", "terrasse", "شرفة", "بلكون"),
    "bathroom": ("salle de bain", "salle d'eau", "bathroom", "حمام", "دوش"),
    "bedroom": ("chambre", "suite", "غرفة نوم", "بيت نوم"),
    "exterior": (
        "maison",
        "villa",
        "jardin",
        "facade",
        "extérieur",
        "دار",
        "فيلا",
        "حديقة",
    ),
    "kitchen": ("cuisine", "مطبخ"),
    "living_room": ("salon", "séjour", "living", "صالون"),
}
USER_AGENT = "DarWin-ML-dataset-builder/1.0"

if os.getenv("TESSERACT_CMD"):
    pytesseract.pytesseract.tesseract_cmd = os.environ["TESSERACT_CMD"]


def classify_listing(listing: dict) -> str | None:
    text = f"{listing.get('title') or ''} {listing.get('description') or ''}".casefold()
    matches = {
        label
        for label, keywords in KEYWORDS.items()
        if any(keyword.casefold() in text for keyword in keywords)
    }
    return next(iter(matches)) if len(matches) == 1 else None


def has_text(image: Image.Image) -> bool:
    text = pytesseract.image_to_string(image, config="--psm 11")
    return bool(re.search(r"\w", text, flags=re.UNICODE))


def download_image(url: str) -> bytes:
    request = Request(url, headers={"User-Agent": USER_AGENT})
    with urlopen(request, timeout=30) as response:
        content = response.read()
    if not content:
        raise ValueError("empty response")
    return content


def predict_label(image: Image.Image) -> tuple[str, float]:
    tensor = image_transform(image.convert("RGB")).unsqueeze(0).to(DEVICE)
    with torch.inference_mode():
        scores = torch.softmax(model(tensor), dim=1)[0]
    index = int(scores.argmax().item())
    return CLASSES[index], float(scores[index].item())


def write_manifest(rows: list[dict]) -> None:
    MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    fields = [
        "status",
        "reason",
        "listing_id",
        "listing_url",
        "label",
        "image_url",
        "image_path",
        "model_confidence",
    ]
    with MANIFEST_PATH.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def build_dataset(limit_per_class: int | None, delay: float) -> None:
    try:
        pytesseract.get_tesseract_version()
    except Exception as exc:
        raise RuntimeError(
            "Tesseract OCR is required. Install Tesseract and add it to PATH."
        ) from exc

    with SOURCE_JSON.open(encoding="utf-8") as file:
        listings = json.load(file)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    counts = {label: 0 for label in CLASSES}
    seen_urls: set[str] = set()
    rows = []

    for listing in listings:
        label = classify_listing(listing)
        if label is None:
            continue
        if limit_per_class is not None and counts[label] >= limit_per_class:
            continue

        for image_url in listing.get("images") or []:
            if image_url in seen_urls:
                continue
            seen_urls.add(image_url)
            if limit_per_class is not None and counts[label] >= limit_per_class:
                break

            base = {
                "listing_id": listing.get("id", ""),
                "listing_url": listing.get("url", ""),
                "label": label,
                "image_url": image_url,
                "image_path": "",
            }
            try:
                content = download_image(image_url)
                with Image.open(__import__("io").BytesIO(content)) as image:
                    image.load()
                    if has_text(image.convert("RGB")):
                        rows.append({**base, "status": "rejected", "reason": "text_detected"})
                        continue
                    image_label, confidence = predict_label(image)

                digest = hashlib.sha256(content).hexdigest()[:16]
                relative_path = Path(
                    "dataset", "raw", "tayara", image_label, f"{digest}.webp"
                )
                output_path = ROOT / relative_path
                output_path.parent.mkdir(parents=True, exist_ok=True)
                output_path.write_bytes(content)
                counts[image_label] += 1
                rows.append({
                    **base,
                    "status": "accepted",
                    "reason": "",
                    "image_path": relative_path.as_posix(),
                    "model_confidence": f"{confidence:.4f}",
                })
                print(f"[{counts[image_label]}] {image_label}: {relative_path.name}")
            except (HTTPError, URLError, OSError, UnidentifiedImageError, ValueError) as exc:
                rows.append({**base, "status": "rejected", "reason": type(exc).__name__})
            finally:
                if delay:
                    time.sleep(delay)

    write_manifest(rows)
    print("Accepted:", counts)
    print("Manifest:", MANIFEST_PATH)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit-per-class", type=int, default=None)
    parser.add_argument("--delay", type=float, default=0.05)
    args = parser.parse_args()
    build_dataset(args.limit_per_class, args.delay)


if __name__ == "__main__":
    main()
