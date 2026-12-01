from fastapi import APIRouter, Depends, HTTPException
from app.core.permission import require_roles
from app.db.models import Role, User
from sqlalchemy.orm import Session
from app.db.postgres import get_db

router = APIRouter(
    prefix="/api/v1/admin",
    tags=["Admin"],
)


@router.get("/dashboard")
def admin_dashboard(
    current_user: User = Depends(require_roles("admin")),
):
    return {
        "message": "Admin access granted",
        "email": current_user.email,
    }
    

@router.put("/users/{user_id}/role")
def change_user_role(
    user_id: int,
    role_name: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("admin")),
):
    # 1. Find target user
    user = db.query(User).filter(User.id == user_id).first()

    if not user:
        raise HTTPException(
            status_code=404,
            detail="User not found",
        )

    # 2. Find requested role
    role = db.query(Role).filter(
        Role.name == role_name.lower()
    ).first()

    if not role:
        raise HTTPException(
            status_code=404,
            detail="Role not found",
        )
        
    # Prevent an admin from removing their own admin role
    if user.id == current_user.id and role.name != "admin":
        raise HTTPException(
            status_code=403,
            detail="You cannot remove your own admin role.",
        )

    # Prevent removing the last administrator
    if "admin" in [r.name for r in user.roles] and role.name != "admin":
        admin_count = (
            db.query(User)
            .join(User.roles)
            .filter(Role.name == "admin")
            .count()
        )

        if admin_count <= 1:
            raise HTTPException(
                status_code=400,
                detail="Cannot remove the last administrator.",
            )

    # 3. Replace the user's existing roles with the new role
    user.roles = [role]

    # 4. Save changes
    db.commit()
    db.refresh(user)

    return {
        "message": "User role updated successfully",
        "user_id": user.id,
        "email": user.email,
        "roles": [r.name for r in user.roles],
    }
