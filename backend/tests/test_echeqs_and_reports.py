# backend/tests/test_echeqs_and_reports.py
from datetime import date
from decimal import Decimal
import io
import openpyxl
import pytest
from fastapi import HTTPException

from app.models import BankMovement, ImportDispatch
from app.schemas import EcheqCreate
from app.services.echeqs import create_echeq, list_echeqs_with_alerts, update_echeq_status
from app.services.reports import build_excel_report


def test_echeq_alerts_for_due_soon_and_rejected(db_session):
    create_echeq(
        db_session,
        EcheqCreate(
            echeq_number="EQ-DUE-SOON",
            issuer_cuit="30711223344",
            issuer_name="Electro Sur S.R.L.",
            amount_ars=Decimal("250000.00"),
            issue_date=date(2026, 12, 1),
            due_date=date(2026, 12, 24),
            status="en_cartera",
        ),
    )
    create_echeq(
        db_session,
        EcheqCreate(
            echeq_number="EQ-REJECTED",
            issuer_cuit="30719988776",
            issuer_name="Hogar Norte S.A.",
            amount_ars=Decimal("100000.00"),
            issue_date=date(2026, 12, 1),
            due_date=date(2026, 12, 30),
            status="rechazado",
        ),
    )

    items = list_echeqs_with_alerts(db_session, today=date(2026, 12, 20))
    by_num = {e.echeq_number: e for e in items}
    assert by_num["EQ-DUE-SOON"].alert_flag is True
    assert by_num["EQ-DUE-SOON"].alert_reason == "Vence en <= 7 días"
    assert by_num["EQ-REJECTED"].alert_flag is True
    assert by_num["EQ-REJECTED"].alert_reason == "eCheq rechazado — gestionar reemplazo"


def test_echeq_alerts_overdue_and_non_alert_statuses(db_session):
    create_echeq(
        db_session,
        EcheqCreate(
            echeq_number="EQ-OVERDUE",
            issuer_cuit="30711223344",
            issuer_name="Electro Sur S.R.L.",
            amount_ars=Decimal("150000.00"),
            issue_date=date(2026, 11, 1),
            due_date=date(2026, 12, 15),
            status="en_cartera",
        ),
    )
    create_echeq(
        db_session,
        EcheqCreate(
            echeq_number="EQ-FAR-FUTURE",
            issuer_cuit="30711223344",
            issuer_name="Electro Sur S.R.L.",
            amount_ars=Decimal("300000.00"),
            issue_date=date(2026, 12, 1),
            due_date=date(2027, 1, 15),
            status="en_cartera",
        ),
    )
    create_echeq(
        db_session,
        EcheqCreate(
            echeq_number="EQ-DEPOSITADO",
            issuer_cuit="30719988776",
            issuer_name="Hogar Norte S.A.",
            amount_ars=Decimal("400000.00"),
            issue_date=date(2026, 12, 1),
            due_date=date(2026, 12, 21),
            status="depositado",
        ),
    )

    items = list_echeqs_with_alerts(db_session, today=date(2026, 12, 20))
    by_num = {e.echeq_number: e for e in items}
    assert by_num["EQ-OVERDUE"].alert_flag is True
    assert by_num["EQ-OVERDUE"].alert_reason == "eCheq vencido en cartera"
    assert by_num["EQ-FAR-FUTURE"].alert_flag is False
    assert by_num["EQ-FAR-FUTURE"].alert_reason is None
    assert by_num["EQ-DEPOSITADO"].alert_flag is False
    assert by_num["EQ-DEPOSITADO"].alert_reason is None

    filtered = list_echeqs_with_alerts(db_session, status_filter="depositado", today=date(2026, 12, 20))
    assert [e.echeq_number for e in filtered] == ["EQ-DEPOSITADO"]


def test_create_echeq_duplicate_and_update_status(db_session):
    payload = EcheqCreate(
        echeq_number="EQ-0001",
        issuer_cuit="30711223344",
        issuer_name="Electro Sur S.R.L.",
        amount_ars=Decimal("500000.00"),
        issue_date=date(2026, 12, 1),
        due_date=date(2026, 12, 28),
        status="en_cartera",
    )
    created = create_echeq(db_session, payload)
    assert created.status == "en_cartera"

    with pytest.raises(HTTPException) as exc_info:
        create_echeq(db_session, payload)
    assert exc_info.value.status_code == 409

    updated = update_echeq_status(db_session, created.id, "acreditado")
    assert updated.status == "acreditado"
    assert updated.alert_flag is False

    with pytest.raises(HTTPException) as missing_exc:
        update_echeq_status(db_session, 999999, "depositado")
    assert missing_exc.value.status_code == 404


def test_excel_report_has_three_sheets(db_session):
    xlsx_bytes = build_excel_report(db_session)
    wb = openpyxl.load_workbook(io.BytesIO(xlsx_bytes))
    assert wb.sheetnames == ["Cobranzas", "eCheqs", "Importaciones"]


def test_excel_report_populates_all_three_sheets(db_session):
    db_session.add(
        BankMovement(
            external_ref="MOV-001",
            movement_date=date(2026, 12, 18),
            cuit="30711223344",
            description="Transferencia Electro Sur S.R.L.",
            amount_ars=Decimal("1500000.00"),
            payment_type="transferencia",
            reconciliation_status="matched",
            odoo_invoice_ref="FAC-A-0001",
        )
    )
    create_echeq(
        db_session,
        EcheqCreate(
            echeq_number="EQ-REP-1",
            issuer_cuit="30719988776",
            issuer_name="Hogar Norte S.A.",
            amount_ars=Decimal("850000.00"),
            issue_date=date(2026, 12, 5),
            due_date=date(2026, 12, 29),
            status="en_cartera",
        ),
    )
    db_session.add(
        ImportDispatch(
            dispatch_number="26001IC04000123A",
            supplier_name="Shenzhen Appliances Co.",
            fob_total_usd=Decimal("25000.00"),
            exchange_rate=Decimal("1050.5000"),
            freight_ars=Decimal("1200000.00"),
            customs_tax_ars=Decimal("4500000.00"),
            total_landed_ars=Decimal("31962500.00"),
            items_json=[{"sku": "HEL-500", "name": "Heladera Inverter", "quantity": 50}],
            status="synced",
        )
    )
    db_session.commit()

    xlsx_bytes = build_excel_report(db_session)
    wb = openpyxl.load_workbook(io.BytesIO(xlsx_bytes))
    assert wb.sheetnames == ["Cobranzas", "eCheqs", "Importaciones"]

    ws_cov = wb["Cobranzas"]
    cov_rows = list(ws_cov.iter_rows(values_only=True))
    assert cov_rows[0] == ("Referencia", "Fecha", "CUIT", "Descripción", "Monto ARS", "Tipo", "Estado", "Factura Odoo")
    assert cov_rows[1] == (
        "MOV-001",
        "2026-12-18",
        "30711223344",
        "Transferencia Electro Sur S.R.L.",
        1500000.0,
        "transferencia",
        "matched",
        "FAC-A-0001",
    )

    ws_eq = wb["eCheqs"]
    eq_rows = list(ws_eq.iter_rows(values_only=True))
    assert eq_rows[0] == ("Número", "CUIT Emisor", "Razón Social", "Monto ARS", "Emisión", "Vencimiento", "Estado")
    assert eq_rows[1] == (
        "EQ-REP-1",
        "30719988776",
        "Hogar Norte S.A.",
        850000.0,
        "2026-12-05",
        "2026-12-29",
        "en_cartera",
    )

    ws_imp = wb["Importaciones"]
    imp_rows = list(ws_imp.iter_rows(values_only=True))
    assert imp_rows[0] == ("Despacho", "Proveedor", "FOB USD", "Tipo Cambio", "Total Nacionalizado ARS", "Estado")
    assert imp_rows[1] == (
        "26001IC04000123A",
        "Shenzhen Appliances Co.",
        25000.0,
        1050.5,
        31962500.0,
        "synced",
    )
