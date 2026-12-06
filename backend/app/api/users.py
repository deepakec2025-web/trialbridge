from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user, require_permission
from app.db.database import get_db
from app.models.auth import User
from app.schemas.auth_schema import AuthenticatedUser, RoleUpdate, StatusUpdate
from app.security.permissions import Permission
from app.services.audit_service import audit_event
from app.services.auth_service import revoke_user_sessions


router = APIRouter(
    prefix="/api/users",
    tags=["user-management"],
    dependencies=[Depends(require_permission(Permission.USER_MANAGE))],
)


def _last_admin(db: Session, user: User, next_role: str) -> bool:
    if user.role != "ADMIN" or next_role == "ADMIN":
        return False
    return (
        db.query(User.id)
        .filter(
            User.role == "ADMIN",
            User.account_status == "ACTIVE",
            User.id != user.id,
        )
        .first()
        is None
    )


@router.get("", response_model=list[AuthenticatedUser])
def list_users(db: Session = Depends(get_db)) -> list[User]:
    return db.query(User).order_by(User.created_at.asc()).all()


@router.get("/{user_id}", response_model=AuthenticatedUser)
def get_user(user_id: int, db: Session = Depends(get_db)) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User was not found.")
    return user


@router.patch("/{user_id}/role", response_model=AuthenticatedUser)
def update_role(
    user_id: int,
    update: RoleUpdate,
    request: Request,
    actor: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User was not found.")
    if user.id == actor.id:
        raise HTTPException(status_code=403, detail="You cannot change your own role.")
    if _last_admin(db, user, update.role):
        raise HTTPException(
            status_code=409, detail="The last active administrator cannot be removed."
        )
    previous = user.role
    user.role = update.role
    user.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(user)
    audit_event(
        db,
        action="user.role_change",
        outcome="SUCCESS",
        actor_user_id=actor.id,
        resource_type="USER",
        resource_id=user.id,
        correlation_id=getattr(request.state, "correlation_id", None),
        metadata={"previous_role": previous, "new_role": user.role},
    )
    return user


@router.patch("/{user_id}/status", response_model=AuthenticatedUser)
def update_status(
    user_id: int,
    update: StatusUpdate,
    request: Request,
    actor: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User was not found.")
    if (
        user.role == "ADMIN"
        and user.account_status == "ACTIVE"
        and update.account_status != "ACTIVE"
        and db.query(User.id)
        .filter(
            User.id != user.id,
            User.role == "ADMIN",
            User.account_status == "ACTIVE",
        )
        .first()
        is None
    ):
        raise HTTPException(
            status_code=409, detail="The last active administrator cannot be disabled."
        )
    if user.id == actor.id and update.account_status != "ACTIVE":
        raise HTTPException(status_code=403, detail="You cannot disable your own account.")
    previous = user.account_status
    user.account_status = update.account_status
    user.updated_at = datetime.now(timezone.utc)
    db.commit()
    if update.account_status in {"SUSPENDED", "DEACTIVATED"}:
        revoke_user_sessions(db, user.id)
    db.refresh(user)
    audit_event(
        db,
        action="user.status_change",
        outcome="SUCCESS",
        actor_user_id=actor.id,
        resource_type="USER",
        resource_id=user.id,
        correlation_id=getattr(request.state, "correlation_id", None),
        metadata={"previous_status": previous, "new_status": user.account_status},
    )
    return user
