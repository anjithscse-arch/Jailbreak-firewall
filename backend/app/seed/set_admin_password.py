"""CLI helper to securely rotate the administrator password."""

import getpass
import sys

from sqlalchemy.orm import Session

from app.config import settings
from app.core.security import hash_password
from app.core.startup_checks import validate_admin_password_bytes
from app.database import SessionLocal
from app.models.user import User


def set_admin_password(db: Session, username: str, new_password: str) -> None:
    """Validate and update the password hash for the specified administrator user."""
    pw_error = validate_admin_password_bytes(new_password)
    if pw_error:
        raise ValueError(pw_error)

    user = db.query(User).filter(User.username == username).first()
    if user is None:
        raise LookupError(f"Administrator account '{username}' not found.")

    user.password_hash = hash_password(new_password)
    db.commit()


def main() -> int:
    pw1 = getpass.getpass("New admin password (12-72 UTF-8 bytes): ")
    pw2 = getpass.getpass("Confirm new admin password: ")
    if pw1 != pw2:
        print("Passwords do not match.", file=sys.stderr)
        return 1

    pw_error = validate_admin_password_bytes(pw1)
    if pw_error:
        print(pw_error, file=sys.stderr)
        return 1

    db: Session = SessionLocal()
    try:
        set_admin_password(db, settings.ADMIN_USERNAME, pw1)
    finally:
        db.close()

    print("password updated")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
