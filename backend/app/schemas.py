# backend/app/schemas.py
from datetime import date, datetime
from decimal import Decimal
from pydantic import BaseModel, Field


class ImportItemIn(BaseModel):
    sku: str = Field(..., min_length=1, max_length=64)
    name: str = Field(..., min_length=1, max_length=150)
    quantity: int = Field(..., gt=0)
    fob_unit_usd: Decimal = Field(..., gt=0)


class ImportDispatchCreate(BaseModel):
    idempotency_key: str = Field(..., min_length=4, max_length=128)
    dispatch_number: str = Field(..., min_length=2, max_length=64)
    supplier_name: str = Field(..., min_length=2, max_length=150)
    exchange_rate: Decimal = Field(..., gt=0)
    freight_ars: Decimal = Field(..., ge=0)
    customs_tax_ars: Decimal = Field(..., ge=0)
    items: list[ImportItemIn] = Field(..., min_length=1)


class ImportItemOut(BaseModel):
    sku: str
    name: str
    quantity: int
    fob_unit_usd: float
    unit_cost_ars: float
    odoo_product_id: int | None = None


class ImportDispatchOut(BaseModel):
    id: int
    dispatch_number: str
    supplier_name: str
    fob_total_usd: float
    exchange_rate: float
    freight_ars: float
    customs_tax_ars: float
    total_landed_ars: float
    items: list[ImportItemOut]
    status: str
    idempotent_replay: bool = False
    created_at: datetime


class BankMovementOut(BaseModel):
    id: int
    external_ref: str
    movement_date: date
    cuit: str | None
    description: str
    amount_ars: float
    payment_type: str
    reconciliation_status: str
    odoo_invoice_id: int | None
    odoo_invoice_ref: str | None
    odoo_payment_id: int | None


class EcheqCreate(BaseModel):
    echeq_number: str = Field(..., min_length=3, max_length=64)
    issuer_cuit: str = Field(..., min_length=11, max_length=11)
    issuer_name: str = Field(..., min_length=2, max_length=150)
    amount_ars: Decimal = Field(..., gt=0)
    issue_date: date
    due_date: date
    status: str = Field(default="en_cartera", pattern="^(en_cartera|depositado|acreditado|rechazado)$")
    odoo_invoice_id: int | None = None


class EcheqStatusUpdate(BaseModel):
    status: str = Field(..., pattern="^(en_cartera|depositado|acreditado|rechazado)$")


class EcheqOut(BaseModel):
    id: int
    echeq_number: str
    issuer_cuit: str
    issuer_name: str
    amount_ars: float
    issue_date: date
    due_date: date
    status: str
    alert_flag: bool
    alert_reason: str | None
    odoo_invoice_id: int | None


class IntegrationLogOut(BaseModel):
    id: int
    idempotency_key: str
    event_type: str
    odoo_record_id: int | None
    status: str
    error_message: str | None
    attempts: int
    created_at: datetime
