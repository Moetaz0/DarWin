
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
DATASET = ROOT / "dataset" / "raw"
SOURCES = ["places365", "collected"]
CLASSES = [
    "balcony",
    "kitchen",
    "bathroom",
    "bedroom",
    "exterior",
    "living_room",
    "other",
]

VALID_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}

for source in SOURCES:
    print(f"\n--- {source.upper()} ---")
    total = 0

    for category in CLASSES:
        folder = DATASET / source / category

        if not folder.is_dir():
            print(f"{category}: MISSING FOLDER")
            continue

        files = [
            p for p in folder.iterdir()
            if p.is_file() and p.suffix.lower() in VALID_EXTENSIONS
        ]

        valid = 0
        invalid = []

        for path in files:
            try:
                with Image.open(path) as image:
                    image.verify()
                valid += 1
            except Exception:
                invalid.append(path.name)

        total += valid
        print(
            f"{category}: {valid} valid images, "
            f"{len(invalid)} unreadable"
        )

        for filename in invalid:
            print(f"  INVALID: {filename}")

    print(f"Total valid images: {total}")
