
from getpass import getpass

from sqlalchemy import select

from app.core.security import hash_password
from app.db.models import Role, User
from app.db.postgres import SessionLocal


def create_admin():
    email = input("Admin email: ").strip().lower()
    password = getpass("Admin password: ")

    if len(password) < 12:
        raise ValueError("Admin password must be at least 12 characters.")

    with SessionLocal() as db:
        existing = db.scalar(
            select(User).where(User.email == email)
        )

        if existing:
            raise ValueError("This email already exists.")

        admin_role = db.scalar(
            select(Role).where(Role.name == "admin")
        )

        if not admin_role:
            raise ValueError("Admin role not found. Run seed_rbac first.")

        admin = User(
            email=email,
            hashed_password=hash_password(password),
            department="management",
            roles=[admin_role],
        )

        db.add(admin)
        db.commit()

        print("Admin user created successfully.")


if __name__ == "__main__":
    create_admin()
