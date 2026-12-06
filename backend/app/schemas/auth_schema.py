from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class AuthenticatedUser(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    display_name: str
    picture_url: str | None = None
    provider: str
    role: str
    account_status: str
    created_at: datetime
    updated_at: datetime
    last_login_at: datetime | None = None


class SessionOutput(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
    expires_at: datetime
    last_activity_at: datetime
    revoked_at: datetime | None = None
    current: bool = False


class RoleUpdate(BaseModel):
    role: str = Field(pattern="^(ADMIN|RESEARCHER|REVIEWER|VIEWER)$")


class StatusUpdate(BaseModel):
    account_status: str = Field(pattern="^(PENDING|ACTIVE|SUSPENDED|DEACTIVATED)$")


class AuditActor(BaseModel):
    id: int
    email: str
    display_name: str


class AuditLogOutput(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    actor: AuditActor | None = None
    action: str
    resource_type: str | None = None
    resource_id: str | None = None
    outcome: str
    timestamp: datetime
    correlation_id: str | None = None
    safe_metadata: dict[str, Any]


class AuditLogPage(BaseModel):
    items: list[AuditLogOutput]
    page: int
    page_size: int
    total: int
