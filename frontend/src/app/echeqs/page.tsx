"use client";
import { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";

interface Echeq {
  id: number;
  echeq_number: string;
  issuer_cuit: string;
  issuer_name: string;
  amount_ars: number;
  due_date: string;
  status: string;
  alert_flag: boolean;
  alert_reason: string | null;
}

interface LogItem {
  id: number;
  idempotency_key: string;
  event_type: string;
  status: string;
  attempts: number;
  error_message: string | null;
  created_at: string;
}

export default function EcheqsAndLogsPage() {
  const [tab, setTab] = useState<"echeqs" | "logs">("echeqs");
  const [echeqs, setEcheqs] = useState<Echeq[]>([]);
  const [logs, setLogs] = useState<LogItem[]>([]);

  const load = () => {
    apiFetch<Echeq[]>("/api/echeqs").then(setEcheqs).catch(() => {});
    apiFetch<LogItem[]>("/api/logs").then(setLogs).catch(() => {});
  };

  useEffect(() => {
    load();
  }, []);

  const changeStatus = async (id: number, status: string) => {
    await apiFetch(`/api/echeqs/${id}/status`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ status }),
    });
    load();
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-2xl font-bold">Cartera de eCheqs & Auditoría</h2>
          <p className="text-sm text-slate-500">Vencimientos próximos, rechazos y trazabilidad de API</p>
        </div>
        <div className="flex gap-2 bg-slate-200 p-1 rounded-lg">
          <button
            onClick={() => setTab("echeqs")}
            className={`px-3 py-1.5 rounded-md text-sm font-medium ${tab === "echeqs" ? "bg-white shadow" : ""}`}
          >
            eCheqs
          </button>
          <button
            onClick={() => setTab("logs")}
            className={`px-3 py-1.5 rounded-md text-sm font-medium ${tab === "logs" ? "bg-white shadow" : ""}`}
          >
            Logs de API
          </button>
        </div>
      </div>

      {tab === "echeqs" ? (
        <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
          <table className="w-full text-sm text-left">
            <thead className="bg-slate-100 text-slate-600">
              <tr>
                <th className="p-3">Número</th>
                <th className="p-3">Emisor</th>
                <th className="p-3">Monto ARS</th>
                <th className="p-3">Vencimiento</th>
                <th className="p-3">Estado</th>
                <th className="p-3">Alerta</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {echeqs.map((e) => (
                <tr key={e.id} className={e.alert_flag ? "bg-rose-50/50" : ""}>
                  <td className="p-3 font-mono">{e.echeq_number}</td>
                  <td className="p-3">{e.issuer_name} ({e.issuer_cuit})</td>
                  <td className="p-3 font-semibold">${e.amount_ars.toLocaleString("es-AR")}</td>
                  <td className="p-3">{e.due_date}</td>
                  <td className="p-3">
                    <select
                      value={e.status}
                      onChange={(ev) => changeStatus(e.id, ev.target.value)}
                      className="border rounded px-2 py-1 text-xs"
                    >
                      <option value="en_cartera">en_cartera</option>
                      <option value="depositado">depositado</option>
                      <option value="acreditado">acreditado</option>
                      <option value="rechazado">rechazado</option>
                    </select>
                  </td>
                  <td className="p-3 text-xs font-medium text-rose-700">{e.alert_reason || "OK"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
          <table className="w-full text-sm text-left">
            <thead className="bg-slate-100 text-slate-600">
              <tr>
                <th className="p-3">Idempotency Key</th>
                <th className="p-3">Evento</th>
                <th className="p-3">Estado</th>
                <th className="p-3">Intentos</th>
                <th className="p-3">Error</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {logs.map((l) => (
                <tr key={l.id}>
                  <td className="p-3 font-mono text-xs">{l.idempotency_key}</td>
                  <td className="p-3">{l.event_type}</td>
                  <td className="p-3">{l.status}</td>
                  <td className="p-3">{l.attempts}</td>
                  <td className="p-3 text-xs text-rose-600">{l.error_message || "-"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
