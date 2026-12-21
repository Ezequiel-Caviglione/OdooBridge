# backend/app/services/echeqs.py
from datetime import date, timedelta
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models import Echeq
from app.schemas import EcheqCreate, EcheqOut


def _to_out(eq: Echeq, today: date) -> EcheqOut:
    """Convert an Echeq ORM instance to EcheqOut with due-date and rejection alert flags."""
    alert_flag = False
    alert_reason = None
    if eq.status == "rechazado":
        alert_flag = True
        alert_reason = "eCheq rechazado — gestionar reemplazo"
    elif eq.status == "en_cartera" and eq.due_date <= today + timedelta(days=7):
        alert_flag = True
        alert_reason = "Vence en <= 7 días" if eq.due_date >= today else "eCheq vencido en cartera"

    return EcheqOut(
        id=eq.id,
        echeq_number=eq.echeq_number,
        issuer_cuit=eq.issuer_cuit,
        issuer_name=eq.issuer_name,
        amount_ars=float(eq.amount_ars),
        issue_date=eq.issue_date,
        due_date=eq.due_date,
        status=eq.status,
        alert_flag=alert_flag,
        alert_reason=alert_reason,
        odoo_invoice_id=eq.odoo_invoice_id,
    )


def list_echeqs_with_alerts(
    db: Session, status_filter: str | None = None, today: date | None = None
) -> list[EcheqOut]:
    """List eCheqs ordered by due date ascending, optionally filtered by status, with alert metadata."""
    ref_day = today or date.today()
    q = db.query(Echeq)
    if status_filter:
        q = q.filter(Echeq.status == status_filter)
    rows = q.order_by(Echeq.due_date.asc()).all()
    return [_to_out(r, ref_day) for r in rows]


def create_echeq(db: Session, payload: EcheqCreate) -> EcheqOut:
    """Create a new eCheq record or raise 409 if the eCheq number already exists."""
    if db.query(Echeq).filter(Echeq.echeq_number == payload.echeq_number).first():
        raise HTTPException(status_code=409, detail="eCheq number already exists")
    eq = Echeq(**payload.model_dump())
    db.add(eq)
    db.commit()
    db.refresh(eq)
    return _to_out(eq, date.today())


def update_echeq_status(db: Session, echeq_id: int, status: str) -> EcheqOut:
    """Update the status of an existing eCheq or raise 404 if not found."""
    eq = db.query(Echeq).filter(Echeq.id == echeq_id).first()
    if not eq:
        raise HTTPException(status_code=404, detail="eCheq not found")
    eq.status = status
    db.commit()
    db.refresh(eq)
    return _to_out(eq, date.today())
