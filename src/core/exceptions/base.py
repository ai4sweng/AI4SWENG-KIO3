from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class ErrorType(StrEnum):
    # Auth
    UNAUTHORIZED = "auth.unauthorized"
    FORBIDDEN = "auth.forbidden"
    # Resources
    NOT_FOUND = "resource.not_found"
    CONFLICT = "resource.conflict"
    # Validation
    VALIDATION_ERROR = "validation.error"
    # Business
    RULE_VIOLATION = "business.rule_violation"
    # Internal
    INTERNAL_ERROR = "internal.server_error"
    SERVICE_UNAVAILABLE = "internal.service_unavailable"


@dataclass
class KioException(Exception):
    """Base exception for all exceptions in the application."""

    code: int = 500
    type: ErrorType = ErrorType.INTERNAL_ERROR
    message: str = "KioException"
    details: dict[str, Any] = field(default_factory=dict[str, Any])


@dataclass
class UnauthorizedException(KioException):
    code: int = 401
    type: ErrorType = ErrorType.UNAUTHORIZED
    message: str = "Unauthorized access!"


@dataclass
class ForbiddenException(KioException):
    code: int = 403
    type: ErrorType = ErrorType.FORBIDDEN
    message: str = "Resource access forbidden!"


@dataclass
class NotFoundException(KioException):
    code: int = 404
    type: ErrorType = ErrorType.NOT_FOUND
    message: str = "Entity not found!"


@dataclass
class ConflictException(KioException):
    code: int = 409
    type: ErrorType = ErrorType.CONFLICT
    message: str = "Conflict error!"


@dataclass
class ValidationException(KioException):
    code: int = 422
    type: ErrorType = ErrorType.VALIDATION_ERROR
    message: str = "Invalid entity!"


@dataclass
class BusinessRuleException(KioException):
    code: int = 500
    type: ErrorType = ErrorType.RULE_VIOLATION
    message: str = "Generic rule violation!"


@dataclass
class ServiceUnavailableException(KioException):
    code: int = 503
    type: ErrorType = ErrorType.SERVICE_UNAVAILABLE
    message: str = "Service unavailable!"
