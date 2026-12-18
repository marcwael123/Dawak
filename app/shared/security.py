import secrets
from functools import wraps

from flask import abort, g, request, session
from werkzeug.security import check_password_hash, generate_password_hash

from .db import get_db


def get_current_user():
    """Return the current database user as a dictionary, or None."""
    if "current_user" not in g:
        user_id = session.get("user_id")
        g.current_user = None
        if type(user_id) is int and 0 < user_id <= 2**63 - 1:
            g.current_user = get_db().execute(
                """SELECT u.id, u.full_name, u.email, u.role
                   FROM users u LEFT JOIN pharmacies p ON p.user_id = u.id
                   WHERE u.id = %s AND (u.role <> 'pharmacy' OR p.status = 'approved')""",
                (user_id,),
            ).fetchone()
            if g.current_user is None:
                session.clear()
    return g.current_user


def sign_in(user_id):
    """Start a session after the auth module has verified credentials."""
    session.clear()
    session["user_id"] = user_id
    g.pop("current_user", None)


def sign_out():
    session.clear()
    g.pop("current_user", None)


def login_required(view):
    @wraps(view)
    def protected(*args, **kwargs):
        if get_current_user() is None:
            abort(401)
        return view(*args, **kwargs)

    return protected


def role_required(*roles):
    def decorate(view):
        @login_required
        @wraps(view)
        def protected(*args, **kwargs):
            if get_current_user()["role"] not in roles:
                abort(403)
            return view(*args, **kwargs)

        return protected

    return decorate


def csrf_token():
    if "_csrf_token" not in session:
        session["_csrf_token"] = secrets.token_urlsafe(32)
    return session["_csrf_token"]


def protect_csrf():
    # This private API authenticates every request with a bearer and ignores session cookies.
    if request.blueprint == "mcp_bridge":
        return
    if request.method in {"GET", "HEAD", "OPTIONS"}:
        return
    expected = session.get("_csrf_token")
    supplied = request.form.get("_csrf_token") or request.headers.get("X-CSRF-Token")
    if not expected or not supplied or not secrets.compare_digest(
        expected.encode("utf-8"), supplied.encode("utf-8")
    ):
        abort(400, description="The form security token is missing or invalid. Reload the page and try again.")


def hash_password(password):
    return generate_password_hash(password)


def verify_password(password_hash, password):
    return check_password_hash(password_hash, password)


def init_app(app):
    app.before_request(protect_csrf)
    app.add_template_global(csrf_token)
    app.add_template_global(get_current_user)
