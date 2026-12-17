"""Create an administrator account interactively.

Usage:  python -m scripts.create_admin
"""
import getpass

from pydantic import ValidationError

from app.db.database import SessionLocal
from app.schemas.user import UserCreate
from app.services import user_service


def main() -> None:
    name = input("Full name: ").strip()
    email = input("Email: ").strip()
    password = getpass.getpass("Password (min 8, upper+lower+digit): ")
    try:
        data = UserCreate(full_name=name, email=email, password=password, role="admin")
    except ValidationError as exc:
        print("[FAIL]", "; ".join(e["msg"] for e in exc.errors()))
        return
    with SessionLocal() as db:
        user = user_service.create_user(db, data)
        print(f"[OK] Admin '{user.email}' created (id {user.user_id}).")


if __name__ == "__main__":
    main()
