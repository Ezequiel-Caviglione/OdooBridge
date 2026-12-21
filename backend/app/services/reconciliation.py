# backend/app/services/reconciliation.py
import csv
from datetime import date
from decimal import Decimal, InvalidOperation
import io
import re
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models import BankMovement, IntegrationLog
from app.odoo_client import OdooConnectionError

CUIT_REGEX = re.compile(r"\b(?:20|23|24|27|30|33|34)\d{9}\b")
REQUIRED_CSV_COLUMNS = {"external_ref", "movement_date", "description", "amount_ars", "payment_type"}
EXACT_MATCH_TOLERANCE = Decimal("1.00")


def extract_cuit(text: str) -> str | None:
    """Extract an 11-digit Argentine CUIT/CUIL from free text, ignoring hyphens."""
    normalized = text.replace("-", "")
    match = CUIT_REGEX.search(normalized)
    return match.group(0) if match else None


def _pick_candidate(candidates: list[dict], desc_upper: str, predicate) -> dict | None:
    """Return the first candidate matching predicate, prioritizing invoice ref mentions in description."""
    matching = [inv for inv in candidates if predicate(Decimal(str(inv["amount_residual"])))]
    if not matching:
        return None
    for inv in matching:
        if inv["name"].upper() in desc_upper:
            return inv
    return matching[0]


def _match_movement(
    cuit: str | None, amount: Decimal, description: str, open_invoices: list[dict]
) -> tuple[str, int | None, str | None]:
    """Classify a bank movement against open Odoo invoices using deterministic CUIT and amount rules."""
    if not cuit:
        return "unmatched", None, None

    candidates = [inv for inv in open_invoices if inv.get("cuit") == cuit]
    if not candidates:
        return "unmatched", None, None

    desc_upper = description.upper()

    exact = _pick_candidate(
        candidates, desc_upper, lambda residual: abs(residual - amount) <= EXACT_MATCH_TOLERANCE
    )
    if exact:
        return "matched_exact", exact["id"], exact["name"]

    partial = _pick_candidate(
        candidates, desc_upper, lambda residual: Decimal("0") < amount < residual
    )
    if partial:
        return "matched_partial", partial["id"], partial["name"]

    return "unmatched", None, None


def ingest_and_match_csv(db: Session, odoo, csv_text: str) -> list[BankMovement]:
    """Parse a bank statement CSV, match rows against open Odoo invoices, and persist idempotently."""
    try:
        open_invoices = odoo.get_open_invoices()
    except OdooConnectionError as exc:
        raise HTTPException(status_code=502, detail=str(exc))

    reader = csv.DictReader(io.StringIO(csv_text.strip()))
    if not reader.fieldnames or not REQUIRED_CSV_COLUMNS.issubset(set(reader.fieldnames)):
        raise HTTPException(
            status_code=400, detail=f"CSV must contain columns: {sorted(REQUIRED_CSV_COLUMNS)}"
        )

    created_or_updated: list[BankMovement] = []
    for row in reader:
        ref = (row.get("external_ref") or "").strip()
        if not ref:
            raise HTTPException(status_code=400, detail="CSV row missing external_ref")

        existing = db.query(BankMovement).filter(BankMovement.external_ref == ref).first()
        if existing:
            created_or_updated.append(existing)
            continue

        desc = (row.get("description") or "").strip()
        cuit = (row.get("cuit") or "").replace("-", "").strip() or extract_cuit(desc)
        try:
            amount = Decimal((row.get("amount_ars") or "").strip())
            mv_date = date.fromisoformat((row.get("movement_date") or "").strip())
        except (InvalidOperation, ValueError) as exc:
            raise HTTPException(status_code=400, detail=f"Invalid CSV row {ref}: {exc}")

        status, inv_id, inv_ref = _match_movement(cuit, amount, desc, open_invoices)

        mv = BankMovement(
            external_ref=ref,
            movement_date=mv_date,
            cuit=cuit,
            description=desc,
            amount_ars=amount,
            payment_type=(row.get("payment_type") or "").strip(),
            reconciliation_status=status,
            odoo_invoice_id=inv_id,
            odoo_invoice_ref=inv_ref,
        )
        db.add(mv)
        db.commit()
        db.refresh(mv)
        created_or_updated.append(mv)

    return created_or_updated


def confirm_reconciliation(db: Session, odoo, movement_id: int) -> BankMovement:
    """Register the matched payment in Odoo and mark the bank movement confirmed."""
    mv = db.query(BankMovement).filter(BankMovement.id == movement_id).first()
    if not mv:
        raise HTTPException(status_code=404, detail="Bank movement not found")
    if mv.reconciliation_status == "confirmed":
        return mv
    if not mv.odoo_invoice_id:
        raise HTTPException(status_code=400, detail="Movement has no matched Odoo invoice")

    idem_key = f"payment-sync-{mv.external_ref}"
    existing_log = (
        db.query(IntegrationLog)
        .filter(IntegrationLog.idempotency_key == idem_key)
        .first()
    )
    if existing_log:
        if existing_log.status == "pending":
            raise HTTPException(status_code=409, detail="Payment confirmation is already in progress")
        log = existing_log
        log.status = "pending"
        log.attempts += 1
    else:
        log = IntegrationLog(
            idempotency_key=idem_key,
            event_type="payment_sync",
            payload_json={
                "movement_id": mv.id,
                "invoice_id": mv.odoo_invoice_id,
                "amount_ars": float(mv.amount_ars),
            },
            status="pending",
            attempts=1,
        )
        db.add(log)
    db.commit()

    try:
        payment_id = odoo.register_payment(
            invoice_id=mv.odoo_invoice_id,
            amount_ars=float(mv.amount_ars),
            ref=mv.external_ref,
            payment_date=mv.movement_date,
        )
    except OdooConnectionError as exc:
        log.status = "failed"
        log.error_message = str(exc)
        db.commit()
        raise HTTPException(status_code=502, detail=str(exc))

    mv.reconciliation_status = "confirmed"
    mv.odoo_payment_id = payment_id
    log.status = "success"
    log.odoo_record_id = payment_id
    log.error_message = None
    db.commit()
    db.refresh(mv)
    return mv
