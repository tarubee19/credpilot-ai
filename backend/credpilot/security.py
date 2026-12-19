"""Password hashing, tokens and audit records."""
import base64
import hashlib
import hmac
import os
import time

import jwt

from .config import get_settings
from .models import AuditEvent

ROLES = {"viewer": 0, "analyst": 1, "admin": 2}


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)
    return f"scrypt${base64.b64encode(salt).decode()}${base64.b64encode(digest).decode()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, salt, digest = stored.split("$")
        got = hashlib.scrypt(password.encode(), salt=base64.b64decode(salt), n=2**14, r=8, p=1)
        return hmac.compare_digest(got, base64.b64decode(digest))
    except (ValueError, TypeError):
        return False


def issue_token(user_id: int, version: int = 0) -> str:
    s = get_settings()
    claims = {"sub": str(user_id), "ver": version, "exp": int(time.time()) + s.jwt_ttl_minutes * 60}
    return jwt.encode(claims, s.secret, algorithm="HS256")


def read_token(token: str) -> tuple[int, int]:
    """(user id, token version). A version older than the account's means the session was ended."""
    claims = jwt.decode(token, get_settings().secret, algorithms=["HS256"], options={"require": ["exp", "sub"]})
    return int(claims["sub"]), int(claims.get("ver", 0))


def audit(db, org_id: int, user_id: int | None, action: str, **detail) -> None:
    db.add(AuditEvent(org_id=org_id, user_id=user_id, action=action, detail=detail))
