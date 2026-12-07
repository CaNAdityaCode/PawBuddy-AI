
from pathlib import Path
import sqlite3
import uuid
from werkzeug.security import generate_password_hash, check_password_hash

BASE_DIR = Path(__file__).resolve().parent
DATABASE_PATH = BASE_DIR / "pawbuddy.db"


# ==========================================
# DATABASE CONNECTION
# ==========================================

def get_db_connection():
    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


# ==========================================
# INITIALIZE DATABASE
# ==========================================

def init_db():
    connection = get_db_connection()

    try:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL CHECK (
                    role IN ('Pet Parent', 'Pet Buddy')
                ),
                is_verified INTEGER NOT NULL DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS admins (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS pets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                pet_name TEXT NOT NULL,
                animal_type TEXT NOT NULL CHECK (
                    animal_type IN ('Dog', 'Cat', 'Bird')
                ),
                breed TEXT,
                age TEXT,
                gender TEXT,
                weight REAL,
                weight_unit TEXT DEFAULT 'kg',
                photo_filename TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id)
                    ON DELETE CASCADE
            )
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS buddy_profiles (
                user_id INTEGER PRIMARY KEY,
                experience_years INTEGER NOT NULL DEFAULT 0,
                services TEXT NOT NULL,
                location TEXT NOT NULL,
                charges_per_day REAL NOT NULL,
                about TEXT,
                profile_photo TEXT,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id)
                    ON DELETE CASCADE
            )
        """)

        columns = connection.execute(
            "PRAGMA table_info(buddy_profiles)"
        ).fetchall()

        column_names = [column["name"] for column in columns]

        if "profile_photo" not in column_names:
            connection.execute("""
                ALTER TABLE buddy_profiles
                ADD COLUMN profile_photo TEXT
            """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS care_requests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                parent_id INTEGER NOT NULL,
                buddy_id INTEGER NOT NULL,
                pet_id INTEGER,
                pet_name TEXT NOT NULL,
                service TEXT NOT NULL,
                booking_date TEXT NOT NULL,
                duration_days INTEGER NOT NULL,
                charges_per_day REAL NOT NULL,
                total_amount REAL NOT NULL,
                message TEXT,
                status TEXT NOT NULL DEFAULT 'Pending'
                CHECK (
                    status IN (
                        'Pending', 'Accepted', 'Rejected',
                        'Cancelled', 'Completed'
                    )
                ),
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (parent_id) REFERENCES users(id)
                    ON DELETE CASCADE,
                FOREIGN KEY (buddy_id) REFERENCES users(id)
                    ON DELETE CASCADE,
                FOREIGN KEY (pet_id) REFERENCES pets(id)
                    ON DELETE SET NULL
            )
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS notifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                care_request_id INTEGER,
                title TEXT NOT NULL,
                message TEXT NOT NULL,
                is_read INTEGER NOT NULL DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id)
                    ON DELETE CASCADE,
                FOREIGN KEY (care_request_id)
                    REFERENCES care_requests(id)
                    ON DELETE SET NULL
            )
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS buddy_verifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL UNIQUE,
                identity_type TEXT NOT NULL,
                document_filename TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'Pending'
                    CHECK (
                        status IN ('Pending', 'Approved', 'Rejected')
                    ),
                admin_note TEXT,
                submitted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                reviewed_at TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id)
                    ON DELETE CASCADE
            )
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS payments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                care_request_id INTEGER NOT NULL UNIQUE,
                parent_id INTEGER NOT NULL,
                buddy_id INTEGER NOT NULL,
                amount REAL NOT NULL,
                payment_method TEXT NOT NULL CHECK (
                    payment_method IN (
                        'UPI', 'Card', 'Net Banking'
                    )
                ),
                transaction_id TEXT NOT NULL UNIQUE,
                status TEXT NOT NULL DEFAULT 'Successful'
                    CHECK (
                        status IN (
                            'Successful', 'Failed', 'Refunded'
                        )
                    ),
                paid_at TIMESTAMP,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (care_request_id)
                    REFERENCES care_requests(id)
                    ON DELETE CASCADE,
                FOREIGN KEY (parent_id)
                    REFERENCES users(id)
                    ON DELETE CASCADE,
                FOREIGN KEY (buddy_id)
                    REFERENCES users(id)
                    ON DELETE CASCADE
            )
        """)

        # ==========================================
        # REVIEWS AND RATINGS TABLE
        # ==========================================

        connection.execute("""
            CREATE TABLE IF NOT EXISTS reviews (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                care_request_id INTEGER NOT NULL UNIQUE,
                parent_id INTEGER NOT NULL,
                buddy_id INTEGER NOT NULL,
                rating INTEGER NOT NULL CHECK (
                    rating BETWEEN 1 AND 5
                ),
                review_text TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

                FOREIGN KEY (care_request_id)
                    REFERENCES care_requests(id)
                    ON DELETE CASCADE,

                FOREIGN KEY (parent_id)
                    REFERENCES users(id)
                    ON DELETE CASCADE,

                FOREIGN KEY (buddy_id)
                    REFERENCES users(id)
                    ON DELETE CASCADE
            )
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_reviews_buddy
            ON reviews(buddy_id)
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_reviews_parent
            ON reviews(parent_id)
        """)

        connection.commit()

    finally:
        connection.close()


# ==========================================
# INTERNAL NOTIFICATION HELPER
# ==========================================

def _add_notification(
    connection,
    user_id,
    care_request_id,
    title,
    message
):
    connection.execute("""
        INSERT INTO notifications (
            user_id, care_request_id, title, message
        )
        VALUES (?, ?, ?, ?)
    """, (user_id, care_request_id, title, message))


# ==========================================
# USER FUNCTIONS
# ==========================================

def register_user(full_name, email, password, role):
    connection = get_db_connection()

    try:
        if role not in ("Pet Parent", "Pet Buddy"):
            return None

        password_hash = generate_password_hash(password)

        cursor = connection.execute("""
            INSERT INTO users (
                full_name, email, password_hash, role
            )
            VALUES (?, ?, ?, ?)
        """, (full_name, email.lower(), password_hash, role))

        connection.commit()
        return cursor.lastrowid

    except sqlite3.IntegrityError:
        return None

    finally:
        connection.close()


def verify_user(email, password):
    connection = get_db_connection()

    try:
        user = connection.execute("""
            SELECT * FROM users WHERE email = ?
        """, (email.lower(),)).fetchone()

        if user and check_password_hash(
            user["password_hash"], password
        ):
            return user

        return None

    finally:
        connection.close()


# ==========================================
# ADMIN ACCOUNT FUNCTIONS
# ==========================================

def create_admin_account(full_name, email, password):
    connection = get_db_connection()

    try:
        email = email.strip().lower()

        if not full_name.strip() or not email or len(password) < 8:
            return False

        password_hash = generate_password_hash(password)

        connection.execute("""
            INSERT INTO admins (
                full_name, email, password_hash
            )
            VALUES (?, ?, ?)
        """, (full_name.strip(), email, password_hash))

        connection.commit()
        return True

    except sqlite3.IntegrityError:
        return False

    finally:
        connection.close()


def verify_admin(email, password):
    connection = get_db_connection()

    try:
        admin = connection.execute("""
            SELECT * FROM admins WHERE email = ?
        """, (email.strip().lower(),)).fetchone()

        if admin and check_password_hash(
            admin["password_hash"], password
        ):
            return admin

        return None

    finally:
        connection.close()


def get_admin_verification_summary():
    connection = get_db_connection()

    try:
        return connection.execute("""
            SELECT
                COUNT(*) AS total,
                COALESCE(SUM(status = 'Pending'), 0) AS pending,
                COALESCE(SUM(status = 'Approved'), 0) AS approved,
                COALESCE(SUM(status = 'Rejected'), 0) AS rejected
            FROM buddy_verifications
        """).fetchone()

    finally:
        connection.close()


# ==========================================
# PET FUNCTIONS
# ==========================================

def add_pet(
    user_id, pet_name, animal_type, breed, age,
    gender, weight, weight_unit, photo_filename
):
    connection = get_db_connection()

    try:
        cursor = connection.execute("""
            INSERT INTO pets (
                user_id, pet_name, animal_type, breed,
                age, gender, weight, weight_unit, photo_filename
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            user_id, pet_name, animal_type, breed, age,
            gender, weight, weight_unit, photo_filename
        ))

        connection.commit()
        return cursor.lastrowid

    finally:
        connection.close()


def get_user_pets(user_id):
    connection = get_db_connection()

    try:
        return connection.execute("""
            SELECT * FROM pets
            WHERE user_id = ?
            ORDER BY created_at DESC
        """, (user_id,)).fetchall()

    finally:
        connection.close()


def get_pet_by_id(pet_id, user_id):
    connection = get_db_connection()

    try:
        return connection.execute("""
            SELECT * FROM pets
            WHERE id = ? AND user_id = ?
        """, (pet_id, user_id)).fetchone()

    finally:
        connection.close()


def update_pet(
    user_id, pet_id, pet_name, animal_type, breed,
    age, gender, weight, weight_unit, photo_filename
):
    connection = get_db_connection()

    try:
        cursor = connection.execute("""
            UPDATE pets
            SET pet_name = ?,
                animal_type = ?,
                breed = ?,
                age = ?,
                gender = ?,
                weight = ?,
                weight_unit = ?,
                photo_filename = COALESCE(?, photo_filename)
            WHERE id = ? AND user_id = ?
        """, (
            pet_name, animal_type, breed, age, gender,
            weight, weight_unit, photo_filename, pet_id, user_id
        ))

        connection.commit()
        return cursor.rowcount > 0

    finally:
        connection.close()


def delete_pet(user_id, pet_id):
    connection = get_db_connection()

    try:
        cursor = connection.execute("""
            DELETE FROM pets
            WHERE id = ? AND user_id = ?
        """, (pet_id, user_id))

        connection.commit()
        return cursor.rowcount > 0

    finally:
        connection.close()


# ==========================================
# PET BUDDY PROFILE FUNCTIONS
# ==========================================

def save_buddy_profile(
    user_id, experience_years, services, location,
    charges_per_day, about, profile_photo=None
):
    connection = get_db_connection()

    try:
        connection.execute("""
            INSERT INTO buddy_profiles (
                user_id, experience_years, services,
                location, charges_per_day, about, profile_photo
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)

            ON CONFLICT(user_id) DO UPDATE SET
                experience_years = excluded.experience_years,
                services = excluded.services,
                location = excluded.location,
                charges_per_day = excluded.charges_per_day,
                about = excluded.about,
                profile_photo = COALESCE(
                    excluded.profile_photo,
                    buddy_profiles.profile_photo
                ),
                updated_at = CURRENT_TIMESTAMP
        """, (
            user_id, experience_years, services, location,
            charges_per_day, about, profile_photo
        ))

        connection.commit()

    finally:
        connection.close()


def get_buddy_profile(user_id):
    connection = get_db_connection()

    try:
        return connection.execute("""
            SELECT
                buddy_profiles.*,
                users.full_name,
                users.email,
                users.is_verified
            FROM buddy_profiles
            JOIN users ON buddy_profiles.user_id = users.id
            WHERE buddy_profiles.user_id = ?
            AND users.role = 'Pet Buddy'
        """, (user_id,)).fetchone()

    finally:
        connection.close()


# ==========================================
# SEARCH AND FILTER VERIFIED PET BUDDIES
# ==========================================

def get_all_buddy_profiles(
    search="",
    location="",
    service="",
    max_charges=None,
    min_experience=None
):
    connection = get_db_connection()

    try:
        query = """
            SELECT
                buddy_profiles.*,
                users.full_name,
                users.is_verified
            FROM buddy_profiles
            JOIN users ON buddy_profiles.user_id = users.id
            WHERE users.role = 'Pet Buddy'
            AND users.is_verified = 1
        """

        parameters = []

        if search:
            query += " AND users.full_name LIKE ?"
            parameters.append(f"%{search.strip()}%")

        if location:
            query += " AND buddy_profiles.location LIKE ?"
            parameters.append(f"%{location.strip()}%")

        if service and service.strip().lower() not in (
            "", "all", "all services"
        ):
            query += " AND LOWER(buddy_profiles.services) LIKE ?"
            parameters.append(f"%{service.strip().lower()}%")

        if max_charges is not None and str(max_charges).strip():
            query += " AND buddy_profiles.charges_per_day <= ?"
            parameters.append(float(max_charges))

        if min_experience is not None and str(min_experience).strip():
            query += " AND buddy_profiles.experience_years >= ?"
            parameters.append(int(min_experience))

        query += " ORDER BY buddy_profiles.updated_at DESC"

        return connection.execute(query, parameters).fetchall()

    finally:
        connection.close()


# ==========================================
# PET BUDDY VERIFICATION FUNCTIONS
# ==========================================

def submit_buddy_verification(
    user_id, identity_type, document_filename
):
    connection = get_db_connection()

    try:
        buddy = connection.execute("""
            SELECT id FROM users
            WHERE id = ? AND role = 'Pet Buddy'
        """, (user_id,)).fetchone()

        if not buddy:
            return False

        connection.execute("""
            INSERT INTO buddy_verifications (
                user_id, identity_type, document_filename,
                status, admin_note, submitted_at, reviewed_at
            )
            VALUES (?, ?, ?, 'Pending', NULL, CURRENT_TIMESTAMP, NULL)

            ON CONFLICT(user_id) DO UPDATE SET
                identity_type = excluded.identity_type,
                document_filename = excluded.document_filename,
                status = 'Pending',
                admin_note = NULL,
                submitted_at = CURRENT_TIMESTAMP,
                reviewed_at = NULL
        """, (user_id, identity_type, document_filename))

        connection.execute("""
            UPDATE users SET is_verified = 0 WHERE id = ?
        """, (user_id,))

        connection.commit()
        return True

    finally:
        connection.close()


def get_buddy_verification(user_id):
    connection = get_db_connection()

    try:
        return connection.execute("""
            SELECT
                buddy_verifications.*,
                users.full_name,
                users.email
            FROM buddy_verifications
            JOIN users ON buddy_verifications.user_id = users.id
            WHERE buddy_verifications.user_id = ?
            AND users.role = 'Pet Buddy'
        """, (user_id,)).fetchone()

    finally:
        connection.close()


def get_all_buddy_verifications(status=None):
    connection = get_db_connection()

    try:
        query = """
            SELECT
                buddy_verifications.*,
                users.full_name,
                users.email
            FROM buddy_verifications
            JOIN users ON buddy_verifications.user_id = users.id
            WHERE users.role = 'Pet Buddy'
        """

        if status:
            query += " AND buddy_verifications.status = ?"
            query += " ORDER BY buddy_verifications.submitted_at DESC"
            return connection.execute(query, (status,)).fetchall()

        query += " ORDER BY buddy_verifications.submitted_at DESC"
        return connection.execute(query).fetchall()

    finally:
        connection.close()


def update_buddy_verification_status(
    verification_id, new_status, admin_note=""
):
    connection = get_db_connection()

    try:
        if new_status not in ("Approved", "Rejected"):
            return False

        verification = connection.execute("""
            SELECT user_id FROM buddy_verifications
            WHERE id = ?
        """, (verification_id,)).fetchone()

        if not verification:
            return False

        user_id = verification["user_id"]

        cursor = connection.execute("""
            UPDATE buddy_verifications
            SET status = ?,
                admin_note = ?,
                reviewed_at = CURRENT_TIMESTAMP
            WHERE id = ?
        """, (new_status, admin_note, verification_id))

        if cursor.rowcount == 0:
            return False

        connection.execute("""
            UPDATE users SET is_verified = ?
            WHERE id = ? AND role = 'Pet Buddy'
        """, (1 if new_status == "Approved" else 0, user_id))

        if new_status == "Approved":
            title = "Verification Approved"
            message = (
                "Congratulations! Your Pet Buddy verification "
                "has been approved."
            )
        else:
            title = "Verification Rejected"
            message = (
                "Your Pet Buddy verification was rejected. "
                "Please check the admin note and submit again."
            )

        _add_notification(
            connection, user_id, None, title, message
        )

        connection.commit()
        return True

    finally:
        connection.close()


# ==========================================
# CARE REQUEST / BOOKING FUNCTIONS
# ==========================================

def create_care_request(
    parent_id, buddy_id, pet_id, pet_name, service,
    booking_date, duration_days, charges_per_day, message
):
    connection = get_db_connection()

    try:
        total_amount = float(charges_per_day) * int(duration_days)

        cursor = connection.execute("""
            INSERT INTO care_requests (
                parent_id, buddy_id, pet_id, pet_name,
                service, booking_date, duration_days,
                charges_per_day, total_amount, message
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            parent_id, buddy_id, pet_id, pet_name,
            service, booking_date, duration_days,
            charges_per_day, total_amount, message
        ))

        request_id = cursor.lastrowid

        _add_notification(
            connection, buddy_id, request_id,
            "New Booking Request",
            f"You have received a new {service} request for {pet_name}."
        )

        connection.commit()
        return request_id

    finally:
        connection.close()


def get_parent_care_requests(parent_id):
    connection = get_db_connection()

    try:
        return connection.execute("""
            SELECT
                care_requests.*,
                users.full_name AS buddy_name,
                buddy_profiles.location AS buddy_location
            FROM care_requests
            JOIN users ON care_requests.buddy_id = users.id
            LEFT JOIN buddy_profiles
                ON care_requests.buddy_id = buddy_profiles.user_id
            WHERE care_requests.parent_id = ?
            ORDER BY care_requests.created_at DESC
        """, (parent_id,)).fetchall()

    finally:
        connection.close()


def get_buddy_care_requests(buddy_id):
    connection = get_db_connection()

    try:
        return connection.execute("""
            SELECT
                care_requests.*,
                users.full_name AS parent_name
            FROM care_requests
            JOIN users ON care_requests.parent_id = users.id
            WHERE care_requests.buddy_id = ?
            ORDER BY care_requests.created_at DESC
        """, (buddy_id,)).fetchall()

    finally:
        connection.close()


def update_care_request_status(request_id, buddy_id, new_status):
    connection = get_db_connection()

    try:
        if new_status not in ("Accepted", "Rejected", "Completed"):
            return False

        booking = connection.execute("""
            SELECT parent_id, pet_name, status
            FROM care_requests
            WHERE id = ? AND buddy_id = ?
        """, (request_id, buddy_id)).fetchone()

        if not booking:
            return False

        if new_status in ("Accepted", "Rejected"):
            if booking["status"] != "Pending":
                return False
        elif new_status == "Completed":
            if booking["status"] != "Accepted":
                return False

        cursor = connection.execute("""
            UPDATE care_requests
            SET status = ?, updated_at = CURRENT_TIMESTAMP
            WHERE id = ? AND buddy_id = ? AND status = ?
        """, (
            new_status, request_id, buddy_id, booking["status"]
        ))

        if cursor.rowcount == 0:
            return False

        if new_status == "Accepted":
            title = "Booking Accepted"
            notification_message = (
                f"Your booking for {booking['pet_name']} "
                "has been accepted by the Pet Buddy."
            )
        elif new_status == "Rejected":
            title = "Booking Rejected"
            notification_message = (
                f"Your booking for {booking['pet_name']} "
                "has been rejected by the Pet Buddy."
            )
        else:
            title = "Booking Completed"
            notification_message = (
                f"The booking for {booking['pet_name']} "
                "has been marked as completed."
            )

        _add_notification(
            connection, booking["parent_id"], request_id,
            title, notification_message
        )

        connection.commit()
        return True

    finally:
        connection.close()


def cancel_care_request(request_id, parent_id):
    connection = get_db_connection()

    try:
        booking = connection.execute("""
            SELECT buddy_id, pet_name
            FROM care_requests
            WHERE id = ? AND parent_id = ?
            AND status = 'Pending'
        """, (request_id, parent_id)).fetchone()

        if not booking:
            return False

        cursor = connection.execute("""
            UPDATE care_requests
            SET status = 'Cancelled',
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ? AND parent_id = ?
            AND status = 'Pending'
        """, (request_id, parent_id))

        if cursor.rowcount == 0:
            return False

        _add_notification(
            connection, booking["buddy_id"], request_id,
            "Booking Cancelled",
            f"The booking request for {booking['pet_name']} "
            "has been cancelled by the Pet Parent."
        )

        connection.commit()
        return True

    finally:
        connection.close()


# ==========================================
# PAYMENT FUNCTIONS
# ==========================================

def process_simulated_payment(
    parent_id,
    care_request_id,
    payment_method,
    simulate_status="Successful"
):
    connection = get_db_connection()

    try:
        allowed_methods = ("UPI", "Card", "Net Banking")
        allowed_statuses = ("Successful", "Failed")

        if payment_method not in allowed_methods:
            return {
                "success": False,
                "message": "Invalid payment method."
            }

        if simulate_status not in allowed_statuses:
            return {
                "success": False,
                "message": "Invalid simulated payment status."
            }

        booking = connection.execute("""
            SELECT id, parent_id, buddy_id, total_amount, status
            FROM care_requests
            WHERE id = ? AND parent_id = ?
        """, (care_request_id, parent_id)).fetchone()

        if not booking:
            return {
                "success": False,
                "message": "Booking not found."
            }

        if booking["status"] != "Accepted":
            return {
                "success": False,
                "message": "Payment is available only for accepted bookings."
            }

        existing = connection.execute("""
            SELECT * FROM payments
            WHERE care_request_id = ?
        """, (care_request_id,)).fetchone()

        if existing and existing["status"] == "Successful":
            return {
                "success": False,
                "message": "This booking has already been paid."
            }

        transaction_id = "PB" + uuid.uuid4().hex[:12].upper()

        if existing:
            connection.execute("""
                UPDATE payments
                SET amount = ?,
                    payment_method = ?,
                    transaction_id = ?,
                    status = ?,
                    paid_at = CASE
                        WHEN ? = 'Successful'
                        THEN CURRENT_TIMESTAMP
                        ELSE NULL
                    END
                WHERE care_request_id = ?
            """, (
                booking["total_amount"],
                payment_method,
                transaction_id,
                simulate_status,
                simulate_status,
                care_request_id
            ))

            payment_id = existing["id"]

        else:
            cursor = connection.execute("""
                INSERT INTO payments (
                    care_request_id,
                    parent_id,
                    buddy_id,
                    amount,
                    payment_method,
                    transaction_id,
                    status,
                    paid_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?,
                    CASE
                        WHEN ? = 'Successful'
                        THEN CURRENT_TIMESTAMP
                        ELSE NULL
                    END
                )
            """, (
                care_request_id,
                parent_id,
                booking["buddy_id"],
                booking["total_amount"],
                payment_method,
                transaction_id,
                simulate_status,
                simulate_status
            ))

            payment_id = cursor.lastrowid

        if simulate_status == "Successful":
            _add_notification(
                connection,
                booking["buddy_id"],
                care_request_id,
                "Payment Received",
                "A simulated payment has been recorded for your booking."
            )

            _add_notification(
                connection,
                parent_id,
                care_request_id,
                "Payment Successful",
                f"Your simulated payment of ₹{booking['total_amount']:.2f} "
                "was successful."
            )

        connection.commit()

        return {
            "success": simulate_status == "Successful",
            "payment_id": payment_id,
            "transaction_id": transaction_id,
            "amount": booking["total_amount"],
            "status": simulate_status,
            "message": (
                "Simulated payment successful."
                if simulate_status == "Successful"
                else "Simulated payment failed. You can try again."
            )
        }

    except sqlite3.IntegrityError:
        connection.rollback()
        return {
            "success": False,
            "message": "Payment could not be recorded."
        }

    finally:
        connection.close()


def get_payment_by_request(care_request_id, parent_id):
    connection = get_db_connection()

    try:
        return connection.execute("""
            SELECT *
            FROM payments
            WHERE care_request_id = ?
            AND parent_id = ?
        """, (care_request_id, parent_id)).fetchone()

    finally:
        connection.close()


def get_parent_payments(parent_id):
    connection = get_db_connection()

    try:
        return connection.execute("""
            SELECT
                payments.*,
                care_requests.pet_name,
                care_requests.service,
                care_requests.booking_date
            FROM payments
            JOIN care_requests
                ON payments.care_request_id = care_requests.id
            WHERE payments.parent_id = ?
            ORDER BY payments.created_at DESC
        """, (parent_id,)).fetchall()

    finally:
        connection.close()


def get_buddy_payments(buddy_id):
    connection = get_db_connection()

    try:
        return connection.execute("""
            SELECT
                payments.*,
                care_requests.pet_name,
                care_requests.service,
                care_requests.booking_date
            FROM payments
            JOIN care_requests
                ON payments.care_request_id = care_requests.id
            WHERE payments.buddy_id = ?
            ORDER BY payments.created_at DESC
        """, (buddy_id,)).fetchall()

    finally:
        connection.close()


# ==========================================
# NOTIFICATION FUNCTIONS
# ==========================================

def get_user_notifications(user_id, limit=50):
    connection = get_db_connection()

    try:
        return connection.execute("""
            SELECT *
            FROM notifications
            WHERE user_id = ?
            ORDER BY created_at DESC, id DESC
            LIMIT ?
        """, (user_id, limit)).fetchall()

    finally:
        connection.close()


def get_unread_notification_count(user_id):
    connection = get_db_connection()

    try:
        result = connection.execute("""
            SELECT COUNT(*) AS total
            FROM notifications
            WHERE user_id = ? AND is_read = 0
        """, (user_id,)).fetchone()

        return result["total"]

    finally:
        connection.close()


def mark_notification_read(notification_id, user_id):
    connection = get_db_connection()

    try:
        cursor = connection.execute("""
            UPDATE notifications
            SET is_read = 1
            WHERE id = ? AND user_id = ?
        """, (notification_id, user_id))

        connection.commit()
        return cursor.rowcount > 0

    finally:
        connection.close()


def mark_all_notifications_read(user_id):
    connection = get_db_connection()

    try:
        cursor = connection.execute("""
            UPDATE notifications
            SET is_read = 1
            WHERE user_id = ? AND is_read = 0
        """, (user_id,))

        connection.commit()
        return cursor.rowcount

    finally:
        connection.close()


# ==========================================
# REVIEWS AND RATINGS FUNCTIONS
# ==========================================

def add_review(parent_id, care_request_id, rating, review_text):
    connection = get_db_connection()

    try:
        try:
            rating = int(rating)
        except (TypeError, ValueError):
            return {
                "success": False,
                "message": "Please select a valid rating."
            }

        if rating < 1 or rating > 5:
            return {
                "success": False,
                "message": "Rating must be between 1 and 5."
            }

        review_text = str(review_text or "").strip()

        if not review_text:
            return {
                "success": False,
                "message": "Please write a review."
            }

        if len(review_text) > 1000:
            return {
                "success": False,
                "message": "Review cannot exceed 1000 characters."
            }

        booking = connection.execute("""
            SELECT
                id,
                parent_id,
                buddy_id,
                pet_name,
                status
            FROM care_requests
            WHERE id = ?
            AND parent_id = ?
        """, (care_request_id, parent_id)).fetchone()

        if not booking:
            return {
                "success": False,
                "message": "Booking not found."
            }

        if booking["status"] != "Completed":
            return {
                "success": False,
                "message": "You can review only completed bookings."
            }

        existing = connection.execute("""
            SELECT id FROM reviews
            WHERE care_request_id = ?
        """, (care_request_id,)).fetchone()

        if existing:
            return {
                "success": False,
                "message": "You have already reviewed this booking."
            }

        cursor = connection.execute("""
            INSERT INTO reviews (
                care_request_id,
                parent_id,
                buddy_id,
                rating,
                review_text
            )
            VALUES (?, ?, ?, ?, ?)
        """, (
            care_request_id,
            parent_id,
            booking["buddy_id"],
            rating,
            review_text
        ))

        review_id = cursor.lastrowid

        _add_notification(
            connection,
            booking["buddy_id"],
            care_request_id,
            "New Review Received",
            (
                f"You received a {rating}-star review "
                f"for your booking with {booking['pet_name']}."
            )
        )

        connection.commit()

        return {
            "success": True,
            "review_id": review_id,
            "message": "Your review has been submitted successfully."
        }

    except sqlite3.IntegrityError:
        connection.rollback()

        return {
            "success": False,
            "message": "A review for this booking already exists."
        }

    finally:
        connection.close()


def get_buddy_reviews(buddy_id):
    connection = get_db_connection()

    try:
        return connection.execute("""
            SELECT
                reviews.*,
                users.full_name AS parent_name,
                care_requests.pet_name,
                care_requests.service
            FROM reviews
            JOIN users
                ON reviews.parent_id = users.id
            JOIN care_requests
                ON reviews.care_request_id = care_requests.id
            WHERE reviews.buddy_id = ?
            ORDER BY reviews.created_at DESC, reviews.id DESC
        """, (buddy_id,)).fetchall()

    finally:
        connection.close()


def get_buddy_rating_summary(buddy_id):
    connection = get_db_connection()

    try:
        return connection.execute("""
            SELECT
                COUNT(*) AS total_reviews,
                COALESCE(ROUND(AVG(rating), 1), 0) AS average_rating,

                COALESCE(SUM(
                    CASE WHEN rating = 5 THEN 1 ELSE 0 END
                ), 0) AS five_star,

                COALESCE(SUM(
                    CASE WHEN rating = 4 THEN 1 ELSE 0 END
                ), 0) AS four_star,

                COALESCE(SUM(
                    CASE WHEN rating = 3 THEN 1 ELSE 0 END
                ), 0) AS three_star,

                COALESCE(SUM(
                    CASE WHEN rating = 2 THEN 1 ELSE 0 END
                ), 0) AS two_star,

                COALESCE(SUM(
                    CASE WHEN rating = 1 THEN 1 ELSE 0 END
                ), 0) AS one_star

            FROM reviews
            WHERE buddy_id = ?
        """, (buddy_id,)).fetchone()

    finally:
        connection.close()


def get_review_by_booking(care_request_id, parent_id):
    connection = get_db_connection()

    try:
        return connection.execute("""
            SELECT *
            FROM reviews
            WHERE care_request_id = ?
            AND parent_id = ?
        """, (care_request_id, parent_id)).fetchone()

    finally:
        connection.close()


def get_parent_reviews(parent_id):
    connection = get_db_connection()

    try:
        return connection.execute("""
            SELECT
                reviews.*,
                users.full_name AS buddy_name,
                care_requests.pet_name,
                care_requests.service
            FROM reviews
            JOIN users
                ON reviews.buddy_id = users.id
            JOIN care_requests
                ON reviews.care_request_id = care_requests.id
            WHERE reviews.parent_id = ?
            ORDER BY reviews.created_at DESC
        """, (parent_id,)).fetchall()

    finally:
        connection.close()
