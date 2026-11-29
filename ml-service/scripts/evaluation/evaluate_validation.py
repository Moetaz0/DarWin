
from pathlib import Path

import pandas as pd
import torch
from torch import nn
from torch.utils.data import Dataset, DataLoader
from PIL import Image
from torchvision import models, transforms
from sklearn.metrics import classification_report, confusion_matrix

ROOT = Path(__file__).resolve().parents[2]
DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")

CLASSES = [
    "balcony", "bathroom", "bedroom", "exterior",
    "kitchen", "living_room", "other",
]

manifest = pd.read_csv(ROOT / "dataset" / "splits.csv")
df = manifest[
    (manifest["source"] == "places365")
    & (manifest["split"] == "validation")
].copy()

checkpoint_path = ROOT / "models" / "mobilenetv3_small_places365_tayara_best.pth"
checkpoint = torch.load(
    checkpoint_path, map_location=DEVICE, weights_only=True
)

weights = models.MobileNet_V3_Small_Weights.DEFAULT
model = models.mobilenet_v3_small(weights=None)
model.classifier[-1] = nn.Linear(
    model.classifier[-1].in_features, len(CLASSES)
)
model.load_state_dict(checkpoint["model_state_dict"])
model.to(DEVICE).eval()

preprocess = transforms.Compose([
    transforms.Resize(256),
    transforms.CenterCrop(224),
    transforms.ToTensor(),
    transforms.Normalize(
        mean=weights.transforms().mean,
        std=weights.transforms().std,
    ),
])


class ValidationDataset(Dataset):
    def __len__(self):
        return len(df)

    def __getitem__(self, index):
        row = df.iloc[index]
        with Image.open(ROOT / row["path"]) as image:
            image = preprocess(image.convert("RGB"))
        return image, CLASSES.index(row["label"])


loader = DataLoader(
    ValidationDataset(), batch_size=32, shuffle=False, num_workers=0
)

truth, predictions = [], []

with torch.no_grad():
    for images, labels in loader:
        outputs = model(images.to(DEVICE))
        predictions.extend(outputs.argmax(1).cpu().tolist())
        truth.extend(labels.tolist())

print(f"Device: {DEVICE}")
print(f"Test images: {len(df)}")
print("\nFINAL TEST REPORT")
print(classification_report(
    truth, predictions,
    labels=list(range(len(CLASSES))),
    target_names=CLASSES,
    zero_division=0,
))

matrix = confusion_matrix(
    truth, predictions, labels=list(range(len(CLASSES)))
)
print("Confusion matrix (rows=true, columns=predicted):")
print(pd.DataFrame(matrix, index=CLASSES, columns=CLASSES))
