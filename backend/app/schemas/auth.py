import uuid
from pydantic import BaseModel, EmailStr

from app.schemas.common import BaseSchema


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class RefreshRequest(BaseModel):
    refresh_token: str


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class RoleBrief(BaseSchema):
    id: uuid.UUID
    code: str
    name: str


class UserOut(BaseSchema):
    id: uuid.UUID
    employee_code: str
    full_name: str
    email: str
    phone: str | None = None
    site_id: uuid.UUID | None = None
    site_name: str | None = None
    department_id: uuid.UUID | None = None
    department_name: str | None = None
    assigned_storage_id: uuid.UUID | None = None
    assigned_storage_name: str | None = None
    is_active: bool
    roles: list[RoleBrief] = []


class UserMeResponse(UserOut):
    permissions: list[str] = []
