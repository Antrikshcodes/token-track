import hashlib
import json
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as DbSession

from tokentrack.models import Agent, CostRate, Model, Project, Provider, Session as TrackingSession, UsageEvent
from tokentrack.schemas import UsageEventCreate


def _dedupe_key(payload: UsageEventCreate) -> str:
    if payload.event_id:
        identity = ["external", payload.provider.casefold(), payload.event_id]
    else:
        identity = [
            "content", payload.provider.casefold(), payload.model.casefold(), payload.agent,
            payload.project_id, payload.session_id, payload.input_tokens, payload.output_tokens,
            payload.cached_tokens, payload.reasoning_tokens, payload.total_tokens,
            payload.inference_duration_ms, payload.started_at.astimezone(timezone.utc).isoformat(),
            payload.completed_at.astimezone(timezone.utc).isoformat() if payload.completed_at else None,
            payload.tracking_source, payload.accuracy_status,
        ]
    return hashlib.sha256(json.dumps(identity, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()


def ingest_event(db: DbSession, payload: UsageEventCreate) -> tuple[UsageEvent, bool]:
    if payload.project_id is not None and db.get(Project, payload.project_id) is None:
        raise LookupError("project_id does not reference a known project")
    if payload.session_id is not None and db.get(TrackingSession, payload.session_id) is None:
        raise LookupError("session_id does not reference a known session")
    provider = db.scalar(select(Provider).where(Provider.name == payload.provider))
    if provider is None:
        provider = Provider(name=payload.provider, provider_type="unknown")
        db.add(provider)
        try:
            db.flush()
        except IntegrityError:
            db.rollback()
            provider = db.scalar(select(Provider).where(Provider.name == payload.provider))
            if provider is None:
                raise
    model = db.scalar(select(Model).where(Model.provider_id == provider.id, Model.model_identifier == payload.model))
    if model is None:
        model = Model(provider_id=provider.id, model_name=payload.model, model_identifier=payload.model)
        db.add(model)
        try:
            db.flush()
        except IntegrityError:
            db.rollback()
            provider = db.scalar(select(Provider).where(Provider.name == payload.provider))
            if provider is None:
                raise
            model = db.scalar(select(Model).where(Model.provider_id == provider.id, Model.model_identifier == payload.model))
            if model is None:
                raise
    agent = None
    if payload.agent:
        agent = db.scalar(
            select(Agent)
            .where(Agent.name == payload.agent)
            .order_by((Agent.provider_id == provider.id).desc(), Agent.id.asc())
            .limit(1)
        )
        if agent is None:
            agent = Agent(name=payload.agent, agent_type="unknown", provider_id=provider.id)
            db.add(agent)
            try:
                db.flush()
            except IntegrityError:
                db.rollback()
                provider = db.scalar(select(Provider).where(Provider.name == payload.provider))
                model = db.scalar(select(Model).where(Model.provider_id == provider.id, Model.model_identifier == payload.model)) if provider else None
                agent = db.scalar(select(Agent).where(Agent.name == payload.agent))
                if provider is None or model is None or agent is None:
                    raise

    key = _dedupe_key(payload)
    duplicate = db.scalar(select(UsageEvent).where(UsageEvent.dedupe_key == key))
    if duplicate:
        return duplicate, False

    event = UsageEvent(
        external_event_id=payload.event_id, dedupe_key=key, provider_id=provider.id, model_id=model.id,
        agent_id=agent.id if agent else None, project_id=payload.project_id, session_id=payload.session_id,
        input_tokens=payload.input_tokens, output_tokens=payload.output_tokens,
        cached_tokens=payload.cached_tokens, reasoning_tokens=payload.reasoning_tokens,
        total_tokens=payload.total_tokens, inference_duration_ms=payload.inference_duration_ms,
        started_at=payload.started_at.astimezone(timezone.utc),
        completed_at=payload.completed_at.astimezone(timezone.utc) if payload.completed_at else None,
        tracking_source=payload.tracking_source, accuracy_status=payload.accuracy_status,
        event_metadata=payload.metadata,
    )
    if agent is not None:
        if agent.first_seen_at is None:
            agent.first_seen_at = payload.started_at.astimezone(timezone.utc)
        agent.last_active_at = payload.started_at.astimezone(timezone.utc)

    db.add(event)
    try:
        db.commit()
    except Exception:
        db.rollback()
        duplicate = db.scalar(select(UsageEvent).where(UsageEvent.dedupe_key == key))
        if duplicate:
            return duplicate, False
        raise
    db.refresh(event)

    from tokentrack.productivity.activity import record_activity

    if payload.session_id is not None:
        sess = db.get(TrackingSession, payload.session_id)
        if sess is not None and sess.status == "active":
            sess.last_activity_at = payload.started_at.astimezone(timezone.utc)

    record_activity(
        db,
        event_type="usage_event_recorded",
        description=f"Recorded {payload.provider} / {payload.model} request",
        occurred_at=event.started_at,
        session_id=event.session_id,
        agent_id=event.agent_id,
        project_id=event.project_id,
        provider_id=event.provider_id,
        metadata={"dedupe_ref": f"usage:{event.id}", "accuracy_status": event.accuracy_status},
    )
    return event, True


def estimate_event_cost(event: UsageEvent, rate: CostRate | None) -> dict:
    if rate is None or event.input_tokens is None or event.output_tokens is None:
        return {"status": "unpriced", "amount": None, "currency": rate.currency if rate else None}
    input_tokens = event.input_tokens
    cached_tokens = min(event.cached_tokens or 0, input_tokens)
    uncached_tokens = input_tokens - cached_tokens
    cached_rate = rate.cached_input_price_per_million
    input_cost = Decimal(uncached_tokens) * rate.input_price_per_million
    input_cost += Decimal(cached_tokens) * (cached_rate if cached_rate is not None else rate.input_price_per_million)
    output_cost = Decimal(event.output_tokens) * rate.output_price_per_million
    amount = (input_cost + output_cost) / Decimal(1_000_000)
    return {"status": "estimated", "amount": amount, "currency": rate.currency}


def rate_for_event(db: DbSession, event: UsageEvent) -> CostRate | None:
    instant = event.completed_at or event.started_at
    return db.scalar(
        select(CostRate)
        .where(
            CostRate.provider_id == event.provider_id,
            (CostRate.model_id == event.model_id) | (CostRate.model_id.is_(None)),
            CostRate.effective_from <= instant,
            (CostRate.effective_until.is_(None)) | (CostRate.effective_until >= instant),
        )
        .order_by(CostRate.model_id.is_(None), CostRate.effective_from.desc())
        .limit(1)
    )


class RateLookup:
    """In-memory index of CostRates to avoid N+1 queries during batch cost evaluation."""

    def __init__(self, db: DbSession):
        rates = db.scalars(
            select(CostRate).order_by(CostRate.model_id.is_(None), CostRate.effective_from.desc(), CostRate.id.desc())
        ).all()
        self._by_provider: dict[int, list[CostRate]] = {}
        for r in rates:
            self._by_provider.setdefault(r.provider_id, []).append(r)

    def match(self, event: UsageEvent) -> CostRate | None:
        candidates = self._by_provider.get(event.provider_id)
        if not candidates:
            return None
        instant = event.completed_at or event.started_at
        if instant.tzinfo is None or instant.utcoffset() is None:
            instant = instant.replace(tzinfo=timezone.utc)
        for r in candidates:
            if r.model_id is not None and r.model_id != event.model_id:
                continue
            eff_from = r.effective_from if r.effective_from.tzinfo else r.effective_from.replace(tzinfo=timezone.utc)
            eff_until = (r.effective_until if r.effective_until.tzinfo else r.effective_until.replace(tzinfo=timezone.utc)) if r.effective_until else None
            if eff_from <= instant and (eff_until is None or eff_until >= instant):
                return r
        return None


def event_public_id(event: UsageEvent) -> str:
    return event.external_event_id or str(event.id)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)
