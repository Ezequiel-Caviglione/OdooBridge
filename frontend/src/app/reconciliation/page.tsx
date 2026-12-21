"use client";
import { useEffect, useState } from "react";
import { API_URL, apiFetch } from "@/lib/api";

interface Movement {
  id: number;
  external_ref: string;
  movement_date: string;
  cuit: string | null;
  description: string;
  amount_ars: number;
  reconciliation_status: string;
  odoo_invoice_ref: string | null;
}

const SAMPLE_CSV = `external_ref,movement_date,description,amount_ars,payment_type
MOV-1001,2026-12-18,TRANSF 30-71122334-4 ELECTRO SUR FAC-A-0001,1500000.00,transfer
MOV-1002,2026-12-18,PAGO HOGAR NORTE CUIT 30719988776 RET IIBB,800000.00,transfer
MOV-1003,2026-12-18,DEPOSITO VARIOS SIN REFERENCIA,12000.00,debit`;

const BADGE: Record<string, string> = {
  matched_exact: "bg-blue-100 text-blue-700",
  matched_partial: "bg-amber-100 text-amber-700",
  confirmed: "bg-emerald-100 text-emerald-700",
  unmatched: "bg-slate-200 text-slate-700",
};

export default function ReconciliationPage() {
  const [movements, setMovements] = useState<Movement[]>([]);
  const [error, setError] = useState<string | null>(null);

  const load = () => apiFetch<Movement[]>("/api/reconciliation").then(setMovements);

  useEffect(() => {
    load().catch(() => {});
  }, []);

  const uploadCsvBlob = async (blob: Blob, filename: string) => {
    setError(null);
    const form = new FormData();
    form.append("file", blob, filename);
    const res = await fetch(`${API_URL}/api/reconciliation/upload`, { method: "POST", body: form });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: res.statusText }));
      setError(err.detail);
      return;
    }
    await load();
  };

  const confirm = async (id: number) => {
    setError(null);
    try {
      await apiFetch(`/api/reconciliation/${id}/confirm`, { method: "POST" });
      await load();
    } catch (e: unknown) {
      setError((e as Error).message);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-2xl font-bold">Conciliación Bancaria</h2>
          <p className="text-sm text-slate-500">Cruce automático de extractos CSV contra facturas abiertas en Odoo</p>
        </div>
        <div className="flex gap-3">
          <button
            onClick={() => uploadCsvBlob(new Blob([SAMPLE_CSV], { type: "text/csv" }), "extracto-demo.csv")}
            className="px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-lg text-sm font-medium"
          >
            Cargar extracto de prueba
          </button>
          <label className="px-4 py-2 bg-slate-200 hover:bg-slate-300 rounded-lg text-sm font-medium cursor-pointer">
            Subir CSV
            <input
              type="file"
              accept=".csv"
              className="hidden"
              onChange={(e) => e.target.files?.[0] && uploadCsvBlob(e.target.files[0], e.target.files[0].name)}
            />
          </label>
        </div>
      </div>

      {error && <div className="p-3 bg-red-50 text-red-700 rounded-lg text-sm">{error}</div>}

      <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
        <table className="w-full text-sm text-left">
          <thead className="bg-slate-100 text-slate-600">
            <tr>
              <th className="p-3">Ref</th>
              <th className="p-3">CUIT</th>
              <th className="p-3">Descripción</th>
              <th className="p-3">Monto ARS</th>
              <th className="p-3">Factura Odoo</th>
              <th className="p-3">Estado</th>
              <th className="p-3">Acción</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {movements.map((m) => (
              <tr key={m.id}>
                <td className="p-3 font-mono">{m.external_ref}</td>
                <td className="p-3 font-mono">{m.cuit || "-"}</td>
                <td className="p-3">{m.description}</td>
                <td className="p-3 font-semibold">${m.amount_ars.toLocaleString("es-AR")}</td>
                <td className="p-3">{m.odoo_invoice_ref || "-"}</td>
                <td className="p-3">
                  <span className={`px-2 py-1 text-xs rounded-full ${BADGE[m.reconciliation_status] || ""}`}>
                    {m.reconciliation_status}
                  </span>
                </td>
                <td className="p-3">
                  {(m.reconciliation_status === "matched_exact" || m.reconciliation_status === "matched_partial") && (
                    <button
                      onClick={() => confirm(m.id)}
                      className="px-3 py-1 bg-emerald-600 hover:bg-emerald-700 text-white rounded text-xs font-medium"
                    >
                      Confirmar en Odoo
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
