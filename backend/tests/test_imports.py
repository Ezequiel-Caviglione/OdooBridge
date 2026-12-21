# backend/tests/test_imports.py
from decimal import Decimal
from fastapi import HTTPException
import pytest

from app.models import IntegrationLog
from app.odoo_client import OdooConnectionError
from app.schemas import ImportDispatchCreate, ImportItemIn
from app.services.imports import process_import_dispatch


def _sample_payload(key: str = "imp-key-001", dispatch_number: str = "26001IC04001234A") -> ImportDispatchCreate:
    return ImportDispatchCreate(
        idempotency_key=key,
        dispatch_number=dispatch_number,
        supplier_name="Midea Electric Appliances",
        exchange_rate=Decimal("1050.00"),
        freight_ars=Decimal("200000.00"),
        customs_tax_ars=Decimal("300000.00"),
        items=[
            ImportItemIn(sku="HEL-INV-320", name="Heladera Inverter 320L", quantity=10, fob_unit_usd=Decimal("300.00")),
            ImportItemIn(sku="AA-SPLIT-3500", name="Aire Split 3500W", quantity=10, fob_unit_usd=Decimal("200.00")),
        ],
    )


def test_landed_cost_and_odoo_sync(db_session, mock_odoo):
    # FOB total = 10*300 + 10*200 = 5000 USD -> * 1050 = 5,250,000 ARS
    # + 200,000 + 300,000 = 5,750,000 ARS total landed
    # Item 1 (60% FOB): 3,450,000 / 10 = 345,000 ARS/unit
    # Item 2 (40% FOB): 2,300,000 / 10 = 230,000 ARS/unit
    result = process_import_dispatch(db_session, mock_odoo, _sample_payload())

    assert result.total_landed_ars == 5750000.0
    assert result.items[0].unit_cost_ars == 345000.0
    assert result.items[1].unit_cost_ars == 230000.0
    assert result.idempotent_replay is False
    assert len(mock_odoo.synced_products) == 2


def test_idempotent_replay_does_not_call_odoo_twice(db_session, mock_odoo):
    first = process_import_dispatch(db_session, mock_odoo, _sample_payload("same-key-99"))
    second = process_import_dispatch(db_session, mock_odoo, _sample_payload("same-key-99"))

    assert first.id == second.id
    assert second.idempotent_replay is True
    assert len(mock_odoo.synced_products) == 2


def test_duplicate_dispatch_number_with_different_key_raises_409(db_session, mock_odoo):
    process_import_dispatch(db_session, mock_odoo, _sample_payload("key-1", "26001IC04009999B"))

    with pytest.raises(HTTPException) as exc_info:
        process_import_dispatch(db_session, mock_odoo, _sample_payload("key-2", "26001IC04009999B"))

    assert exc_info.value.status_code == 409


def test_pending_idempotency_key_raises_409(db_session, mock_odoo):
    db_session.add(
        IntegrationLog(
            idempotency_key="pending-key-1",
            event_type="import_dispatch",
            payload_json={},
            status="pending",
            attempts=1,
        )
    )
    db_session.commit()

    with pytest.raises(HTTPException) as exc_info:
        process_import_dispatch(db_session, mock_odoo, _sample_payload("pending-key-1"))

    assert exc_info.value.status_code == 409


def test_odoo_connection_error_marks_log_failed_and_allows_retry(db_session, mock_odoo):
    def fail_once(*args, **kwargs):
        raise OdooConnectionError("Odoo unreachable")

    original = mock_odoo.upsert_product_and_stock
    mock_odoo.upsert_product_and_stock = fail_once

    with pytest.raises(HTTPException) as exc_info:
        process_import_dispatch(db_session, mock_odoo, _sample_payload("retry-key-1", "26001IC04008888C"))

    assert exc_info.value.status_code == 502
    failed_log = (
        db_session.query(IntegrationLog)
        .filter(IntegrationLog.idempotency_key == "retry-key-1")
        .first()
    )
    assert failed_log is not None
    assert failed_log.status == "failed"
    assert failed_log.attempts == 1
    assert "Odoo unreachable" in failed_log.error_message

    mock_odoo.upsert_product_and_stock = original
    retried = process_import_dispatch(db_session, mock_odoo, _sample_payload("retry-key-1", "26001IC04008888C"))

    db_session.refresh(failed_log)
    assert retried.status == "synced"
    assert retried.idempotent_replay is False
    assert failed_log.status == "success"
    assert failed_log.attempts == 2
    assert failed_log.error_message is None
