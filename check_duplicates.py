import hashlib
from pathlib import Path
from collections import defaultdict

dataset = Path("dataset")
hashes = defaultdict(list)
total = 0

for split in ["train", "validation", "test"]:
    for folder in (dataset / split).iterdir():
        if not folder.is_dir():
            continue

        for image in folder.iterdir():
            if image.suffix.lower() not in [".jpg", ".jpeg", ".png"]:
                continue

            total += 1
            digest = hashlib.sha256(image.read_bytes()).hexdigest()
            hashes[digest].append(f"{split}/{folder.name}/{image.name}")

duplicates = {key: files for key, files in hashes.items() if len(files) > 1}

print("Total images checked:", total)
print("Unique images:", len(hashes))
print("Duplicate groups:", len(duplicates))

for files in duplicates.values():
    print("\nDuplicate files:")
    for file in files:
        print(" -", file)
