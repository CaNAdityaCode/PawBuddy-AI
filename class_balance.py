from pathlib import Path

dataset = Path("dataset")
splits = ["train", "validation", "test"]
extensions = {".jpg", ".jpeg", ".png"}

classes = sorted(
    folder.name
    for folder in (dataset / "train").iterdir()
    if folder.is_dir()
)

print(f"{'CLASS':30} {'TRAIN':>8} {'VALID':>8} {'TEST':>8} {'TOTAL':>8}")
print("-" * 66)

for class_name in classes:
    counts = []

    for split in splits:
        folder = dataset / split / class_name

        count = sum(
            1 for f in folder.iterdir()
            if f.is_file() and f.suffix.lower() in extensions
        ) if folder.exists() else 0

        counts.append(count)

    print(f"{class_name:30} {counts[0]:8} {counts[1]:8} {counts[2]:8} {sum(counts):8}")

print("-" * 66)
print("Total classes:", len(classes))
