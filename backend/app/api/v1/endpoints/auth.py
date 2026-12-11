from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_user_permission_codes
from app.core.security import (
    create_access_token,
    generate_refresh_token,
    hash_refresh_token,
    verify_password,
)
from app.db.session import get_db
from app.models.master import Department, MasterStorage, Site
from app.models.rbac import RefreshToken, Role, User, UserRole
from app.schemas.auth import (
    LoginRequest,
    RefreshRequest,
    RoleBrief,
    TokenResponse,
    UserMeResponse,
    UserOut,
)
from app.schemas.common import MessageResponse

router = APIRouter(prefix="/auth", tags=["Auth"])


def serialize_user(db: Session, user: User) -> UserOut:
    role_rows = db.scalars(
        select(Role).join(UserRole, UserRole.role_id == Role.id).where(UserRole.user_id == user.id)
    ).all()
    site = db.get(Site, user.site_id) if user.site_id else None
    dept = db.get(Department, user.department_id) if user.department_id else None
    assigned_storage = db.get(MasterStorage, user.assigned_storage_id) if user.assigned_storage_id else None

    return UserOut(
        id=user.id,
        employee_code=user.employee_code,
        full_name=user.full_name,
        email=user.email,
        phone=user.phone,
        site_id=user.site_id,
        site_name=site.name if site else None,
        department_id=user.department_id,
        department_name=dept.name if dept else None,
        assigned_storage_id=user.assigned_storage_id,
        assigned_storage_name=(
            f"{assigned_storage.storage_code} — {assigned_storage.name}" if assigned_storage else None
        ),
        is_active=user.is_active,
        roles=[RoleBrief(id=r.id, code=r.code, name=r.name) for r in role_rows],
    )


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == payload.email.lower()))
    if not user or not user.is_active or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    access_token = create_access_token(str(user.id))
    raw_refresh, refresh_hash, expires_at = generate_refresh_token()

    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=refresh_hash,
            expires_at=expires_at,
            user_agent=request.headers.get("user-agent"),
        )
    )
    db.commit()
    return TokenResponse(access_token=access_token, refresh_token=raw_refresh)


@router.post("/refresh", response_model=TokenResponse)
def refresh_tokens(payload: RefreshRequest, request: Request, db: Session = Depends(get_db)):
    token_hash = hash_refresh_token(payload.refresh_token)
    stored = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == token_hash))
    now = datetime.now(timezone.utc)

    expires_at = (
        stored.expires_at.replace(tzinfo=timezone.utc)
        if stored and stored.expires_at.tzinfo is None
        else (stored.expires_at if stored else None)
    )

    if not stored or stored.revoked_at is not None or (expires_at is not None and expires_at <= now):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token",
        )

    user = db.get(User, stored.user_id)
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User inactive")

    stored.revoked_at = now
    access_token = create_access_token(str(user.id))
    raw_refresh, new_hash, expires_at = generate_refresh_token()
    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=new_hash,
            expires_at=expires_at,
            user_agent=request.headers.get("user-agent"),
        )
    )
    db.commit()
    return TokenResponse(access_token=access_token, refresh_token=raw_refresh)


@router.post("/logout", response_model=MessageResponse)
def logout(payload: RefreshRequest, db: Session = Depends(get_db)):
    token_hash = hash_refresh_token(payload.refresh_token)
    stored = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == token_hash))
    if stored and stored.revoked_at is None:
        stored.revoked_at = datetime.now(timezone.utc)
        db.commit()
    return MessageResponse(message="Logged out successfully")


@router.get("/me", response_model=UserMeResponse)
def get_me(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    base = serialize_user(db, current_user)
    perms = sorted(get_user_permission_codes(db, current_user.id) | getattr(current_user, "_sso_permissions", set()))
    return UserMeResponse(**base.model_dump(), permissions=perms)
