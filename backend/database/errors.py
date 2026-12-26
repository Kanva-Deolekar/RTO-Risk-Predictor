"""Custom database exceptions that never expose sensitive connection details."""


class DatabaseError(Exception):
    """Base exception for database layer failures."""


class DatabaseConfigError(DatabaseError):
    """Raised when required MongoDB configuration is missing or invalid."""


class DatabaseUnavailableError(DatabaseError):
    """Raised when MongoDB Atlas cannot be reached."""


class ValidationError(DatabaseError):
    """Raised when a document fails application-level validation."""


class DuplicateRecordError(DatabaseError):
    """Raised when inserting a document violates a unique index."""


class DuplicateOrderError(DuplicateRecordError):
    """Raised when an order_id already exists for the same seller."""


class DuplicateUserError(DuplicateRecordError):
    """Raised when a seller email is already registered."""


class RecordNotFoundError(DatabaseError):
    """Raised when a requested seller-scoped record does not exist."""
