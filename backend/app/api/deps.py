from contextvars import ContextVar
from dataclasses import dataclass
import secrets
import uuid

from fastapi import Depends, HTTPException, Query, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.security import decode_access_token, hash_password
from app.core.sso_verifier import is_rs256_token, verify_rs256_token
from app.db.session import get_db
from app.models.master import Department, Site
from app.models.rbac import Permission, Role, RolePermission, User, UserRole

bearer_scheme = HTTPBearer(auto_error=False)
_sso_perms_ctx: ContextVar[set[str]] = ContextVar("sso_perms_ctx", default=set())


@dataclass
class PaginationParams:
    page: int = 1
    page_size: int = 15


def get_pagination(
    page: int = Query(1, ge=1),
    page_size: int = Query(15, ge=1, le=200),
) -> PaginationParams:
    return PaginationParams(page=page, page_size=page_size)


def get_user_permission_codes(db: Session, user_id: uuid.UUID) -> set[str]:
    stmt = (
        select(Permission.code)
        .join(RolePermission, RolePermission.permission_id == Permission.id)
        .join(Role, Role.id == RolePermission.role_id)
        .join(UserRole, UserRole.role_id == Role.id)
        .where(UserRole.user_id == user_id, Role.is_active.is_(True))
    )
    return set(db.scalars(stmt).all()) | set(_sso_perms_ctx.get())


def _resolve_or_jit_sso_user(db: Session, claims: dict) -> User:
    email = (claims.get("email") or "").strip().lower()
    emp_code = (claims.get("employee_code") or "").strip().upper()
    if not email and not emp_code:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="SSO token missing user identity")

    conds = []
    if email:
        conds.append(User.email == email)
    if emp_code:
        conds.append(User.employee_code == emp_code)
    user = db.scalar(select(User).where(or_(*conds)))
    if user:
        return user

    site_obj = db.scalar(select(Site).where(Site.code == claims.get("site_code"))) if claims.get("site_code") else None
    dept_obj = (
        db.scalar(select(Department).where(Department.code == claims.get("department_code")))
        if claims.get("department_code")
        else None
    )
    user = User(
        employee_code=emp_code or f"SSO-{uuid.uuid4().hex[:6].upper()}",
        full_name=claims.get("full_name") or email or "SSO User",
        email=email or f"{emp_code.lower()}@mining.co.id",
        password_hash=hash_password(secrets.token_urlsafe(24)),
        site_id=site_obj.id if site_obj else None,
        department_id=dept_obj.id if dept_obj else None,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    _sso_perms_ctx.set(set())
    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )
    raw = credentials.credentials
    if is_rs256_token(raw):
        try:
            claims = verify_rs256_token(raw)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired SSO access token",
            )
        user = _resolve_or_jit_sso_user(db, claims)
        if not user.is_active:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User is inactive")
        user._sso_permissions = set(claims.get("permissions") or [])
        return user

    try:
        payload = decode_access_token(raw)
        user_id = uuid.UUID(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token",
        )

    user = db.get(User, user_id)
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or inactive",
        )
    return user


def require_permission(permission_code: str):
    """Dynamic permission-based authorization guard (zero hardcoded roles)."""

    def _checker(
        current_user: User = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> User:
        perms = get_user_permission_codes(db, current_user.id) | getattr(current_user, "_sso_permissions", set())
        if permission_code not in perms and "*" not in perms:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Missing required permission: {permission_code}",
            )
        return current_user

    return _checker
