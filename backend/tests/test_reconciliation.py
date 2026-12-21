# backend/tests/test_reconciliation.py
from fastapi import HTTPException
import pytest

from app.models import IntegrationLog
from app.odoo_client import OdooConnectionError
from app.services.reconciliation import confirm_reconciliation, extract_cuit, ingest_and_match_csv

SAMPLE_CSV = """external_ref,movement_date,description,amount_ars,payment_type
MOV-1001,2026-12-18,TRANSF 30-71122334-4 ELECTRO SUR FAC-A-0001,1500000.00,transfer
MOV-1002,2026-12-18,PAGO HOGAR NORTE CUIT 30719988776 RET IIBB,800000.00,transfer
MOV-1003,2026-12-18,DEPOSITO VARIOS SIN DATOS,12000.00,debit
"""


def test_extract_cuit_handles_hyphens_and_dirty_text():
    assert extract_cuit("TRANSF 30-71122334-4 ELECTRO SUR") == "30711223344"
    assert extract_cuit("CUIT 30719988776 PAGO") == "30719988776"
    assert extract_cuit("SIN CUIT AQUI") is None
    assert extract_cuit("INVALIDO 99-12345678-9") is None


def test_ingest_and_match_csv_classifies_exact_partial_unmatched(db_session, mock_odoo):
    movements = ingest_and_match_csv(db_session, mock_odoo, SAMPLE_CSV)
    by_ref = {m.external_ref: m for m in movements}

    assert by_ref["MOV-1001"].reconciliation_status == "matched_exact"
    assert by_ref["MOV-1001"].odoo_invoice_id == 101

    assert by_ref["MOV-1002"].reconciliation_status == "matched_partial"
    assert by_ref["MOV-1002"].odoo_invoice_id == 102

    assert by_ref["MOV-1003"].reconciliation_status == "unmatched"
    assert by_ref["MOV-1003"].odoo_invoice_id is None


def test_ingest_csv_is_idempotent_and_supports_tolerance(db_session, mock_odoo):
    first = ingest_and_match_csv(db_session, mock_odoo, SAMPLE_CSV)
    second = ingest_and_match_csv(db_session, mock_odoo, SAMPLE_CSV)
    assert [m.id for m in first] == [m.id for m in second]

    tolerance_csv = """external_ref,movement_date,description,amount_ars,payment_type
MOV-TOL-1,2026-12-18,PAGO 30-71122334-4 CENTAVOS,1499999.25,transfer
MOV-OVER-1,2026-12-18,PAGO EXCEDENTE 30-71122334-4,1500005.00,transfer
"""
    tol_movements = ingest_and_match_csv(db_session, mock_odoo, tolerance_csv)
    by_ref = {m.external_ref: m for m in tol_movements}
    assert by_ref["MOV-TOL-1"].reconciliation_status == "matched_exact"
    assert by_ref["MOV-TOL-1"].odoo_invoice_id == 101
    assert by_ref["MOV-OVER-1"].reconciliation_status == "unmatched"


def test_ingest_csv_validates_columns_and_handles_odoo_error(db_session, mock_odoo):
    with pytest.raises(HTTPException) as exc_info:
        ingest_and_match_csv(db_session, mock_odoo, "external_ref,amount_ars\nMOV-1,100\n")
    assert exc_info.value.status_code == 400

    def fail_invoices():
        raise OdooConnectionError("Odoo timeout")

    mock_odoo.get_open_invoices = fail_invoices
    with pytest.raises(HTTPException) as exc_info:
        ingest_and_match_csv(db_session, mock_odoo, SAMPLE_CSV)
    assert exc_info.value.status_code == 502


def test_confirm_reconciliation_registers_payment_in_odoo(db_session, mock_odoo):
    movements = ingest_and_match_csv(db_session, mock_odoo, SAMPLE_CSV)
    exact = next(m for m in movements if m.external_ref == "MOV-1001")

    confirmed = confirm_reconciliation(db_session, mock_odoo, exact.id)
    assert confirmed.reconciliation_status == "confirmed"
    assert confirmed.odoo_payment_id == 900
    assert len(mock_odoo.registered_payments) == 1

    # Re-confirming an already confirmed movement is idempotent
    reconfirmed = confirm_reconciliation(db_session, mock_odoo, exact.id)
    assert reconfirmed.odoo_payment_id == 900
    assert len(mock_odoo.registered_payments) == 1


def test_confirm_reconciliation_errors_and_retry_after_odoo_failure(db_session, mock_odoo):
    with pytest.raises(HTTPException) as not_found:
        confirm_reconciliation(db_session, mock_odoo, 99999)
    assert not_found.value.status_code == 404

    movements = ingest_and_match_csv(db_session, mock_odoo, SAMPLE_CSV)
    unmatched = next(m for m in movements if m.external_ref == "MOV-1003")
    with pytest.raises(HTTPException) as no_invoice:
        confirm_reconciliation(db_session, mock_odoo, unmatched.id)
    assert no_invoice.value.status_code == 400

    exact = next(m for m in movements if m.external_ref == "MOV-1001")
    original_register = mock_odoo.register_payment

    def fail_payment(*args, **kwargs):
        raise OdooConnectionError("Odoo unavailable")

    mock_odoo.register_payment = fail_payment
    with pytest.raises(HTTPException) as odoo_err:
        confirm_reconciliation(db_session, mock_odoo, exact.id)
    assert odoo_err.value.status_code == 502

    log = (
        db_session.query(IntegrationLog)
        .filter(IntegrationLog.idempotency_key == f"payment-sync-{exact.external_ref}")
        .first()
    )
    assert log is not None
    assert log.status == "failed"
    assert log.attempts == 1

    mock_odoo.register_payment = original_register
    retried = confirm_reconciliation(db_session, mock_odoo, exact.id)
    db_session.refresh(log)
    assert retried.reconciliation_status == "confirmed"
    assert retried.odoo_payment_id == 900
    assert log.status == "success"
    assert log.attempts == 2
    assert log.error_message is None
