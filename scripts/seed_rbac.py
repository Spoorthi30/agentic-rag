
from sqlalchemy import select

from app.db.postgres import SessionLocal
from app.db.models import Role, Permission


ROLE_PERMISSIONS = {
    "admin": [
        "users:manage",
        "roles:manage",
        "documents:upload",
        "documents:read",
        "documents:delete",
    ],
    "manager": [
        "documents:read",
        "documents:upload",
    ],
    "employee": [
        "documents:read",
    ],
}


def seed_rbac():
    with SessionLocal() as db:
        permissions = {}

        all_permission_names = {
            permission_name
            for permission_names in ROLE_PERMISSIONS.values()
            for permission_name in permission_names
        }

        for name in all_permission_names:
            permission = db.scalar(
                select(Permission).where(Permission.name == name)
            )

            if not permission:
                permission = Permission(name=name)
                db.add(permission)

            permissions[name] = permission

        db.flush()

        for role_name, permission_names in ROLE_PERMISSIONS.items():
            role = db.scalar(
                select(Role).where(Role.name == role_name)
            )

            if not role:
                role = Role(name=role_name)
                db.add(role)

            role.permissions = [
                permissions[name] for name in permission_names
            ]

        db.commit()

    print("RBAC roles and permissions initialized.")


if __name__ == "__main__":
    seed_rbac()
