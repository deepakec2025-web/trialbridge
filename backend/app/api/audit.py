from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, joinedload

from app.api.dependencies import require_permission
from app.db.database import get_db
from app.models.auth import AuthenticationAuditLog
from app.schemas.auth_schema import AuditLogOutput, AuditLogPage
from app.security.permissions import Permission


router = APIRouter(
    prefix="/api/audit-logs",
    tags=["audit-logging"],
    dependencies=[Depends(require_permission(Permission.AUDIT_READ))],
)


def _audit_output(record: AuthenticationAuditLog) -> AuditLogOutput:
    return AuditLogOutput.model_validate(record)


@router.get("", response_model=AuditLogPage)
def list_audit_logs(
    action: str | None = None,
    outcome: str | None = None,
    correlation_id: str | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 50,
    db: Session = Depends(get_db),
) -> AuditLogPage:
    query = db.query(AuthenticationAuditLog).options(
        joinedload(AuthenticationAuditLog.actor)
    )
    if action:
        query = query.filter(AuthenticationAuditLog.action == action)
    if outcome:
        query = query.filter(AuthenticationAuditLog.outcome == outcome)
    if correlation_id:
        query = query.filter(AuthenticationAuditLog.correlation_id == correlation_id)
    total = query.count()
    records = (
        query.order_by(AuthenticationAuditLog.timestamp.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return AuditLogPage(
        items=[_audit_output(record) for record in records],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.get("/{audit_id}", response_model=AuditLogOutput)
def get_audit_log(
    audit_id: int, db: Session = Depends(get_db)
) -> AuditLogOutput:
    record = (
        db.query(AuthenticationAuditLog)
        .options(joinedload(AuthenticationAuditLog.actor))
        .filter(AuthenticationAuditLog.id == audit_id)
        .one_or_none()
    )
    if record is None:
        raise HTTPException(status_code=404, detail="Audit event was not found.")
    return _audit_output(record)
