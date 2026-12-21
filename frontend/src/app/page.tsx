"use client";
import { useEffect, useState } from "react";
import { API_URL, apiFetch } from "@/lib/api";

interface DashboardData {
  confirmed_ars: number;
  pending_ars: number;
  echeqs_alert_count: number;
  dispatches_count: number;
  odoo: { connected: boolean; server_version?: string; error?: string };
}

export default function DashboardPage() {
  const [data, setData] = useState<DashboardData | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiFetch<DashboardData>("/api/dashboard")
      .then(setData)
      .catch((e) => setError(e.message));
  }, []);

  const fmt = (n: number) =>
    new Intl.NumberFormat("es-AR", { style: "currency", currency: "ARS", maximumFractionDigits: 0 }).format(n);

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-2xl font-bold text-slate-900">Dashboard General</h2>
          <p className="text-sm text-slate-500">Resumen operativo de cobranzas, eCheqs e integración con Odoo</p>
        </div>
        <a
          href={`${API_URL}/api/reports/export`}
          className="px-4 py-2 bg-emerald-600 hover:bg-emerald-700 text-white text-sm font-medium rounded-lg shadow-sm"
        >
          Exportar Reporte Excel (.xlsx)
        </a>
      </div>

      {error && <div className="p-4 bg-red-50 text-red-700 rounded-lg text-sm">{error}</div>}

      {data && (
        <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
          <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm">
            <p className="text-xs font-medium text-slate-500 uppercase">Cobranzas Conciliadas</p>
            <p className="text-2xl font-bold text-emerald-600 mt-2">{fmt(data.confirmed_ars)}</p>
          </div>
          <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm">
            <p className="text-xs font-medium text-slate-500 uppercase">Pendiente de Conciliar</p>
            <p className="text-2xl font-bold text-amber-600 mt-2">{fmt(data.pending_ars)}</p>
          </div>
          <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm">
            <p className="text-xs font-medium text-slate-500 uppercase">eCheqs con Alerta</p>
            <p className="text-2xl font-bold text-rose-600 mt-2">{data.echeqs_alert_count}</p>
          </div>
          <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm">
            <p className="text-xs font-medium text-slate-500 uppercase">Conexión Odoo 17</p>
            <div className="mt-2 flex items-center gap-2">
              <span
                className={`inline-block w-3 h-3 rounded-full ${
                  data.odoo.connected ? "bg-emerald-500" : "bg-rose-500"
                }`}
              />
              <span className="text-sm font-semibold">
                {data.odoo.connected ? `Conectado (${data.odoo.server_version})` : "Desconectado"}
              </span>
            </div>
            <p className="text-xs text-slate-400 mt-1">Despachos sync: {data.dispatches_count}</p>
          </div>
        </div>
      )}
    </div>
  );
}
