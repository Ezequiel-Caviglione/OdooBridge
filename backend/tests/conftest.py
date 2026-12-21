# backend/tests/conftest.py
from datetime import date
from decimal import Decimal
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base
import app.models  # noqa: F401


@pytest.fixture()
def db_session():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = TestingSession()
    try:
        yield session
    finally:
        session.close()


class MockOdooClient:
    def __init__(self):
        self.synced_products = []
        self.registered_payments = []
        self.open_invoices = [
            {
                "id": 101,
                "name": "FAC-A-0001",
                "partner_id": 10,
                "partner_name": "Electro Sur S.R.L.",
                "cuit": "30711223344",
                "amount_residual": 1500000.00,
                "amount_total": 1500000.00,
            },
            {
                "id": 102,
                "name": "FAC-A-0002",
                "partner_id": 11,
                "partner_name": "Hogar Norte S.A.",
                "cuit": "30719988776",
                "amount_residual": 850000.00,
                "amount_total": 850000.00,
            },
        ]

    def ping(self) -> dict:
        return {"connected": True, "server_version": "17.0-mock", "uid": 2}

    def get_open_invoices(self) -> list[dict]:
        return list(self.open_invoices)

    def upsert_product_and_stock(self, sku: str, name: str, unit_cost_ars: float, qty: int) -> int:
        record_id = 500 + len(self.synced_products)
        self.synced_products.append(
            {"id": record_id, "sku": sku, "name": name, "unit_cost_ars": unit_cost_ars, "qty": qty}
        )
        return record_id

    def register_payment(self, invoice_id: int, amount_ars: float, ref: str, payment_date: date) -> int:
        payment_id = 900 + len(self.registered_payments)
        self.registered_payments.append(
            {"id": payment_id, "invoice_id": invoice_id, "amount_ars": amount_ars, "ref": ref, "date": str(payment_date)}
        )
        return payment_id


@pytest.fixture()
def mock_odoo():
    return MockOdooClient()
