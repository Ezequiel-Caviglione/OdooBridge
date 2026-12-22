# backend/tests/test_odoo_client.py
from datetime import date
import logging
import pytest
from app.odoo_client import OdooClient, OdooConnectionError, get_odoo_client


def test_retry_succeeds_on_second_attempt(monkeypatch):
    calls = {"count": 0}

    class FakeProxy:
        def version(self):
            calls["count"] += 1
            if calls["count"] == 1:
                raise ConnectionRefusedError("Odoo starting up")
            return {"server_version": "17.0"}

        def authenticate(self, db, user, pwd, ctx):
            return 2

    client = OdooClient("http://odoo:8069", "odoo", "admin", "admin", retry_delays=(0.0, 0.0))
    monkeypatch.setattr(client, "_common_proxy", lambda: FakeProxy())

    info = client.ping()
    assert info["connected"] is True
    assert info["server_version"] == "17.0"
    assert info["uid"] == 2
    assert calls["count"] == 2


def test_retry_exhausted_raises_odoo_connection_error(monkeypatch):
    class FailingProxy:
        def version(self):
            raise ConnectionRefusedError("Down")

    client = OdooClient("http://odoo:8069", "odoo", "admin", "admin", retry_delays=(0.0, 0.0))
    monkeypatch.setattr(client, "_common_proxy", lambda: FailingProxy())

    with pytest.raises(OdooConnectionError):
        client.ping()


def test_default_backoff_sleeps_and_logs_attempts(monkeypatch, caplog):
    sleep_calls: list[float] = []
    attempts = {"count": 0}

    class FailingProxy:
        def version(self):
            attempts["count"] += 1
            raise ConnectionRefusedError("Temporary error")

    monkeypatch.setattr("app.odoo_client.time.sleep", lambda s: sleep_calls.append(s))
    client = OdooClient("http://odoo:8069/", "odoo", "admin", "admin")
    assert client.url == "http://odoo:8069"
    assert client.retry_delays == (0.5, 1.5)
    monkeypatch.setattr(client, "_common_proxy", lambda: FailingProxy())

    with caplog.at_level(logging.WARNING, logger="app.odoo_client"):
        with pytest.raises(OdooConnectionError, match="3 attempts"):
            client.ping()

    assert attempts["count"] == 3
    assert sleep_calls == [0.5, 1.5]
    assert len(caplog.records) >= 3


def test_authenticate_invalid_credentials_raises(monkeypatch):
    class BadAuthProxy:
        def authenticate(self, db, user, pwd, ctx):
            return False

    client = OdooClient("http://odoo:8069", "odoo", "admin", "bad", retry_delays=(0.0, 0.0))
    monkeypatch.setattr(client, "_common_proxy", lambda: BadAuthProxy())

    with pytest.raises(OdooConnectionError, match="Invalid Odoo credentials"):
        client._authenticate()


def test_get_open_invoices_normalizes_cuit(monkeypatch):
    class FakeObjectProxy:
        def execute_kw(self, db, uid, pwd, model, method, args, kwargs):
            if model == "account.move" and method == "search_read":
                return [
                    {
                        "id": 101,
                        "name": "FAC-A-0001",
                        "partner_id": [10, "Electro Sur"],
                        "amount_residual": 1500.5,
                        "amount_total": 2000.0,
                    },
                    {
                        "id": 102,
                        "name": "FAC-A-0002",
                        "partner_id": False,
                        "amount_residual": 500.0,
                        "amount_total": 500.0,
                    },
                ]
            if model == "res.partner" and method == "read":
                return [{"id": 10, "name": "Electro Sur S.R.L.", "vat": "AR 30-71122334-4"}]
            raise AssertionError(f"Unexpected call: {model}.{method}")

    client = OdooClient("http://odoo:8069", "odoo", "admin", "admin", retry_delays=(0.0, 0.0))
    client._uid = 2
    monkeypatch.setattr(client, "_object_proxy", lambda: FakeObjectProxy())

    invoices = client.get_open_invoices()
    assert invoices == [
        {
            "id": 101,
            "name": "FAC-A-0001",
            "partner_id": 10,
            "partner_name": "Electro Sur S.R.L.",
            "cuit": "30711223344",
            "amount_residual": 1500.5,
            "amount_total": 2000.0,
        },
        {
            "id": 102,
            "name": "FAC-A-0002",
            "partner_id": None,
            "partner_name": "",
            "cuit": "",
            "amount_residual": 500.0,
            "amount_total": 500.0,
        },
    ]


def test_upsert_product_and_stock_creates_new_without_with_context(monkeypatch):
    calls: list[tuple] = []

    class FakeObjectProxy:
        def execute_kw(self, db, uid, pwd, model, method, args, kwargs):
            calls.append((model, method, args, kwargs))
            if model == "product.product" and method == "search":
                return []
            if model == "product.product" and method == "create":
                return 42
            if model == "stock.location" and method == "search":
                return [8]
            if model == "stock.quant" and method == "search":
                return []
            if model == "stock.quant" and method == "create":
                return 77
            if model == "stock.quant" and method == "action_apply_inventory":
                return True
            raise AssertionError(f"Unexpected call: {model}.{method}")

    client = OdooClient("http://odoo:8069", "odoo", "admin", "admin", retry_delays=(0.0, 0.0))
    client._uid = 2
    monkeypatch.setattr(client, "_object_proxy", lambda: FakeObjectProxy())
    monkeypatch.setattr(
        client, "_common_proxy", lambda: type("P", (), {"version": lambda self: {"server_version": "17.0"}})()
    )

    pid = client.upsert_product_and_stock("SKU-1", "Widget", 1200.0, 5)
    assert pid == 42
    assert all(method != "with_context" for _, method, _, _ in calls)
    assert ("stock.quant", "create", [{"product_id": 42, "location_id": 8, "inventory_quantity": 5.0}], {}) in calls
    assert ("stock.quant", "action_apply_inventory", [[77]], {}) in calls


def test_upsert_product_and_stock_updates_existing(monkeypatch):
    calls: list[tuple] = []

    class FakeObjectProxy:
        def execute_kw(self, db, uid, pwd, model, method, args, kwargs):
            calls.append((model, method, args, kwargs))
            if model == "product.product" and method == "search":
                return [42]
            if model == "product.product" and method == "write":
                return True
            if model == "stock.location" and method == "search":
                return [8]
            if model == "stock.quant" and method == "search":
                return [99]
            if model == "stock.quant" and method == "read":
                return [{"id": 99, "quantity": 10.0}]
            if model == "stock.quant" and method == "write":
                return True
            if model == "stock.quant" and method == "action_apply_inventory":
                return True
            raise AssertionError(f"Unexpected call: {model}.{method}")

    client = OdooClient("http://odoo:8069", "odoo", "admin", "admin", retry_delays=(0.0, 0.0))
    client._uid = 2
    monkeypatch.setattr(client, "_object_proxy", lambda: FakeObjectProxy())

    pid = client.upsert_product_and_stock("SKU-1", "Widget", 1500.0, 5)
    assert pid == 42
    assert ("product.product", "write", [[42], {"standard_price": 1500.0}], {}) in calls
    assert ("stock.quant", "write", [[99], {"inventory_quantity": 15.0}], {}) in calls
    assert ("stock.quant", "action_apply_inventory", [[99]], {}) in calls


def test_register_payment(monkeypatch):
    calls: list[tuple] = []

    class FakeObjectProxy:
        def execute_kw(self, db, uid, pwd, model, method, args, kwargs):
            calls.append((model, method, args, kwargs))
            if model == "account.payment.register" and method == "create":
                return 321
            if model == "account.payment.register" and method == "action_create_payments":
                return True
            raise AssertionError(f"Unexpected call: {model}.{method}")

    client = OdooClient("http://odoo:8069", "odoo", "admin", "admin", retry_delays=(0.0, 0.0))
    client._uid = 2
    monkeypatch.setattr(client, "_object_proxy", lambda: FakeObjectProxy())

    wizard_id = client.register_payment(101, 50000.0, "TRANSF-001", date(2026, 12, 20))
    assert wizard_id == 321
    assert (
        "account.payment.register",
        "create",
        [{"amount": 50000.0, "payment_date": "2026-12-20", "communication": "TRANSF-001"}],
        {"context": {"active_model": "account.move", "active_ids": [101]}},
    ) in calls
    assert ("account.payment.register", "action_create_payments", [[321]], {}) in calls


def test_get_odoo_client_uses_settings(monkeypatch):
    class FakeSettings:
        odoo_url = "http://odoo-test:8069"
        odoo_db = "test_db"
        odoo_user = "test_user"
        odoo_password = "test_password"

    monkeypatch.setattr("app.odoo_client.get_settings", lambda: FakeSettings())
    client = get_odoo_client()
    assert isinstance(client, OdooClient)
    assert client.url == "http://odoo-test:8069"
    assert client.db == "test_db"
    assert client.user == "test_user"
    assert client.password == "test_password"
