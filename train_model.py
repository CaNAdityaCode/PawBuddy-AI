
from pathlib import Path
import json
import tensorflow as tf
from tensorflow.keras import layers, models

BASE_DIR = Path(__file__).resolve().parent
DATASET_DIR = BASE_DIR / "dataset"
MODEL_DIR = BASE_DIR / "models"
MODEL_DIR.mkdir(exist_ok=True)

IMAGE_SIZE = (224, 224)
BATCH_SIZE = 16
EPOCHS = 8
SEED = 123

tf.random.set_seed(SEED)

TRAIN_DIR = DATASET_DIR / "train"
VAL_DIR = DATASET_DIR / "validation"
TEST_DIR = DATASET_DIR / "test"

EXTENSIONS = {".jpg", ".jpeg", ".png"}

# Find classes that actually contain training images.
class_names = sorted([
    folder.name
    for folder in TRAIN_DIR.iterdir()
    if folder.is_dir() and any(
        f.is_file() and f.suffix.lower() in EXTENSIONS
        for f in folder.iterdir()
    )
])

if len(class_names) != 17:
    raise SystemExit(
        f"Expected 17 populated classes, found {len(class_names)}: {class_names}"
    )

print("Classes:", class_names)

# Check that every class has images in all three splits.
for split_dir in [TRAIN_DIR, VAL_DIR, TEST_DIR]:
    for class_name in class_names:
        folder = split_dir / class_name

        count = sum(
            1 for f in folder.iterdir()
            if f.is_file() and f.suffix.lower() in EXTENSIONS
        ) if folder.exists() else 0

        if count == 0:
            raise SystemExit(
                f"No images found: {split_dir.name}/{class_name}"
            )

# Load the three separate datasets using the same class order.
train_ds = tf.keras.utils.image_dataset_from_directory(
    TRAIN_DIR,
    class_names=class_names,
    image_size=IMAGE_SIZE,
    batch_size=BATCH_SIZE,
    seed=SEED,
    shuffle=True
)

val_ds = tf.keras.utils.image_dataset_from_directory(
    VAL_DIR,
    class_names=class_names,
    image_size=IMAGE_SIZE,
    batch_size=BATCH_SIZE,
    shuffle=False
)

test_ds = tf.keras.utils.image_dataset_from_directory(
    TEST_DIR,
    class_names=class_names,
    image_size=IMAGE_SIZE,
    batch_size=BATCH_SIZE,
    shuffle=False
)

# Calculate class weights from training image counts.
train_counts = {}

for index, class_name in enumerate(class_names):
    folder = TRAIN_DIR / class_name
    train_counts[index] = sum(
        1 for f in folder.iterdir()
        if f.is_file() and f.suffix.lower() in EXTENSIONS
    )

total_images = sum(train_counts.values())
number_of_classes = len(class_names)

class_weights = {
    index: total_images / (number_of_classes * count)
    for index, count in train_counts.items()
}

print("\nTraining image counts:", train_counts)
print("Class weights:", class_weights)

# Improve data loading performance.
AUTOTUNE = tf.data.AUTOTUNE
train_ds = train_ds.prefetch(AUTOTUNE)
val_ds = val_ds.prefetch(AUTOTUNE)
test_ds = test_ds.prefetch(AUTOTUNE)

# Data augmentation.
augmentation = tf.keras.Sequential([
    layers.RandomFlip("horizontal"),
    layers.RandomRotation(0.08),
    layers.RandomZoom(0.10)
])

# MobileNetV2 transfer learning.
base_model = tf.keras.applications.MobileNetV2(
    input_shape=IMAGE_SIZE + (3,),
    include_top=False,
    weights="imagenet"
)

base_model.trainable = False

inputs = layers.Input(shape=IMAGE_SIZE + (3,))
x = augmentation(inputs)
x = tf.keras.applications.mobilenet_v2.preprocess_input(x)
x = base_model(x, training=False)
x = layers.GlobalAveragePooling2D()(x)
x = layers.Dropout(0.25)(x)
outputs = layers.Dense(
    number_of_classes,
    activation="softmax"
)(x)

model = models.Model(inputs, outputs)

model.compile(
    optimizer=tf.keras.optimizers.Adam(learning_rate=0.001),
    loss="sparse_categorical_crossentropy",
    metrics=["accuracy"]
)

# Train the model.
print("\nStarting PawBuddy AI training...")

history = model.fit(
    train_ds,
    validation_data=val_ds,
    epochs=EPOCHS,
    class_weight=class_weights
)

# Evaluate using the separate test dataset.
print("\nEvaluating on test dataset...")

test_loss, test_accuracy = model.evaluate(test_ds)

print(f"\nTest Loss: {test_loss:.4f}")
print(f"Test Accuracy: {test_accuracy * 100:.2f}%")

# Save model and class names.
model.save(MODEL_DIR / "pet_classifier.keras")

(MODEL_DIR / "classes.json").write_text(
    json.dumps(class_names, indent=2),
    encoding="utf-8"
)

print("\nPawBuddy AI training completed.")
print("Model saved:", MODEL_DIR / "pet_classifier.keras")
print("Classes saved:", MODEL_DIR / "classes.json")
