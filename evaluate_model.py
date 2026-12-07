
from pathlib import Path
import json
import numpy as np
import tensorflow as tf

from sklearn.metrics import (
    classification_report,
    confusion_matrix
)

BASE_DIR = Path(__file__).resolve().parent
MODEL_DIR = BASE_DIR / "models"
TEST_DIR = BASE_DIR / "dataset" / "test"

IMAGE_SIZE = (224, 224)
BATCH_SIZE = 16

# Load trained model and class names.
model = tf.keras.models.load_model(
    MODEL_DIR / "pet_classifier.keras"
)

class_names = json.loads(
    (MODEL_DIR / "classes.json").read_text(encoding="utf-8")
)

# Load test images.
test_ds = tf.keras.utils.image_dataset_from_directory(
    TEST_DIR,
    class_names=class_names,
    image_size=IMAGE_SIZE,
    batch_size=BATCH_SIZE,
    shuffle=False
)

# Get actual labels.
y_true = np.concatenate([
    labels.numpy() for images, labels in test_ds
])

# Get model predictions.
predictions = model.predict(test_ds)
y_pred = np.argmax(predictions, axis=1)

# Print classification report.
print("\n========== CLASSIFICATION REPORT ==========\n")

print(classification_report(
    y_true,
    y_pred,
    labels=list(range(len(class_names))),
    target_names=class_names,
    zero_division=0,
    digits=4
))

# Print confusion matrix.
print("\n========== CONFUSION MATRIX ==========\n")

print(confusion_matrix(
    y_true,
    y_pred,
    labels=list(range(len(class_names)))
))

print("\nEvaluation completed.")
