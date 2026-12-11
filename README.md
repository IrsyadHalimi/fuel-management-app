# FuelFlow — Mining Fuel Management & FIMCS Service (`fuel-management-app`)

Service #8 of the **Mining Operations Platform** (`D:\newprojects`).

- **Backend**: FastAPI + SQLAlchemy 2.0 + Alembic + PostgreSQL (`fuel_management_app`) on `:8009`
- **Frontend**: React 19 + Vite 8 + Tailwind CSS v4 (Clarity Grid Design System) on `:5180`
- **API Gateway Route**: `http://localhost:8000/svc/fuel/api/v1`
- **Embedded AI Meter Reader**: YOLOv8 (`ai_models/meter_v1/best.pt`) + `TotalizerCRNN` (`ai_models/flowmeter_sequence/best.pt`) + `HourMeterCRNN` (`ai_models/hm_sequence/best.pt`)

## Core FIMCS Flows
1. **KPI Summary (`Dashboard`)**: 6 headline KPIs, Fuel Movement waterfall, Storage SOH gauges, Shift 1/2 comparison, Top Consumers & Fuel Rate (L/HM) vs budget, Suspicious Alerts, and Live Feed.
2. **Fuel Transactions & AI Screening**: Full CRUD for `OFI`, `GRV`, `TFI`, `TFO` transactions, Flowmeter continuity, HM delta & L/HM calculation, evidence photo uploads, instant Flowmeter & HM AI OCR, and validator approval workflow.
3. **Fuel Reports**: 8 FIMCS operational reports (Multi-Station Daily Balance Matrix with drill-down, Consumption per Unit, Station Distribution, Vendor GR Receipts, Anomaly Audit, Fuelman Shift Performance, Daily Reconciliation & Stock Deviation, Unit Model Consumption) with CSV export.

## Quick Run
```powershell
# Backend
cd D:\newprojects\fuel-management-app\backend
.\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8009

# Frontend
cd D:\newprojects\fuel-management-app\frontend
npm run dev

# Or via Mining Platform Gateway Launcher
cd D:\newprojects\mining-platform-gateway
.\start-all.cmd --services fuel
```
