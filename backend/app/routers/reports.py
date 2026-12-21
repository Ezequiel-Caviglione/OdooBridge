# backend/app/routers/reports.py
from fastapi import APIRouter, Depends
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.db import get_db
from app.services.reports import build_excel_report

router = APIRouter(prefix="/api/reports", tags=["reports"])


@router.get("/export")
def export_excel(db: Session = Depends(get_db)):
    """Generate and download the 3-sheet Excel report."""
    xlsx = build_excel_report(db)
    return Response(
        content=xlsx,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="odoobridge-reporte.xlsx"'},
    )
