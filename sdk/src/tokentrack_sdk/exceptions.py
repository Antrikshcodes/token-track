"""Exceptions raised by the TokenTrack Python SDK."""
from __future__ import annotations


class TokenTrackError(Exception):
    """Base exception for TokenTrack SDK errors."""


class TokenTrackUnavailableError(TokenTrackError):
    """Raised when the local TokenTrack service cannot be reached."""


class TokenTrackValidationError(TokenTrackError):
    """Raised when an event payload fails validation."""


class TokenTrackDuplicateError(TokenTrackError):
    """Raised when an event with the same idempotency key already exists."""

    def __init__(self, message: str, *, event_id: str | None = None):
        super().__init__(message)
        self.event_id = event_id
