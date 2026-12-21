# backend/app/routers/reconciliation.py
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import BankMovement
from app.odoo_client import get_odoo_client
from app.schemas import BankMovementOut
from app.services.reconciliation import confirm_reconciliation, ingest_and_match_csv

router = APIRouter(prefix="/api/reconciliation", tags=["reconciliation"])


@router.get("", response_model=list[BankMovementOut])
def list_movements(db: Session = Depends(get_db)):
    """List bank movements ordered by movement date and ID descending."""
    return db.query(BankMovement).order_by(BankMovement.movement_date.desc(), BankMovement.id.desc()).all()


@router.post("/upload", response_model=list[BankMovementOut])
async def upload_csv(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    odoo=Depends(get_odoo_client),
):
    """Upload a bank statement CSV and match rows against open Odoo invoices."""
    raw = await file.read()
    try:
        content = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=400, detail="CSV file must be UTF-8 encoded") from exc
    return ingest_and_match_csv(db, odoo, content)


@router.post("/{movement_id}/confirm", response_model=BankMovementOut)
def confirm_movement(
    movement_id: int,
    db: Session = Depends(get_db),
    odoo=Depends(get_odoo_client),
):
    """Register the matched customer payment in Odoo and confirm the bank movement."""
    return confirm_reconciliation(db, odoo, movement_id)
