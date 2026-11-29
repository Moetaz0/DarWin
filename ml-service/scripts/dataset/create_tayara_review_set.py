"""Create a manually reviewed Tayara image candidate set.

Images are grouped by a proposed label from listing metadata, but are never
added to the training dataset automatically. Tayara watermarks are allowed.
The review manifest records OCR output so reviewers can reject other text.
"""

import argparse
import csv
import hashlib
import io
import json
import os
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from PIL import Image, UnidentifiedImageError
import pytesseract


ROOT = Path(__file__).resolve().parents[2]
SOURCE_JSON = ROOT / "TayaraDataDetailed (1).json"
OUTPUT_DIR = ROOT / "dataset" / "candidates" / "tayara"
MANIFEST_PATH = ROOT / "dataset" / "tayara_review_manifest.csv"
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
        "maison", "villa", "jardin", "facade", "extérieur", "دار", "فيلا", "حديقة",
    ),
    "kitchen": ("cuisine", "مطبخ"),
    "living_room": ("salon", "séjour", "living", "صالون"),
}
USER_AGENT = "DarWin-ML-dataset-review-builder/1.0"

if os.getenv("TESSERACT_CMD"):
    pytesseract.pytesseract.tesseract_cmd = os.environ["TESSERACT_CMD"]


def proposed_label(listing: dict) -> str | None:
    text = f"{listing.get('title') or ''} {listing.get('description') or ''}".casefold()
    matches = {
        label
        for label, words in KEYWORDS.items()
        if any(word.casefold() in text for word in words)
    }
    return next(iter(matches)) if len(matches) == 1 else None


def download(url: str) -> bytes:
    request = Request(url, headers={"User-Agent": USER_AGENT})
    with urlopen(request, timeout=30) as response:
        content = response.read()
    if not content:
        raise ValueError("empty response")
    return content


def create_review_set(delay: float) -> None:
    try:
        pytesseract.get_tesseract_version()
    except Exception as exc:
        raise RuntimeError(
            "Tesseract OCR is required. Set TESSERACT_CMD or add Tesseract to PATH."
        ) from exc

    with SOURCE_JSON.open(encoding="utf-8") as file:
        listings = json.load(file)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    seen_urls: set[str] = set()
    rows = []

    for listing in listings:
        label = proposed_label(listing)
        if label is None:
            continue

        for image_url in listing.get("images") or []:
            if image_url in seen_urls:
                continue
            seen_urls.add(image_url)
            base = {
                "review_status": "pending",
                "proposed_label": label,
                "listing_id": listing.get("id", ""),
                "listing_title": listing.get("title", ""),
                "listing_url": listing.get("url", ""),
                "image_url": image_url,
                "image_path": "",
                "ocr_text": "",
                "reason": "",
            }
            try:
                content = download(image_url)
                with Image.open(io.BytesIO(content)) as image:
                    image.load()
                    ocr_text = pytesseract.image_to_string(
                        image.convert("RGB"), config="--psm 11"
                    ).strip()
                digest = hashlib.sha256(content).hexdigest()[:16]
                relative_path = Path(
                    "dataset", "candidates", "tayara", label, f"{digest}.webp"
                )
                output_path = ROOT / relative_path
                output_path.parent.mkdir(parents=True, exist_ok=True)
                output_path.write_bytes(content)
                rows.append({
                    **base,
                    "image_path": relative_path.as_posix(),
                    "ocr_text": ocr_text.replace("\n", " "),
                })
                print(f"[candidate] {label}: {relative_path.name}")
            except (HTTPError, URLError, OSError, UnidentifiedImageError, ValueError) as exc:
                rows.append({**base, "reason": type(exc).__name__})
            finally:
                if delay:
                    time.sleep(delay)

    fields = list(rows[0].keys()) if rows else list({
        "review_status": "",
        "proposed_label": "",
        "listing_id": "",
        "listing_title": "",
        "listing_url": "",
        "image_url": "",
        "image_path": "",
        "ocr_text": "",
        "reason": "",
    }.keys())
    MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    with MANIFEST_PATH.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    print(f"Candidates: {len(rows)}")
    print(f"Review manifest: {MANIFEST_PATH}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--delay", type=float, default=0.02)
    args = parser.parse_args()
    create_review_set(args.delay)


if __name__ == "__main__":
    main()
