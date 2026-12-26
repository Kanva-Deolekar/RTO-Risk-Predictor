"""Reusable CSV historical orders parser, validator, and importer."""

from __future__ import annotations

import csv
import io
from typing import Any

from backend.database.errors import DuplicateOrderError, ValidationError
from backend.database.repositories import OrdersRepository

# Canonical required columns for CSV import
REQUIRED_COLUMNS: tuple[str, ...] = (
    "order_id",
    "customer_id",
    "customer_name",
    "customer_phone",
    "delivery_pincode",
    "order_value",
    "payment_mode",
    "product_category",
    "order_timestamp",
    "previous_order_count",
    "previous_rto_count",
    "actual_outcome",
)

# Helpful column aliases normalized to canonical names
COLUMN_ALIASES: dict[str, str] = {
    "order_amount": "order_value",
    "amount": "order_value",
    "pincode": "delivery_pincode",
    "status": "actual_outcome",
    "outcome": "actual_outcome",
    "order_date": "order_timestamp",
    "date": "order_timestamp",
    "category": "product_category",
    "phone": "customer_phone",
    "prev_orders": "previous_order_count",
    "prev_rtos": "previous_rto_count",
}


def _normalize_header(name: str) -> str:
    clean = (name or "").strip().lower().replace(" ", "_").replace("-", "_")
    return COLUMN_ALIASES.get(clean, clean)


def _parse_float(raw: str, field: str) -> float:
    text = (raw or "").strip().replace(",", "")
    if not text:
        raise ValidationError(f"Missing required value for '{field}'.")
    try:
        return float(text)
    except ValueError as exc:
        raise ValidationError(f"'{field}' must be a valid number.") from exc


def _parse_int(raw: str, field: str, default: int = 0) -> int:
    text = (raw or "").strip()
    if not text:
        return default
    try:
        val = int(float(text))
    except ValueError as exc:
        raise ValidationError(f"'{field}' must be a valid integer.") from exc
    if val < 0:
        raise ValidationError(f"'{field}' cannot be negative.")
    return val


def import_orders_from_csv(
    *,
    seller_id: str,
    csv_text: str,
    orders_repo: OrdersRepository,
) -> dict[str, Any]:
    """Parse, validate, deduplicate, and persist seller-scoped historical orders from CSV.

    Raises ValidationError if CSV headers are missing required columns or empty.
    Returns a detailed summary including invalid rows separated from saved rows.
    """
    if not csv_text or not csv_text.strip():
        raise ValidationError("Uploaded CSV file is empty.")

    reader = csv.DictReader(io.StringIO(csv_text.lstrip("\ufeff")))
    if not reader.fieldnames:
        raise ValidationError("CSV file is missing a header row.")

    header_map = {orig: _normalize_header(orig) for orig in reader.fieldnames}
    present_cols = set(header_map.values())
    missing_cols = [col for col in REQUIRED_COLUMNS if col not in present_cols]
    if missing_cols:
        raise ValidationError(
            f"CSV is missing required column(s): {', '.join(missing_cols)}"
        )

    total_rows = 0
    success_count = 0
    duplicate_count = 0
    invalid_rows: list[dict[str, Any]] = []
    inserted_order_ids: list[str] = []
    seen_order_ids: set[str] = set()

    for row_number, raw_row in enumerate(reader, start=2):  # Header is row 1
        total_rows += 1
        row = {header_map[k]: (v or "").strip() for k, v in raw_row.items() if k in header_map}
        order_id = row.get("order_id", "")

        try:
            if not order_id:
                raise ValidationError("Missing required value for 'order_id'.")
            if order_id in seen_order_ids:
                duplicate_count += 1
                invalid_rows.append(
                    {
                        "row_number": row_number,
                        "order_id": order_id,
                        "error": f"Duplicate order_id '{order_id}' within CSV file.",
                    }
                )
                continue

            seen_order_ids.add(order_id)

            order_value = _parse_float(row.get("order_value", ""), "order_value")
            prev_orders = _parse_int(row.get("previous_order_count", ""), "previous_order_count", 0)
            prev_rtos = _parse_int(row.get("previous_rto_count", ""), "previous_rto_count", 0)
            outcome = (row.get("actual_outcome") or "pending").strip().lower()

            orders_repo.create_order(
                order_id=order_id,
                seller_id=seller_id,
                customer_id=row.get("customer_id", ""),
                customer_name=row.get("customer_name", ""),
                customer_phone=row.get("customer_phone", ""),
                delivery_pincode=row.get("delivery_pincode", ""),
                order_value=order_value,
                payment_mode=row.get("payment_mode", ""),
                product_category=row.get("product_category", ""),
                order_timestamp=row.get("order_timestamp") or None,
                previous_order_count=prev_orders,
                previous_rto_count=prev_rtos,
                actual_outcome=outcome,
            )
            success_count += 1
            inserted_order_ids.append(order_id)
        except DuplicateOrderError as exc:
            duplicate_count += 1
            invalid_rows.append(
                {"row_number": row_number, "order_id": order_id or None, "error": str(exc)}
            )
        except ValidationError as exc:
            invalid_rows.append(
                {"row_number": row_number, "order_id": order_id or None, "error": str(exc)}
            )

    return {
        "total_rows": total_rows,
        "success_count": success_count,
        "failed_count": len(invalid_rows),
        "duplicate_count": duplicate_count,
        "inserted_order_ids": inserted_order_ids,
        "invalid_rows": invalid_rows,
    }
