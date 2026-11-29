
from pathlib import Path
from itertools import combinations

import imagehash
import pandas as pd
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "dataset" / "splits.csv"
OUTPUT = ROOT / "models" / "duplicate_candidates.csv"

df = pd.read_csv(MANIFEST)
hashes = []
failed = []

print("Calculating perceptual hashes...")

for _, row in df.iterrows():
    path = ROOT / row["path"]

    try:
        with Image.open(path) as image:
            phash = imagehash.phash(image.convert("RGB"))

        hashes.append({
            "path": row["path"],
            "label": row["label"],
            "source": row["source"],
            "split": row["split"],
            "hash": phash,
        })
    except Exception as error:
        failed.append((row["path"], str(error)))

pairs = []

print(f"Comparing {len(hashes)} images...")

for a, b in combinations(hashes, 2):
    distance = a["hash"] - b["hash"]

    # Small Hamming distance means visually similar images.
    if distance <= 4:
        pairs.append({
            "distance": distance,
            "same_label": a["label"] == b["label"],
            "same_split": a["split"] == b["split"],
            "path_a": a["path"],
            "label_a": a["label"],
            "source_a": a["source"],
            "split_a": a["split"],
            "path_b": b["path"],
            "label_b": b["label"],
            "source_b": b["source"],
            "split_b": b["split"],
        })

OUTPUT.parent.mkdir(parents=True, exist_ok=True)
result = pd.DataFrame(pairs)

if not result.empty:
    result = result.sort_values("distance")
    result.to_csv(OUTPUT, index=False)

    print("\nPotential duplicate pairs:")
    print(f"Total: {len(result)}")
    print(f"Across different splits: {(~result['same_split']).sum()}")
    print(f"Across different labels: {(~result['same_label']).sum()}")
    print(result.head(20).to_string(index=False))
    print(f"\nFull report saved to: {OUTPUT}")
else:
    print("\nNo near-duplicate candidates found at distance <= 4.")

if failed:
    print(f"\nImages that could not be processed: {len(failed)}")
