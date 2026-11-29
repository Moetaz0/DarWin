
from pathlib import Path
import json
import random

import numpy as np
import pandas as pd
from PIL import Image

import torch
from torch import nn
from torch.utils.data import Dataset, DataLoader
from torchvision import models, transforms
from torchvision.models import MobileNet_V3_Small_Weights

from sklearn.metrics import classification_report, confusion_matrix


ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "dataset" / "splits.csv"
MODEL_DIR = ROOT / "models"

CLASSES = [
    "balcony",
    "bathroom",
    "bedroom",
    "exterior",
    "kitchen",
    "living_room",
    "other",
]

IMAGE_SIZE = 224
BATCH_SIZE = 32
EPOCHS = 15
SEED = 42

random.seed(SEED)
np.random.seed(SEED)
torch.manual_seed(SEED)

if torch.cuda.is_available():
    torch.cuda.manual_seed_all(SEED)

device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
MODEL_DIR.mkdir(parents=True, exist_ok=True)

print(f"Device: {device}")
if device.type == "cuda":
    print(f"GPU: {torch.cuda.get_device_name(0)}")

df = pd.read_csv(MANIFEST)

# Only Places365 participates in training, validation and test.
df = df[df["source"] == "places365"].copy()

for split in ["train", "validation", "test"]:
    if split not in set(df["split"]):
        raise ValueError(f"Missing split: {split}")

class_to_idx = {name: i for i, name in enumerate(CLASSES)}

if set(df["label"].unique()) != set(CLASSES):
    raise ValueError("Manifest labels do not match the expected classes.")


class RoomDataset(Dataset):
    def __init__(self, frame, transform):
        self.frame = frame.reset_index(drop=True)
        self.transform = transform

    def __len__(self):
        return len(self.frame)

    def __getitem__(self, index):
        row = self.frame.iloc[index]
        path = ROOT / row["path"]

        with Image.open(path) as image:
            image = image.convert("RGB")
            image = self.transform(image)

        label = class_to_idx[row["label"]]
        return image, label


weights = MobileNet_V3_Small_Weights.DEFAULT
mean = weights.transforms().mean
std = weights.transforms().std

train_transform = transforms.Compose([
    transforms.RandomResizedCrop(
        IMAGE_SIZE, scale=(0.75, 1.0)
    ),
    transforms.RandomHorizontalFlip(),
    transforms.ColorJitter(
        brightness=0.15, contrast=0.15, saturation=0.10
    ),
    transforms.ToTensor(),
    transforms.Normalize(mean, std),
])

eval_transform = transforms.Compose([
    transforms.Resize(256),
    transforms.CenterCrop(IMAGE_SIZE),
    transforms.ToTensor(),
    transforms.Normalize(mean, std),
])

train_df = df[df["split"] == "train"]
val_df = df[df["split"] == "validation"]
test_df = df[df["split"] == "test"]

train_ds = RoomDataset(train_df, train_transform)
val_ds = RoomDataset(val_df, eval_transform)
test_ds = RoomDataset(test_df, eval_transform)

train_loader = DataLoader(
    train_ds, batch_size=BATCH_SIZE,
    shuffle=True, num_workers=0,
)
val_loader = DataLoader(
    val_ds, batch_size=BATCH_SIZE,
    shuffle=False, num_workers=0,
)
test_loader = DataLoader(
    test_ds, batch_size=BATCH_SIZE,
    shuffle=False, num_workers=0,
)

# Inverse-frequency class weights help the smaller kitchen class.
counts = train_df["label"].value_counts()
class_weights = torch.tensor(
    [len(train_df) / (len(CLASSES) * counts[c]) for c in CLASSES],
    dtype=torch.float32,
    device=device,
)

model = models.mobilenet_v3_small(weights=weights)
in_features = model.classifier[-1].in_features
model.classifier[-1] = nn.Linear(in_features, len(CLASSES))
model = model.to(device)

criterion = nn.CrossEntropyLoss(weight=class_weights)

# Use a smaller learning rate for pretrained features.
optimizer = torch.optim.AdamW([
    {"params": model.features.parameters(), "lr": 1e-4},
    {"params": model.classifier.parameters(), "lr": 1e-3},
], weight_decay=1e-4)

scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(
    optimizer, mode="min", factor=0.5, patience=2
)

best_val_loss = float("inf")
best_path = MODEL_DIR / "mobilenetv3_small_best.pth"
patience = 5
epochs_without_improvement = 0


def run_epoch(loader, training):
    model.train(training)
    total_loss = 0.0
    correct = 0
    total = 0

    context = torch.enable_grad if training else torch.no_grad

    with context():
        for images, labels in loader:
            images = images.to(device)
            labels = labels.to(device)

            if training:
                optimizer.zero_grad(set_to_none=True)

            outputs = model(images)
            loss = criterion(outputs, labels)

            if training:
                loss.backward()
                optimizer.step()

            total_loss += loss.item() * labels.size(0)
            correct += (outputs.argmax(1) == labels).sum().item()
            total += labels.size(0)

    return total_loss / total, correct / total


for epoch in range(1, EPOCHS + 1):
    train_loss, train_acc = run_epoch(train_loader, True)
    val_loss, val_acc = run_epoch(val_loader, False)
    scheduler.step(val_loss)

    print(
        f"Epoch {epoch:02d}/{EPOCHS} | "
        f"train loss={train_loss:.4f} acc={train_acc:.3f} | "
        f"val loss={val_loss:.4f} acc={val_acc:.3f}"
    )

    if val_loss < best_val_loss:
        best_val_loss = val_loss
        epochs_without_improvement = 0

        torch.save({
            "model_state_dict": model.state_dict(),
            "classes": CLASSES,
            "image_size": IMAGE_SIZE,
            "architecture": "mobilenet_v3_small",
            "seed": SEED,
        }, best_path)
        print("  Saved best model.")
    else:
        epochs_without_improvement += 1

    if epochs_without_improvement >= patience:
        print("Early stopping.")
        break


# Evaluate the best checkpoint on the untouched Places365 test split.
checkpoint = torch.load(
    best_path, map_location=device, weights_only=True
)
model.load_state_dict(checkpoint["model_state_dict"])
model.eval()

all_true = []
all_pred = []

with torch.no_grad():
    for images, labels in test_loader:
        outputs = model(images.to(device))
        predictions = outputs.argmax(1).cpu().tolist()

        all_pred.extend(predictions)
        all_true.extend(labels.tolist())

print("\nPlaces365 TEST RESULTS")
print(classification_report(
    all_true,
    all_pred,
    labels=list(range(len(CLASSES))),
    target_names=CLASSES,
    zero_division=0,
))

report = classification_report(
    all_true,
    all_pred,
    labels=list(range(len(CLASSES))),
    target_names=CLASSES,
    zero_division=0,
    output_dict=True,
)

with open(MODEL_DIR / "test_report.json", "w", encoding="utf-8") as file:
    json.dump(report, file, indent=2)

matrix = confusion_matrix(
    all_true, all_pred, labels=list(range(len(CLASSES)))
)
pd.DataFrame(matrix, index=CLASSES, columns=CLASSES).to_csv(
    MODEL_DIR / "confusion_matrix.csv"
)

print(f"Best model saved to: {best_path}")
print(f"Test report saved to: {MODEL_DIR / 'test_report.json'}")
print(f"Confusion matrix saved to: {MODEL_DIR / 'confusion_matrix.csv'}")
