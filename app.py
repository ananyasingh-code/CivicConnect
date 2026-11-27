
import os
import uuid
from dotenv import load_dotenv

from flask import (
    Flask, render_template, request,
    redirect, url_for, flash, session
)

from werkzeug.security import (
    generate_password_hash,
    check_password_hash
)

from werkzeug.utils import secure_filename

from database import initialize_database, get_db_connection


app = Flask(__name__)

load_dotenv()

app.secret_key = os.getenv("SECRET_KEY")

ADMIN_EMAIL = os.getenv("ADMIN_EMAIL")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD")



# Upload configuration
UPLOAD_FOLDER = os.path.join(app.root_path, "static", "uploads")

ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}

app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024

os.makedirs(UPLOAD_FOLDER, exist_ok=True)


def allowed_file(filename):
    return (
        "." in filename
        and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS
    )


# HOME PAGE
@app.route("/")
def home():
    return render_template("index.html")


# USER REGISTRATION
@app.route("/user-register", methods=["GET", "POST"])
def user_register():

    if request.method == "POST":

        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        if not name or not email or not password:
            flash("Please fill in all required fields.")
            return redirect(url_for("user_register"))

        if password != confirm_password:
            flash("Passwords do not match.")
            return redirect(url_for("user_register"))

        if len(password) < 8:
            flash("Password must contain at least 8 characters.")
            return redirect(url_for("user_register"))

        connection = get_db_connection()

        existing_user = connection.execute(
            "SELECT id FROM users WHERE email = ?",
            (email,)
        ).fetchone()

        if existing_user:
            connection.close()
            flash("An account with this email already exists.")
            return redirect(url_for("user_register"))

        hashed_password = generate_password_hash(password)

        connection.execute(
            """
            INSERT INTO users (name, email, password)
            VALUES (?, ?, ?)
            """,
            (name, email, hashed_password)
        )

        connection.commit()
        connection.close()

        flash("Registration successful! Please login.")
        return redirect(url_for("user_login"))

    return render_template("user_register.html")


# USER LOGIN
@app.route("/user-login", methods=["GET", "POST"])
def user_login():

    if request.method == "POST":

        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        connection = get_db_connection()

        user = connection.execute(
            "SELECT * FROM users WHERE email = ?",
            (email,)
        ).fetchone()

        connection.close()

        if user and check_password_hash(user["password"], password):

            session["user_id"] = user["id"]
            session["user_name"] = user["name"]

            return redirect(url_for("user_dashboard"))

        flash("Invalid email address or password.")
        return redirect(url_for("user_login"))

    return render_template("user_login.html")


# USER DASHBOARD
@app.route("/user-dashboard")
def user_dashboard():

    if "user_id" not in session:
        flash("Please login to access your dashboard.")
        return redirect(url_for("user_login"))

    connection = get_db_connection()

    total_complaints = connection.execute(
        "SELECT COUNT(*) FROM complaints WHERE user_id = ?",
        (session["user_id"],)
    ).fetchone()[0]

    pending_complaints = connection.execute(
        "SELECT COUNT(*) FROM complaints WHERE user_id = ? AND status = ?",
        (session["user_id"], "Pending")
    ).fetchone()[0]

    under_review_complaints = connection.execute(
        "SELECT COUNT(*) FROM complaints WHERE user_id = ? AND status = ?",
        (session["user_id"], "Under review")
    ).fetchone()[0]

    resolved_complaints = connection.execute(
        "SELECT COUNT(*) FROM complaints WHERE user_id = ? AND status = ?",
        (session["user_id"], "Resolved")
    ).fetchone()[0]

    connection.close()

    return render_template(
        "user_dashboard.html",
        total_complaints=total_complaints,
        pending_complaints=pending_complaints,
        under_review_complaints=under_review_complaints,
        resolved_complaints=resolved_complaints
    )

# PUBLIC COMPLAINTS
@app.route("/public-complaints")
def public_complaints():

    connection = get_db_connection()

    complaints = connection.execute(
        """
        SELECT tracking_id, category, description,
               location, status, created_at, image, verified
        FROM complaints
        ORDER BY created_at DESC
        """
    ).fetchall()

    connection.close()

    return render_template(
        "public_complaints.html",
        complaints=complaints
    )

# TRACK COMPLAINT
@app.route("/track-complaint", methods=["GET", "POST"])
def track_complaint():

    complaint = None

    if request.method == "POST":

        tracking_id = request.form.get("tracking_id", "").strip().upper()

        connection = get_db_connection()

        complaint = connection.execute(
            """
            SELECT tracking_id, category, description,
                   location, status, created_at
            FROM complaints
            WHERE tracking_id = ?
            """,
            (tracking_id,)
        ).fetchone()

        connection.close()

        if not complaint:
            flash("No complaint found with this Tracking ID.")

    return render_template(
        "track_complaint.html",
        complaint=complaint
    )

# MY COMPLAINTS
@app.route("/my-complaints")
def my_complaints():

    if "user_id" not in session:
        flash("Please login to view your complaints.")
        return redirect(url_for("user_login"))

    connection = get_db_connection()

    complaints = connection.execute(
        """
        SELECT *
        FROM complaints
        WHERE user_id = ?
        ORDER BY created_at DESC
        """,
        (session["user_id"],)
    ).fetchall()

    connection.close()

    return render_template(
        "my_complaints.html",
        complaints=complaints
    )

# SUBMIT COMPLAINT
@app.route("/submit-complaint", methods=["GET", "POST"])
def submit_complaint():

    if "user_id" not in session:
        flash("Please login to submit a complaint.")
        return redirect(url_for("user_login"))

    if request.method == "POST":

        category = request.form.get("category", "").strip()
        description = request.form.get("description", "").strip()
        location = request.form.get("location", "").strip()

        if not category or not description or not location:
            flash("Please complete all required fields.")
            return redirect(url_for("submit_complaint"))

        image_file = request.files.get("image")
        image_path = None

        if image_file and image_file.filename:

            if not allowed_file(image_file.filename):
                flash("Invalid image format. Use JPG, PNG or WEBP.")
                return redirect(url_for("submit_complaint"))

            if not image_file.mimetype.startswith("image/"):
                flash("Please upload a valid image.")
                return redirect(url_for("submit_complaint"))

            safe_name = secure_filename(image_file.filename)

            unique_name = f"{uuid.uuid4().hex}_{safe_name}"

            image_file.save(
                os.path.join(app.config["UPLOAD_FOLDER"], unique_name)
            )

            image_path = "uploads/" + unique_name

        tracking_id = "CC-" + uuid.uuid4().hex[:10].upper()

        connection = get_db_connection()

        connection.execute(
            """
            INSERT INTO complaints
            (tracking_id, user_id, category, description, location, image, status)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                tracking_id,
                session["user_id"],
                category,
                description,
                location,
                image_path,
                "Pending"
            )
        )

        connection.commit()
        connection.close()

        flash(f"Complaint submitted successfully! Tracking ID: {tracking_id}")

        return redirect(url_for("user_dashboard"))

    return render_template("submit_complaint.html")


# ADMIN DASHBOARD
@app.route("/admin-dashboard")
def admin_dashboard():

    if not session.get("is_admin"):
        flash("Please login as administrator first.")
        return redirect(url_for("admin_login"))

    connection = get_db_connection()

    total_complaints = connection.execute(
        "SELECT COUNT(*) FROM complaints"
    ).fetchone()[0]

    pending_complaints = connection.execute(
        "SELECT COUNT(*) FROM complaints WHERE status = ?",
        ("Pending",)
    ).fetchone()[0]

    under_review_complaints = connection.execute(
        "SELECT COUNT(*) FROM complaints WHERE status = ?",
        ("Under review",)
    ).fetchone()[0]

    forwarded_complaints = connection.execute(
        "SELECT COUNT(*) FROM complaints WHERE status = ?",
        ("Forwarded",)
    ).fetchone()[0]

    resolved_complaints = connection.execute(
        "SELECT COUNT(*) FROM complaints WHERE status = ?",
        ("Resolved",)
    ).fetchone()[0]

    recent_complaints = connection.execute(
        """
        SELECT tracking_id, category, location, created_at, status
        FROM complaints
        ORDER BY created_at DESC
        LIMIT 5
        """
    ).fetchall()

    connection.close()

    return render_template(
        "admin_dashboard.html",
        total_complaints=total_complaints,
        pending_complaints=pending_complaints,
        under_review_complaints=under_review_complaints,
        forwarded_complaints=forwarded_complaints,
        resolved_complaints=resolved_complaints,
        recent_complaints=recent_complaints
    )

@app.route("/admin-complaints")
def admin_complaints():

    if not session.get("is_admin"):
        flash("Please login as administrator first.")
        return redirect(url_for("admin_login"))

    connection = get_db_connection()

    complaints = connection.execute(
    """
    SELECT
        tracking_id, category, description,
        location, image, status, created_at, verified
    FROM complaints
    ORDER BY created_at DESC
    """
).fetchall()

    connection.close()

    return render_template(
        "admin_complaints.html",
        complaints=complaints
    )


# UPDATE COMPLAINT STATUS
@app.route("/update-status/<tracking_id>", methods=["POST"])
def update_status(tracking_id):

    if not session.get("is_admin"):
        flash("Please login as administrator first.")
        return redirect(url_for("admin_login"))

    new_status = request.form.get("status")

    allowed_statuses = [
        "Pending",
        "Under review",
        "Forwarded",
        "Resolved"
    ]

    if new_status not in allowed_statuses:
        flash("Invalid complaint status.")
        return redirect(url_for("admin_complaints"))

    connection = get_db_connection()

    connection.execute(
        """
        UPDATE complaints
        SET status = ?
        WHERE tracking_id = ?
        """,
        (new_status, tracking_id)
    )

    connection.commit()
    connection.close()

    flash("Complaint status updated successfully!")
    return redirect(url_for("admin_complaints"))

# VERIFY COMPLAINT
@app.route("/verify-complaint/<tracking_id>", methods=["POST"])
def verify_complaint(tracking_id):

    if not session.get("is_admin"):
        flash("Please login as administrator first.")
        return redirect(url_for("admin_login"))

    connection = get_db_connection()

    connection.execute(
        """
        UPDATE complaints
        SET verified = 1
        WHERE tracking_id = ?
        """,
        (tracking_id,)
    )

    connection.commit()
    connection.close()

    flash("Complaint verified successfully!")
    return redirect(url_for("admin_complaints"))


# ADMIN LOGIN
@app.route("/admin-login", methods=["GET", "POST"])
def admin_login():

    if request.method == "POST":

        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if (
            email == ADMIN_EMAIL
            and password == ADMIN_PASSWORD
        ):
            session["is_admin"] = True

            flash("Admin login successful!")
            return redirect(url_for("admin_dashboard"))

        flash("Invalid admin email or password.")
        return redirect(url_for("admin_login"))

    return render_template("admin_login.html")

# USER LOGOUT
@app.route("/logout")
def logout():

    session.clear()

    flash("You have been logged out successfully.")
    return redirect(url_for("home"))


if __name__ == "__main__":
    initialize_database()
    app.run(debug=True)
