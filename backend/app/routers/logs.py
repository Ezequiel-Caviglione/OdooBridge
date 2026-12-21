# backend/app/routers/logs.py
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import IntegrationLog
from app.schemas import IntegrationLogOut

router = APIRouter(prefix="/api/logs", tags=["logs"])


@router.get("", response_model=list[IntegrationLogOut])
def list_logs(db: Session = Depends(get_db)):
    """List the 100 most recent integration audit log entries."""
    return db.query(IntegrationLog).order_by(IntegrationLog.created_at.desc()).limit(100).all()
