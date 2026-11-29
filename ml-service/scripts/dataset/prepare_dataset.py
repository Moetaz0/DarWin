
from pathlib import Path
import pandas as pd
from sklearn.model_selection import train_test_split

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "dataset" / "raw"
OUTPUT = ROOT / "dataset" / "splits.csv"

SEED = 42

# Map folder names to consistent model labels.
CLASSES = {
    "balcony": "balcony",
    "kitchen": "kitchen",
    "bathroom": "bathroom",
    "bedroom": "bedroom",
    "exterior": "exterior",
    "living_room": "living_room",
    "other": "other",
}

VALID_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
records = []

for source in ("places365", "collected"):
    for folder_name, label in CLASSES.items():
        folder = RAW / source / folder_name

        if not folder.is_dir():
            raise FileNotFoundError(f"Missing folder: {folder}")

        images = sorted(
            p for p in folder.iterdir()
            if p.is_file() and p.suffix.lower() in VALID_EXTENSIONS
        )

        if not images:
            raise ValueError(f"No images found in {folder}")

        for path in images:
            records.append({
                "path": path.relative_to(ROOT).as_posix(),
                "label": label,
                "source": source,
            })

df = pd.DataFrame(records)

# Split Places365 only, keeping class proportions.
places = df[df["source"] == "places365"].copy()
collected = df[df["source"] == "collected"].copy()

train_val, test = train_test_split(
    places,
    test_size=0.15,
    random_state=SEED,
    stratify=places["label"],
)

train, val = train_test_split(
    train_val,
    test_size=0.15 / 0.85,
    random_state=SEED,
    stratify=train_val["label"],
)

train = train.assign(split="train")
val = val.assign(split="validation")
test = test.assign(split="test")
collected = collected.assign(split="real_world_test")

result = pd.concat([train, val, test, collected], ignore_index=True)
result = result[["path", "label", "source", "split"]]
result.to_csv(OUTPUT, index=False)

print(f"Saved manifest: {OUTPUT}")
print("\nImages per split and class:")
print(pd.crosstab(result["split"], result["label"], margins=True))
print("\nSource counts:")
print(pd.crosstab(result["split"], result["source"]))
