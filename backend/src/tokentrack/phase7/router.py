"""FastAPI router for Phase 7 advanced analytics, budgets, notifications, exports, and settings."""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session as DbSession

from tokentrack.database import get_session
from tokentrack.models import Budget
from tokentrack.phase7.advanced_analytics import advanced_analytics
from tokentrack.phase7.budgets import create_budget, evaluate_budget, list_budgets_with_status
from tokentrack.phase7.exports import ExportDataset, ExportFormat, generate_export
from tokentrack.phase7.notifications import evaluate_alerts, list_notifications, mark_notification
from tokentrack.phase7.settings_service import clear_usage_data, get_preferences, update_preferences

router = APIRouter(tags=["phase7"])


def _validate_range(start_at: datetime | None, end_at: datetime | None) -> None:
    for name, value in (("start_at", start_at), ("end_at", end_at)):
        if value is not None and (value.tzinfo is None or value.utcoffset() is None):
            raise HTTPException(
                status_code=422,
                detail={"code": "invalid_timestamp", "message": f"{name} must include a timezone offset"},
            )
    if start_at and end_at and start_at > end_at:
        raise HTTPException(
            status_code=422,
            detail={"code": "invalid_date_range", "message": "start_at must be at or before end_at"},
        )


class BudgetCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=160)
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=4)
    currency: str = Field(default="USD", min_length=3, max_length=3, pattern="^[A-Za-z]{3}$")
    period: Literal["daily", "weekly", "monthly", "custom"] = "monthly"
    start_date: datetime | None = None
    end_date: datetime | None = None
    provider_id: int | None = Field(default=None, gt=0)
    project_id: int | None = Field(default=None, gt=0)
    model_id: int | None = Field(default=None, gt=0)
    agent_id: int | None = Field(default=None, gt=0)
    enabled: bool = True


class BudgetUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=160)
    amount: Decimal | None = Field(default=None, gt=0, max_digits=14, decimal_places=4)
    period: Literal["daily", "weekly", "monthly", "custom"] | None = None
    start_date: datetime | None = None
    end_date: datetime | None = None
    enabled: bool | None = None


class NotificationUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_read: bool | None = None
    is_dismissed: bool | None = None


class ClearDataRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    confirm: bool = False
    older_than_days: int | None = Field(default=None, ge=1)


# --- Advanced Analytics ---

@router.get("/api/analytics/advanced")
def get_advanced_analytics(
    preset: str | None = Query(default=None),
    start_at: datetime | None = None,
    end_at: datetime | None = None,
    db: DbSession = Depends(get_session),
):
    _validate_range(start_at, end_at)
    return advanced_analytics(db, preset=preset, start_at=start_at, end_at=end_at)


# --- Budgets ---

@router.get("/api/budgets")
def get_budgets(db: DbSession = Depends(get_session)):
    return list_budgets_with_status(db)


@router.post("/api/budgets", status_code=status.HTTP_201_CREATED)
def create_budget_endpoint(body: BudgetCreateRequest, db: DbSession = Depends(get_session)):
    _validate_range(body.start_date, body.end_date)
    try:
        budget = create_budget(
            db,
            name=body.name,
            amount=body.amount,
            currency=body.currency,
            period=body.period,
            start_date=body.start_date,
            end_date=body.end_date,
            provider_id=body.provider_id,
            project_id=body.project_id,
            model_id=body.model_id,
            agent_id=body.agent_id,
            enabled=body.enabled,
        )
    except LookupError as exc:
        raise HTTPException(status_code=422, detail={"code": "invalid_reference", "message": str(exc)}) from exc
    return evaluate_budget(db, budget)


@router.patch("/api/budgets/{budget_id}")
def update_budget_endpoint(budget_id: int, body: BudgetUpdateRequest, db: DbSession = Depends(get_session)):
    budget = db.get(Budget, budget_id)
    if budget is None:
        raise HTTPException(status_code=404, detail={"code": "budget_not_found", "message": "Budget not found"})
    if body.name is not None:
        budget.name = body.name.strip()
    if body.amount is not None:
        budget.amount = body.amount
    if body.period is not None:
        budget.period = body.period
    if body.start_date is not None:
        budget.start_date = body.start_date
    if body.end_date is not None:
        budget.end_date = body.end_date
    if body.enabled is not None:
        budget.enabled = body.enabled
    db.commit()
    db.refresh(budget)
    return evaluate_budget(db, budget)


@router.delete("/api/budgets/{budget_id}")
def delete_budget_endpoint(budget_id: int, db: DbSession = Depends(get_session)):
    budget = db.get(Budget, budget_id)
    if budget is None:
        raise HTTPException(status_code=404, detail={"code": "budget_not_found", "message": "Budget not found"})
    db.delete(budget)
    db.commit()
    return {"deleted": True, "budget_id": budget_id}


# --- Notifications ---

@router.get("/api/notifications")
def get_notifications(
    include_dismissed: bool = False,
    unread_only: bool = False,
    evaluate: bool = True,
    limit: int = Query(default=50, ge=1, le=200),
    db: DbSession = Depends(get_session),
):
    if evaluate:
        evaluate_alerts(db)
    return list_notifications(db, include_dismissed=include_dismissed, unread_only=unread_only, limit=limit)


@router.post("/api/notifications/evaluate")
def evaluate_notifications_endpoint(db: DbSession = Depends(get_session)):
    created = evaluate_alerts(db)
    return {"created_count": len(created), "created": created}


@router.patch("/api/notifications/{notification_id}")
def update_notification_endpoint(
    notification_id: int,
    body: NotificationUpdateRequest,
    db: DbSession = Depends(get_session),
):
    updated = mark_notification(db, notification_id, is_read=body.is_read, is_dismissed=body.is_dismissed)
    if updated is None:
        raise HTTPException(status_code=404, detail={"code": "notification_not_found", "message": "Notification not found"})
    return updated


# --- Exports ---

@router.get("/api/exports/{dataset}")
def export_dataset(
    dataset: ExportDataset,
    format: ExportFormat = Query(default="json"),
    start_at: datetime | None = None,
    end_at: datetime | None = None,
    provider: str | None = None,
    model: str | None = None,
    agent: str | None = None,
    project_id: int | None = Query(default=None, gt=0),
    tracking_source: str | None = None,
    accuracy_status: str | None = None,
    db: DbSession = Depends(get_session),
):
    _validate_range(start_at, end_at)
    content, media_type = generate_export(
        db,
        dataset=dataset,
        fmt=format,
        start_at=start_at,
        end_at=end_at,
        provider=provider,
        model=model,
        agent=agent,
        project_id=project_id,
        tracking_source=tracking_source,
        accuracy_status=accuracy_status,
    )
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="tokentrack-{dataset}.{format}"'},
    )


# --- Settings ---

@router.get("/api/settings")
def get_settings_endpoint(db: DbSession = Depends(get_session)):
    return get_preferences(db)


@router.patch("/api/settings")
def update_settings_endpoint(body: dict[str, Any], db: DbSession = Depends(get_session)):
    return update_preferences(db, body)


@router.post("/api/settings/clear-usage")
def clear_usage_endpoint(body: ClearDataRequest, db: DbSession = Depends(get_session)):
    try:
        return clear_usage_data(db, confirm=body.confirm, older_than_days=body.older_than_days)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail={"code": "confirmation_required", "message": str(exc)}) from exc
