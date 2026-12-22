# backend/tests/test_api.py
from datetime import date, timedelta
import io
import openpyxl
import pytest
from fastapi.testclient import TestClient

from app.db import get_db
from app.main import app
from app.models import Echeq
from app.odoo_client import OdooConnectionError, get_odoo_client
from scripts import seed_odoo


@pytest.fixture()
def api_client(db_session, mock_odoo):
    """Provide a FastAPI TestClient wired to the in-memory DB and mock Odoo client."""
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_odoo_client] = lambda: mock_odoo
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


def test_health_endpoint_connected_and_disconnected(api_client, mock_odoo):
    res = api_client.get("/api/health")
    assert res.status_code == 200
    assert res.json() == {
        "status": "ok",
        "odoo": {"connected": True, "server_version": "17.0-mock", "uid": 2},
    }

    def fail_ping():
        raise OdooConnectionError("Odoo unreachable")

    mock_odoo.ping = fail_ping
    res_down = api_client.get("/api/health")
    assert res_down.status_code == 200
    assert res_down.json() == {
        "status": "ok",
        "odoo": {"connected": False, "error": "Odoo unreachable"},
    }


def test_dashboard_and_excel_endpoint(db_session, mock_odoo):
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_odoo_client] = lambda: mock_odoo
    try:
        client = TestClient(app)
        res = client.get("/api/dashboard")
        assert res.status_code == 200
        data = res.json()
        assert data["odoo"]["connected"] is True

        xlsx = client.get("/api/reports/export")
        assert xlsx.status_code == 200
        assert "spreadsheetml" in xlsx.headers["content-type"]
        wb = openpyxl.load_workbook(io.BytesIO(xlsx.content))
        assert wb.sheetnames == ["Cobranzas", "eCheqs", "Importaciones"]
    finally:
        app.dependency_overrides.clear()


def test_imports_dispatch_list_and_logs(api_client):
    payload = {
        "idempotency_key": "api-imp-001",
        "dispatch_number": "26001IC04009999A",
        "supplier_name": "Shenzhen Cooling Co.",
        "exchange_rate": 1100.0,
        "freight_ars": 200000.0,
        "customs_tax_ars": 100000.0,
        "items": [
            {"sku": "HEL-INV-320", "name": "Heladera No Frost 320L", "quantity": 2, "fob_unit_usd": 500.0}
        ],
    }
    res = api_client.post("/api/imports/dispatch", json=payload)
    assert res.status_code == 200
    created = res.json()
    assert created["dispatch_number"] == "26001IC04009999A"
    assert created["total_landed_ars"] == 1400000.0
    assert created["idempotent_replay"] is False

    replay = api_client.post("/api/imports/dispatch", json=payload)
    assert replay.status_code == 200
    assert replay.json()["idempotent_replay"] is True

    listed = api_client.get("/api/imports")
    assert listed.status_code == 200
    assert len(listed.json()) == 1
    assert listed.json()[0]["dispatch_number"] == "26001IC04009999A"

    logs = api_client.get("/api/logs")
    assert logs.status_code == 200
    assert len(logs.json()) == 1
    assert logs.json()[0]["idempotency_key"] == "api-imp-001"
    assert logs.json()[0]["status"] == "success"


def test_reconciliation_upload_list_confirm_and_dashboard_kpis(api_client):
    csv_body = (
        "external_ref,movement_date,cuit,description,amount_ars,payment_type\n"
        "MOV-101,2026-12-10,30711223344,Transferencia Electro Sur FAC-A-0001,1500000.00,transfer\n"
        "MOV-102,2026-12-11,30719988776,Pago parcial Hogar Norte,400000.00,transfer\n"
    )
    upload = api_client.post(
        "/api/reconciliation/upload",
        files={"file": ("extracto.csv", csv_body.encode("utf-8"), "text/csv")},
    )
    assert upload.status_code == 200
    rows = upload.json()
    assert len(rows) == 2
    assert rows[0]["reconciliation_status"] == "matched_exact"
    assert rows[1]["reconciliation_status"] == "matched_partial"

    listed = api_client.get("/api/reconciliation")
    assert listed.status_code == 200
    assert [r["external_ref"] for r in listed.json()] == ["MOV-102", "MOV-101"]

    mov_101 = next(r for r in rows if r["external_ref"] == "MOV-101")
    confirmed = api_client.post(f"/api/reconciliation/{mov_101['id']}/confirm")
    assert confirmed.status_code == 200
    assert confirmed.json()["reconciliation_status"] == "confirmed"
    assert confirmed.json()["odoo_payment_id"] is not None

    dash = api_client.get("/api/dashboard").json()
    assert dash["confirmed_ars"] == 1500000.0
    assert dash["pending_ars"] == 400000.0

    bad_upload = api_client.post(
        "/api/reconciliation/upload",
        files={"file": ("bad.csv", b"\xff\xfe\x00\x00", "text/csv")},
    )
    assert bad_upload.status_code == 400


def test_echeqs_create_filter_status_patch_and_dashboard_alerts(api_client):
    today = date.today()
    payload = {
        "echeq_number": "ECHQ-777001",
        "issuer_cuit": "30711223344",
        "issuer_name": "Electro Sur S.R.L.",
        "amount_ars": 500000.00,
        "issue_date": (today - timedelta(days=5)).isoformat(),
        "due_date": (today + timedelta(days=2)).isoformat(),
        "status": "en_cartera",
    }
    created = api_client.post("/api/echeqs", json=payload)
    assert created.status_code == 200
    eq = created.json()
    assert eq["alert_flag"] is True

    filtered = api_client.get("/api/echeqs?status=en_cartera")
    assert filtered.status_code == 200
    assert len(filtered.json()) == 1

    empty_filter = api_client.get("/api/echeqs?status=depositado")
    assert empty_filter.status_code == 200
    assert empty_filter.json() == []

    dash = api_client.get("/api/dashboard").json()
    assert dash["echeqs_alert_count"] == 1

    patched = api_client.patch(f"/api/echeqs/{eq['id']}/status", json={"status": "acreditado"})
    assert patched.status_code == 200
    assert patched.json()["status"] == "acreditado"
    assert patched.json()["alert_flag"] is False


def test_seed_odoo_is_idempotent(db_session, monkeypatch):
    class FakeSeedOdoo:
        def __init__(self):
            self.calls = []
            self.partners = {}
            self.products = {}
            self.invoices = set()

        def _authenticate(self):
            return 2

        def _product_create_vals(self):
            return {"type": "product"}

        def _execute(self, model, method, args, kwargs=None):
            self.calls.append((model, method))
            if model == "res.partner" and method == "search":
                vat = args[0][0][2]
                return [self.partners[vat]] if vat in self.partners else []
            if model == "res.partner" and method == "create":
                vat = args[0]["vat"]
                pid = len(self.partners) + 10
                self.partners[vat] = pid
                return pid
            if model == "product.product" and method == "search":
                sku = args[0][0][2]
                return [self.products[sku]] if sku in self.products else []
            if model == "product.product" and method == "create":
                sku = args[0]["default_code"]
                pid = len(self.products) + 20
                self.products[sku] = pid
                return pid
            if model == "account.move" and method == "search":
                partner_id = args[0][0][2]
                return [100 + partner_id] if partner_id in self.invoices else []
            if model == "account.move" and method == "create":
                partner_id = args[0]["partner_id"]
                self.invoices.add(partner_id)
                return 100 + partner_id
            if model == "account.move" and method == "action_post":
                return True
            raise AssertionError(f"Unexpected Odoo call: {model}.{method}")

    fake_odoo = FakeSeedOdoo()

    class NonClosingSession:
        def __init__(self, inner):
            self._inner = inner

        def __getattr__(self, name):
            return getattr(self._inner, name)

        def close(self):
            pass

    monkeypatch.setattr(seed_odoo, "get_odoo_client", lambda: fake_odoo)
    monkeypatch.setattr(seed_odoo, "SessionLocal", lambda: NonClosingSession(db_session))
    monkeypatch.setattr(seed_odoo.Base.metadata, "create_all", lambda bind: None)

    seed_odoo.seed_all()
    seed_odoo.seed_all()

    assert len(fake_odoo.partners) == 3
    assert len(fake_odoo.products) == 2
    assert len(fake_odoo.invoices) == 2
    assert db_session.query(Echeq).count() == 3
