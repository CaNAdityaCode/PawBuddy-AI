
from pathlib import Path
from datetime import timedelta

from auth import auth
from database import init_db

import json
import uuid
import re
import os
import warnings

import numpy as np

from flask import Flask, jsonify, render_template, request
from PIL import Image, UnidentifiedImageError

from werkzeug.utils import secure_filename


try:
    from tensorflow.keras.models import load_model
except ImportError:
    load_model = None


# ==========================================
# PROJECT PATHS
# ==========================================

BASE_DIR = Path(__file__).resolve().parent

UPLOAD_DIR = BASE_DIR / "static" / "uploads"

MODEL_PATH = BASE_DIR / "models" / "pet_classifier.keras"
CLASSES_PATH = BASE_DIR / "models" / "classes.json"
PET_INFO_PATH = BASE_DIR / "pet_info.json"

ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png", "webp"}
ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP"}

IMAGE_SIZE = (224, 224)

CONFIDENCE_THRESHOLD = 0.70

MAX_IMAGE_PIXELS = 20_000_000


# ==========================================
# FLASK CONFIGURATION AND SECURITY
# ==========================================

app = Flask(__name__)

# Secret key
secret_key = os.environ.get("PAWBUDDY_SECRET_KEY")

if not secret_key:
    secret_key = "pawbuddy-local-development-key-change-before-deployment"
    print(
        "WARNING: Using development secret key. "
        "Set PAWBUDDY_SECRET_KEY before deployment."
    )

app.config["SECRET_KEY"] = secret_key

# Maximum request size: 8 MB
app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024

# Session cookie security
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

app.config["SESSION_COOKIE_SECURE"] = (
    os.environ.get("PAWBUDDY_HTTPS", "0") == "1"
)

# Session lifetime
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(minutes=30)

# Disable caching by default
app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 0

# Protect against decompression bomb images
Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS

warnings.simplefilter(
    "error",
    Image.DecompressionBombWarning
)

# Create upload directory
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

# Initialize database
init_db()

# Register authentication blueprint
app.register_blueprint(auth)


# ==========================================
# AI MODEL
# ==========================================

model = None
class_names = []


def load_ai_model():

    global model, class_names

    if load_model is None:
        print("TensorFlow is unavailable.")
        return

    if not MODEL_PATH.exists() or not CLASSES_PATH.exists():
        print("Trained model or classes file is missing.")
        return

    try:
        loaded_model = load_model(MODEL_PATH)

        loaded_classes = json.loads(
            CLASSES_PATH.read_text(encoding="utf-8")
        )

        if not isinstance(loaded_classes, list) or not loaded_classes:
            raise ValueError("Invalid class names file.")

        if len(loaded_model.output_shape) != 2:
            raise ValueError("Unexpected model output shape.")

        if loaded_model.output_shape[-1] != len(loaded_classes):
            raise ValueError(
                "Model output and class names do not match."
            )

        model = loaded_model
        class_names = loaded_classes

        print(
            f"PawBuddy AI loaded: {len(class_names)} classes"
        )

    except Exception as error:
        model = None
        class_names = []

        print(f"AI model loading failed: {error}")


load_ai_model()


# ==========================================
# PET INFORMATION DATABASE
# ==========================================

def load_pet_info():

    if not PET_INFO_PATH.exists():
        return None

    try:
        data = json.loads(
            PET_INFO_PATH.read_text(encoding="utf-8")
        )

        if not isinstance(data, dict):
            return None

        return data

    except (json.JSONDecodeError, OSError):
        return None


def make_breed_key(animal, breed):

    animal_part = animal.strip().lower()

    breed_part = re.sub(
        r"[^a-z0-9]+",
        "_",
        breed.strip().lower()
    ).strip("_")

    return f"{animal_part}_{breed_part}"


# ==========================================
# IMAGE HELPERS
# ==========================================

def allowed_file(filename):

    if not filename or "." not in filename:
        return False

    extension = filename.rsplit(".", 1)[1].lower()

    return extension in ALLOWED_EXTENSIONS


def preprocess_image(image):

    image = image.convert("RGB").resize(IMAGE_SIZE)

    array = np.asarray(image, dtype=np.float32)

    return np.expand_dims(array, axis=0)


def validate_uploaded_image(photo):

    if not photo or not photo.filename:
        raise ValueError("Please select an image.")

    if not allowed_file(photo.filename):
        raise ValueError(
            "Only JPG, JPEG, PNG and WEBP images are allowed."
        )

    try:

        photo.stream.seek(0)

        # First check the actual image format
        with Image.open(photo.stream) as test_image:

            if test_image.format not in ALLOWED_IMAGE_FORMATS:
                raise ValueError("Unsupported image format.")

            if (
                test_image.width < 50
                or test_image.height < 50
            ):
                raise ValueError(
                    "Image dimensions are too small."
                )

            if test_image.width * test_image.height > MAX_IMAGE_PIXELS:
                raise ValueError(
                    "Image dimensions are too large."
                )

            test_image.verify()

        # Reopen and fully load the image
        photo.stream.seek(0)

        with Image.open(photo.stream) as image:

            image.load()

            if image.width < 50 or image.height < 50:
                raise ValueError(
                    "Image dimensions are too small."
                )

            if image.width * image.height > MAX_IMAGE_PIXELS:
                raise ValueError(
                    "Image dimensions are too large."
                )

            return image.convert("RGB")

    except ValueError:
        raise

    except (
        UnidentifiedImageError,
        OSError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning
    ):
        raise ValueError(
            "Invalid or unsafe image. Please upload another photo."
        )


# ==========================================
# HOME PAGE
# ==========================================

@app.route("/")
def home():

    return render_template("index.html")


# ==========================================
# PET IDENTIFICATION
# ==========================================

@app.route("/identify", methods=["POST"])
def identify():

    if "photo" not in request.files:

        return jsonify({
            "ok": False,
            "message": "Please capture or select a photo."
        }), 400

    photo = request.files["photo"]

    if not photo.filename:

        return jsonify({
            "ok": False,
            "message": "No photo was selected."
        }), 400

    if not allowed_file(photo.filename):

        return jsonify({
            "ok": False,
            "message": "Use JPG, JPEG, PNG or WEBP."
        }), 400

    if model is None:

        return jsonify({
            "ok": False,
            "message": "PawBuddy AI model could not be loaded."
        }), 503

    # Validate uploaded image
    try:

        image = validate_uploaded_image(photo)

    except ValueError as error:

        return jsonify({
            "ok": False,
            "message": str(error)
        }), 400

    # Generate a safe random filename
    original_filename = secure_filename(photo.filename)

    extension = original_filename.rsplit(".", 1)[1].lower()

    saved_name = f"{uuid.uuid4().hex}.{extension}"

    saved_path = UPLOAD_DIR / saved_name

    try:

        # Re-encode image before saving
        image.save(
            saved_path,
            format="JPEG",
            quality=90
        )

    except OSError:

        return jsonify({
            "ok": False,
            "message": "Unable to save the uploaded image."
        }), 500

    # AI prediction
    try:

        probabilities = model.predict(
            preprocess_image(image),
            verbose=0
        )[0]

    except Exception:

        # Remove image if prediction fails
        if saved_path.exists():
            saved_path.unlink()

        return jsonify({
            "ok": False,
            "message": "Unable to identify this image. Please try again."
        }), 500

    # Validate prediction output
    if (
        len(probabilities) != len(class_names)
        or not np.all(np.isfinite(probabilities))
    ):

        if saved_path.exists():
            saved_path.unlink()

        return jsonify({
            "ok": False,
            "message": "AI model returned an invalid prediction."
        }), 500

    # Get top 3 predictions
    top_indices = np.argsort(probabilities)[::-1][:3]

    top_predictions = []

    for index in top_indices:

        label = class_names[int(index)]

        if "_" not in label:
            continue

        animal = label.split("_", 1)[0].lower()

        breed = (
            label.split("_", 1)[1]
            .replace("_", " ")
            .title()
        )

        top_predictions.append({

            "animal": animal.title(),

            "breed_or_species": breed,

            "confidence": round(
                float(probabilities[index]) * 100,
                2
            )

        })

    if not top_predictions:

        if saved_path.exists():
            saved_path.unlink()

        return jsonify({
            "ok": False,
            "message": "Unable to interpret the AI prediction."
        }), 500

    best = top_predictions[0]

    confidence = best["confidence"] / 100

    image_url = f"/static/uploads/{saved_name}"

    # Confidence threshold
    if confidence < CONFIDENCE_THRESHOLD:

        return jsonify({

            "ok": True,

            "identified": False,

            "image_url": image_url,

            "top_predictions": top_predictions,

            "message": (
                "The result is uncertain. "
                "Please try another clear photo."
            )

        })

    return jsonify({

        "ok": True,

        "identified": True,

        "image_url": image_url,

        "animal": best["animal"],

        "breed_or_species": best["breed_or_species"],

        "confidence": best["confidence"],

        "top_predictions": top_predictions,

        "message": (
            "Identification suggestion generated. "
            "Please review it before saving the pet profile."
        )

    })


# ==========================================
# PERSONALISED FEEDING PLAN
# ==========================================

@app.route("/feeding-plan", methods=["POST"])
def feeding_plan():

    details = request.get_json(silent=True)

    if not isinstance(details, dict):

        return jsonify({
            "ok": False,
            "message": "Invalid pet information."
        }), 400

    required_fields = [

        "animal",
        "breed",
        "name",
        "age",
        "weight",
        "weight_unit",
        "activity",
        "body_condition",
        "food_preference"

    ]

    if any(field not in details for field in required_fields):

        return jsonify({
            "ok": False,
            "message": "Please provide all required pet details."
        }), 400

    # Validate text fields

    animal = str(details["animal"]).strip().title()

    breed = str(details["breed"]).strip()

    pet_name = str(details["name"]).strip()

    if animal not in ["Dog", "Cat", "Bird"]:

        return jsonify({
            "ok": False,
            "message": "Unsupported animal category."
        }), 400

    if (
        not breed
        or len(breed) > 100
        or not pet_name
        or len(pet_name) > 60
    ):

        return jsonify({
            "ok": False,
            "message": "Please enter a valid pet name and breed."
        }), 400

    # Validate numeric fields

    try:

        age = float(details["age"])

        weight = float(details["weight"])

    except (TypeError, ValueError):

        return jsonify({
            "ok": False,
            "message": "Age and weight must be valid numbers."
        }), 400

    if not np.isfinite(age) or not np.isfinite(weight):

        return jsonify({
            "ok": False,
            "message": "Please enter valid age and weight."
        }), 400

    if (
        age < 0
        or age > 50
        or weight <= 0
        or weight > 500
    ):

        return jsonify({
            "ok": False,
            "message": (
                "Age or weight is outside the accepted input range."
            )
        }), 400

    # Validate weight unit

    weight_unit = str(details["weight_unit"]).lower()

    if weight_unit not in ["kg", "g"]:

        return jsonify({
            "ok": False,
            "message": "Choose kg or g for weight."
        }), 400

    weight_kg = weight / 1000 if weight_unit == "g" else weight

    if weight_kg <= 0 or weight_kg > 500:

        return jsonify({
            "ok": False,
            "message": "Please enter a valid weight."
        }), 400

    # Validate choices

    activity = str(details["activity"]).title()

    body_condition = str(details["body_condition"]).title()

    food_preference = str(details["food_preference"]).title()

    if activity not in ["Low", "Moderate", "High"]:

        return jsonify({
            "ok": False,
            "message": "Please select a valid activity level."
        }), 400

    if body_condition not in [
        "Underweight",
        "Ideal",
        "Overweight",
        "Not Sure"
    ]:

        return jsonify({
            "ok": False,
            "message": "Please select a valid body condition."
        }), 400

    allowed_preferences = [

        "Dry Food",
        "Wet Food",
        "Mixed Food",
        "Fresh Food",
        "Not Sure"

    ]

    if food_preference not in allowed_preferences:

        return jsonify({
            "ok": False,
            "message": "Please select a valid food preference."
        }), 400

    # Find matching breed information

    pet_database = load_pet_info()

    if pet_database is None:

        return jsonify({
            "ok": False,
            "message": (
                "Pet information database is missing or invalid."
            )
        }), 500

    breed_key = make_breed_key(animal, breed)

    pet_information = pet_database.get(breed_key)

    if not isinstance(pet_information, dict):

        return jsonify({
            "ok": False,
            "message": (
                "Information for this breed is not available."
            )
        }), 404

    # Breed-specific food recommendations

    recommendations = pet_information.get("food", [])

    if not isinstance(recommendations, list):
        recommendations = []

    else:
        recommendations = [
            str(item)[:500]
            for item in recommendations
            if isinstance(item, str)
        ]

    # Food preference guidance

    preference_guidance = {

        "Dry Food": (
            "Choose a complete and balanced dry food suitable "
            "for this species and life stage."
        ),

        "Wet Food": (
            "Choose a complete and balanced wet food suitable "
            "for this species and life stage."
        ),

        "Mixed Food": (
            "If combining wet and dry food, make sure the total "
            "diet remains nutritionally balanced."
        ),

        "Fresh Food": (
            "Fresh or homemade meals should be formulated with "
            "a qualified veterinary nutrition professional."
        ),

        "Not Sure": (
            "Discuss suitable food types with your veterinarian "
            "before choosing a regular diet."
        )

    }

    recommendations.append(
        preference_guidance[food_preference]
    )

    # Activity guidance

    if activity == "Low":

        recommendations.append(
            "Monitor portions carefully because lower activity "
            "may reduce energy needs."
        )

    elif activity == "High":

        recommendations.append(
            "Discuss suitable energy intake with your veterinarian, "
            "especially if activity is consistently high."
        )

    else:

        recommendations.append(
            "Review food portions regularly as activity and "
            "body weight change."
        )

    # Body condition guidance

    if body_condition == "Underweight":

        recommendations.append(
            "Ask a veterinarian to assess the low body condition "
            "and recommend a safe feeding adjustment."
        )

    elif body_condition == "Overweight":

        recommendations.append(
            "Ask a veterinarian for a safe weight-management "
            "feeding plan. Avoid sudden food restriction."
        )

    elif body_condition == "Not Sure":

        recommendations.append(
            "Ask a veterinarian to assess body condition "
            "before changing food portions."
        )

    else:

        recommendations.append(
            "Continue monitoring body condition and adjust "
            "feeding only when appropriate."
        )

    # Foods to avoid

    foods_to_avoid = [

        "Chocolate",
        "Alcohol",
        "Caffeinated drinks",
        "Onions and garlic"

    ]

    if animal == "Dog":

        foods_to_avoid.extend([

            "Grapes and raisins",
            "Products containing xylitol"

        ])

        frequency = (
            "Follow a consistent meal schedule. Meal frequency "
            "depends on age, health and veterinary advice."
        )

    elif animal == "Cat":

        foods_to_avoid.extend([

            "Grapes and raisins",
            "Products containing xylitol",
            "Dog food as a regular replacement for cat food"

        ])

        frequency = (
            "Offer measured meals on a consistent schedule. "
            "Frequency depends on age, health and individual needs."
        )

    else:

        foods_to_avoid.extend([

            "Avocado",
            "Fruit seeds and pits where unsafe"

        ])

        frequency = (
            "Provide an appropriate daily diet and follow an "
            "avian veterinarian's advice on feeding frequency "
            "and portions."
        )

    # Allergy and restriction information

    allergies = str(details.get("allergies", "")).strip()

    if len(allergies) > 500:

        return jsonify({
            "ok": False,
            "message": "Allergy information is too long."
        }), 400

    if allergies:

        recommendations.append(
            "Avoid the ingredients or foods reported by the "
            "pet parent: "
            + allergies
            + ". Check food labels and confirm safe alternatives "
            "with a veterinarian."
        )

    # Summary

    summary = (

        f"This guidance is prepared for {pet_name}, a {breed}. "

        f"Age: {age:g} years. "

        f"Weight: {weight:g} {weight_unit}. "

        f"Activity: {activity}. "

        f"Body condition: {body_condition}. "

        f"Food preference: {food_preference}."

    )

    return jsonify({

        "ok": True,

        "plan": {

            "summary": summary,

            "recommendations": recommendations,

            "foods_to_avoid": foods_to_avoid,

            "feeding_frequency": frequency,

            "water": (
                "Keep clean, fresh drinking water available."
            ),

            "vet_note": (

                "This is general feeding guidance, not a medically "
                "calculated diet or a veterinary prescription. "
                "Exact portions depend on life stage, health, "
                "body condition and the food's nutritional composition. "
                "Consult a veterinarian for a precise feeding plan."

            )

        }

    })


# ==========================================
# IMAGE SIZE ERROR
# ==========================================

@app.errorhandler(413)
def too_large(_error):

    return jsonify({

        "ok": False,

        "message": "Image is too large. Maximum size is 8 MB."

    }), 413


# ==========================================
# RUN APPLICATION
# ==========================================

if __name__ == "__main__":

    app.run(

        debug=os.environ.get("PAWBUDDY_DEBUG", "0") == "1"

    )
