# backend/app/odoo_client.py
from datetime import date
import logging
import time
from typing import Any, Callable, TypeVar
import xmlrpc.client

from app.config import get_settings

logger = logging.getLogger(__name__)

T = TypeVar("T")


class OdooConnectionError(Exception):
    """Raised when Odoo XML-RPC communication or authentication fails."""


class OdooClient:
    """XML-RPC client for Odoo 17 with incremental retry backoff."""

    def __init__(
        self,
        url: str,
        db: str,
        user: str,
        password: str,
        retry_delays: tuple[float, ...] = (0.5, 1.5),
    ):
        self.url = url.rstrip("/")
        self.db = db
        self.user = user
        self.password = password
        self.retry_delays = retry_delays
        self._uid: int | None = None

    def _common_proxy(self) -> xmlrpc.client.ServerProxy:
        return xmlrpc.client.ServerProxy(f"{self.url}/xmlrpc/2/common", allow_none=True)

    def _object_proxy(self) -> xmlrpc.client.ServerProxy:
        return xmlrpc.client.ServerProxy(f"{self.url}/xmlrpc/2/object", allow_none=True)

    def _with_retry(self, fn: Callable[[], T]) -> T:
        last_exc: Exception | None = None
        total_attempts = 1 + len(self.retry_delays)
        for attempt in range(total_attempts):
            try:
                return fn()
            except Exception as exc:
                last_exc = exc
                if attempt < len(self.retry_delays):
                    delay = self.retry_delays[attempt]
                    logger.warning(
                        "Odoo XML-RPC attempt %d/%d failed (%s); retrying in %.2fs",
                        attempt + 1,
                        total_attempts,
                        exc,
                        delay,
                    )
                    time.sleep(delay)
                else:
                    logger.error(
                        "Odoo XML-RPC attempt %d/%d failed (%s); no retries left",
                        attempt + 1,
                        total_attempts,
                        exc,
                    )
        raise OdooConnectionError(
            f"Odoo XML-RPC failed after {total_attempts} attempts: {last_exc}"
        ) from last_exc

    def _authenticate(self) -> int:
        if self._uid is not None:
            return self._uid

        uid = self._with_retry(
            lambda: self._common_proxy().authenticate(self.db, self.user, self.password, {})
        )
        if not uid:
            logger.error("Odoo authentication failed for user %s on db %s", self.user, self.db)
            raise OdooConnectionError("Invalid Odoo credentials")
        self._uid = int(uid)
        return self._uid

    def _execute(
        self,
        model: str,
        method: str,
        args: list[Any],
        kwargs: dict[str, Any] | None = None,
    ) -> Any:
        uid = self._authenticate()
        return self._with_retry(
            lambda: self._object_proxy().execute_kw(
                self.db, uid, self.password, model, method, args, kwargs or {}
            )
        )

    def ping(self) -> dict[str, Any]:
        """Verify Odoo server connectivity and authentication."""
        version_info = self._with_retry(lambda: self._common_proxy().version())
        uid = self._authenticate()
        return {
            "connected": True,
            "server_version": version_info.get("server_version", "unknown"),
            "uid": uid,
        }

    def _server_major(self) -> int:
        """Cached Odoo major version number (e.g. 17, 20)."""
        if not hasattr(self, "_major"):
            raw = self._with_retry(lambda: self._common_proxy().version()).get(
                "server_version", "0"
            )
            try:
                self._major = int(str(raw).split(".")[0])
            except ValueError:
                self._major = 0
        return self._major

    def _product_create_vals(self) -> dict[str, Any]:
        """Storable product fields: Odoo 18+ replaced type 'product' with 'consu' + is_storable."""
        if self._server_major() >= 18:
            return {"type": "consu", "is_storable": True}
        return {"type": "product"}

    def _execute_void(
        self, model: str, method: str, args: list[Any], kwargs: dict[str, Any] | None = None
    ) -> None:
        """Run a method that returns None, which Odoo's XML-RPC cannot marshal."""
        uid = self._authenticate()
        try:
            self._object_proxy().execute_kw(
                self.db, uid, self.password, model, method, args, kwargs or {}
            )
        except xmlrpc.client.Fault as exc:
            if "cannot marshal None" not in str(exc):
                raise OdooConnectionError(str(exc))

    def get_open_invoices(self) -> list[dict[str, Any]]:
        """Return posted customer invoices that remain unpaid or partially paid."""
        invoices = self._execute(
            "account.move",
            "search_read",
            [
                [
                    ["move_type", "=", "out_invoice"],
                    ["state", "=", "posted"],
                    ["payment_state", "in", ["not_paid", "partial"]],
                ]
            ],
            {"fields": ["id", "name", "partner_id", "amount_residual", "amount_total"]},
        )
        partner_ids = list({inv["partner_id"][0] for inv in invoices if inv.get("partner_id")})
        partners_by_id: dict[int, dict[str, Any]] = {}
        if partner_ids:
            partners = self._execute(
                "res.partner",
                "read",
                [partner_ids],
                {"fields": ["id", "name", "vat"]},
            )
            partners_by_id = {p["id"]: p for p in partners}

        result: list[dict[str, Any]] = []
        for inv in invoices:
            pid = inv["partner_id"][0] if inv.get("partner_id") else None
            partner = partners_by_id.get(pid, {}) if pid else {}
            raw_vat = (partner.get("vat") or "").replace("-", "").replace("AR", "").strip()
            result.append(
                {
                    "id": inv["id"],
                    "name": inv["name"],
                    "partner_id": pid,
                    "partner_name": partner.get("name", ""),
                    "cuit": raw_vat,
                    "amount_residual": float(inv["amount_residual"]),
                    "amount_total": float(inv["amount_total"]),
                }
            )
        return result

    def upsert_product_and_stock(
        self, sku: str, name: str, unit_cost_ars: float, qty: int
    ) -> int:
        """Create or update a storable product and add stock to the internal location."""
        existing = self._execute(
            "product.product",
            "search",
            [[["default_code", "=", sku]]],
            {"limit": 1},
        )
        if existing:
            product_id = int(existing[0])
            self._execute(
                "product.product", "write", [[product_id], {"standard_price": unit_cost_ars}]
            )
        else:
            product_id = int(
                self._execute(
                    "product.product",
                    "create",
                    [
                        {
                            "name": name,
                            "default_code": sku,
                            **self._product_create_vals(),
                            "standard_price": unit_cost_ars,
                        }
                    ],
                )
            )

        locations = self._execute(
            "stock.location",
            "search",
            [[["usage", "=", "internal"]]],
            {"limit": 1},
        )
        if locations:
            location_id = int(locations[0])
            quant_ids = self._execute(
                "stock.quant",
                "search",
                [[["product_id", "=", product_id], ["location_id", "=", location_id]]],
                {"limit": 1},
            )
            if quant_ids:
                current = self._execute("stock.quant", "read", [quant_ids, ["quantity"]])[0][
                    "quantity"
                ]
                self._execute(
                    "stock.quant",
                    "write",
                    [quant_ids, {"inventory_quantity": float(current) + float(qty)}],
                )
                self._execute_void("stock.quant", "action_apply_inventory", [quant_ids])
            else:
                qid = self._execute(
                    "stock.quant",
                    "create",
                    [
                        {
                            "product_id": product_id,
                            "location_id": location_id,
                            "inventory_quantity": float(qty),
                        }
                    ],
                )
                self._execute_void("stock.quant", "action_apply_inventory", [[qid]])
        return product_id

    def register_payment(
        self, invoice_id: int, amount_ars: float, ref: str, payment_date: date
    ) -> int:
        """Register and post a customer payment against an Odoo invoice."""
        wizard_id = self._execute(
            "account.payment.register",
            "create",
            [
                {
                    "amount": float(amount_ars),
                    "payment_date": payment_date.isoformat(),
                    "communication": ref,
                }
            ],
            {"context": {"active_model": "account.move", "active_ids": [invoice_id]}},
        )
        self._execute("account.payment.register", "action_create_payments", [[wizard_id]])
        return int(wizard_id)


def get_odoo_client() -> OdooClient:
    """Build an OdooClient configured from application settings."""
    s = get_settings()
    return OdooClient(url=s.odoo_url, db=s.odoo_db, user=s.odoo_user, password=s.odoo_password)
