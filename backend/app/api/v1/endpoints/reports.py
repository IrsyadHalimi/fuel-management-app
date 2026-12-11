import csv
from datetime import date, timedelta
import io
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.db.session import get_db
from app.models.fuel import FuelTransaction
from app.models.rbac import User
from app.services.fuel_analytics_service import get_fuel_report, get_kpi_summary
from app.services.fuel_service import serialize_transaction, transaction_eager_options

router = APIRouter(tags=["KPI Summary & Fuel Reports"])


def _default_dates(start_date: date | None, end_date: date | None) -> tuple[date, date]:
    today = date.today()
    ed = end_date or today
    sd = start_date or (ed - timedelta(days=13))
    if ed < sd:
        raise HTTPException(status_code=400, detail="end_date cannot be earlier than start_date")
    return sd, ed


@router.get("/kpi/summary")
def kpi_summary(
    start_date: date | None = Query(None),
    end_date: date | None = Query(None),
    shift: str | None = Query(None),
    storage_id: uuid.UUID | None = Query(None),
    _: User = Depends(require_permission("dashboard:view")),
    db: Session = Depends(get_db),
):
    sd, ed = _default_dates(start_date, end_date)
    return get_kpi_summary(db, start_date=sd, end_date=ed, shift=shift, storage_id=storage_id)


@router.get("/reports/types")
def list_report_types(_: User = Depends(require_permission("fuel:report"))):
    return {
        "items": [
            {
                "id": "multi_station_fuel_balance",
                "short_title": "Fuel Summary",
                "title": "1. Fuel Summary Report (Multi-Station Daily Balance)",
                "description": "Daily stock balance matrix (Opening, Receipt, Issue, Transfer, Closing Stock) per mine operational station.",
            },
            {
                "id": "unit_consumption",
                "short_title": "Consumption per Unit",
                "title": "2. Fuel Consumption per Equipment Unit & Category",
                "description": "Fuel allocation per SAP unit code, Technical ID, HM delta, refuel frequency, & L/HM rate vs budget.",
            },
            {
                "id": "station_distribution",
                "short_title": "Station Distribution",
                "title": "3. Tank & Mobile Bowser Allocation Distribution",
                "description": "Fuel throughput summary per station (Jetty, Pit Tanks, Mobile Fuel Bowsers) and site share percentage.",
            },
            {
                "id": "vendor_inward_gr",
                "short_title": "Vendor Receipts",
                "title": "4. Vendor Barge & Tanker Fuel Receipts",
                "description": "Audit of incoming fuel deliveries from approved vendors with PO, Delivery Order, and Bill of Lading variance.",
            },
            {
                "id": "audit_anomaly",
                "short_title": "Anomaly Audit",
                "title": "5. Anomaly Audit, Over-Budget & AI Validation",
                "description": "Refueling deviations exceeding tank capacity, HM regressions/jumps, transit losses, over-budget fuel rates, & AI meter mismatches.",
            },
            {
                "id": "fuelman_shift",
                "short_title": "Operator Performance",
                "title": "6. Fuel Operator Performance & Productivity / Shift",
                "description": "Refueling trip summary, total liters served, attachment compliance %, and AI verification rate per shift.",
            },
            {
                "id": "daily_reconciliation",
                "short_title": "Reconciliation & Deviation",
                "title": "7. Daily Flow Reconciliation & Stock Take Deviation",
                "description": "Daily receipt inflow, issue outflow, closing system stock vs physical tank sounding deviation.",
            },
            {
                "id": "unit_model_consumption",
                "short_title": "Equipment Model",
                "title": "8. Fuel Consumption per Equipment Model",
                "description": "Accumulated total liters, HM delta, average L/HM, and unit count grouped by normalized equipment model.",
            },
        ]
    }


@router.get("/reports/balance/detail")
def balance_drilldown_detail(
    target_date: date = Query(...),
    storage_id: uuid.UUID = Query(...),
    transaction_type: str | None = Query(None),
    _: User = Depends(require_permission("fuel:report")),
    db: Session = Depends(get_db),
):
    stmt = (
        select(FuelTransaction)
        .options(*transaction_eager_options())
        .where(
            FuelTransaction.lifecycle_status == "POSTED",
            FuelTransaction.mining_date == target_date,
            FuelTransaction.storage_id == storage_id,
        )
        .order_by(FuelTransaction.transaction_at.asc())
    )
    if transaction_type and transaction_type.upper() != "ALL":
        tt = transaction_type.upper()
        if tt == "RECEIPT_ALL":
            stmt = stmt.where(FuelTransaction.transaction_type.in_(["RECEIPT", "TRANSFER_IN"]))
        else:
            stmt = stmt.where(FuelTransaction.transaction_type == tt)
    rows = db.scalars(stmt).unique().all()
    return {
        "date": target_date.isoformat(),
        "storage_id": str(storage_id),
        "total": len(rows),
        "items": [serialize_transaction(r) for r in rows],
    }


@router.get("/reports/{report_type}")
def get_report(
    report_type: str,
    start_date: date | None = Query(None),
    end_date: date | None = Query(None),
    shift: str | None = Query(None),
    storage_id: uuid.UUID | None = Query(None),
    _: User = Depends(require_permission("fuel:report")),
    db: Session = Depends(get_db),
):
    sd, ed = _default_dates(start_date, end_date)
    try:
        return get_fuel_report(db, report_type, start_date=sd, end_date=ed, shift=shift, storage_id=storage_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/reports/{report_type}/export/csv")
def export_report_csv(
    report_type: str,
    start_date: date | None = Query(None),
    end_date: date | None = Query(None),
    shift: str | None = Query(None),
    storage_id: uuid.UUID | None = Query(None),
    _: User = Depends(require_permission("fuel:report")),
    db: Session = Depends(get_db),
):
    sd, ed = _default_dates(start_date, end_date)
    try:
        data = get_fuel_report(db, report_type, start_date=sd, end_date=ed, shift=shift, storage_id=storage_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    rows = data.get("rows") or []
    buf = io.StringIO()
    writer = csv.writer(buf)

    if report_type == "multi_station_fuel_balance":
        stations = data.get("stations_meta") or []
        header = ["Date"]
        for st in stations:
            sc = st["storage_code"]
            header.extend([f"{sc} Opening", f"{sc} Receipt", f"{sc} Issue", f"{sc} Transfer", f"{sc} Closing"])
        header.extend(["Total Receipt", "Total Issue", "Total Transfer", "Total Closing Stock"])
        writer.writerow(header)
        for r in rows:
            line = [r["date"]]
            for st in stations:
                m = r["stations"].get(st["storage_code"], {})
                line.extend([
                    m.get("opening", 0),
                    m.get("receipt", 0),
                    m.get("issue", 0),
                    m.get("transfer", 0),
                    m.get("closing", 0),
                ])
            line.extend([r["total_receipt"], r["total_issue"], r["total_transfer"], r["total_stock"]])
            writer.writerow(line)
    elif rows:
        keys = [k for k in rows[0].keys() if not isinstance(rows[0][k], dict)]
        writer.writerow(keys)
        for r in rows:
            writer.writerow(["; ".join(r[k]) if isinstance(r.get(k), list) else r.get(k, "") for k in keys])

    buf.seek(0)
    filename = f"fimcs_{report_type}_{sd.isoformat()}_{ed.isoformat()}.csv"
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )
