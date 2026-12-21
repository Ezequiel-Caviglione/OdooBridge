# backend/app/models.py
from datetime import date, datetime, timezone
from decimal import Decimal
from sqlalchemy import (
    JSON,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class IntegrationLog(Base):
    __tablename__ = "integration_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    idempotency_key: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    event_type: Mapped[str] = mapped_column(String(50), nullable=False)
    payload_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    odoo_record_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ImportDispatch(Base):
    __tablename__ = "import_dispatches"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    dispatch_number: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    supplier_name: Mapped[str] = mapped_column(String(150), nullable=False)
    fob_total_usd: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    exchange_rate: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    freight_ars: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    customs_tax_ars: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    total_landed_ars: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    items_json: Mapped[list] = mapped_column(JSON, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="synced")
    odoo_picking_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class BankMovement(Base):
    __tablename__ = "bank_movements"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    external_ref: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    movement_date: Mapped[date] = mapped_column(Date, nullable=False)
    cuit: Mapped[str | None] = mapped_column(String(11), nullable=True, index=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    amount_ars: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    payment_type: Mapped[str] = mapped_column(String(20), nullable=False)
    reconciliation_status: Mapped[str] = mapped_column(String(30), nullable=False, default="unmatched")
    odoo_invoice_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    odoo_invoice_ref: Mapped[str | None] = mapped_column(String(64), nullable=True)
    odoo_payment_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    echeqs: Mapped[list["Echeq"]] = relationship("Echeq", back_populates="bank_movement")


class Echeq(Base):
    __tablename__ = "echeqs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    echeq_number: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    issuer_cuit: Mapped[str] = mapped_column(String(11), nullable=False, index=True)
    issuer_name: Mapped[str] = mapped_column(String(150), nullable=False)
    amount_ars: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    issue_date: Mapped[date] = mapped_column(Date, nullable=False)
    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="en_cartera")
    odoo_invoice_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    bank_movement_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("bank_movements.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    bank_movement: Mapped[BankMovement | None] = relationship("BankMovement", back_populates="echeqs")
