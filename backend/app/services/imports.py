# backend/app/services/imports.py
from decimal import Decimal, ROUND_HALF_UP
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models import ImportDispatch, IntegrationLog
from app.odoo_client import OdooConnectionError
from app.schemas import ImportDispatchCreate, ImportDispatchOut, ImportItemOut


def _to_out(dispatch: ImportDispatch, replay: bool = False) -> ImportDispatchOut:
    """Map an ImportDispatch ORM model to its API output schema."""
    return ImportDispatchOut(
        id=dispatch.id,
        dispatch_number=dispatch.dispatch_number,
        supplier_name=dispatch.supplier_name,
        fob_total_usd=float(dispatch.fob_total_usd),
        exchange_rate=float(dispatch.exchange_rate),
        freight_ars=float(dispatch.freight_ars),
        customs_tax_ars=float(dispatch.customs_tax_ars),
        total_landed_ars=float(dispatch.total_landed_ars),
        items=[ImportItemOut(**item) for item in dispatch.items_json],
        status=dispatch.status,
        idempotent_replay=replay,
        created_at=dispatch.created_at,
    )


def process_import_dispatch(db: Session, odoo, payload: ImportDispatchCreate) -> ImportDispatchOut:
    """Compute landed costs, sync products/stock to Odoo, and persist dispatch idempotently."""
    existing_log = (
        db.query(IntegrationLog)
        .filter(IntegrationLog.idempotency_key == payload.idempotency_key)
        .first()
    )
    if existing_log:
        if existing_log.status == "pending":
            raise HTTPException(status_code=409, detail="Dispatch is currently being processed")
        if existing_log.status == "success":
            dispatch = (
                db.query(ImportDispatch)
                .filter(ImportDispatch.dispatch_number == payload.dispatch_number)
                .first()
            )
            if dispatch:
                return _to_out(dispatch, replay=True)

    duplicate_dispatch = (
        db.query(ImportDispatch)
        .filter(ImportDispatch.dispatch_number == payload.dispatch_number)
        .first()
    )
    if duplicate_dispatch:
        raise HTTPException(status_code=409, detail=f"Dispatch {payload.dispatch_number} already exists")

    log = existing_log or IntegrationLog(
        idempotency_key=payload.idempotency_key,
        event_type="import_dispatch",
        payload_json=payload.model_dump(mode="json"),
        status="pending",
        attempts=1,
    )
    if not existing_log:
        db.add(log)
        db.commit()
        db.refresh(log)
    else:
        log.status = "pending"
        log.attempts += 1
        db.commit()

    fob_total_usd = sum(item.fob_unit_usd * item.quantity for item in payload.items)
    total_landed_ars = (
        (fob_total_usd * payload.exchange_rate) + payload.freight_ars + payload.customs_tax_ars
    ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    computed_items: list[dict] = []
    last_odoo_id: int | None = None
    try:
        for item in payload.items:
            item_fob = item.fob_unit_usd * item.quantity
            weight = item_fob / fob_total_usd
            item_landed = total_landed_ars * weight
            unit_cost_ars = (item_landed / item.quantity).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

            odoo_id = odoo.upsert_product_and_stock(
                sku=item.sku,
                name=item.name,
                unit_cost_ars=float(unit_cost_ars),
                qty=item.quantity,
            )
            last_odoo_id = odoo_id
            computed_items.append(
                {
                    "sku": item.sku,
                    "name": item.name,
                    "quantity": item.quantity,
                    "fob_unit_usd": float(item.fob_unit_usd),
                    "unit_cost_ars": float(unit_cost_ars),
                    "odoo_product_id": odoo_id,
                }
            )
    except OdooConnectionError as exc:
        log.status = "failed"
        log.error_message = str(exc)
        db.commit()
        raise HTTPException(status_code=502, detail=str(exc))

    dispatch = ImportDispatch(
        dispatch_number=payload.dispatch_number,
        supplier_name=payload.supplier_name,
        fob_total_usd=fob_total_usd,
        exchange_rate=payload.exchange_rate,
        freight_ars=payload.freight_ars,
        customs_tax_ars=payload.customs_tax_ars,
        total_landed_ars=total_landed_ars,
        items_json=computed_items,
        status="synced",
        odoo_picking_id=last_odoo_id,
    )
    db.add(dispatch)
    log.status = "success"
    log.odoo_record_id = last_odoo_id
    log.error_message = None
    db.commit()
    db.refresh(dispatch)
    return _to_out(dispatch, replay=False)
