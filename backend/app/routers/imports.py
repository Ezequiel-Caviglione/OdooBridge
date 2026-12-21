# backend/app/routers/imports.py
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import ImportDispatch
from app.odoo_client import get_odoo_client
from app.schemas import ImportDispatchCreate, ImportDispatchOut
from app.services.imports import _to_out, process_import_dispatch

router = APIRouter(prefix="/api/imports", tags=["imports"])


@router.get("", response_model=list[ImportDispatchOut])
def list_dispatches(db: Session = Depends(get_db)):
    """List persisted import dispatches ordered from newest to oldest."""
    rows = db.query(ImportDispatch).order_by(ImportDispatch.created_at.desc()).all()
    return [_to_out(r) for r in rows]


@router.post("/dispatch", response_model=ImportDispatchOut)
def create_dispatch(
    payload: ImportDispatchCreate,
    db: Session = Depends(get_db),
    odoo=Depends(get_odoo_client),
):
    """Calculate landed costs, sync products/stock to Odoo, and persist dispatch idempotently."""
    return process_import_dispatch(db, odoo, payload)
