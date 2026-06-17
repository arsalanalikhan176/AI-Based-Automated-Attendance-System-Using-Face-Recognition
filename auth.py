"""
User accounts, password handling and role-based access control (database-backed).

Two roles exist:
  - "admin"   : full access (manage students, view everyone's records, reports, CSV, kiosk)
  - "student" : can only see their own attendance, status and reports

Accounts live in the `users` table (see db.py). Passwords are stored as salted
hashes (never in plain text) using Werkzeug's helpers.
"""

from functools import wraps

from flask import session, redirect, url_for, flash, request, jsonify
from werkzeug.security import generate_password_hash, check_password_hash

import db

# Default administrator created automatically on first run.
DEFAULT_ADMIN = {"username": "admin", "password": "admin123"}
# Default password for accounts auto-seeded from the face dataset.
DEFAULT_STUDENT_PASSWORD = "student123"


def load_users():
    """Return { username: {password, role, name} } for compatibility helpers."""
    with db.session() as s:
        return {
            u.username: {"password": u.password, "role": u.role, "name": u.name}
            for u in s.query(db.User).all()
        }


def create_user(username, password, role, name, email=None, phone=None, must_change=0):
    """Create or overwrite a user. Returns nothing meaningful (raises on DB error)."""
    uname = username.lower()
    with db.session() as s:
        rec = s.get(db.User, uname)
        if rec:
            rec.password = generate_password_hash(password)
            rec.role = role
            rec.name = name
            rec.email = email
            rec.phone = phone
            rec.must_change = must_change
        else:
            s.add(db.User(username=uname, password=generate_password_hash(password),
                          role=role, name=name, email=email, phone=phone,
                          must_change=must_change))
        s.commit()


def user_exists(username):
    with db.session() as s:
        return s.get(db.User, username.lower()) is not None


def delete_user(username):
    """Remove a user account. Returns True if it existed."""
    with db.session() as s:
        rec = s.get(db.User, username.lower())
        if not rec:
            return False
        s.delete(rec)
        s.commit()
        return True


def set_password(username, password, clear_must_change=True):
    """Reset a user's password (and clear the force-change flag). True if existed."""
    with db.session() as s:
        rec = s.get(db.User, username.lower())
        if not rec:
            return False
        rec.password = generate_password_hash(password)
        if clear_must_change:
            rec.must_change = 0
        s.commit()
        return True


def verify_user(username, password):
    """Return account fields if credentials are valid, else None."""
    with db.session() as s:
        rec = s.get(db.User, username.lower())
        if rec and check_password_hash(rec.password, password):
            return {"role": rec.role, "name": rec.name,
                    "must_change": int(rec.must_change or 0)}
    return None


def set_must_change(username, value):
    """Set/clear the force-password-change flag. True if the user existed."""
    with db.session() as s:
        rec = s.get(db.User, username.lower())
        if not rec:
            return False
        rec.must_change = 1 if value else 0
        s.commit()
        return True


def get_profile(username):
    """Return the profile dict for a user, or None."""
    with db.session() as s:
        rec = s.get(db.User, username.lower())
        if not rec:
            return None
        return {"username": rec.username, "name": rec.name, "role": rec.role,
                "email": rec.email or "", "phone": rec.phone or "",
                "must_change": int(rec.must_change or 0)}


def update_profile(username, email, phone):
    """Update the editable profile fields (email, phone). True if user existed."""
    with db.session() as s:
        rec = s.get(db.User, username.lower())
        if not rec:
            return False
        rec.email = email
        rec.phone = phone
        s.commit()
        return True


def list_students():
    """Return [{username, name}] for every student account, sorted by name."""
    with db.session() as s:
        rows = s.query(db.User).filter(db.User.role == "student").all()
    return sorted(({"username": r.username, "name": r.name} for r in rows),
                  key=lambda x: x["name"].lower())


def ensure_seed_accounts(student_names):
    """Ensure the default admin and one account per enrolled face exist."""
    with db.session() as s:
        if not s.get(db.User, DEFAULT_ADMIN["username"]):
            s.add(db.User(
                username=DEFAULT_ADMIN["username"],
                password=generate_password_hash(DEFAULT_ADMIN["password"]),
                role="admin", name="Administrator"))
        for name in student_names:
            uname = name.lower()
            if not s.get(db.User, uname):
                s.add(db.User(
                    username=uname,
                    password=generate_password_hash(DEFAULT_STUDENT_PASSWORD),
                    role="student", name=name, must_change=1))
        s.commit()


# --------------------------------------------------------------------------- #
# Decorators
# --------------------------------------------------------------------------- #
def _wants_json():
    return request.path.startswith("/api/") or \
        request.accept_mimetypes.best == "application/json"


def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if "username" not in session:
            if _wants_json():
                return jsonify({"error": "Authentication required"}), 401
            return redirect(url_for("login", next=request.path))
        return view(*args, **kwargs)
    return wrapper


def role_required(*roles):
    def decorator(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            if "username" not in session:
                if _wants_json():
                    return jsonify({"error": "Authentication required"}), 401
                return redirect(url_for("login", next=request.path))
            if session.get("role") not in roles:
                if _wants_json():
                    return jsonify({"error": "Forbidden"}), 403
                flash("You do not have access to that page.", "error")
                return redirect(url_for("dashboard"))
            return view(*args, **kwargs)
        return wrapper
    return decorator
