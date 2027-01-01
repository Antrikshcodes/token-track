from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

AccuracyStatus = Literal["verified", "estimated", "imported", "unavailable"]


class UsageEventCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: str | None = Field(default=None, min_length=1, max_length=240)
    provider: str = Field(min_length=1, max_length=120)
    model: str = Field(min_length=1, max_length=180)
    agent: str | None = Field(default=None, min_length=1, max_length=120)
    project_id: int | None = Field(default=None, gt=0)
    session_id: int | None = Field(default=None, gt=0)
    input_tokens: int | None = Field(default=None, ge=0)
    output_tokens: int | None = Field(default=None, ge=0)
    cached_tokens: int | None = Field(default=None, ge=0)
    reasoning_tokens: int | None = Field(default=None, ge=0)
    total_tokens: int | None = Field(default=None, ge=0)
    inference_duration_ms: int | None = Field(default=None, ge=0)
    started_at: datetime
    completed_at: datetime | None = None
    tracking_source: str = Field(min_length=1, max_length=60)
    accuracy_status: AccuracyStatus
    metadata: dict = Field(default_factory=dict)

    @field_validator("provider", "model", "tracking_source", "event_id", "agent")
    @classmethod
    def strip_identifiers(cls, value: str | None) -> str | None:
        return value.strip() if value is not None else value

    @field_validator("started_at", "completed_at")
    @classmethod
    def require_timezone(cls, value: datetime | None) -> datetime | None:
        if value is not None and (value.tzinfo is None or value.utcoffset() is None):
            raise ValueError("timestamp must include a timezone offset")
        return value

    @model_validator(mode="after")
    def validate_event(self) -> "UsageEventCreate":
        if not self.provider or not self.model or not self.tracking_source:
            raise ValueError("provider, model, and tracking_source must not be blank")
        if self.event_id is not None and not self.event_id:
            raise ValueError("event_id must not be blank when provided")
        if self.completed_at and self.completed_at < self.started_at:
            raise ValueError("completed_at must be at or after started_at")
        if self.accuracy_status == "verified" and (self.input_tokens is None or self.output_tokens is None):
            raise ValueError("verified events require both input_tokens and output_tokens")
        if self.total_tokens is None and self.input_tokens is not None and self.output_tokens is not None:
            self.total_tokens = self.input_tokens + self.output_tokens
        return self


class UsageEventRead(BaseModel):
    id: int
    event_id: str
    provider: str
    model: str
    agent: str | None
    project_id: int | None
    session_id: int | None
    input_tokens: int | None
    output_tokens: int | None
    cached_tokens: int | None
    reasoning_tokens: int | None
    total_tokens: int | None
    inference_duration_ms: int | None
    started_at: datetime
    completed_at: datetime | None
    tracking_source: str
    accuracy_status: AccuracyStatus
    metadata: dict
    created_at: datetime


class UsageEventPage(BaseModel):
    items: list[UsageEventRead]
    total: int
    limit: int
    offset: int


class DeleteResult(BaseModel):
    deleted: bool
    event_id: str


class CostRateCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: str = Field(min_length=1, max_length=120)
    model: str | None = Field(default=None, min_length=1, max_length=180)
    input_price_per_million: Decimal = Field(ge=0, max_digits=14, decimal_places=8)
    output_price_per_million: Decimal = Field(ge=0, max_digits=14, decimal_places=8)
    cached_input_price_per_million: Decimal | None = Field(default=None, ge=0, max_digits=14, decimal_places=8)
    currency: str = Field(default="USD", min_length=3, max_length=3, pattern="^[A-Za-z]{3}$")
    effective_from: datetime
    effective_until: datetime | None = None

    @field_validator("provider", "model")
    @classmethod
    def strip_rate_names(cls, value: str | None) -> str | None:
        return value.strip() if value is not None else None

    @field_validator("effective_from", "effective_until")
    @classmethod
    def rate_timestamps_need_timezone(cls, value: datetime | None) -> datetime | None:
        if value is not None and (value.tzinfo is None or value.utcoffset() is None):
            raise ValueError("timestamp must include a timezone offset")
        return value

    @model_validator(mode="after")
    def validate_rate(self) -> "CostRateCreate":
        if not self.provider:
            raise ValueError("provider must not be blank")
        if self.model is not None and not self.model:
            raise ValueError("model must not be blank")
        if self.effective_until and self.effective_until <= self.effective_from:
            raise ValueError("effective_until must be after effective_from")
        self.currency = self.currency.upper()
        return self
