"""Centralized MongoDB Atlas connection, validation, and repository layer."""

from backend.database.connection import (
    REQUIRED_COLLECTIONS,
    close_db,
    ensure_collections_and_indexes,
    get_client,
    get_db,
    init_db,
    ping_db,
)
from backend.database.errors import (
    DatabaseConfigError,
    DatabaseError,
    DatabaseUnavailableError,
    DuplicateOrderError,
    DuplicateRecordError,
    DuplicateUserError,
    RecordNotFoundError,
    ValidationError,
)
from backend.database.repositories import (
    CustomersRepository,
    InterventionsRepository,
    ModelMetricsRepository,
    OrdersRepository,
    PredictionsRepository,
    UsersRepository,
)

__all__ = [
    "REQUIRED_COLLECTIONS",
    "init_db",
    "get_client",
    "get_db",
    "ping_db",
    "close_db",
    "ensure_collections_and_indexes",
    "DatabaseError",
    "DatabaseConfigError",
    "DatabaseUnavailableError",
    "ValidationError",
    "DuplicateRecordError",
    "DuplicateOrderError",
    "DuplicateUserError",
    "RecordNotFoundError",
    "UsersRepository",
    "OrdersRepository",
    "CustomersRepository",
    "PredictionsRepository",
    "InterventionsRepository",
    "ModelMetricsRepository",
]
