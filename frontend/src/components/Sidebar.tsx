"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";

const links = [
  { href: "/", label: "Dashboard General" },
  { href: "/imports", label: "Importaciones → Odoo" },
  { href: "/reconciliation", label: "Conciliación Bancaria" },
  { href: "/echeqs", label: "eCheqs & Auditoría" },
];

export default function Sidebar() {
  const pathname = usePathname();
  return (
    <aside className="w-64 bg-slate-900 text-slate-100 min-h-screen p-6 flex flex-col justify-between">
      <div>
        <div className="mb-8">
          <h1 className="text-xl font-bold tracking-tight text-white">OdooBridge</h1>
          <p className="text-xs text-slate-400 mt-1">ERP Odoo + Conciliación</p>
        </div>
        <nav className="space-y-2">
          {links.map((item) => {
            const active = pathname === item.href;
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`block px-3 py-2.5 rounded-lg text-sm font-medium transition ${
                  active ? "bg-blue-600 text-white" : "text-slate-300 hover:bg-slate-800"
                }`}
              >
                {item.label}
              </Link>
            );
          })}
        </nav>
      </div>
      <div className="text-xs text-slate-500 border-t border-slate-800 pt-4">
        FastAPI · PostgreSQL · Odoo 17
      </div>
    </aside>
  );
}
