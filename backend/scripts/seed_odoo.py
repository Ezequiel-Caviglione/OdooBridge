# backend/scripts/seed_odoo.py
"""Seed Odoo 17 with Argentine wholesale customers, appliance products, open invoices, and sample eCheqs."""
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
import sys

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.db import Base, SessionLocal, engine
from app.models import Echeq
from app.odoo_client import get_odoo_client

CUSTOMERS = [
    {"name": "Electro Sur S.R.L.", "vat": "30711223344", "email": "pagos@electrosur.com.ar"},
    {"name": "Hogar Norte S.A.", "vat": "30719988776", "email": "admin@hogarnorte.com.ar"},
    {"name": "Distribuidora Oeste S.A.", "vat": "30715554443", "email": "cuentas@distrioeste.com.ar"},
]

PRODUCTS = [
    {
        "default_code": "HEL-INV-320",
        "name": "Heladera No Frost Inverter 320L",
        "list_price": 750000.0,
        "standard_price": 450000.0,
    },
    {
        "default_code": "AA-SPLIT-3500",
        "name": "Aire Acondicionado Split 3500W",
        "list_price": 520000.0,
        "standard_price": 310000.0,
    },
]

INVOICES_SPEC = [
    ("30711223344", "HEL-INV-320", 2, 750000.0),
    ("30719988776", "AA-SPLIT-3500", 2, 425000.0),
]


def _get_or_create_record(odoo, model: str, domain: list, create_vals: dict) -> int:
    """Find an existing Odoo record by domain or create it and return its ID."""
    found = odoo._execute(model, "search", [domain], {"limit": 1})
    if found:
        return int(found[0])
    return int(odoo._execute(model, "create", [create_vals]))


def _seed_sample_echeqs(db) -> None:
    """Insert sample Argentine wholesale eCheqs idempotently."""
    today = date.today()
    sample_echeqs = [
        Echeq(
            echeq_number="ECHQ-00192837",
            issuer_cuit="30711223344",
            issuer_name="Electro Sur S.R.L.",
            amount_ars=Decimal("650000.00"),
            issue_date=today - timedelta(days=20),
            due_date=today + timedelta(days=3),
            status="en_cartera",
        ),
        Echeq(
            echeq_number="ECHQ-00192899",
            issuer_cuit="30719988776",
            issuer_name="Hogar Norte S.A.",
            amount_ars=Decimal("420000.00"),
            issue_date=today - timedelta(days=15),
            due_date=today + timedelta(days=18),
            status="depositado",
        ),
        Echeq(
            echeq_number="ECHQ-00192701",
            issuer_cuit="30715554443",
            issuer_name="Distribuidora Oeste S.A.",
            amount_ars=Decimal("310000.00"),
            issue_date=today - timedelta(days=30),
            due_date=today - timedelta(days=2),
            status="rechazado",
        ),
    ]
    for eq in sample_echeqs:
        if not db.query(Echeq).filter(Echeq.echeq_number == eq.echeq_number).first():
            db.add(eq)
    db.commit()


def seed_all() -> None:
    """Seed Odoo master data, open invoices, and local sample eCheqs."""
    Base.metadata.create_all(bind=engine)
    odoo = get_odoo_client()
    uid = odoo._authenticate()
    print(f"Connected to Odoo uid={uid}")

    partner_ids = {
        c["vat"]: _get_or_create_record(
            odoo, "res.partner", [["vat", "=", c["vat"]]], {**c, "customer_rank": 1}
        )
        for c in CUSTOMERS
    }

    product_ids = {
        p["default_code"]: _get_or_create_record(
            odoo,
            "product.product",
            [["default_code", "=", p["default_code"]]],
            {**p, **odoo._product_create_vals()},
        )
        for p in PRODUCTS
    }

    for vat, sku, qty, price in INVOICES_SPEC:
        pid = partner_ids[vat]
        existing = odoo._execute(
            "account.move",
            "search",
            [[["partner_id", "=", pid], ["move_type", "=", "out_invoice"], ["state", "=", "posted"]]],
            {"limit": 1},
        )
        if not existing:
            move_id = odoo._execute(
                "account.move",
                "create",
                [
                    {
                        "move_type": "out_invoice",
                        "partner_id": pid,
                        "invoice_line_ids": [
                            (0, 0, {"product_id": product_ids[sku], "quantity": qty, "price_unit": price})
                        ],
                    }
                ],
            )
            odoo._execute("account.move", "action_post", [[move_id]])

    db = SessionLocal()
    try:
        _seed_sample_echeqs(db)
    finally:
        db.close()

    print("Seed completed successfully.")


if __name__ == "__main__":
    try:
        seed_all()
    except Exception as exc:
        print(f"Seed failed: {exc}", file=sys.stderr)
        sys.exit(1)
