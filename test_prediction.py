
from pathlib import Path
import json
import numpy as np
import tensorflow as tf

from tensorflow.keras.utils import load_img, img_to_array

BASE_DIR = Path(__file__).resolve().parent
MODEL_DIR = BASE_DIR / "models"

MODEL_PATH = MODEL_DIR / "pet_classifier.keras"
CLASSES_PATH = MODEL_DIR / "classes.json"

IMAGE_SIZE = (224, 224)

# Load model and class names.
model = tf.keras.models.load_model(MODEL_PATH)

class_names = json.loads(
    CLASSES_PATH.read_text(encoding="utf-8")
)

# Ask for an image path.
image_path = input(
    "\nEnter the full path of your pet image: "
).strip().strip('"')

image_path = Path(image_path)

if not image_path.is_file():
    raise SystemExit("Image file not found. Check the path.")

# Load and prepare image.
image = load_img(
    image_path,
    target_size=IMAGE_SIZE
)

image_array = img_to_array(image)
image_array = np.expand_dims(image_array, axis=0)

# Predict.
predictions = model.predict(image_array, verbose=0)[0]

top_indices = np.argsort(predictions)[::-1][:3]

print("\n========== PAWBUDDY AI RESULTS ==========")

for rank, index in enumerate(top_indices, start=1):
    breed = class_names[index]
    confidence = predictions[index] * 100

    animal = breed.split("_", 1)[0].capitalize()
    breed_name = breed.split("_", 1)[1].replace("_", " ").title()

    print(f"\n{rank}. {animal} - {breed_name}")
    print(f"   Confidence: {confidence:.2f}%")

print("\nPrediction completed.")
