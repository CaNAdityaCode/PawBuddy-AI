
import os
import tarfile
import urllib.request
import random
import shutil
from pathlib import Path

# PawBuddy project dataset folders
BASE_DIR = Path(__file__).parent
SOURCE_DIR = BASE_DIR / "dataset" / "source"
EXTRACT_DIR = SOURCE_DIR / "oxford-pet"

TRAIN_DIR = BASE_DIR / "dataset" / "train"
VAL_DIR = BASE_DIR / "dataset" / "validation"
TEST_DIR = BASE_DIR / "dataset" / "test"

SOURCE_DIR.mkdir(parents=True, exist_ok=True)
EXTRACT_DIR.mkdir(parents=True, exist_ok=True)

# Official Oxford dataset download links
FILES = {
    "images.tar.gz":
    "https://www.robots.ox.ac.uk/~vgg/data/pets/data/images.tar.gz",

    "annotations.tar.gz":
    "https://www.robots.ox.ac.uk/~vgg/data/pets/data/annotations.tar.gz"
}

# Exact breed matches available in Oxford dataset
BREED_MAPPING = {
    "beagle": "dog_beagle",
    "pomeranian": "dog_pomeranian",
    "pug": "dog_pug",

    "bengal": "cat_bengal",
    "british_shorthair": "cat_british_shorthair",
    "maine_coon": "cat_maine_coon",
    "persian": "cat_persian",
    "siamese": "cat_siamese"
}


def download_file(filename, url):
    destination = SOURCE_DIR / filename

    if destination.exists():
        print(f"Already downloaded: {filename}")
        return destination

    print(f"\nDownloading {filename}...")

    def progress(block_num, block_size, total_size):
        if total_size > 0:
            percent = min(100, block_num * block_size * 100 // total_size)
            print(f"\rProgress: {percent}%", end="")

    urllib.request.urlretrieve(url, destination, progress)

    print(f"\nDownload completed: {filename}")
    return destination


def extract_file(archive_path):
    print(f"\nExtracting {archive_path.name}...")

    with tarfile.open(archive_path, "r:gz") as archive:
        archive.extractall(EXTRACT_DIR, filter="data")

    print("Extraction completed.")


def get_breed(filename):
    name = Path(filename).stem.lower()

    for breed in BREED_MAPPING:
        if name.startswith(breed + "_"):
            return BREED_MAPPING[breed]

    return None


def prepare_images():
    image_dir = EXTRACT_DIR / "images"

    if not image_dir.exists():
        print("Images folder not found after extraction.")
        return

    images_by_breed = {
        folder: [] for folder in BREED_MAPPING.values()
    }

    for image in image_dir.iterdir():
        if not image.is_file():
            continue

        if image.suffix.lower() not in [".jpg", ".jpeg", ".png"]:
            continue

        breed_folder = get_breed(image.name)

        if breed_folder:
            images_by_breed[breed_folder].append(image)

    random.seed(42)

    for breed_folder, images in images_by_breed.items():

        random.shuffle(images)

        total = len(images)

        if total == 0:
            print(f"\nNo matching images found: {breed_folder}")
            continue

        train_count = int(total * 0.70)
        val_count = int(total * 0.15)

        splits = {
            TRAIN_DIR: images[:train_count],
            VAL_DIR: images[train_count:train_count + val_count],
            TEST_DIR: images[train_count + val_count:]
        }

        for destination, selected_images in splits.items():

            target = destination / breed_folder
            target.mkdir(parents=True, exist_ok=True)

            for image in selected_images:
                output = target / image.name

                if not output.exists():
                    shutil.copy2(image, output)

        print(
            f"{breed_folder}: "
            f"Total={total}, "
            f"Train={len(splits[TRAIN_DIR])}, "
            f"Validation={len(splits[VAL_DIR])}, "
            f"Test={len(splits[TEST_DIR])}"
        )

    print("\nDataset preparation completed!")


def main():
    print("================================")
    print("       PAWBUDDY DATASET")
    print("================================")

    for filename, url in FILES.items():
        archive = download_file(filename, url)
        extract_file(archive)

    prepare_images()


if __name__ == "__main__":
    main()