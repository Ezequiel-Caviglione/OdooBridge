# backend/app/services/reports.py
import io
import openpyxl
from sqlalchemy.orm import Session

from app.models import BankMovement, Echeq, ImportDispatch


def _populate_sheet(ws, headers: list[str], rows) -> None:
    """Write a header row followed by data rows into an openpyxl worksheet."""
    ws.append(headers)
    for row in rows:
        ws.append(row)


def build_excel_report(db: Session) -> bytes:
    """Build a 3-sheet Excel report (Cobranzas, eCheqs, Importaciones) and return its bytes."""
    wb = openpyxl.Workbook()

    ws_cov = wb.active
    ws_cov.title = "Cobranzas"
    _populate_sheet(
        ws_cov,
        ["Referencia", "Fecha", "CUIT", "Descripción", "Monto ARS", "Tipo", "Estado", "Factura Odoo"],
        [
            [
                mv.external_ref,
                mv.movement_date.isoformat(),
                mv.cuit or "-",
                mv.description,
                float(mv.amount_ars),
                mv.payment_type,
                mv.reconciliation_status,
                mv.odoo_invoice_ref or "-",
            ]
            for mv in db.query(BankMovement).order_by(BankMovement.movement_date.desc()).all()
        ],
    )

    ws_eq = wb.create_sheet("eCheqs")
    _populate_sheet(
        ws_eq,
        ["Número", "CUIT Emisor", "Razón Social", "Monto ARS", "Emisión", "Vencimiento", "Estado"],
        [
            [
                eq.echeq_number,
                eq.issuer_cuit,
                eq.issuer_name,
                float(eq.amount_ars),
                eq.issue_date.isoformat(),
                eq.due_date.isoformat(),
                eq.status,
            ]
            for eq in db.query(Echeq).order_by(Echeq.due_date.asc()).all()
        ],
    )

    ws_imp = wb.create_sheet("Importaciones")
    _populate_sheet(
        ws_imp,
        ["Despacho", "Proveedor", "FOB USD", "Tipo Cambio", "Total Nacionalizado ARS", "Estado"],
        [
            [
                imp.dispatch_number,
                imp.supplier_name,
                float(imp.fob_total_usd),
                float(imp.exchange_rate),
                float(imp.total_landed_ars),
                imp.status,
            ]
            for imp in db.query(ImportDispatch).order_by(ImportDispatch.created_at.desc()).all()
        ],
    )

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
