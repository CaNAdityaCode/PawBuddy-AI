
import json
import os
import uuid
import re
from datetime import date
from difflib import get_close_matches
from pathlib import Path

from PIL import Image, UnidentifiedImageError

from werkzeug.utils import secure_filename

from flask import (
    Blueprint, render_template, request,
    redirect, url_for, flash, session, current_app,
    send_from_directory, abort
)

from database import (
    register_user,
    verify_user,
    add_pet,
    get_user_pets,
    get_pet_by_id,
    update_pet,
    delete_pet,
    save_buddy_profile,
    get_buddy_profile,
    get_all_buddy_profiles,
    create_care_request,
    get_parent_care_requests,
    get_buddy_care_requests,
    update_care_request_status,
    cancel_care_request,
    get_user_notifications,
    get_unread_notification_count,
    mark_notification_read,
    mark_all_notifications_read,
    submit_buddy_verification,
    get_buddy_verification,
    get_all_buddy_verifications,
    update_buddy_verification_status,
    create_admin_account,
    verify_admin,
    get_admin_verification_summary,
    process_simulated_payment,
    get_payment_by_request,
    get_parent_payments,
    get_buddy_payments,
    add_review,
    get_buddy_reviews,
    get_buddy_rating_summary,
    get_review_by_booking
)


auth = Blueprint("auth", __name__)


# ==========================================
# SECURITY CONSTANTS
# ==========================================

ALLOWED_PHOTO_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}

ALLOWED_DOCUMENT_EXTENSIONS = {".jpg", ".jpeg", ".png", ".pdf"}

ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP"}

MAX_PHOTO_SIZE = 5 * 1024 * 1024
MAX_DOCUMENT_SIZE = 5 * 1024 * 1024
MAX_IMAGE_PIXELS = 20_000_000

ALLOWED_IDENTITY_TYPES = [
    "Aadhaar Card",
    "Driving Licence",
    "Passport",
    "Voter ID",
    "Other"
]


# ==========================================
# SAFE UPLOAD FOLDER
# ==========================================

def get_upload_folder(folder_name):

    allowed_folders = {
        "pet_uploads",
        "buddy_uploads"
    }

    if folder_name not in allowed_folders:
        raise ValueError("Invalid upload folder.")

    folder = (
        Path(current_app.root_path)
        / "static"
        / folder_name
    ).resolve()

    static_folder = (
        Path(current_app.root_path)
        / "static"
    ).resolve()

    if static_folder not in folder.parents:
        raise ValueError("Invalid upload location.")

    folder.mkdir(parents=True, exist_ok=True)

    return folder


# ==========================================
# VALIDATE IMAGE UPLOAD
# ==========================================

def validate_photo(photo):

    if not photo or not photo.filename:
        raise ValueError("Please select a photo.")

    safe_filename = secure_filename(photo.filename)

    if not safe_filename or "." not in safe_filename:
        raise ValueError("Invalid photo filename.")

    extension = Path(safe_filename).suffix.lower()

    if extension not in ALLOWED_PHOTO_EXTENSIONS:
        raise ValueError(
            "Please upload a JPG, PNG or WEBP photo."
        )

    try:

        photo.stream.seek(0)

        image_bytes = photo.stream.read(MAX_PHOTO_SIZE + 1)

        if len(image_bytes) > MAX_PHOTO_SIZE:
            raise ValueError("Photo size must not exceed 5 MB.")

        if not image_bytes:
            raise ValueError("The selected photo is empty.")

        # Verify the actual image content
        from io import BytesIO

        with Image.open(BytesIO(image_bytes)) as test_image:

            if test_image.format not in ALLOWED_IMAGE_FORMATS:
                raise ValueError("Unsupported image format.")

            if test_image.width < 50 or test_image.height < 50:
                raise ValueError("Image dimensions are too small.")

            if test_image.width * test_image.height > MAX_IMAGE_PIXELS:
                raise ValueError("Image dimensions are too large.")

            test_image.verify()

        # Reopen and fully decode the image
        with Image.open(BytesIO(image_bytes)) as image:

            image.load()

            if image.width * image.height > MAX_IMAGE_PIXELS:
                raise ValueError("Image dimensions are too large.")

            actual_format = image.format

            return image.copy(), actual_format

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

    finally:
        photo.stream.seek(0)


# ==========================================
# SAVE PET OR BUDDY PHOTO
# ==========================================

def save_uploaded_photo(photo, folder_name="pet_uploads"):

    if not photo or not photo.filename:
        return None

    image, actual_format = validate_photo(photo)

    extension_map = {
        "JPEG": ".jpg",
        "PNG": ".png",
        "WEBP": ".webp"
    }

    extension = extension_map[actual_format]

    filename = uuid.uuid4().hex + extension

    upload_folder = get_upload_folder(folder_name)

    photo_path = upload_folder / filename

    try:

        # Save decoded image content, not the original untrusted file
        if actual_format == "JPEG":
            image.save(photo_path, format="JPEG", quality=90)

        elif actual_format == "PNG":
            image.save(photo_path, format="PNG")

        elif actual_format == "WEBP":
            image.save(photo_path, format="WEBP", quality=90)

        return filename

    except Exception:
        if photo_path.exists():
            photo_path.unlink()
        raise


# ==========================================
# SAVE PRIVATE VERIFICATION DOCUMENT
# ==========================================

def save_uploaded_document(document):

    if not document or not document.filename:
        raise ValueError("Please select an identity document.")

    safe_filename = secure_filename(document.filename)

    if not safe_filename or "." not in safe_filename:
        raise ValueError("Invalid document filename.")

    extension = Path(safe_filename).suffix.lower()

    if extension not in ALLOWED_DOCUMENT_EXTENSIONS:
        raise ValueError(
            "Only PDF, JPG, JPEG and PNG documents are allowed."
        )

    document.stream.seek(0)

    file_bytes = document.stream.read(MAX_DOCUMENT_SIZE + 1)

    document.stream.seek(0)

    if not file_bytes:
        raise ValueError("The selected document is empty.")

    if len(file_bytes) > MAX_DOCUMENT_SIZE:
        raise ValueError("Document size must not exceed 5 MB.")

    # Validate actual document content
    if extension == ".pdf":

        if not file_bytes.startswith(b"%PDF-"):
            raise ValueError("The uploaded PDF file is invalid.")

    else:

        from io import BytesIO

        try:

            with Image.open(BytesIO(file_bytes)) as test_image:

                if test_image.format not in ALLOWED_IMAGE_FORMATS:
                    raise ValueError("Invalid identity image format.")

                if test_image.width * test_image.height > MAX_IMAGE_PIXELS:
                    raise ValueError("Image dimensions are too large.")

                test_image.verify()

            with Image.open(BytesIO(file_bytes)) as image:
                image.load()

        except ValueError:
            raise

        except (
            UnidentifiedImageError,
            OSError,
            Image.DecompressionBombError,
            Image.DecompressionBombWarning
        ):
            raise ValueError("The uploaded identity image is invalid.")

    filename = uuid.uuid4().hex + extension

    upload_folder = (
        Path(current_app.instance_path)
        / "verification_documents"
    )

    upload_folder.mkdir(parents=True, exist_ok=True)

    document_path = upload_folder / filename

    try:
        document_path.write_bytes(file_bytes)

    except OSError:
        raise ValueError("Could not save the identity document.")

    return filename


# ==========================================
# REMOVE UPLOADED PHOTO
# ==========================================

def remove_uploaded_photo(filename, folder_name="pet_uploads"):

    if not filename:
        return

    # Only allow generated simple filenames
    if os.path.basename(filename) != filename:
        return

    try:

        upload_folder = get_upload_folder(folder_name)

        photo_path = (upload_folder / filename).resolve()

        if upload_folder.resolve() not in photo_path.parents:
            return

        if photo_path.is_file():
            photo_path.unlink()

    except (OSError, ValueError):
        current_app.logger.exception("Could not remove uploaded photo")


# ==========================================
# REMOVE PRIVATE VERIFICATION DOCUMENT
# ==========================================

def remove_verification_document(filename):

    if not filename:
        return

    if os.path.basename(filename) != filename:
        return

    private_folder = (
        Path(current_app.instance_path)
        / "verification_documents"
    ).resolve()

    private_path = (private_folder / filename).resolve()

    if private_folder not in private_path.parents:
        return

    if private_path.is_file():
        private_path.unlink()
        return

    # Legacy folder support
    legacy_folder = (
        Path(current_app.root_path)
        / "static"
        / "verification_documents"
    ).resolve()

    legacy_path = (legacy_folder / filename).resolve()

    if legacy_folder in legacy_path.parents and legacy_path.is_file():
        legacy_path.unlink()


# ==========================================
# LOGIN CHECKS
# ==========================================

def login_required():

    if "user_id" not in session:
        flash("Please log in to continue.", "error")
        return False

    return True


def admin_required():

    if "admin_id" not in session:
        flash("Please log in as an administrator.", "error")
        return False

    return True


# ==========================================
# REGISTRATION
# ==========================================

@auth.route("/register", methods=["GET", "POST"])
def register():

    if request.method == "POST":

        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")
        role = request.form.get("role", "").strip()

        if not full_name or not email or not password:
            flash("Please fill in all required fields.", "error")
            return redirect(url_for("auth.register"))

        if len(full_name) > 80:
            flash("Name must be 80 characters or fewer.", "error")
            return redirect(url_for("auth.register"))

        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            flash("Please enter a valid email address.", "error")
            return redirect(url_for("auth.register"))

        if len(password) < 8 or len(password) > 128:
            flash("Password must contain 8 to 128 characters.", "error")
            return redirect(url_for("auth.register"))

        if password != confirm_password:
            flash("Passwords do not match.", "error")
            return redirect(url_for("auth.register"))

        if role not in ["Pet Parent", "Pet Buddy"]:
            flash("Please select a valid account type.", "error")
            return redirect(url_for("auth.register"))

        user_id = register_user(full_name, email, password, role)

        if user_id is None:
            flash("This email is already registered.", "error")
            return redirect(url_for("auth.register"))

        flash("Registration successful! Please log in.", "success")

        return redirect(url_for("auth.login"))

    return render_template("register.html")


# ==========================================
# USER LOGIN
# ==========================================

@auth.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not email or not password or len(email) > 254 or len(password) > 128:
            flash("Incorrect email or password.", "error")
            return redirect(url_for("auth.login"))

        user = verify_user(email, password)

        if user is None:
            flash("Incorrect email or password.", "error")
            return redirect(url_for("auth.login"))

        session.clear()

        session.permanent = True

        session["user_id"] = user["id"]
        session["user_name"] = user["full_name"]
        session["user_role"] = user["role"]

        flash("Welcome back, " + user["full_name"] + "!", "success")

        if user["role"] == "Pet Parent":
            return redirect(url_for("auth.parent_dashboard"))

        return redirect(url_for("auth.buddy_dashboard"))

    return render_template("login.html")


# ==========================================
# PET PARENT DASHBOARD
# ==========================================

@auth.route("/parent-dashboard")
def parent_dashboard():

    if not login_required():
        return redirect(url_for("auth.login"))

    if session.get("user_role") != "Pet Parent":
        return redirect(url_for("auth.login"))

    unread_count = get_unread_notification_count(session["user_id"])

    return render_template(
        "dashboard.html",
        user_name=session["user_name"],
        role="Pet Parent",
        unread_count=unread_count
    )


# ==========================================
# PET BUDDY DASHBOARD
# ==========================================

@auth.route("/buddy-dashboard")
def buddy_dashboard():

    if not login_required():
        return redirect(url_for("auth.login"))

    if session.get("user_role") != "Pet Buddy":
        return redirect(url_for("auth.login"))

    unread_count = get_unread_notification_count(session["user_id"])

    verification = get_buddy_verification(session["user_id"])

    return render_template(
        "dashboard.html",
        user_name=session["user_name"],
        role="Pet Buddy",
        unread_count=unread_count,
        verification=verification
    )


# ==========================================
# USER LOGOUT
# ==========================================

@auth.route("/logout")
def logout():

    session.clear()

    flash("You have been logged out.", "success")

    return redirect(url_for("auth.login"))


# ==========================================
# ADMIN LOGIN
# ==========================================

@auth.route("/admin-login", methods=["GET", "POST"])
def admin_login():

    if request.method == "POST":

        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not email or not password or len(email) > 254 or len(password) > 128:
            flash("Incorrect administrator email or password.", "error")
            return redirect(url_for("auth.admin_login"))

        admin = verify_admin(email, password)

        if admin is None:
            flash("Incorrect administrator email or password.", "error")
            return redirect(url_for("auth.admin_login"))

        session.clear()

        session.permanent = True

        session["admin_id"] = admin["id"]
        session["admin_name"] = admin["full_name"]

        flash("Welcome to the PawBuddy Admin Panel!", "success")

        return redirect(url_for("auth.admin_dashboard"))

    return render_template("admin_login.html")


# ==========================================
# ADMIN DASHBOARD
# ==========================================

@auth.route("/admin-dashboard")
def admin_dashboard():

    if not admin_required():
        return redirect(url_for("auth.admin_login"))

    selected_status = request.args.get("status", "All")

    allowed_filters = ["All", "Pending", "Approved", "Rejected"]

    if selected_status not in allowed_filters:
        selected_status = "All"

    if selected_status == "All":
        verifications = get_all_buddy_verifications()
    else:
        verifications = get_all_buddy_verifications(selected_status)

    summary = get_admin_verification_summary()

    return render_template(
        "admin_dashboard.html",
        admin_name=session["admin_name"],
        verifications=verifications,
        summary=summary,
        selected_status=selected_status
    )


# ==========================================
# ADMIN - VIEW PRIVATE IDENTITY DOCUMENT
# ==========================================

@auth.route("/admin-verification-document/<int:verification_id>")
def admin_verification_document(verification_id):

    if not admin_required():
        return redirect(url_for("auth.admin_login"))

    verification = next(
        (
            item for item in get_all_buddy_verifications()
            if item["id"] == verification_id
        ),
        None
    )

    if verification is None:
        abort(404)

    filename = verification["document_filename"]

    if not filename or os.path.basename(filename) != filename:
        abort(404)

    private_folder = os.path.join(
        current_app.instance_path,
        "verification_documents"
    )

    if os.path.isfile(os.path.join(private_folder, filename)):
        return send_from_directory(
            private_folder,
            filename,
            as_attachment=False
        )

    legacy_folder = os.path.join(
        current_app.root_path,
        "static",
        "verification_documents"
    )

    if os.path.isfile(os.path.join(legacy_folder, filename)):
        return send_from_directory(
            legacy_folder,
            filename,
            as_attachment=False
        )

    abort(404)


# ==========================================
# ADMIN - APPROVE OR REJECT VERIFICATION
# ==========================================

@auth.route(
    "/admin-review-verification/<int:verification_id>",
    methods=["POST"]
)
def admin_review_verification(verification_id):

    if not admin_required():
        return redirect(url_for("auth.admin_login"))

    new_status = request.form.get("status", "").strip()
    admin_note = request.form.get("admin_note", "").strip()

    if new_status not in ["Approved", "Rejected"]:
        flash("Invalid verification action.", "error")
        return redirect(url_for("auth.admin_dashboard"))

    if len(admin_note) > 1000:
        flash("Admin note must be under 1000 characters.", "error")
        return redirect(url_for("auth.admin_dashboard"))

    updated = update_buddy_verification_status(
        verification_id,
        new_status,
        admin_note
    )

    if updated:
        flash(
            "Buddy verification successfully " + new_status.lower() + ".",
            "success"
        )
    else:
        flash("Could not update this verification request.", "error")

    return redirect(url_for("auth.admin_dashboard"))


# ==========================================
# ADMIN LOGOUT
# ==========================================

@auth.route("/admin-logout")
def admin_logout():

    if not admin_required():
        return redirect(url_for("auth.admin_login"))

    session.pop("admin_id", None)
    session.pop("admin_name", None)

    flash("Administrator logged out successfully.", "success")

    return redirect(url_for("auth.admin_login"))


# ==========================================
# ADD PET
# ==========================================

@auth.route("/add-pet", methods=["GET", "POST"])
def add_pet_route():

    if not login_required():
        return redirect(url_for("auth.login"))

    if session.get("user_role") != "Pet Parent":
        flash("Only Pet Parents can add pet profiles.", "error")
        return redirect(url_for("auth.login"))

    if request.method == "POST":

        pet_name = request.form.get("pet_name", "").strip()
        animal_type = request.form.get("animal_type", "").strip()
        breed = request.form.get("breed", "").strip()
        age = request.form.get("age", "").strip()
        gender = request.form.get("gender", "").strip()
        weight_value = request.form.get("weight", "").strip()
        weight_unit = request.form.get("weight_unit", "kg")

        if not pet_name or len(pet_name) > 60:
            flash("Please enter a valid pet name.", "error")
            return redirect(url_for("auth.add_pet_route"))

        if animal_type not in ["Dog", "Cat", "Bird"]:
            flash("Please select a valid animal type.", "error")
            return redirect(url_for("auth.add_pet_route"))

        if len(breed) > 80 or len(age) > 30:
            flash("Breed or age information is too long.", "error")
            return redirect(url_for("auth.add_pet_route"))

        if gender not in ["", "Male", "Female", "Unknown"]:
            flash("Please select a valid gender.", "error")
            return redirect(url_for("auth.add_pet_route"))

        if weight_unit not in ["kg", "g"]:
            flash("Please select a valid weight unit.", "error")
            return redirect(url_for("auth.add_pet_route"))

        try:

            weight = float(weight_value) if weight_value else None

            if weight is not None and (
                not (0 < weight <= 1000) or not __import__("math").isfinite(weight)
            ):
                raise ValueError

        except ValueError:
            flash("Please enter a valid weight.", "error")
            return redirect(url_for("auth.add_pet_route"))

        photo_filename = None

        try:

            photo_filename = save_uploaded_photo(
                request.files.get("pet_photo")
            )

            add_pet(
                session["user_id"],
                pet_name,
                animal_type,
                breed,
                age,
                gender,
                weight,
                weight_unit,
                photo_filename
            )

        except ValueError as error:
            flash(str(error), "error")
            return redirect(url_for("auth.add_pet_route"))

        except Exception:
            remove_uploaded_photo(photo_filename)
            current_app.logger.exception("Could not save pet profile")
            flash("Could not save the pet profile. Please try again.", "error")
            return redirect(url_for("auth.add_pet_route"))

        flash("Pet profile saved successfully!", "success")

        return redirect(url_for("auth.my_pets"))

    return render_template("add_pet.html")


# ==========================================
# MY PETS
# ==========================================

@auth.route("/my-pets")
def my_pets():

    if not login_required():
        return redirect(url_for("auth.login"))

    if session.get("user_role") != "Pet Parent":
        return redirect(url_for("auth.login"))

    pets = get_user_pets(session["user_id"])

    return render_template("my_pets.html", pets=pets)


# ==========================================
# EDIT PET
# ==========================================

@auth.route("/edit-pet/<int:pet_id>", methods=["GET", "POST"])
def edit_pet_route(pet_id):

    if not login_required():
        return redirect(url_for("auth.login"))

    if session.get("user_role") != "Pet Parent":
        return redirect(url_for("auth.login"))

    pet = get_pet_by_id(pet_id, session["user_id"])

    if pet is None:
        flash("Pet profile not found.", "error")
        return redirect(url_for("auth.my_pets"))

    if request.method == "POST":

        pet_name = request.form.get("pet_name", "").strip()
        animal_type = request.form.get("animal_type", "").strip()
        breed = request.form.get("breed", "").strip()
        age = request.form.get("age", "").strip()
        gender = request.form.get("gender", "").strip()
        weight_value = request.form.get("weight", "").strip()
        weight_unit = request.form.get("weight_unit", "kg")

        if not pet_name or len(pet_name) > 60:
            flash("Please enter a valid pet name.", "error")
            return redirect(url_for("auth.edit_pet_route", pet_id=pet_id))

        if animal_type not in ["Dog", "Cat", "Bird"]:
            flash("Please select a valid animal type.", "error")
            return redirect(url_for("auth.edit_pet_route", pet_id=pet_id))

        if len(breed) > 80 or len(age) > 30:
            flash("Breed or age information is too long.", "error")
            return redirect(url_for("auth.edit_pet_route", pet_id=pet_id))

        if gender not in ["", "Male", "Female", "Unknown"]:
            flash("Please select a valid gender.", "error")
            return redirect(url_for("auth.edit_pet_route", pet_id=pet_id))

        if weight_unit not in ["kg", "g"]:
            flash("Invalid weight unit.", "error")
            return redirect(url_for("auth.edit_pet_route", pet_id=pet_id))

        try:

            weight = float(weight_value) if weight_value else None

            if weight is not None and (
                not (0 < weight <= 1000) or not __import__("math").isfinite(weight)
            ):
                raise ValueError

        except ValueError:
            flash("Please enter a valid weight.", "error")
            return redirect(url_for("auth.edit_pet_route", pet_id=pet_id))

        photo_filename = None

        try:

            photo_filename = save_uploaded_photo(
                request.files.get("pet_photo")
            )

            update_pet(
                session["user_id"],
                pet_id,
                pet_name,
                animal_type,
                breed,
                age,
                gender,
                weight,
                weight_unit,
                photo_filename
            )

        except ValueError as error:
            flash(str(error), "error")
            return redirect(url_for("auth.edit_pet_route", pet_id=pet_id))

        except Exception:
            remove_uploaded_photo(photo_filename)
            current_app.logger.exception("Pet update failed")
            flash("Could not update pet profile.", "error")
            return redirect(url_for("auth.edit_pet_route", pet_id=pet_id))

        if photo_filename and pet["photo_filename"]:
            remove_uploaded_photo(pet["photo_filename"])

        flash("Pet profile updated successfully!", "success")

        return redirect(url_for("auth.my_pets"))

    return render_template("edit_pet.html", pet=pet)


# ==========================================
# DELETE PET
# ==========================================

@auth.route("/delete-pet/<int:pet_id>", methods=["POST"])
def delete_pet_route(pet_id):

    if not login_required():
        return redirect(url_for("auth.login"))

    if session.get("user_role") != "Pet Parent":
        return redirect(url_for("auth.login"))

    pet = get_pet_by_id(pet_id, session["user_id"])

    if pet is None:
        flash("Pet profile not found.", "error")
        return redirect(url_for("auth.my_pets"))

    photo_filename = pet["photo_filename"]

    deleted = delete_pet(session["user_id"], pet_id)

    if deleted:
        remove_uploaded_photo(photo_filename)
        flash("Pet profile deleted successfully.", "success")
    else:
        flash("Could not delete pet profile.", "error")

    return redirect(url_for("auth.my_pets"))


# ==========================================
# PET DETAILS
# ==========================================

@auth.route("/pet-details/<int:pet_id>")
def pet_details(pet_id):

    if not login_required():
        return redirect(url_for("auth.login"))

    if session.get("user_role") != "Pet Parent":
        return redirect(url_for("auth.login"))

    pet = get_pet_by_id(pet_id, session["user_id"])

    if pet is None:
        flash("Pet profile not found.", "error")
        return redirect(url_for("auth.my_pets"))

    care_info = {}

    try:

        info_path = Path(__file__).resolve().parent / "pet_info.json"

        with open(info_path, "r", encoding="utf-8") as file:
            all_info = json.load(file)

        if not isinstance(all_info, dict):
            all_info = {}

        animal = str(pet["animal_type"]).strip().lower()
        breed = str(pet["breed"] or "").strip().lower()

        breed_key = animal + "_" + re.sub(
            r"[^a-z0-9]+",
            "_",
            breed
        ).strip("_")

        care_info = all_info.get(breed_key, {})

        if not care_info:

            matching_key = get_close_matches(
                breed_key,
                list(all_info.keys()),
                n=1,
                cutoff=0.75
            )

            if matching_key:
                care_info = all_info[matching_key[0]]

    except (FileNotFoundError, json.JSONDecodeError, OSError) as error:
        current_app.logger.error(
            "Pet care information error: %s",
            error
        )

    return render_template(
        "pet_details.html",
        pet=pet,
        care_info=care_info
    )


# ==========================================
# PET BUDDY PROFILE
# ==========================================

@auth.route("/buddy-profile", methods=["GET", "POST"])
def buddy_profile():

    if not login_required():
        return redirect(url_for("auth.login"))

    if session.get("user_role") != "Pet Buddy":
        flash("Only Pet Buddies can access this page.", "error")
        return redirect(url_for("auth.login"))

    user_id = session["user_id"]

    profile = get_buddy_profile(user_id)

    if request.method == "POST":

        new_photo_filename = None

        try:

            experience_years = int(
                request.form.get("experience_years", 0)
            )

            services = request.form.get("services", "").strip()

            location = request.form.get("location", "").strip()

            charges_per_day = float(
                request.form.get("charges_per_day", 0)
            )

            about = request.form.get("about", "").strip()

            if experience_years < 0 or experience_years > 60:
                raise ValueError(
                    "Experience must be between 0 and 60 years."
                )

            allowed_services = [
                "Pet Sitting",
                "Dog Walking",
                "Pet Boarding",
                "Pet Day Care",
                "Pet Feeding",
                "Multiple Services"
            ]

            if services not in allowed_services:
                raise ValueError("Please select a valid service.")

            if not location or len(location) > 150:
                raise ValueError("Please enter a valid location.")

            if (
                not __import__("math").isfinite(charges_per_day)
                or charges_per_day <= 0
                or charges_per_day > 100000
            ):
                raise ValueError("Please enter valid charges.")

            if len(about) > 1000:
                raise ValueError(
                    "About section must be under 1000 characters."
                )

            photo = request.files.get("profile_photo")

            if photo and photo.filename:
                new_photo_filename = save_uploaded_photo(
                    photo,
                    folder_name="buddy_uploads"
                )

            save_buddy_profile(
                user_id,
                experience_years,
                services,
                location,
                charges_per_day,
                about,
                new_photo_filename
            )

            if (
                new_photo_filename
                and profile
                and profile["profile_photo"]
            ):
                remove_uploaded_photo(
                    profile["profile_photo"],
                    folder_name="buddy_uploads"
                )

            flash(
                "Pet Buddy profile saved successfully!",
                "success"
            )

            return redirect(url_for("auth.buddy_profile"))

        except (ValueError, TypeError) as error:

            remove_uploaded_photo(
                new_photo_filename,
                "buddy_uploads"
            )

            flash(
                str(error) or "Please enter valid information.",
                "error"
            )

        except Exception:

            remove_uploaded_photo(
                new_photo_filename,
                "buddy_uploads"
            )

            current_app.logger.exception(
                "Buddy profile save failed"
            )

            flash(
                "Could not save your profile. Please try again.",
                "error"
            )

        profile = get_buddy_profile(user_id)

    return render_template(
        "buddy_profile.html",
        profile=profile
    )


# ==========================================
# PET BUDDY VERIFICATION
# ==========================================

@auth.route("/buddy-verification", methods=["GET", "POST"])
def buddy_verification():

    if not login_required():
        return redirect(url_for("auth.login"))

    if session.get("user_role") != "Pet Buddy":
        flash("Only Pet Buddies can submit verification.", "error")
        return redirect(url_for("auth.login"))

    user_id = session["user_id"]

    verification = get_buddy_verification(user_id)

    if request.method == "POST":

        if (
            verification
            and verification["status"] in ["Pending", "Approved"]
        ):
            flash(
                "You already have a verification submission. "
                "Please check its current status.",
                "error"
            )

            return redirect(url_for("auth.buddy_verification"))

        new_document = None

        try:

            identity_type = request.form.get(
                "identity_type",
                ""
            ).strip()

            if identity_type not in ALLOWED_IDENTITY_TYPES:
                raise ValueError(
                    "Please select a valid identity document type."
                )

            document = request.files.get("identity_document")

            new_document = save_uploaded_document(document)

            submitted = submit_buddy_verification(
                user_id,
                identity_type,
                new_document
            )

            if not submitted:
                raise ValueError(
                    "Verification could not be submitted. Please try again."
                )

            if verification and verification["document_filename"]:
                remove_verification_document(
                    verification["document_filename"]
                )

            flash(
                "Verification document submitted successfully! "
                "Your application is pending admin review.",
                "success"
            )

            return redirect(url_for("auth.buddy_verification"))

        except ValueError as error:

            remove_verification_document(new_document)

            flash(str(error), "error")

        except Exception:

            remove_verification_document(new_document)

            current_app.logger.exception(
                "Buddy verification submission failed"
            )

            flash(
                "Could not submit verification. Please try again.",
                "error"
            )

        verification = get_buddy_verification(user_id)

    return render_template(
        "buddy_verification.html",
        verification=verification,
        identity_types=ALLOWED_IDENTITY_TYPES
    )


# ==========================================
# FIND PET BUDDIES - SEARCH AND FILTERS
# ==========================================

@auth.route("/find-buddies")
def find_buddies():

    if not login_required():
        return redirect(url_for("auth.login"))

    if session.get("user_role") != "Pet Parent":
        flash("Only Pet Parents can browse Pet Buddies.", "error")
        return redirect(url_for("auth.login"))

    search_query = request.args.get("search", "").strip()[:100]

    selected_location = (
        request.args.get("location", "").strip()[:150]
    )

    selected_service = request.args.get("service", "").strip()

    max_charge_value = request.args.get("max_charge", "").strip()

    min_experience_value = (
        request.args.get("min_experience", "").strip()
    )

    sort_by = request.args.get("sort_by", "recommended").strip()

    allowed_services = [
        "Pet Sitting",
        "Dog Walking",
        "Pet Boarding",
        "Pet Day Care",
        "Pet Feeding"
    ]

    allowed_sort_options = [
        "recommended",
        "price_low",
        "price_high",
        "experience"
    ]

    if selected_service not in allowed_services:
        selected_service = ""

    if sort_by not in allowed_sort_options:
        sort_by = "recommended"

    max_charge = None

    if max_charge_value:

        try:

            max_charge = float(max_charge_value)

            if (
                not __import__("math").isfinite(max_charge)
                or not (0 < max_charge <= 100000)
            ):
                raise ValueError

        except (ValueError, TypeError):

            max_charge = None
            max_charge_value = ""

    min_experience = None

    if min_experience_value:

        try:

            min_experience = int(min_experience_value)

            if not (0 <= min_experience <= 60):
                raise ValueError

        except (ValueError, TypeError):

            min_experience = None
            min_experience_value = ""

    all_buddies = get_all_buddy_profiles(
        location=selected_location,
        max_charges=max_charge,
        min_experience=min_experience
    )

    buddies = [dict(buddy) for buddy in all_buddies]

    if search_query:

        search_text = search_query.casefold()

        buddies = [
            buddy for buddy in buddies
            if search_text in str(
                buddy.get("full_name", "")
            ).casefold()
            or search_text in str(
                buddy.get("location", "")
            ).casefold()
            or search_text in str(
                buddy.get("services", "")
            ).casefold()
        ]

    if selected_service:

        buddies = [
            buddy for buddy in buddies
            if (
                str(buddy.get("services", "")).strip()
                == selected_service
                or str(buddy.get("services", "")).strip()
                == "Multiple Services"
            )
        ]

    if sort_by == "price_low":

        buddies.sort(
            key=lambda buddy: float(
                buddy.get("charges_per_day") or 0
            )
        )

    elif sort_by == "price_high":

        buddies.sort(
            key=lambda buddy: float(
                buddy.get("charges_per_day") or 0
            ),
            reverse=True
        )

    elif sort_by == "experience":

        buddies.sort(
            key=lambda buddy: int(
                buddy.get("experience_years") or 0
            ),
            reverse=True
        )

    return render_template(
        "find_buddies.html",
        buddies=buddies,
        search_query=search_query,
        selected_location=selected_location,
        selected_service=selected_service,
        max_charge_value=max_charge_value,
        min_experience_value=min_experience_value,
        sort_by=sort_by,
        available_services=allowed_services
    )


# ==========================================
# REQUEST BOOKING
# ==========================================

@auth.route("/request-booking/<int:buddy_id>", methods=["GET", "POST"])
def request_booking(buddy_id):

    if not login_required():
        return redirect(url_for("auth.login"))

    if session.get("user_role") != "Pet Parent":
        flash("Only Pet Parents can request bookings.", "error")
        return redirect(url_for("auth.login"))

    buddy = get_buddy_profile(buddy_id)

    if buddy is None:
        flash("Pet Buddy profile not found.", "error")
        return redirect(url_for("auth.find_buddies"))

    if buddy["is_verified"] != 1:
        flash("You can only book verified Pet Buddies.", "error")
        return redirect(url_for("auth.find_buddies"))

    pets = get_user_pets(session["user_id"])

    if not pets:
        flash(
            "Please add a pet profile before requesting a booking.",
            "error"
        )
        return redirect(url_for("auth.add_pet_route"))

    available_services = [
        "Pet Sitting",
        "Dog Walking",
        "Pet Boarding",
        "Pet Day Care",
        "Pet Feeding"
    ]

    if buddy["services"] == "Multiple Services":
        services = available_services
    elif buddy["services"] in available_services:
        services = [buddy["services"]]
    else:
        services = []

    if request.method == "POST":

        try:

            pet_id = int(request.form.get("pet_id", ""))

            pet = get_pet_by_id(
                pet_id,
                session["user_id"]
            )

            if pet is None:
                raise ValueError(
                    "Please select one of your own pets."
                )

            service = request.form.get("service", "").strip()

            if service not in services:
                raise ValueError(
                    "This Pet Buddy does not offer that service."
                )

            booking_date = request.form.get(
                "booking_date",
                ""
            ).strip()

            try:
                selected_date = date.fromisoformat(booking_date)
            except ValueError:
                raise ValueError("Please select a valid booking date.")

            if selected_date < date.today():
                raise ValueError("Booking date cannot be in the past.")

            duration_days = int(
                request.form.get("duration_days", "")
            )

            if not 1 <= duration_days <= 365:
                raise ValueError(
                    "Duration must be between 1 and 365 days."
                )

            message = request.form.get("message", "").strip()

            if len(message) > 1000:
                raise ValueError(
                    "Message must be under 1000 characters."
                )

            charges_per_day = float(buddy["charges_per_day"])

            if (
                not __import__("math").isfinite(charges_per_day)
                or charges_per_day <= 0
            ):
                raise ValueError(
                    "This Buddy has invalid booking charges."
                )

            create_care_request(
                parent_id=session["user_id"],
                buddy_id=buddy_id,
                pet_id=pet_id,
                pet_name=pet["pet_name"],
                service=service,
                booking_date=booking_date,
                duration_days=duration_days,
                charges_per_day=charges_per_day,
                message=message
            )

            flash(
                "Your booking request has been sent successfully! "
                "It is now pending approval.",
                "success"
            )

            return redirect(url_for("auth.find_buddies"))

        except (ValueError, TypeError) as error:

            flash(str(error), "error")

        except Exception:

            current_app.logger.exception("Booking request failed")

            flash(
                "Could not send your booking request. Please try again.",
                "error"
            )

    return render_template(
        "booking.html",
        buddy=buddy,
        pets=pets,
        services=services,
        min_date=date.today().isoformat()
    )


# ==========================================
# PET PARENT - MY CARE REQUESTS
# ==========================================

@auth.route("/my-care-requests")
def parent_care_requests():

    if not login_required():
        return redirect(url_for("auth.login"))

    if session.get("user_role") != "Pet Parent":
        flash("Only Pet Parents can access this page.", "error")
        return redirect(url_for("auth.login"))

    parent_id = session["user_id"]

    requests_list = [
        dict(booking)
        for booking in get_parent_care_requests(parent_id)
    ]

    for booking in requests_list:

        payment_record = get_payment_by_request(
            booking["id"],
            parent_id
        )

        booking["payment_status"] = (
            payment_record["status"]
            if payment_record else "Unpaid"
        )

        booking["review"] = get_review_by_booking(
            booking["id"],
            parent_id
        )

    return render_template(
        "parent_requests.html",
        requests=requests_list
    )


# ==========================================
# PET PARENT - CANCEL BOOKING
# ==========================================

@auth.route("/cancel-request/<int:request_id>", methods=["POST"])
def cancel_booking_request(request_id):

    if not login_required():
        return redirect(url_for("auth.login"))

    if session.get("user_role") != "Pet Parent":
        flash("Only Pet Parents can cancel requests.", "error")
        return redirect(url_for("auth.login"))

    cancelled = cancel_care_request(
        request_id,
        session["user_id"]
    )

    if cancelled:
        flash("Booking request cancelled successfully.", "success")
    else:
        flash(
            "Request could not be cancelled. "
            "Only pending requests can be cancelled.",
            "error"
        )

    return redirect(url_for("auth.parent_care_requests"))


# ==========================================
# PET BUDDY - INCOMING CARE REQUESTS
# ==========================================

@auth.route("/buddy-care-requests")
def buddy_care_requests():

    if not login_required():
        return redirect(url_for("auth.login"))

    if session.get("user_role") != "Pet Buddy":
        flash("Only Pet Buddies can access this page.", "error")
        return redirect(url_for("auth.login"))

    requests_list = get_buddy_care_requests(
        session["user_id"]
    )

    return render_template(
        "buddy_requests.html",
        requests=requests_list
    )


# ==========================================
# PET BUDDY - UPDATE BOOKING STATUS
# ==========================================

@auth.route(
    "/update-request-status/<int:request_id>/<status>",
    methods=["POST"]
)
def update_booking_status(request_id, status):

    if not login_required():
        return redirect(url_for("auth.login"))

    if session.get("user_role") != "Pet Buddy":
        flash(
            "Only Pet Buddies can update booking requests.",
            "error"
        )
        return redirect(url_for("auth.login"))

    allowed_statuses = [
        "Accepted",
        "Rejected",
        "Completed"
    ]

    if status not in allowed_statuses:
        flash("Invalid booking status.", "error")
        return redirect(url_for("auth.buddy_care_requests"))

    updated = update_care_request_status(
        request_id,
        session["user_id"],
        status
    )

    if updated:
        flash(
            "Booking status updated to " + status + ".",
            "success"
        )
    else:
        flash(
            "Could not update booking. Please check its current status.",
            "error"
        )

    return redirect(url_for("auth.buddy_care_requests"))


# ==========================================
# PAYMENT PAGE - PET PARENT
# ==========================================

@auth.route("/payment/<int:request_id>", methods=["GET", "POST"])
def payment(request_id):

    if not login_required():
        return redirect(url_for("auth.login"))

    if session.get("user_role") != "Pet Parent":
        flash("Only Pet Parents can make payments.", "error")
        return redirect(url_for("auth.login"))

    parent_id = session["user_id"]

    bookings = get_parent_care_requests(parent_id)

    booking = next(
        (item for item in bookings if item["id"] == request_id),
        None
    )

    if booking is None:
        flash("Booking not found.", "error")
        return redirect(url_for("auth.parent_care_requests"))

    if booking["status"] != "Accepted":
        flash(
            "Payment is available only for accepted bookings.",
            "error"
        )
        return redirect(url_for("auth.parent_care_requests"))

    existing_payment = get_payment_by_request(
        request_id,
        parent_id
    )

    if existing_payment and existing_payment["status"] == "Successful":
        flash(
            "This booking has already been paid.",
            "error"
        )
        return redirect(url_for("auth.payment_history"))

    if request.method == "POST":

        payment_method = request.form.get(
            "payment_method",
            ""
        ).strip()

        if payment_method not in [
            "UPI",
            "Card",
            "Net Banking"
        ]:
            flash(
                "Please select a valid payment method.",
                "error"
            )
            return redirect(
                url_for("auth.payment", request_id=request_id)
            )

        result = process_simulated_payment(
            parent_id=parent_id,
            care_request_id=request_id,
            payment_method=payment_method,
            simulate_status="Successful"
        )

        return render_template(
            "payment_result.html",
            result=result
        )

    return render_template(
        "payment.html",
        booking=booking,
        existing_payment=existing_payment
    )


# ==========================================
# PAYMENT HISTORY
# ==========================================

@auth.route("/payment-history")
def payment_history():

    if not login_required():
        return redirect(url_for("auth.login"))

    if session.get("user_role") == "Pet Parent":

        payments = get_parent_payments(
            session["user_id"]
        )

    elif session.get("user_role") == "Pet Buddy":

        payments = get_buddy_payments(
            session["user_id"]
        )

    else:
        return redirect(url_for("auth.login"))

    return render_template(
        "payment_history.html",
        payments=payments
    )


# ==========================================
# REVIEW SUBMISSION - PET PARENT
# ==========================================

@auth.route(
    "/submit-review/<int:request_id>",
    methods=["GET", "POST"]
)
def submit_review(request_id):

    if not login_required():
        return redirect(url_for("auth.login"))

    if session.get("user_role") != "Pet Parent":
        flash("Only Pet Parents can submit reviews.", "error")
        return redirect(url_for("auth.login"))

    parent_id = session["user_id"]

    bookings = get_parent_care_requests(parent_id)

    booking = next(
        (
            item for item in bookings
            if item["id"] == request_id
        ),
        None
    )

    if booking is None:
        flash("Booking not found.", "error")
        return redirect(url_for("auth.parent_care_requests"))

    if booking["status"] != "Completed":
        flash(
            "You can review a Pet Buddy only after service completion.",
            "error"
        )
        return redirect(url_for("auth.parent_care_requests"))

    existing_review = get_review_by_booking(
        request_id,
        parent_id
    )

    if existing_review:
        flash(
            "You have already reviewed this booking.",
            "error"
        )
        return redirect(url_for("auth.parent_care_requests"))

    if request.method == "POST":

        try:

            rating_value = request.form.get(
                "rating",
                ""
            ).strip()

            review_text = request.form.get(
                "review_text",
                ""
            ).strip()

            if not rating_value.isdigit():
                raise ValueError(
                    "Please select a rating from 1 to 5."
                )

            rating = int(rating_value)

            if rating < 1 or rating > 5:
                raise ValueError(
                    "Rating must be between 1 and 5."
                )

            if not review_text:
                raise ValueError("Please write a review.")

            if len(review_text) > 1000:
                raise ValueError(
                    "Review must be 1000 characters or fewer."
                )

            result = add_review(
                parent_id=parent_id,
                care_request_id=request_id,
                rating=rating,
                review_text=review_text
            )

            if result and result.get("success"):

                flash(
                    "Thank you! Your review has been submitted.",
                    "success"
                )

                return redirect(
                    url_for(
                        "auth.buddy_reviews",
                        buddy_id=booking["buddy_id"]
                    )
                )

            flash(
                result.get(
                    "message",
                    "Could not submit your review."
                )
                if result else "Could not submit your review.",
                "error"
            )

        except (ValueError, TypeError) as error:

            flash(str(error), "error")

        except Exception:

            current_app.logger.exception(
                "Review submission failed"
            )

            flash(
                "Could not submit your review. Please try again.",
                "error"
            )

    return render_template(
        "review_form.html",
        booking=booking
    )


# ==========================================
# VIEW PET BUDDY REVIEWS AND RATINGS
# ==========================================

@auth.route("/buddy-reviews/<int:buddy_id>")
def buddy_reviews(buddy_id):

    if not login_required():
        return redirect(url_for("auth.login"))

    if session.get("user_role") not in [
        "Pet Parent",
        "Pet Buddy"
    ]:
        return redirect(url_for("auth.login"))

    buddy = get_buddy_profile(buddy_id)

    if buddy is None:
        flash("Pet Buddy profile not found.", "error")
        return redirect(url_for("auth.parent_dashboard"))

    reviews = get_buddy_reviews(buddy_id)

    rating_summary = get_buddy_rating_summary(buddy_id)

    return render_template(
        "buddy_reviews.html",
        buddy=buddy,
        reviews=reviews,
        rating_summary=rating_summary
    )


# ==========================================
# NOTIFICATIONS PAGE
# ==========================================

@auth.route("/notifications")
def notifications():

    if not login_required():
        return redirect(url_for("auth.login"))

    user_id = session["user_id"]

    notifications_list = get_user_notifications(user_id)

    unread_count = get_unread_notification_count(user_id)

    return render_template(
        "notifications.html",
        notifications=notifications_list,
        unread_count=unread_count
    )


# ==========================================
# MARK ONE NOTIFICATION AS READ
# ==========================================

@auth.route(
    "/notifications/read/<int:notification_id>",
    methods=["POST"]
)
def read_notification(notification_id):

    if not login_required():
        return redirect(url_for("auth.login"))

    marked = mark_notification_read(
        notification_id,
        session["user_id"]
    )

    if marked:
        flash("Notification marked as read.", "success")
    else:
        flash("Notification could not be updated.", "error")

    return redirect(url_for("auth.notifications"))


# ==========================================
# MARK ALL NOTIFICATIONS AS READ
# ==========================================

@auth.route("/notifications/read-all", methods=["POST"])
def read_all_notifications():

    if not login_required():
        return redirect(url_for("auth.login"))

    mark_all_notifications_read(session["user_id"])

    flash("All notifications marked as read.", "success")

    return redirect(url_for("auth.notifications"))
