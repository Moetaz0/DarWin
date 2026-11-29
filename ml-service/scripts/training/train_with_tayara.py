"""Reproducible balanced fine-tuning pipeline for Places365 and Tayara."""

from pathlib import Path
import copy
import json
import random

import numpy as np
import pandas as pd
from PIL import Image
import torch
from torch import nn
from torch.utils.data import Dataset, DataLoader, WeightedRandomSampler
from torchvision import models, transforms
from torchvision.models import MobileNet_V3_Small_Weights
from sklearn.metrics import classification_report
from sklearn.model_selection import train_test_split


ROOT = Path(__file__).resolve().parents[2]
SPLITS = ROOT / "dataset" / "splits.csv"
TAYARA_DIR = ROOT / "dataset" / "raw" / "tayara"
MODEL_DIR = ROOT / "models"
OUTPUT = MODEL_DIR / "mobilenetv3_small_places365_tayara_pipeline_best.pth"
REPORT = MODEL_DIR / "places365_tayara_pipeline_report.json"

CLASSES = [
    "balcony", "bathroom", "bedroom", "exterior",
    "kitchen", "living_room", "other",
]
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
SEED = 42
TAYARA_VALIDATION_FRACTION = 0.15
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
class_to_idx = {name: index for index, name in enumerate(CLASSES)}

weights = MobileNet_V3_Small_Weights.DEFAULT
mean = weights.transforms().mean
std = weights.transforms().std
train_transform = transforms.Compose([
    transforms.RandomResizedCrop(IMAGE_SIZE, scale=(0.70, 1.0)),
    transforms.RandomHorizontalFlip(),
    transforms.RandomApply([
        transforms.RandomAffine(degrees=5, translate=(0.03, 0.03)),
    ], p=0.5),
    transforms.RandomApply([
        transforms.ColorJitter(
            brightness=0.20,
            contrast=0.20,
            saturation=0.15,
            hue=0.03,
        ),
    ], p=0.8),
    transforms.RandomApply([
        transforms.GaussianBlur(kernel_size=3, sigma=(0.1, 1.5)),
    ], p=0.15),
    transforms.ToTensor(),
    transforms.Normalize(mean, std),
    transforms.RandomErasing(
        p=0.15,
        scale=(0.02, 0.10),
        ratio=(0.3, 3.3),
    ),
])
eval_transform = transforms.Compose([
    transforms.Resize(256),
    transforms.CenterCrop(IMAGE_SIZE),
    transforms.ToTensor(),
    transforms.Normalize(mean, std),
])


class RoomDataset(Dataset):
    def __init__(self, frame: pd.DataFrame, transform):
        self.frame = frame.reset_index(drop=True)
        self.transform = transform

    def __len__(self):
        return len(self.frame)

    def __getitem__(self, index):
        row = self.frame.iloc[index]
        with Image.open(ROOT / row["path"]) as image:
            tensor = self.transform(image.convert("RGB"))
        return tensor, class_to_idx[row["label"]]


def tayara_frame() -> pd.DataFrame:
    rows = [
        {
            "path": path.relative_to(ROOT).as_posix(),
            "label": path.parent.name,
        }
        for path in TAYARA_DIR.rglob("*")
        if (
            path.is_file()
            and path.suffix.lower() in IMAGE_EXTENSIONS
            and path.parent.name in class_to_idx
        )
    ]
    if not rows:
        raise RuntimeError(f"No labelled Tayara images found in {TAYARA_DIR}")
    return pd.DataFrame(rows)


def load_frames() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    manifest = pd.read_csv(SPLITS)
    places = manifest[manifest["source"] == "places365"]
    places_train = places[places["split"] == "train"][["path", "label"]]
    places_validation = places[
        places["split"] == "validation"
    ][["path", "label"]]

    tayara = tayara_frame()
    tayara_train, tayara_validation = train_test_split(
        tayara,
        test_size=TAYARA_VALIDATION_FRACTION,
        random_state=SEED,
        stratify=tayara["label"],
    )
    train = pd.concat([places_train, tayara_train], ignore_index=True)
    return train, places_validation, tayara_validation


def balanced_loader(frame: pd.DataFrame, transform) -> DataLoader:
    labels = frame["label"].map(class_to_idx).to_numpy()
    class_counts = np.bincount(labels, minlength=len(CLASSES))
    sample_weights = torch.as_tensor(
        1.0 / class_counts[labels],
        dtype=torch.double,
    )
    sampler = WeightedRandomSampler(
        sample_weights,
        num_samples=len(frame),
        replacement=True,
    )
    return DataLoader(
        RoomDataset(frame, transform),
        batch_size=BATCH_SIZE,
        sampler=sampler,
        num_workers=0,
    )


def evaluation_loader(frame: pd.DataFrame) -> DataLoader:
    return DataLoader(
        RoomDataset(frame, eval_transform),
        batch_size=BATCH_SIZE,
        shuffle=False,
        num_workers=0,
    )


def run_epoch(model, loader, criterion, optimizer=None):
    training = optimizer is not None
    model.train(training)
    if training:
        # BatchNorm statistics in pretrained blocks are not adapted to pseudo-label noise.
        for module in model.features.modules():
            if isinstance(module, nn.BatchNorm2d):
                module.eval()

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
                torch.nn.utils.clip_grad_norm_(model.parameters(), max_norm=2.0)
                optimizer.step()
            total_loss += loss.item() * labels.size(0)
            correct += (outputs.argmax(1) == labels).sum().item()
            total += labels.size(0)
    return total_loss / total, correct / total


def evaluate(model, loader) -> dict:
    truth = []
    predictions = []
    with torch.no_grad():
        for images, labels in loader:
            predictions.extend(
                model(images.to(device)).argmax(1).cpu().tolist()
            )
            truth.extend(labels.tolist())
    return classification_report(
        truth,
        predictions,
        labels=list(range(len(CLASSES))),
        target_names=CLASSES,
        zero_division=0,
        output_dict=True,
    )


def main() -> None:
    train_frame, places_validation, tayara_validation = load_frames()
    train_loader = balanced_loader(train_frame, train_transform)
    places_loader = evaluation_loader(places_validation)
    tayara_loader = evaluation_loader(tayara_validation)

    checkpoint = torch.load(
        MODEL_DIR / "mobilenetv3_small_places365_tayara_best.pth",
        map_location="cpu",
        weights_only=True,
    )
    model = models.mobilenet_v3_small(weights=None)
    model.classifier[-1] = nn.Linear(
        model.classifier[-1].in_features,
        len(CLASSES),
    )
    model.load_state_dict(checkpoint["model_state_dict"])

    for parameter in model.features.parameters():
        parameter.requires_grad = False
    for block in list(model.features.children())[-5:]:
        for parameter in block.parameters():
            parameter.requires_grad = True
    model.to(device)

    feature_params = [
        parameter
        for parameter in model.features.parameters()
        if parameter.requires_grad
    ]
    criterion = nn.CrossEntropyLoss(label_smoothing=0.05)
    optimizer = torch.optim.AdamW([
        {"params": feature_params, "lr": 5e-6},
        {"params": model.classifier.parameters(), "lr": 5e-5},
    ], weight_decay=1e-3)
    scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(
        optimizer, mode="min", factor=0.5, patience=2,
    )

    best_loss = float("inf")
    best_state = None
    stale_epochs = 0
    print(f"Device: {device}")
    print(f"Training images: {len(train_frame)}")
    print(f"Places365 validation images: {len(places_validation)}")
    print(f"Tayara validation images: {len(tayara_validation)}")
    print("Tayara split is image-stratified because listing IDs are unavailable.")

    for epoch in range(1, EPOCHS + 1):
        train_loss, train_accuracy = run_epoch(
            model, train_loader, criterion, optimizer
        )
        places_loss, places_accuracy = run_epoch(
            model, places_loader, criterion
        )
        tayara_loss, tayara_accuracy = run_epoch(
            model, tayara_loader, criterion
        )
        validation_loss = (places_loss + tayara_loss) / 2
        scheduler.step(validation_loss)
        print(
            f"Epoch {epoch:02d}/{EPOCHS} | "
            f"train={train_loss:.4f}/{train_accuracy:.3f} | "
            f"places={places_loss:.4f}/{places_accuracy:.3f} | "
            f"tayara={tayara_loss:.4f}/{tayara_accuracy:.3f}"
        )
        if validation_loss < best_loss:
            best_loss = validation_loss
            best_state = copy.deepcopy(model.state_dict())
            stale_epochs = 0
        else:
            stale_epochs += 1
        if stale_epochs >= PATIENCE:
            print("Early stopping.")
            break

    if best_state is None:
        raise RuntimeError("Training did not produce a checkpoint.")
    model.load_state_dict(best_state)
    model.eval()
    reports = {
        "places365_validation": evaluate(model, places_loader),
        "tayara_validation": evaluate(model, tayara_loader),
        "configuration": {
            "seed": SEED,
            "tayara_validation_fraction": TAYARA_VALIDATION_FRACTION,
            "training_images": len(train_frame),
            "places365_validation_images": len(places_validation),
            "tayara_validation_images": len(tayara_validation),
            "listing_group_split": False,
        },
    }
    torch.save({
        "model_state_dict": best_state,
        "classes": CLASSES,
        "image_size": IMAGE_SIZE,
        "architecture": "mobilenet_v3_small",
        "experiment": "balanced_places365_tayara_pipeline",
        "seed": SEED,
    }, OUTPUT)
    REPORT.write_text(json.dumps(reports, indent=2), encoding="utf-8")
    print(f"Saved checkpoint: {OUTPUT}")
    print(f"Saved report: {REPORT}")


if __name__ == "__main__":
    main()
