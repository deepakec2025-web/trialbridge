from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.exc import SQLAlchemyError

from app.api.trials import _database_exception, _validate_nct_id
from app.db.database import get_db
from app.api.dependencies import require_application_access
from app.schemas.recruitment_operations_schema import (
    ActionStatus,
    BottleneckAnalyzeRequest,
    RecruitmentActionCreate,
    RecruitmentActionStatusUpdate,
    RecruitmentOperationsHealth,
    RecruitmentOperationsList,
    RecruitmentOperationsOutput,
    ReviewQueueNoteCreate,
    ReviewQueueStatusUpdate,
    ReviewStatus,
    SnapshotCompareRequest,
    SnapshotCreateRequest,
)
from app.services.recruitment_operations_context_service import (
    RecruitmentOperationsContextService,
    RecruitmentOperationsError,
    RULE_VERSION,
)
from app.services.recruitment_operations_service import (
    RecruitmentOperationsService,
)
from app.services.recruitment_snapshot_service import RecruitmentSnapshotService


router = APIRouter(
    prefix="/api/recruitment-operations",
    tags=["recruitment-operations"],
    dependencies=[Depends(require_application_access)],
)


def _record(item: Any) -> dict[str, Any]:
    data = {
        column.name: getattr(item, column.name)
        for column in item.__table__.columns
    }
    if hasattr(item, "results") and "analysis_id" not in data:
        data["results"] = [_record(value) for value in item.results]
    if hasattr(item, "history"):
        data["history"] = [_record(value) for value in item.history]
    return data


def _exception(exc: RecruitmentOperationsError) -> HTTPException:
    code = status.HTTP_422_UNPROCESSABLE_ENTITY
    if exc.code in {"trial_not_found", "record_not_found"}:
        code = status.HTTP_404_NOT_FOUND
    elif exc.code == "invalid_transition":
        code = status.HTTP_409_CONFLICT
    return HTTPException(
        status_code=code,
        detail={"code": exc.code, "message": str(exc)},
    )


@router.get("/studies/{nct_id}/workspace")
def workspace(nct_id: str, db=Depends(get_db)) -> RecruitmentOperationsOutput:
    try:
        data = RecruitmentOperationsContextService(db).workspace(
            _validate_nct_id(nct_id)
        )
        return RecruitmentOperationsOutput(data=data)
    except RecruitmentOperationsError as exc:
        raise _exception(exc) from exc


@router.get("/studies/{nct_id}/funnel")
def funnel(nct_id: str, db=Depends(get_db)) -> RecruitmentOperationsOutput:
    try:
        return RecruitmentOperationsOutput(
            data=RecruitmentOperationsContextService(db).funnel(
                _validate_nct_id(nct_id)
            )
        )
    except RecruitmentOperationsError as exc:
        raise _exception(exc) from exc


@router.post(
    "/studies/{nct_id}/bottlenecks/analyze",
    status_code=status.HTTP_201_CREATED,
)
def analyze_bottlenecks(
    nct_id: str,
    request: BottleneckAnalyzeRequest,
    db=Depends(get_db),
) -> RecruitmentOperationsOutput:
    try:
        analysis = RecruitmentOperationsService(db).analyze_bottlenecks(
            _validate_nct_id(nct_id),
            request.model_dump(),
        )
        return RecruitmentOperationsOutput(
            data=RecruitmentSnapshotService(db).analysis_payload(analysis)
        )
    except RecruitmentOperationsError as exc:
        raise _exception(exc) from exc
    except SQLAlchemyError as exc:
        raise _database_exception() from exc


@router.get("/studies/{nct_id}/bottlenecks")
def list_bottlenecks(
    nct_id: str,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    db=Depends(get_db),
) -> RecruitmentOperationsList:
    try:
        items, total = RecruitmentOperationsService(
            db
        ).list_bottleneck_analyses(
            _validate_nct_id(nct_id), page, page_size
        )
        return RecruitmentOperationsList(
            items=[_record(item) for item in items],
            page=page,
            page_size=page_size,
            total=total,
        )
    except RecruitmentOperationsError as exc:
        raise _exception(exc) from exc


@router.get("/bottlenecks/{bottleneck_id}")
def get_bottleneck(
    bottleneck_id: int, db=Depends(get_db)
) -> RecruitmentOperationsOutput:
    try:
        return RecruitmentOperationsOutput(
            data=_record(
                RecruitmentOperationsService(db).get_bottleneck(bottleneck_id)
            )
        )
    except RecruitmentOperationsError as exc:
        raise _exception(exc) from exc


@router.get("/studies/{nct_id}/criterion-difficulty")
def criterion_difficulty(
    nct_id: str, db=Depends(get_db)
) -> RecruitmentOperationsOutput:
    try:
        return RecruitmentOperationsOutput(
            data=RecruitmentOperationsContextService(
                db
            ).criterion_difficulty(_validate_nct_id(nct_id))
        )
    except RecruitmentOperationsError as exc:
        raise _exception(exc) from exc


@router.get("/review-queue")
def list_review_queue(
    nct_id: Annotated[str | None, Query()] = None,
    review_status: Annotated[ReviewStatus | None, Query()] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    db=Depends(get_db),
) -> RecruitmentOperationsList:
    try:
        items, total = RecruitmentOperationsService(db).list_review_queue(
            nct_id=_validate_nct_id(nct_id) if nct_id else None,
            review_status=review_status,
            page=page,
            page_size=page_size,
        )
        return RecruitmentOperationsList(
            items=[_record(item) for item in items],
            page=page,
            page_size=page_size,
            total=total,
        )
    except RecruitmentOperationsError as exc:
        raise _exception(exc) from exc
    except SQLAlchemyError as exc:
        raise _database_exception() from exc


@router.get("/review-queue/{item_id}")
def get_review_queue_item(
    item_id: int, db=Depends(get_db)
) -> RecruitmentOperationsOutput:
    try:
        return RecruitmentOperationsOutput(
            data=_record(
                RecruitmentOperationsService(db).get_queue_item(item_id)
            )
        )
    except RecruitmentOperationsError as exc:
        raise _exception(exc) from exc


@router.patch("/review-queue/{item_id}/status")
def update_review_queue_status(
    item_id: int,
    request: ReviewQueueStatusUpdate,
    db=Depends(get_db),
) -> RecruitmentOperationsOutput:
    try:
        item = RecruitmentOperationsService(db).update_queue_status(
            item_id, request.status, request.note
        )
        return RecruitmentOperationsOutput(data=_record(item))
    except RecruitmentOperationsError as exc:
        raise _exception(exc) from exc
    except SQLAlchemyError as exc:
        raise _database_exception() from exc


@router.post(
    "/review-queue/{item_id}/notes",
    status_code=status.HTTP_201_CREATED,
)
def add_review_queue_note(
    item_id: int,
    request: ReviewQueueNoteCreate,
    db=Depends(get_db),
) -> RecruitmentOperationsOutput:
    try:
        history = RecruitmentOperationsService(db).add_queue_note(
            item_id, request.note
        )
        return RecruitmentOperationsOutput(data=_record(history))
    except RecruitmentOperationsError as exc:
        raise _exception(exc) from exc
    except SQLAlchemyError as exc:
        raise _database_exception() from exc


@router.get("/review-queue/{item_id}/history")
def review_queue_history(
    item_id: int, db=Depends(get_db)
) -> RecruitmentOperationsOutput:
    try:
        item = RecruitmentOperationsService(db).get_queue_item(item_id)
        return RecruitmentOperationsOutput(
            data={
                "queue_item_id": item.id,
                "items": [_record(value) for value in item.history],
            }
        )
    except RecruitmentOperationsError as exc:
        raise _exception(exc) from exc


@router.post("/actions", status_code=status.HTTP_201_CREATED)
def create_action(
    request: RecruitmentActionCreate, db=Depends(get_db)
) -> RecruitmentOperationsOutput:
    try:
        action = RecruitmentOperationsService(db).create_action(
            request.model_dump(mode="python")
        )
        return RecruitmentOperationsOutput(data=_record(action))
    except RecruitmentOperationsError as exc:
        raise _exception(exc) from exc
    except SQLAlchemyError as exc:
        raise _database_exception() from exc


@router.get("/actions")
def list_actions(
    nct_id: Annotated[str | None, Query()] = None,
    action_status: Annotated[ActionStatus | None, Query()] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    db=Depends(get_db),
) -> RecruitmentOperationsList:
    try:
        items, total = RecruitmentOperationsService(db).list_actions(
            nct_id=_validate_nct_id(nct_id) if nct_id else None,
            status=action_status,
            page=page,
            page_size=page_size,
        )
        return RecruitmentOperationsList(
            items=[_record(item) for item in items],
            page=page,
            page_size=page_size,
            total=total,
        )
    except RecruitmentOperationsError as exc:
        raise _exception(exc) from exc


@router.get("/actions/{action_id}")
def get_action(
    action_id: int, db=Depends(get_db)
) -> RecruitmentOperationsOutput:
    try:
        return RecruitmentOperationsOutput(
            data=_record(RecruitmentOperationsService(db).get_action(action_id))
        )
    except RecruitmentOperationsError as exc:
        raise _exception(exc) from exc


@router.patch("/actions/{action_id}/status")
def update_action_status(
    action_id: int,
    request: RecruitmentActionStatusUpdate,
    db=Depends(get_db),
) -> RecruitmentOperationsOutput:
    try:
        action = RecruitmentOperationsService(db).update_action_status(
            action_id, request.status, request.note
        )
        return RecruitmentOperationsOutput(data=_record(action))
    except RecruitmentOperationsError as exc:
        raise _exception(exc) from exc
    except SQLAlchemyError as exc:
        raise _database_exception() from exc


@router.get("/actions/{action_id}/history")
def action_history(
    action_id: int, db=Depends(get_db)
) -> RecruitmentOperationsOutput:
    try:
        action = RecruitmentOperationsService(db).get_action(action_id)
        return RecruitmentOperationsOutput(
            data={
                "action_id": action.id,
                "items": [_record(item) for item in action.history],
            }
        )
    except RecruitmentOperationsError as exc:
        raise _exception(exc) from exc


@router.post(
    "/studies/{nct_id}/snapshots",
    status_code=status.HTTP_201_CREATED,
)
def create_snapshot(
    nct_id: str,
    request: SnapshotCreateRequest = SnapshotCreateRequest(),
    db=Depends(get_db),
) -> RecruitmentOperationsOutput:
    try:
        snapshot = RecruitmentSnapshotService(db).create_snapshot(
            _validate_nct_id(nct_id), request.label
        )
        return RecruitmentOperationsOutput(data=_record(snapshot))
    except RecruitmentOperationsError as exc:
        raise _exception(exc) from exc
    except SQLAlchemyError as exc:
        raise _database_exception() from exc


@router.get("/studies/{nct_id}/snapshots")
def list_snapshots(
    nct_id: str,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    db=Depends(get_db),
) -> RecruitmentOperationsList:
    try:
        items, total = RecruitmentSnapshotService(db).list_snapshots(
            _validate_nct_id(nct_id), page, page_size
        )
        return RecruitmentOperationsList(
            items=[_record(item) for item in items],
            page=page,
            page_size=page_size,
            total=total,
        )
    except RecruitmentOperationsError as exc:
        raise _exception(exc) from exc


@router.get("/snapshots/{snapshot_id}")
def get_snapshot(
    snapshot_id: int, db=Depends(get_db)
) -> RecruitmentOperationsOutput:
    try:
        return RecruitmentOperationsOutput(
            data=_record(RecruitmentSnapshotService(db).get_snapshot(snapshot_id))
        )
    except RecruitmentOperationsError as exc:
        raise _exception(exc) from exc


@router.post("/snapshots/compare", status_code=status.HTTP_201_CREATED)
def compare_snapshots(
    request: SnapshotCompareRequest, db=Depends(get_db)
) -> RecruitmentOperationsOutput:
    try:
        comparison = RecruitmentSnapshotService(db).compare(
            request.previous_snapshot_id, request.current_snapshot_id
        )
        return RecruitmentOperationsOutput(data=_record(comparison))
    except RecruitmentOperationsError as exc:
        raise _exception(exc) from exc
    except SQLAlchemyError as exc:
        raise _database_exception() from exc


@router.get("/studies/{nct_id}/report")
def recruitment_report(
    nct_id: str, db=Depends(get_db)
) -> RecruitmentOperationsOutput:
    try:
        return RecruitmentOperationsOutput(
            data=RecruitmentSnapshotService(db).report(
                _validate_nct_id(nct_id)
            )
        )
    except RecruitmentOperationsError as exc:
        raise _exception(exc) from exc


@router.get("/health")
def health() -> RecruitmentOperationsHealth:
    return RecruitmentOperationsHealth(rule_version=RULE_VERSION)
