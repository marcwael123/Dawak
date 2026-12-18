import re

from flask import Blueprint, current_app, flash, redirect, render_template, request, url_for
from psycopg import Error
from werkzeug.exceptions import ServiceUnavailable

from shared.areas import normalize_area
from shared.db import get_db, transaction
from shared.security import hash_password, login_required, sign_in, sign_out, verify_password

from . import documents


bp = Blueprint("auth", __name__)


# Keep password verification work similar for unknown emails.
_DUMMY_HASH = hash_password("unused login placeholder")
_HOME = {"patient": "search.index", "pharmacy": "pharmacy.dashboard", "admin": "admin.dashboard"}


@bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        return render_template("auth/login.html")

    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")
    if not email or len(email) > 255 or "\x00" in email or not 1 <= len(password) <= 128:
        return render_template("auth/login.html", error="Enter your email and password."), 400

    try:
        user = get_db().execute(
            """SELECT u.id, u.role, u.password_hash, p.status
               FROM users u LEFT JOIN pharmacies p ON p.user_id = u.id
               WHERE lower(u.email) = %s""",
            (email,),
        ).fetchone()
    except Error:
        raise ServiceUnavailable("Sign-in is temporarily unavailable. Please try again.") from None

    password_hash = user["password_hash"] if user else _DUMMY_HASH
    if not verify_password(password_hash, password) or not user:
        return render_template("auth/login.html", error="Incorrect email or password."), 401

    if user["role"] == "pharmacy" and user["status"] != "approved":
        messages = {
            "pending": "Your pharmacy is awaiting admin approval.",
            "rejected": "Your pharmacy application was rejected. Contact an administrator.",
            "suspended": "Your pharmacy account is suspended. Contact an administrator.",
        }
        error = messages.get(user["status"], "Pharmacy profile unavailable. Contact an administrator.")
        return render_template("auth/login.html", error=error), 403

    sign_in(user["id"])
    return redirect(url_for(_HOME[user["role"]]), code=303)


@bp.post("/logout")
@login_required
def logout():
    sign_out()
    return redirect(url_for("auth.login"), code=303)


@bp.route("/register/patient", methods=["GET", "POST"])
def register_patient():
    return _register("patient")


@bp.url_value_preprocessor
def limit_auth_request(endpoint, values):
    # Bound multipart input before the CSRF hook parses request.form.
    if endpoint == "auth.register_pharmacy":
        request.max_content_length = documents.MAX_BYTES + 128 * 1024
    elif request.method == "POST":
        request.max_content_length = 64 * 1024


@bp.route("/register/pharmacy", methods=["GET", "POST"])
def register_pharmacy():
    return _register("pharmacy")


def _valid_phone(phone):
    digits = re.sub(r"[ ()-]", "", phone)
    return len(phone) <= 20 and re.fullmatch(r"\+?[0-9]{7,15}", digits)


def _register(role):
    template = f"auth/register_{role}.html"
    require_document = role == "pharmacy" and documents.required()
    if require_document and not documents.available():
        return render_template(template, storage_unavailable=True), 503

    def form(errors=None):
        return render_template(template, errors=errors, require_document=require_document)

    if request.method == "GET":
        return form()

    name = request.form.get("full_name", "").strip()
    email = request.form.get("email", "").strip().lower()
    phone = request.form.get("phone", "").strip()
    password = request.form.get("password", "")
    errors = {}

    if not name or len(name) > 150 or "\x00" in name:
        errors["full_name"] = "Enter your name (up to 150 characters)."
    if len(email) > 255 or not re.fullmatch(r"[^\s@\x00]+@[^\s@.\x00]+(?:\.[^\s@.\x00]+)+", email):
        errors["email"] = "Enter a valid email address."
    if not _valid_phone(phone):
        errors["phone"] = "Enter 7 to 15 digits, with an optional leading +."
    if not 12 <= len(password) <= 128 or not password.strip():
        errors["password"] = "Use 12 to 128 characters."
    if password != request.form.get("confirm_password"):
        errors["confirm_password"] = "Passwords do not match."

    if request.files and not require_document:
        return form({"files": "This registration form does not accept attachments."}), 400
    document = documents.read_document(errors) if require_document else None
    if role == "pharmacy":
        pharmacy_name = request.form.get("pharmacy_name", "").strip()
        address = request.form.get("address", "").strip()
        area = normalize_area(request.form.get("area", ""))
        pharmacy_phone = request.form.get("pharmacy_phone", "").strip()
        for key, value, limit in [
            ("pharmacy_name", pharmacy_name, 150),
            ("address", address, 500),
            ("area", area, 100),
        ]:
            if not value or len(value) > limit or "\x00" in value:
                errors[key] = f"Enter a value up to {limit} characters."
        if not _valid_phone(pharmacy_phone):
            errors["pharmacy_phone"] = "Enter a valid pharmacy phone number."

    if errors:
        return form(errors), 400

    password_hash = hash_password(password)
    uploaded = None
    committing = False
    try:
        with transaction() as db:
            user = db.execute(
                """INSERT INTO users (full_name, email, phone, password_hash, role)
                   VALUES (%s, %s, %s, %s, %s)
                   ON CONFLICT (lower(email)) DO NOTHING RETURNING id""",
                (name, email, phone, password_hash, role),
            ).fetchone()
            if user is None:
                errors["email"] = "This email is already registered."
                return form(errors), 409

            if role == "pharmacy":
                pharmacy = db.execute(
                    """INSERT INTO pharmacies (user_id, name, address, area, phone, status)
                       VALUES (%s, %s, %s, %s, %s, 'pending') RETURNING id""",
                    (user["id"], pharmacy_name, address, area, pharmacy_phone),
                ).fetchone()
                if document:
                    uploaded = documents.upload(document, db)
                    db.execute(
                        """INSERT INTO pharmacy_documents
                           (pharmacy_id, document_type, s3_object_key, s3_version_id)
                           VALUES (%s, 'verification', %s, %s)""",
                        (pharmacy["id"], *uploaded),
                    )
            committing = True
    except Error as exc:
        if uploaded:
            if committing and (not exc.sqlstate or exc.sqlstate.startswith("08")):
                # A lost commit response can mean PostgreSQL kept the reference.
                current_app.logger.error("Reconcile verification commit key=%s version=%s", *uploaded)
            else:
                documents.undo_upload(*uploaded)
        raise ServiceUnavailable("Registration is temporarily unavailable. Please try again.") from None

    if role == "pharmacy":
        flash("Your pharmacy registration is pending admin approval.", "success")
    else:
        flash("Your patient account has been created.", "success")
    return redirect(url_for("auth.login"), code=303)
