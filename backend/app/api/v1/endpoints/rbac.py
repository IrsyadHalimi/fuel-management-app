from datetime import datetime, timezone
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import delete, or_, select, update
from sqlalchemy.orm import Session

from app.api.deps import PaginationParams, get_current_user, get_pagination, require_permission
from app.api.v1.endpoints.auth import serialize_user
from app.core.security import hash_password
from app.db.session import get_db
from app.models.rbac import Permission, RefreshToken, Role, RolePermission, User, UserRole
from app.schemas.auth import UserOut
from app.schemas.common import PaginatedResponse
from app.schemas.rbac import (
    PermissionOut,
    RoleCreate,
    RoleOut,
    RolePermissionsUpdate,
    RoleUpdate,
    UserCreate,
    UserRolesAssign,
    UserUpdate,
)
from app.services.pagination import paginate_select

router = APIRouter(tags=["RBAC & Users"])


def _serialize_role(db: Session, role: Role) -> RoleOut:
    perms = db.scalars(
        select(Permission)
        .join(RolePermission, RolePermission.permission_id == Permission.id)
        .where(RolePermission.role_id == role.id)
        .order_by(Permission.module, Permission.code)
    ).all()
    return RoleOut(
        id=role.id,
        code=role.code,
        name=role.name,
        description=role.description,
        is_system=role.is_system,
        is_active=role.is_active,
        permissions=[PermissionOut.model_validate(p) for p in perms],
    )


@router.get("/permissions", response_model=list[PermissionOut])
def list_permissions(
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = db.scalars(select(Permission).order_by(Permission.module, Permission.code)).all()
    return [PermissionOut.model_validate(r) for r in rows]


@router.get("/roles", response_model=PaginatedResponse[RoleOut])
def list_roles(
    search: str | None = Query(None),
    pagination: PaginationParams = Depends(get_pagination),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(Role).order_by(Role.name)
    if search:
        like = f"%{search.strip()}%"
        stmt = stmt.where(or_(Role.code.ilike(like), Role.name.ilike(like)))
    rows, total = paginate_select(db, stmt, pagination.page, pagination.page_size)
    return PaginatedResponse.create(
        [_serialize_role(db, r) for r in rows], total, pagination.page, pagination.page_size
    )


@router.post("/roles", response_model=RoleOut, status_code=status.HTTP_201_CREATED)
def create_role(
    payload: RoleCreate,
    _: User = Depends(require_permission("rbac:manage")),
    db: Session = Depends(get_db),
):
    code_up = payload.code.strip().upper()
    if db.scalar(select(Role).where(Role.code == code_up)):
        raise HTTPException(status_code=409, detail="Role code already exists")

    role = Role(code=code_up, name=payload.name.strip(), description=payload.description)
    db.add(role)
    db.flush()

    for pid in set(payload.permission_ids):
        if db.get(Permission, pid):
            db.add(RolePermission(role_id=role.id, permission_id=pid))
    db.commit()
    db.refresh(role)
    return _serialize_role(db, role)


@router.patch("/roles/{role_id}", response_model=RoleOut)
def update_role(
    role_id: uuid.UUID,
    payload: RoleUpdate,
    _: User = Depends(require_permission("rbac:manage")),
    db: Session = Depends(get_db),
):
    role = db.get(Role, role_id)
    if not role:
        raise HTTPException(status_code=404, detail="Role not found")
    for field, val in payload.model_dump(exclude_unset=True).items():
        setattr(role, field, val)
    db.commit()
    db.refresh(role)
    return _serialize_role(db, role)


@router.put("/roles/{role_id}/permissions", response_model=RoleOut)
def set_role_permissions(
    role_id: uuid.UUID,
    payload: RolePermissionsUpdate,
    _: User = Depends(require_permission("rbac:manage")),
    db: Session = Depends(get_db),
):
    role = db.get(Role, role_id)
    if not role:
        raise HTTPException(status_code=404, detail="Role not found")
    db.execute(delete(RolePermission).where(RolePermission.role_id == role.id))
    for pid in set(payload.permission_ids):
        if db.get(Permission, pid):
            db.add(RolePermission(role_id=role.id, permission_id=pid))
    db.commit()
    db.refresh(role)
    return _serialize_role(db, role)


@router.get("/users", response_model=PaginatedResponse[UserOut])
def list_users(
    search: str | None = Query(None),
    site_id: uuid.UUID | None = Query(None),
    pagination: PaginationParams = Depends(get_pagination),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(User).order_by(User.full_name)
    if search:
        like = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(User.employee_code.ilike(like), User.full_name.ilike(like), User.email.ilike(like))
        )
    if site_id:
        stmt = stmt.where(User.site_id == site_id)
    rows, total = paginate_select(db, stmt, pagination.page, pagination.page_size)
    return PaginatedResponse.create(
        [serialize_user(db, u) for u in rows], total, pagination.page, pagination.page_size
    )


@router.post("/users", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserCreate,
    _: User = Depends(require_permission("rbac:manage")),
    db: Session = Depends(get_db),
):
    if db.scalar(select(User).where(User.email == payload.email.lower())):
        raise HTTPException(status_code=409, detail="Email already registered")
    if db.scalar(select(User).where(User.employee_code == payload.employee_code.strip().upper())):
        raise HTTPException(status_code=409, detail="Employee code already exists")

    user = User(
        employee_code=payload.employee_code.strip().upper(),
        full_name=payload.full_name.strip(),
        email=payload.email.lower(),
        phone=payload.phone,
        password_hash=hash_password(payload.password),
        site_id=payload.site_id,
        department_id=payload.department_id,
        assigned_storage_id=payload.assigned_storage_id,
    )
    db.add(user)
    db.flush()

    for rid in set(payload.role_ids):
        if db.get(Role, rid):
            db.add(UserRole(user_id=user.id, role_id=rid, scope_site_id=payload.site_id))
    db.commit()
    db.refresh(user)
    return serialize_user(db, user)


@router.patch("/users/{user_id}", response_model=UserOut)
def update_user(
    user_id: uuid.UUID,
    payload: UserUpdate,
    _: User = Depends(require_permission("rbac:manage")),
    db: Session = Depends(get_db),
):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    updates = payload.model_dump(exclude_unset=True)

    if "email" in updates and updates["email"] is not None:
        normalized_email = updates["email"].strip().lower()
        if db.scalar(select(User).where(User.email == normalized_email, User.id != user.id)):
            raise HTTPException(status_code=409, detail="Email already registered")
        updates["email"] = normalized_email

    if "employee_code" in updates and updates["employee_code"] is not None:
        normalized_code = updates["employee_code"].strip().upper()
        if db.scalar(select(User).where(User.employee_code == normalized_code, User.id != user.id)):
            raise HTTPException(status_code=409, detail="Employee code already exists")
        updates["employee_code"] = normalized_code

    revoke_sessions = False
    if "password" in updates:
        pwd = updates.pop("password")
        if pwd:
            user.password_hash = hash_password(pwd)
            revoke_sessions = True
    if updates.get("is_active") is False:
        revoke_sessions = True

    for field, val in updates.items():
        setattr(user, field, val)

    if revoke_sessions:
        db.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=datetime.now(timezone.utc))
        )
    db.commit()
    db.refresh(user)
    return serialize_user(db, user)


@router.put("/users/{user_id}/roles", response_model=UserOut)
def assign_user_roles(
    user_id: uuid.UUID,
    payload: UserRolesAssign,
    _: User = Depends(require_permission("rbac:manage")),
    db: Session = Depends(get_db),
):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    db.execute(delete(UserRole).where(UserRole.user_id == user.id))
    for rid in set(payload.role_ids):
        if db.get(Role, rid):
            db.add(UserRole(user_id=user.id, role_id=rid, scope_site_id=payload.scope_site_id))
    db.commit()
    db.refresh(user)
    return serialize_user(db, user)
