
from pathlib import Path
import copy
import random

import numpy as np
import pandas as pd
from PIL import Image

import torch
from torch import nn
from torch.utils.data import Dataset, DataLoader
from torchvision import models, transforms
from torchvision.models import MobileNet_V3_Small_Weights

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "dataset" / "splits.csv"
MODEL_DIR = ROOT / "models"

CLASSES = [
    "balcony", "bathroom", "bedroom", "exterior",
    "kitchen", "living_room", "other",
]

SEED = 42
IMAGE_SIZE = 224
BATCH_SIZE = 32
EPOCHS = 20
PATIENCE = 5

random.seed(SEED)
np.random.seed(SEED)
torch.manual_seed(SEED)

if torch.cuda.is_available():
    torch.cuda.manual_seed_all(SEED)

device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
MODEL_DIR.mkdir(parents=True, exist_ok=True)

df = pd.read_csv(MANIFEST)
df = df[df["source"] == "places365"].copy()

class_to_idx = {name: i for i, name in enumerate(CLASSES)}

weights = MobileNet_V3_Small_Weights.DEFAULT
mean = weights.transforms().mean
std = weights.transforms().std

train_transform = transforms.Compose([
    transforms.RandomResizedCrop(IMAGE_SIZE, scale=(0.85, 1.0)),
    transforms.RandomHorizontalFlip(),
    transforms.ColorJitter(brightness=0.10, contrast=0.10),
    transforms.ToTensor(),
    transforms.Normalize(mean, std),
])

eval_transform = transforms.Compose([
    transforms.Resize(256),
    transforms.CenterCrop(IMAGE_SIZE),
    transforms.ToTensor(),
    transforms.Normalize(mean, std),
])


class RoomDataset(Dataset):
    def __init__(self, frame, transform):
        self.frame = frame.reset_index(drop=True)
        self.transform = transform

    def __len__(self):
        return len(self.frame)

    def __getitem__(self, index):
        row = self.frame.iloc[index]
        with Image.open(ROOT / row["path"]) as image:
            tensor = self.transform(image.convert("RGB"))
        return tensor, class_to_idx[row["label"]]


train_df = df[df["split"] == "train"]
val_df = df[df["split"] == "validation"]

train_loader = DataLoader(
    RoomDataset(train_df, train_transform),
    batch_size=BATCH_SIZE, shuffle=True, num_workers=0,
)
val_loader = DataLoader(
    RoomDataset(val_df, eval_transform),
    batch_size=BATCH_SIZE, shuffle=False, num_workers=0,
)

# Start from pretrained weights, not the previous experimental checkpoint.
frozen_checkpoint = torch.load(
    MODEL_DIR / "mobilenetv3_small_frozen_best.pth",
    map_location="cpu",
    weights_only=True,
)
model = models.mobilenet_v3_small(weights=None)
model.classifier[-1] = nn.Linear(
    model.classifier[-1].in_features, len(CLASSES)
)
model.load_state_dict(frozen_checkpoint["model_state_dict"])

# Freeze the pretrained feature extractor.
for parameter in model.features.parameters():
    parameter.requires_grad = False

for parameter in model.features.parameters():
    parameter.requires_grad = False

# Unfreeze only the final feature blocks.
for block in list(model.features.children())[-3:]:
    for parameter in block.parameters():
        parameter.requires_grad = True

model = model.to(device)
print("Fine-tuning the last 3 feature blocks and classifier.")

counts = train_df["label"].value_counts()
class_weights = torch.tensor(
    [len(train_df) / (len(CLASSES) * counts[c]) for c in CLASSES],
    dtype=torch.float32,
    device=device,
)

criterion = nn.CrossEntropyLoss(
    weight=class_weights,
    label_smoothing=0.05,
)
feature_params = [
    p for p in model.features.parameters() if p.requires_grad
]

optimizer = torch.optim.AdamW([
    {"params": feature_params, "lr": 1e-5},
    {"params": model.classifier.parameters(), "lr": 1e-4},
], weight_decay=1e-3)
scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(
    optimizer, mode="min", factor=0.5, patience=2,
)

best_val_loss = float("inf")
best_state = None
stale_epochs = 0

def run_epoch(loader, training):
    # Keep frozen feature layers in evaluation mode.
    model.eval()
    model.classifier.train(training)

    total_loss = 0.0
    correct = 0
    total = 0

    context = torch.enable_grad() if training else torch.no_grad()
    with context:
        for images, labels in loader:
            images, labels = images.to(device), labels.to(device)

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


print(f"Device: {device}")
if device.type == "cuda":
    print(f"GPU: {torch.cuda.get_device_name(0)}")
print("Training classifier head; pretrained features are frozen.")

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
        best_state = copy.deepcopy(model.state_dict())
        stale_epochs = 0
    else:
        stale_epochs += 1

    if stale_epochs >= PATIENCE:
        print("Early stopping.")
        break

if best_state is None:
    raise RuntimeError("Training did not produce a model checkpoint.")

# Save to a NEW file so the original model remains untouched.
output_path = MODEL_DIR / "mobilenetv3_small_finetuned_best.pth"
torch.save({
    "model_state_dict": best_state,
    "classes": CLASSES,
    "image_size": IMAGE_SIZE,
    "architecture": "mobilenet_v3_small",
    "experiment": "frozen_features",
    "seed": SEED,
}, output_path)

print(f"\nBest validation loss: {best_val_loss:.4f}")
print(f"Experimental checkpoint saved to: {output_path}")
print("The original checkpoint was not modified.")
