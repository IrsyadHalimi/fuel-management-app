import uuid
from pydantic import BaseModel, EmailStr, Field

from app.schemas.common import BaseSchema


class PermissionOut(BaseSchema):
    id: uuid.UUID
    code: str
    module: str
    action: str
    description: str | None = None


class RoleCreate(BaseModel):
    code: str = Field(min_length=2, max_length=50)
    name: str = Field(min_length=2, max_length=120)
    description: str | None = None
    permission_ids: list[uuid.UUID] = []


class RoleUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    is_active: bool | None = None


class RolePermissionsUpdate(BaseModel):
    permission_ids: list[uuid.UUID]


class RoleOut(BaseSchema):
    id: uuid.UUID
    code: str
    name: str
    description: str | None = None
    is_system: bool
    is_active: bool
    permissions: list[PermissionOut] = []


class UserCreate(BaseModel):
    employee_code: str = Field(min_length=2, max_length=40)
    full_name: str = Field(min_length=2, max_length=140)
    email: EmailStr
    phone: str | None = None
    password: str = Field(min_length=6, max_length=128)
    site_id: uuid.UUID | None = None
    department_id: uuid.UUID | None = None
    assigned_storage_id: uuid.UUID | None = None
    role_ids: list[uuid.UUID] = []


class UserUpdate(BaseModel):
    employee_code: str | None = None
    full_name: str | None = None
    email: EmailStr | None = None
    phone: str | None = None
    password: str | None = Field(default=None, min_length=6, max_length=128)
    site_id: uuid.UUID | None = None
    department_id: uuid.UUID | None = None
    assigned_storage_id: uuid.UUID | None = None
    is_active: bool | None = None


class UserRolesAssign(BaseModel):
    role_ids: list[uuid.UUID]
    scope_site_id: uuid.UUID | None = None
