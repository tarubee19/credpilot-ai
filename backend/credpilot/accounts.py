"""User accounts: creation, password rules, lockout. Accounts are created by administrators only."""
import re
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .models import User, now
from .security import ROLES, hash_password, verify_password

MIN_PASSWORD = 12
MAX_FAILURES = 5
LOCKOUT = timedelta(minutes=15)
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_DUMMY_HASH = hash_password("no-such-account-placeholder")


class AccountError(ValueError):
    pass


def check_password(password: str, email: str) -> None:
    if len(password) < MIN_PASSWORD:
        raise AccountError(f"password must be at least {MIN_PASSWORD} characters")
    if password.lower() in (email.lower(), email.split("@")[0].lower()) or len(set(password)) < 5:
        raise AccountError("password is too easy to guess")


def create_user(db: Session, org_id: int, email: str, password: str, role: str) -> User:
    email = email.lower().strip()
    if not _EMAIL.match(email) or len(email) > 200:
        raise AccountError("not a valid email address")
    if role not in ROLES:
        raise AccountError("unknown role")
    check_password(password, email)
    if db.scalar(select(func.count()).select_from(User).where(User.email == email)):
        raise AccountError("that email address is not available")
    user = User(org_id=org_id, email=email, password_hash=hash_password(password), role=role, active=True)
    db.add(user)
    db.flush()
    return user


def set_password(user: User, password: str) -> None:
    check_password(password, user.email)
    user.password_hash = hash_password(password)
    user.token_version += 1  # every existing session ends
    user.failed_logins, user.locked_until = 0, None


def authenticate(db: Session, email: str, password: str) -> tuple[User | None, User | None]:
    """(signed-in user, account the attempt was for). The caller reports one message for every failure."""
    user = db.scalar(select(User).where(User.email == email.lower().strip()))
    if user is None:
        verify_password(password, _DUMMY_HASH)  # similar timing whether or not the account exists
        return None, None
    locked = user.locked_until is not None and user.locked_until > now()
    valid = verify_password(password, user.password_hash)
    if locked or not user.active:
        return None, user
    if not valid:
        user.failed_logins += 1
        if user.failed_logins >= MAX_FAILURES:
            user.failed_logins, user.locked_until = 0, now() + LOCKOUT
        return None, user
    user.failed_logins, user.locked_until = 0, None
    return user, user
