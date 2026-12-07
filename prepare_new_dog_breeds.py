import random
import shutil
from pathlib import Path

source = Path.home() / "OneDrive" / "Desktop" / "paw buddy" / "Roboflow"
destination = Path("dataset")

breeds = {
    "golden_retriever": "dog_golden_retriever",
    "Labrador_retriever": "dog_labrador",
    "Shih-Tzu": "dog_shih_tzu"
}

splits = {
    "train": 141,
    "validation": 30,
    "test": 30
}

random.seed(42)
extensions = {".jpg", ".jpeg", ".png"}

for source_class, target_class in breeds.items():
    images = []

    for source_split in ["train", "valid"]:
        folder = source / source_split / source_class

        if not folder.exists():
            raise FileNotFoundError(f"Missing folder: {folder}")

        images.extend(
            f for f in folder.iterdir()
            if f.is_file() and f.suffix.lower() in extensions
        )

    if len(images) < 201:
        raise ValueError(f"Not enough images for {source_class}")

    for split, count in splits.items():
        target = destination / split / target_class

        existing = [
            f for f in target.iterdir()
            if f.is_file() and f.suffix.lower() in extensions
        ] if target.exists() else []

        if existing:
            raise ValueError(f"Destination already contains images: {target}")

    random.shuffle(images)
    selected = images[:201]

    start = 0
    for split, count in splits.items():
        target = destination / split / target_class
        target.mkdir(parents=True, exist_ok=True)

        for index, image in enumerate(selected[start:start + count], 1):
            new_name = f"{target_class}_{index:04d}{image.suffix.lower()}"
            shutil.copy2(image, target / new_name)

        start += count

    print(f"{target_class}: 141 train, 30 validation, 30 test")

print("\nDataset preparation completed.")
