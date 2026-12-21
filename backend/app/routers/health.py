# backend/app/routers/health.py
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import BankMovement, ImportDispatch
from app.odoo_client import OdooConnectionError, get_odoo_client
from app.services.echeqs import list_echeqs_with_alerts

router = APIRouter(prefix="/api", tags=["health"])


def _get_odoo_status(odoo) -> dict:
    """Return Odoo connectivity status without failing the endpoint if Odoo is down."""
    try:
        return odoo.ping()
    except OdooConnectionError as exc:
        return {"connected": False, "error": str(exc)}


@router.get("/health")
def health_check(odoo=Depends(get_odoo_client)):
    """Report API readiness and Odoo XML-RPC connectivity."""
    return {"status": "ok", "odoo": _get_odoo_status(odoo)}


@router.get("/dashboard")
def dashboard_summary(db: Session = Depends(get_db), odoo=Depends(get_odoo_client)):
    """Aggregate KPI totals across bank movements, eCheqs, dispatches, and Odoo status."""
    movements = db.query(BankMovement).all()
    confirmed_ars = sum(float(m.amount_ars) for m in movements if m.reconciliation_status == "confirmed")
    pending_ars = sum(float(m.amount_ars) for m in movements if m.reconciliation_status != "confirmed")
    echeqs = list_echeqs_with_alerts(db)
    echeqs_alert_count = sum(1 for e in echeqs if e.alert_flag)
    dispatches_count = db.query(ImportDispatch).count()

    return {
        "confirmed_ars": confirmed_ars,
        "pending_ars": pending_ars,
        "echeqs_alert_count": echeqs_alert_count,
        "dispatches_count": dispatches_count,
        "odoo": _get_odoo_status(odoo),
    }
