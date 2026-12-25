"""Password verification and user-scoped workspace identifiers."""
import hashlib
import hmac
import json
import os
import re
import secrets
from codeforge.config import TutorError


def hash_password(password):
    if len(password) < 12:
        raise TutorError("Use a password with at least 12 characters.")
    salt = secrets.token_hex(16)
    digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1).hex()
    return f"scrypt${salt}${digest}"


def verify_password(password, encoded):
    try:
        algorithm, salt, expected = encoded.split("$")
        if algorithm != "scrypt" or len(password) > 1024:
            return False
        actual = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1).hex()
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError):
        return False


def configured_users():
    try:
        users = json.loads(os.getenv("CODEFORGE_USERS", "{}"))
        if not isinstance(users, dict) or not users:
            raise ValueError()
        for name, value in users.items():
            if not re.fullmatch(r"[a-zA-Z0-9_.-]{1,64}", name) or not isinstance(value, str) or not re.fullmatch(r"scrypt\$[a-f0-9]{32}\$[a-f0-9]{128}", value):
                raise ValueError()
        return users
    except (ValueError, TypeError):
        raise TutorError("Configure CODEFORGE_USERS with username/password hashes before enabling access.") from None


def workspace_id(username, session):
    return hashlib.sha256(json.dumps([username, session], separators=(",", ":")).encode()).hexdigest()
