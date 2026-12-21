# backend/app/routers/echeqs.py
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db import get_db
from app.schemas import EcheqCreate, EcheqOut, EcheqStatusUpdate
from app.services.echeqs import create_echeq, list_echeqs_with_alerts, update_echeq_status

router = APIRouter(prefix="/api/echeqs", tags=["echeqs"])


@router.get("", response_model=list[EcheqOut])
def list_echeqs(status: str | None = Query(default=None), db: Session = Depends(get_db)):
    """List eCheqs ordered by due date with optional status filter and alert metadata."""
    return list_echeqs_with_alerts(db, status_filter=status)


@router.post("", response_model=EcheqOut)
def add_echeq(payload: EcheqCreate, db: Session = Depends(get_db)):
    """Create a new eCheq record."""
    return create_echeq(db, payload)


@router.patch("/{echeq_id}/status", response_model=EcheqOut)
def patch_echeq_status(echeq_id: int, payload: EcheqStatusUpdate, db: Session = Depends(get_db)):
    """Update the lifecycle status of an existing eCheq."""
    return update_echeq_status(db, echeq_id, payload.status)
