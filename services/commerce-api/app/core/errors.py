"""Typed domain exceptions mapped to structured HTTP and MCP errors."""
from __future__ import annotations

from typing import Any


class DomainError(Exception):
    status_code: int = 400
    error_code: str = "DOMAIN_ERROR"

    def __init__(self, message: str, *, code: str | None = None, details: dict[str, Any] | None = None):
        super().__init__(message)
        self.message = message
        if code:
            self.error_code = code
        self.details = details or {}

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "error": self.error_code,
            "message": self.message,
        }
        if self.details:
            payload["details"] = self.details
        return payload


class AuthError(DomainError):
    status_code = 401
    error_code = "UNAUTHORIZED"


class ForbiddenError(DomainError):
    status_code = 403
    error_code = "FORBIDDEN"


class NotFoundError(DomainError):
    status_code = 404
    error_code = "NOT_FOUND"


class ConflictError(DomainError):
    status_code = 409
    error_code = "CONFLICT"


class GuardrailError(DomainError):
    status_code = 422
    error_code = "GUARDRAIL_VIOLATION"
