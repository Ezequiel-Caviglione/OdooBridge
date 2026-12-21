"use client";
import { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";

interface DispatchOut {
  id: number;
  dispatch_number: string;
  supplier_name: string;
  fob_total_usd: number;
  total_landed_ars: number;
  status: string;
  idempotent_replay: boolean;
  items: { sku: string; name: string; quantity: number; unit_cost_ars: number }[];
}

const SAMPLE_PAYLOAD = {
  idempotency_key: `imp-${Date.now()}`,
  dispatch_number: `26001IC04-${Math.floor(1000 + Math.random() * 9000)}`,
  supplier_name: "Midea Electric Appliances",
  exchange_rate: 1050,
  freight_ars: 250000,
  customs_tax_ars: 420000,
  items: [
    { sku: "HEL-INV-320", name: "Heladera No Frost Inverter 320L", quantity: 10, fob_unit_usd: 300 },
    { sku: "AA-SPLIT-3500", name: "Aire Acondicionado Split 3500W", quantity: 15, fob_unit_usd: 210 },
  ],
};

export default function ImportsPage() {
  const [dispatches, setDispatches] = useState<DispatchOut[]>([]);
  const [jsonInput, setJsonInput] = useState(JSON.stringify(SAMPLE_PAYLOAD, null, 2));
  const [msg, setMsg] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const loadDispatches = () => apiFetch<DispatchOut[]>("/api/imports").then(setDispatches);

  useEffect(() => {
    loadDispatches().catch(() => {});
  }, []);

  const handleSend = async () => {
    setLoading(true);
    setMsg(null);
    try {
      const res = await apiFetch<DispatchOut>("/api/imports/dispatch", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: jsonInput,
      });
      setMsg(
        res.idempotent_replay
          ? `Replay idempotente detectado para ${res.dispatch_number} (sin duplicar en Odoo)`
          : `Despacho ${res.dispatch_number} sincronizado con Odoo`
      );
      await loadDispatches();
    } catch (e: unknown) {
      setMsg(`Error: ${(e as Error).message}`);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-2xl font-bold">Importaciones & Logística → Odoo</h2>
          <p className="text-sm text-slate-500">Ingesta JSON, cálculo de costo nacionalizado e idempotencia</p>
        </div>
        <button
          onClick={() =>
            setJsonInput(
              JSON.stringify(
                {
                  ...SAMPLE_PAYLOAD,
                  idempotency_key: `imp-${Date.now()}`,
                  dispatch_number: `26001IC04-${Math.floor(1000 + Math.random() * 9000)}`,
                },
                null,
                2
              )
            )
          }
          className="px-3 py-2 bg-slate-200 hover:bg-slate-300 rounded-lg text-sm font-medium"
        >
          Nuevo ejemplo
        </button>
      </div>

      <div className="bg-white p-5 rounded-xl border border-slate-200 space-y-4">
        <textarea
          value={jsonInput}
          onChange={(e) => setJsonInput(e.target.value)}
          rows={11}
          className="w-full font-mono text-xs p-3 bg-slate-900 text-emerald-300 rounded-lg"
        />
        <div className="flex items-center gap-4">
          <button
            onClick={handleSend}
            disabled={loading}
            className="px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-lg text-sm font-medium disabled:opacity-50"
          >
            {loading ? "Sincronizando..." : "Enviar Despacho a Odoo"}
          </button>
          {msg && <span className="text-sm font-medium text-slate-700">{msg}</span>}
        </div>
      </div>

      <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
        <table className="w-full text-sm text-left">
          <thead className="bg-slate-100 text-slate-600">
            <tr>
              <th className="p-3">Despacho</th>
              <th className="p-3">Proveedor</th>
              <th className="p-3">FOB USD</th>
              <th className="p-3">Total Nacionalizado ARS</th>
              <th className="p-3">Estado</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {dispatches.map((d) => (
              <tr key={d.id}>
                <td className="p-3 font-mono font-medium">{d.dispatch_number}</td>
                <td className="p-3">{d.supplier_name}</td>
                <td className="p-3">USD {d.fob_total_usd.toLocaleString("es-AR")}</td>
                <td className="p-3 font-semibold">${d.total_landed_ars.toLocaleString("es-AR")}</td>
                <td className="p-3">
                  <span className="px-2 py-1 text-xs rounded-full bg-emerald-100 text-emerald-700">{d.status}</span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
