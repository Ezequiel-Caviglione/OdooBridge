# OdooBridge — Integrador ERP (Odoo) & Conciliador Bancario

Plataforma de integración y automatización administrativa diseñada para una importadora y distribuidora mayorista de electrodomésticos.

## Arquitectura

```mermaid
flowchart LR
  UI["Frontend (Next.js + Tailwind)"] -->|REST / JSON| API["Middleware API (FastAPI + Python)"]
  API -->|SQL| DB[("PostgreSQL: middleware_db")]
  API -->|XML-RPC| ODOO["Odoo 17 Community"]
  ODOO --> ODOO_DB[("PostgreSQL: odoo")]
```

## Módulos

- **Importaciones → Odoo:** ingesta de despachos JSON, cálculo determinístico de costo nacionalizado (prorrateo por FOB) y alta/actualización de productos y stock en Odoo. Idempotente por `idempotency_key`.
- **Conciliación bancaria:** parseo de extractos CSV, extracción de CUIT por regex y cruce contra facturas abiertas de Odoo (`matched_exact` / `matched_partial` / `unmatched`), con confirmación de pago en Odoo.
- **eCheqs & auditoría:** cartera de eCheqs con alertas de vencimiento (≤ 7 días) y rechazos, más log de integraciones.
- **Reportes:** exportación Excel de 3 hojas (Cobranzas, eCheqs, Importaciones).

## Cómo levantar el proyecto

1. Levantar todos los servicios:
   ```bash
   docker compose up --build -d
   ```
2. Esperar ~30s a que Odoo inicialice la base de datos (en `http://localhost:8069`, crear la DB `odoo` con usuario/clave `admin` / `admin` si es el primer arranque, e instalar `Facturación` e `Inventario`).
3. Ejecutar el seed de datos de prueba (clientes con CUIT, electrodomésticos, facturas abiertas y eCheqs):
   ```bash
   docker compose exec backend python -m scripts.seed_odoo
   ```
4. Abrir el panel visual en [http://localhost:3000](http://localhost:3000) y la documentación Swagger en [http://localhost:8000/docs](http://localhost:8000/docs).

## Tests locales (sin necesidad de Docker)

```bash
cd backend
pip install -r requirements.txt
pytest -v
```

Frontend:

```bash
cd frontend
npm install
npm run build
```
