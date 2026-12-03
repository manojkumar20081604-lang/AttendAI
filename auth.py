"""
Authentication Module for AttendAI
Simple session-based authentication
"""

import secrets
import hashlib
import hmac
import time
from functools import wraps
from flask import session, request, jsonify
import config
import database
from logger import get_logger

logger = get_logger()

_PBKDF2_ITERATIONS = 260000

# Default users (in production, use database or environment variables)
_DEFAULT_USERS = {
    "admin": {
        "password_hash": hashlib.sha256("admin123".encode()).hexdigest(),
        "role": "admin",
        "name": "Administrator",
    },
    "viewer": {
        "password_hash": hashlib.sha256("viewer123".encode()).hexdigest(),
        "role": "viewer",
        "name": "Viewer Account",
    },
}


# Load users from database settings if configured
def _get_users():
    """Get users from database or defaults."""
    users = dict(_DEFAULT_USERS)

    # Check if custom admin is set (only if not empty/default)
    try:
        custom_admin = database.get_setting("admin_user")
        custom_pass = database.get_setting("admin_password")
    except Exception as e:
        logger.warning(f"Could not load custom admin credentials: {e}")
        return users

    # Only override if both are set and not default-like values
    if custom_admin and custom_pass and len(custom_pass) >= 6:
        if custom_pass.startswith("pbkdf2_sha256$"):
            password_hash = custom_pass
        elif len(custom_pass) == 64 and all(
            ch in "0123456789abcdef" for ch in custom_pass.lower()
        ):
            password_hash = custom_pass  # legacy unsalted SHA256
        else:
            # Migrate plaintext password to a salted hash
            password_hash = _hash_password_secure(custom_pass)
            database.set_setting("admin_password", password_hash)
        users["admin"] = {
            "password_hash": password_hash,
            "role": "admin",
            "name": "Administrator",
        }

    return users


def _hash_password(password):
    """Legacy SHA256 hash (kept for default users and migration)."""
    return hashlib.sha256(password.encode()).hexdigest()


def _hash_password_secure(password, salt=None, iterations=_PBKDF2_ITERATIONS):
    """Hash password with salted PBKDF2-HMAC-SHA256."""
    if salt is None:
        salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode(), bytes.fromhex(salt), iterations
    )
    return f"pbkdf2_sha256${iterations}${salt}${digest.hex()}"


def login_required(f):
    """Decorator to require authentication."""

    @wraps(f)
    def decorated(*args, **kwargs):
        if not is_authenticated():
            if request.is_json:
                return (
                    jsonify(
                        {"error": "Authentication required", "code": "AUTH_REQUIRED"}
                    ),
                    401,
                )
            return jsonify({"error": "Please login first"}), 401
        return f(*args, **kwargs)

    return decorated


def admin_required(f):
    """Decorator to require admin role."""

    @wraps(f)
    @login_required
    def decorated(*args, **kwargs):
        if session.get("role") != "admin":
            return (
                jsonify({"error": "Admin access required", "code": "ADMIN_REQUIRED"}),
                403,
            )
        return f(*args, **kwargs)

    return decorated


def generate_session_token():
    """Generate a secure session token."""
    return secrets.token_hex(32)


def verify_password(password, password_hash):
    """Verify password against a PBKDF2 or legacy SHA256 hash."""
    if password_hash.startswith("pbkdf2_sha256$"):
        try:
            _, iterations, salt, digest = password_hash.split("$", 3)
            computed = hashlib.pbkdf2_hmac(
                "sha256", password.encode(), bytes.fromhex(salt), int(iterations)
            )
            return hmac.compare_digest(computed.hex(), digest)
        except (ValueError, TypeError):
            return False
    return hmac.compare_digest(_hash_password(password), password_hash)


def authenticate(username, password):
    """Authenticate user. Returns user dict or None."""
    users = _get_users()

    user = users.get(username)
    if not user:
        return None

    if verify_password(password, user["password_hash"]):
        return {"username": username, "role": user["role"], "name": user["name"]}

    return None


def change_password(username, old_password, new_password):
    """Change user password. Returns True on success."""
    users = _get_users()

    user = users.get(username)
    if not user:
        return False

    if not verify_password(old_password, user["password_hash"]):
        return False

    # Save to database
    if username == "admin":
        database.set_setting("admin_user", username)
        database.set_setting("admin_password", _hash_password_secure(new_password))
        logger.info(f"Password changed for user: {username}")
        return True

    return False


def is_authenticated():
    """Check if current session is authenticated and not expired."""
    if "user" not in session:
        return False

    login_time = session.get("login_time", 0)
    timeout = config.AUTH_CONFIG.get("session_timeout", 3600)
    if login_time and time.time() - login_time > timeout:
        session.clear()
        return False

    return True


def get_current_user():
    """Get current authenticated user."""
    if "user" not in session:
        return None
    return {
        "username": session.get("user"),
        "role": session.get("role"),
        "name": session.get("name"),
    }


if __name__ == "__main__":
    # Test authentication
    result = authenticate("admin", "admin123")
    print(f"Login test: {result}")
