"""
FIMCS KPI Summary & Fuel Report Analytics Service.
Implements the exact operational flows from fmsbot-backend (FuelSOHService & FuelReportService)
and vimcs_bi-frontend (KpiSummary & ReportProcessing).
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from typing import Any
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.fuel import FuelTransaction
from app.models.master import FleetUnit, InitialStock, MasterStorage


def _date_range(start_date: date, end_date: date) -> list[date]:
    days: list[date] = []
    cur = start_date
    while cur <= end_date:
        days.append(cur)
        cur += timedelta(days=1)
    return days


def _get_opening_stock_map(
    db: Session,
    storages: list[MasterStorage],
    before_date: date,
) -> dict[uuid.UUID, float]:
    """
    Computes accurate Opening Stock (SOH) per storage right before `before_date`:
      latest InitialStock(stock_date <= before_date) + net transactions between stock_date and before_date - 1.
    """
    init_rows = db.scalars(
        select(InitialStock)
        .where(InitialStock.stock_date <= before_date)
        .order_by(InitialStock.stock_date.desc(), InitialStock.stock_time.desc())
    ).all()

    latest_init: dict[uuid.UUID, InitialStock] = {}
    for row in init_rows:
        if row.storage_id not in latest_init:
            latest_init[row.storage_id] = row

    # Fetch transactions prior to `before_date` to roll forward from each tank's cutoff date
    earliest_cutoff = min((r.stock_date for r in latest_init.values()), default=before_date - timedelta(days=30))
    prior_txs = db.scalars(
        select(FuelTransaction).where(
            FuelTransaction.mining_date >= earliest_cutoff,
            FuelTransaction.mining_date < before_date,
        )
    ).all()

    opening: dict[uuid.UUID, float] = {}
    for st in storages:
        init = latest_init.get(st.id)
        base_qty = float(init.opening_qty_liters) if init else 0.0
        cutoff_date = init.stock_date if init else earliest_cutoff
        delta = 0.0
        for tx in prior_txs:
            if tx.storage_id != st.id:
                continue
            if tx.mining_date < cutoff_date:
                continue
            qty = abs(float(tx.qty_liters or 0.0))
            if tx.trx_type in ("GRV", "TFI"):
                delta += qty
            elif tx.trx_type in ("OFI", "TFO"):
                delta -= qty
        opening[st.id] = round(max(0.0, base_qty + delta), 2)
    return opening


def _filter_transactions(
    db: Session,
    start_date: date,
    end_date: date,
    shift: str | None = None,
    storage_id: uuid.UUID | None = None,
) -> list[FuelTransaction]:
    stmt = (
        select(FuelTransaction)
        .where(
            FuelTransaction.mining_date >= start_date,
            FuelTransaction.mining_date <= end_date,
        )
        .order_by(FuelTransaction.trx_date.desc(), FuelTransaction.jam_isi.desc())
    )
    if shift and shift.upper() in ("DAY", "NIGHT"):
        stmt = stmt.where(FuelTransaction.shift == shift.upper())
    if storage_id:
        stmt = stmt.where(FuelTransaction.storage_id == storage_id)
    return list(db.scalars(stmt).all())


def _detect_transaction_anomalies(
    txs: list[FuelTransaction],
    unit_by_sap: dict[str, FleetUnit],
) -> list[dict[str, Any]]:
    anomalies: list[dict[str, Any]] = []
    for tx in txs:
        flags: list[str] = []
        severity = "WARNING"
        unit = unit_by_sap.get(tx.no_unit_sap)

        if tx.flow_status == "MISMATCH":
            flags.append(f"AI Flowmeter Mismatch (User: {tx.flow_meter_end} vs AI: {tx.ai_flow_read})")
            severity = "CRITICAL"
        if tx.hm_status == "MISMATCH":
            flags.append(f"AI HM Mismatch (User: {tx.hm_km_unit} vs AI: {tx.ai_hm_read})")
            severity = "CRITICAL"

        if tx.trx_type == "OFI":
            if unit and tx.qty_liters > unit.tank_capacity_liters * 1.05:
                flags.append(f"Over Tank Capacity ({tx.qty_liters:.0f}L > {unit.tank_capacity_liters:.0f}L)")
                severity = "CRITICAL"
            if tx.hm_delta is not None:
                if tx.hm_delta < 0:
                    flags.append(f"HM Regression ({tx.last_hm} -> {tx.hm_km_unit})")
                    severity = "CRITICAL"
                elif tx.hm_delta == 0 and tx.qty_liters >= 100:
                    flags.append("Stagnant HM (0h delta with >=100L refuel)")
                elif tx.hm_delta > 24:
                    flags.append(f"HM Jump > 24h (+{tx.hm_delta:.1f}h)")
            if unit and tx.fuel_rate_l_per_hm is not None and unit.budget_fuel_rate_l_per_hm > 0:
                if tx.fuel_rate_l_per_hm > unit.budget_fuel_rate_l_per_hm * 1.35:
                    flags.append(
                        f"High Fuel Rate ({tx.fuel_rate_l_per_hm:.1f} vs budget {unit.budget_fuel_rate_l_per_hm:.1f} L/HM)"
                    )

        if flags:
            anomalies.append({
                "id": str(tx.id),
                "transaction_code": tx.transaction_code,
                "trx_date": tx.trx_date.isoformat(),
                "jam_isi": tx.jam_isi,
                "shift": tx.shift,
                "location_code": tx.location_code,
                "no_unit_sap": tx.no_unit_sap,
                "tech_id": tx.tech_id,
                "qty_liters": round(float(tx.qty_liters), 2),
                "hm_km_unit": tx.hm_km_unit,
                "last_hm": tx.last_hm,
                "hm_delta": tx.hm_delta,
                "fuel_rate_l_per_hm": tx.fuel_rate_l_per_hm,
                "flow_meter_end": tx.flow_meter_end,
                "ai_flow_read": tx.ai_flow_read,
                "ai_hm_read": tx.ai_hm_read,
                "screening_status": tx.screening_status,
                "severity": severity,
                "reasons": flags,
            })
    return anomalies


def get_kpi_summary(
    db: Session,
    start_date: date,
    end_date: date,
    shift: str | None = None,
    storage_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    storages = list(
        db.scalars(
            select(MasterStorage)
            .where(MasterStorage.is_active.is_(True))
            .order_by(MasterStorage.display_order, MasterStorage.storage_code)
        ).all()
    )
    filtered_storages = [s for s in storages if not storage_id or s.id == storage_id]
    storage_map = {s.id: s for s in storages}

    units = list(db.scalars(select(FleetUnit).where(FleetUnit.is_active.is_(True))).all())
    unit_by_sap = {u.code_sap: u for u in units}

    txs = _filter_transactions(db, start_date, end_date, shift=shift, storage_id=storage_id)
    opening_map = _get_opening_stock_map(db, filtered_storages, before_date=start_date)

    # Headline totals
    total_dispensed = 0.0
    dispensed_count = 0
    total_received = 0.0
    received_count = 0
    total_tfi = 0.0
    total_tfo = 0.0
    prod_liters = 0.0
    non_prod_liters = 0.0
    unique_units: set[str] = set()

    # Per-storage movements
    st_in: dict[uuid.UUID, float] = defaultdict(float)
    st_out: dict[uuid.UUID, float] = defaultdict(float)
    st_gr: dict[uuid.UUID, float] = defaultdict(float)
    st_ofi: dict[uuid.UUID, float] = defaultdict(float)
    st_tfi: dict[uuid.UUID, float] = defaultdict(float)
    st_tfo: dict[uuid.UUID, float] = defaultdict(float)

    # Daily trend
    days = _date_range(start_date, end_date)
    daily_map: dict[str, dict[str, float]] = {
        d.isoformat(): {"date": d.isoformat(), "receive": 0.0, "issue": 0.0, "transfer": 0.0}
        for d in days
    }

    # Shift summary
    shift_stats = {
        "DAY": {"shift": "DAY", "label": "Shift 1 (Day 06:00–17:59)", "liters": 0.0, "transactions": 0, "units": set()},
        "NIGHT": {"shift": "NIGHT", "label": "Shift 2 (Night 18:00–05:59)", "liters": 0.0, "transactions": 0, "units": set()},
    }

    # Unit aggregation
    unit_agg: dict[str, dict[str, Any]] = {}

    for tx in txs:
        qty = abs(float(tx.qty_liters or 0.0))
        d_key = tx.mining_date.isoformat()

        if tx.trx_type == "GRV":
            total_received += qty
            received_count += 1
            if tx.storage_id:
                st_in[tx.storage_id] += qty
                st_gr[tx.storage_id] += qty
            if d_key in daily_map:
                daily_map[d_key]["receive"] += qty
        elif tx.trx_type == "TFI":
            total_tfi += qty
            if tx.storage_id:
                st_in[tx.storage_id] += qty
                st_tfi[tx.storage_id] += qty
        elif tx.trx_type == "TFO":
            total_tfo += qty
            if tx.storage_id:
                st_out[tx.storage_id] += qty
                st_tfo[tx.storage_id] += qty
            if d_key in daily_map:
                daily_map[d_key]["transfer"] += qty
        elif tx.trx_type == "OFI":
            total_dispensed += qty
            dispensed_count += 1
            if tx.storage_id:
                st_out[tx.storage_id] += qty
                st_ofi[tx.storage_id] += qty
            if d_key in daily_map:
                daily_map[d_key]["issue"] += qty

            if tx.fleet_category == "PRODUCTION":
                prod_liters += qty
            else:
                non_prod_liters += qty

            if tx.no_unit_sap:
                unique_units.add(tx.no_unit_sap)
                u_obj = unit_by_sap.get(tx.no_unit_sap)
                bucket = unit_agg.setdefault(
                    tx.no_unit_sap,
                    {
                        "no_unit_sap": tx.no_unit_sap,
                        "tech_id": tx.tech_id or (u_obj.tech_id if u_obj else ""),
                        "model_name": u_obj.model_name if u_obj else tx.tech_id,
                        "fleet_category": tx.fleet_category,
                        "total_liters": 0.0,
                        "refuel_count": 0,
                        "hm_delta_total": 0.0,
                        "budget_rate": u_obj.budget_fuel_rate_l_per_hm if u_obj else 0.0,
                    },
                )
                bucket["total_liters"] += qty
                bucket["refuel_count"] += 1
                if tx.hm_delta and tx.hm_delta > 0:
                    bucket["hm_delta_total"] += float(tx.hm_delta)

            sh_key = "NIGHT" if tx.shift == "NIGHT" else "DAY"
            shift_stats[sh_key]["liters"] += qty
            shift_stats[sh_key]["transactions"] += 1
            if tx.no_unit_sap:
                shift_stats[sh_key]["units"].add(tx.no_unit_sap)

    # Storage Tank Monitoring (SOH gauges)
    storage_cards = []
    total_opening = 0.0
    total_closing_soh = 0.0
    total_capacity = 0.0
    for st in filtered_storages:
        op = opening_map.get(st.id, 0.0)
        closing = round(max(0.0, op + st_in[st.id] - st_out[st.id]), 2)
        cap = float(st.capacity_liters or 1.0)
        fill_pct = round(min(100.0, (closing / cap) * 100.0), 1)
        total_opening += op
        total_closing_soh += closing
        total_capacity += cap
        storage_cards.append({
            "storage_id": str(st.id),
            "storage_code": st.storage_code,
            "display_code": st.display_code or st.storage_code,
            "name": st.name,
            "storage_type": st.storage_type,
            "is_main_hub": st.is_main_hub,
            "capacity_liters": round(cap, 2),
            "opening_stock": round(op, 2),
            "received_liters": round(st_gr[st.id] + st_tfi[st.id], 2),
            "issued_liters": round(st_ofi[st.id], 2),
            "transfer_out_liters": round(st_tfo[st.id], 2),
            "closing_soh": closing,
            "fill_pct": fill_pct,
            "status": "LOW" if fill_pct < 20 else ("MEDIUM" if fill_pct < 45 else "HEALTHY"),
        })

    # Top Consumers & Fuel Rate Monitoring
    unit_list = []
    for item in unit_agg.values():
        hm_d = item["hm_delta_total"]
        actual_rate = round(item["total_liters"] / hm_d, 2) if hm_d > 0 else None
        budget = float(item["budget_rate"] or 0.0)
        variance_pct = (
            round(((actual_rate - budget) / budget) * 100.0, 1)
            if actual_rate is not None and budget > 0
            else None
        )
        rate_status = "NORMAL"
        if variance_pct is not None:
            if variance_pct > 20:
                rate_status = "OVER_BUDGET"
            elif variance_pct < -15:
                rate_status = "EFFICIENT"
        unit_list.append({
            **item,
            "total_liters": round(item["total_liters"], 2),
            "hm_delta_total": round(hm_d, 2),
            "actual_fuel_rate": actual_rate,
            "variance_pct": variance_pct,
            "rate_status": rate_status,
        })

    top_consumers = sorted(unit_list, key=lambda x: x["total_liters"], reverse=True)[:10]
    fuel_rate_monitoring = sorted(
        [u for u in unit_list if u["actual_fuel_rate"] is not None],
        key=lambda x: (x["variance_pct"] if x["variance_pct"] is not None else -999),
        reverse=True,
    )[:12]

    anomalies = _detect_transaction_anomalies(txs, unit_by_sap)

    live_feed = [
        {
            "id": str(tx.id),
            "transaction_code": tx.transaction_code,
            "trx_type": tx.trx_type,
            "trx_date": tx.trx_date.isoformat(),
            "jam_isi": tx.jam_isi,
            "shift": tx.shift,
            "location_code": tx.location_code,
            "no_unit_sap": tx.no_unit_sap,
            "tech_id": tx.tech_id,
            "qty_liters": round(float(tx.qty_liters), 2),
            "hm_km_unit": tx.hm_km_unit,
            "flow_meter_end": tx.flow_meter_end,
            "screening_status": tx.screening_status,
            "fuelman_name": tx.fuelman_name,
            "flow_meter_foto": tx.flow_meter_foto,
            "hm_foto": tx.hm_foto,
        }
        for tx in txs[:15]
    ]

    overall_fill_pct = round((total_closing_soh / total_capacity) * 100.0, 1) if total_capacity > 0 else 0.0
    prod_share = round((prod_liters / total_dispensed) * 100.0, 1) if total_dispensed > 0 else 0.0
    non_prod_share = round((non_prod_liters / total_dispensed) * 100.0, 1) if total_dispensed > 0 else 0.0
    avg_per_unit = round(total_dispensed / len(unique_units), 1) if unique_units else 0.0

    shift_summary = [
        {
            "shift": v["shift"],
            "label": v["label"],
            "liters": round(v["liters"], 2),
            "transactions": v["transactions"],
            "unique_units": len(v["units"]),
            "share_pct": round((v["liters"] / total_dispensed) * 100.0, 1) if total_dispensed > 0 else 0.0,
        }
        for v in shift_stats.values()
    ]

    return {
        "period": {"start_date": start_date.isoformat(), "end_date": end_date.isoformat(), "shift": shift or "ALL"},
        "kpis": {
            "total_dispensed_liters": round(total_dispensed, 2),
            "dispensed_transactions": dispensed_count,
            "total_received_liters": round(total_received, 2),
            "received_transactions": received_count,
            "current_soh_liters": round(total_closing_soh, 2),
            "total_capacity_liters": round(total_capacity, 2),
            "soh_fill_pct": overall_fill_pct,
            "active_units_served": len(unique_units),
            "avg_liters_per_unit": avg_per_unit,
            "production_liters": round(prod_liters, 2),
            "production_share_pct": prod_share,
            "non_production_liters": round(non_prod_liters, 2),
            "non_production_share_pct": non_prod_share,
            "anomaly_count": len(anomalies),
            "pending_screening_count": sum(1 for t in txs if t.screening_status == "Pending"),
        },
        "fuel_movement": {
            "opening_stock": round(total_opening, 2),
            "vendor_receive_grv": round(total_received, 2),
            "transfer_in_tfi": round(total_tfi, 2),
            "equipment_issue_ofi": round(total_dispensed, 2),
            "transfer_out_tfo": round(total_tfo, 2),
            "closing_soh": round(total_closing_soh, 2),
        },
        "daily_trend": [
            {
                "date": v["date"],
                "receive": round(v["receive"], 2),
                "issue": round(v["issue"], 2),
                "transfer": round(v["transfer"], 2),
            }
            for v in daily_map.values()
        ],
        "storages": storage_cards,
        "shift_summary": shift_summary,
        "top_consumers": top_consumers,
        "fuel_rate_monitoring": fuel_rate_monitoring,
        "suspicious_alerts": anomalies[:20],
        "live_feed": live_feed,
    }


def get_fuel_report(
    db: Session,
    report_type: str,
    start_date: date,
    end_date: date,
    shift: str | None = None,
    storage_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    storages = list(
        db.scalars(
            select(MasterStorage)
            .where(MasterStorage.is_active.is_(True))
            .order_by(MasterStorage.display_order, MasterStorage.storage_code)
        ).all()
    )
    filtered_storages = [s for s in storages if not storage_id or s.id == storage_id]
    units = list(db.scalars(select(FleetUnit)).all())
    unit_by_sap = {u.code_sap: u for u in units}
    txs = _filter_transactions(db, start_date, end_date, shift=shift, storage_id=storage_id)
    days = _date_range(start_date, end_date)

    if report_type == "multi_station_fuel_balance":
        running_stock = _get_opening_stock_map(db, filtered_storages, before_date=start_date)
        by_date_storage: dict[tuple[date, uuid.UUID], dict[str, float]] = defaultdict(
            lambda: {"receive": 0.0, "issue": 0.0, "transfer": 0.0}
        )
        for tx in txs:
            if not tx.storage_id:
                continue
            qty = abs(float(tx.qty_liters or 0.0))
            b = by_date_storage[(tx.mining_date, tx.storage_id)]
            if tx.trx_type in ("GRV", "TFI"):
                b["receive"] += qty
            elif tx.trx_type == "OFI":
                b["issue"] += qty
            elif tx.trx_type == "TFO":
                b["transfer"] += qty

        rows = []
        for d in days:
            stations_day = {}
            tot_rec = tot_iss = tot_tf = tot_stk = 0.0
            for st in filtered_storages:
                op = running_stock[st.id]
                mov = by_date_storage[(d, st.id)]
                rec = round(mov["receive"], 2)
                iss = round(mov["issue"], 2)
                tf = round(mov["transfer"], 2)
                closing = round(max(0.0, op + rec - iss - tf), 2)
                running_stock[st.id] = closing
                stations_day[st.storage_code] = {
                    "storage_id": str(st.id),
                    "opening": round(op, 2),
                    "receive": rec,
                    "issue": iss,
                    "transfer": tf,
                    "closing": closing,
                }
                tot_rec += rec
                tot_iss += iss
                tot_tf += tf
                tot_stk += closing
            rows.append({
                "date": d.isoformat(),
                "stations": stations_day,
                "total_receive": round(tot_rec, 2),
                "total_issue": round(tot_iss, 2),
                "total_transfer": round(tot_tf, 2),
                "total_stock": round(tot_stk, 2),
            })

        return {
            "report_type": report_type,
            "title": "Fuel Summary Report (Multi-Station Daily Balance)",
            "stations_meta": [
                {
                    "id": str(s.id),
                    "storage_code": s.storage_code,
                    "display_code": s.display_code or s.storage_code,
                    "name": s.name,
                    "capacity_liters": s.capacity_liters,
                }
                for s in filtered_storages
            ],
            "rows": rows,
        }

    if report_type == "unit_consumption":
        agg: dict[str, dict[str, Any]] = {}
        for tx in txs:
            if tx.trx_type != "OFI":
                continue
            key = tx.no_unit_sap or "UNKNOWN"
            u = unit_by_sap.get(key)
            b = agg.setdefault(
                key,
                {
                    "no_unit_sap": key,
                    "code_unit": u.code_unit if u else key,
                    "tech_id": tx.tech_id or (u.tech_id if u else ""),
                    "model_name": u.model_name if u else tx.tech_id,
                    "unit_type": u.unit_type if u else "EQUIPMENT",
                    "fleet_category": tx.fleet_category,
                    "refuel_count": 0,
                    "total_liters": 0.0,
                    "hm_delta": 0.0,
                    "budget_rate": u.budget_fuel_rate_l_per_hm if u else 0.0,
                    "last_hm": tx.hm_km_unit or 0.0,
                },
            )
            b["refuel_count"] += 1
            b["total_liters"] += abs(float(tx.qty_liters or 0.0))
            if tx.hm_delta and tx.hm_delta > 0:
                b["hm_delta"] += float(tx.hm_delta)
            if tx.hm_km_unit and tx.hm_km_unit > b["last_hm"]:
                b["last_hm"] = tx.hm_km_unit

        rows = []
        for item in agg.values():
            rate = round(item["total_liters"] / item["hm_delta"], 2) if item["hm_delta"] > 0 else None
            bud = item["budget_rate"]
            var_pct = round(((rate - bud) / bud) * 100.0, 1) if rate is not None and bud > 0 else None
            rows.append({
                **item,
                "total_liters": round(item["total_liters"], 2),
                "hm_delta": round(item["hm_delta"], 2),
                "fuel_rate_l_per_hm": rate,
                "variance_pct": var_pct,
            })
        rows.sort(key=lambda r: r["total_liters"], reverse=True)
        return {
            "report_type": report_type,
            "title": "Fuel Consumption per Fleet Unit & Category",
            "summary": {
                "total_units": len(rows),
                "total_liters": round(sum(r["total_liters"] for r in rows), 2),
                "total_refuels": sum(r["refuel_count"] for r in rows),
            },
            "rows": rows,
        }

    if report_type == "station_distribution":
        st_agg: dict[str, dict[str, Any]] = {}
        for st in filtered_storages:
            st_agg[st.storage_code] = {
                "storage_code": st.storage_code,
                "name": st.name,
                "storage_type": st.storage_type,
                "capacity_liters": st.capacity_liters,
                "receive_liters": 0.0,
                "issue_liters": 0.0,
                "transfer_out_liters": 0.0,
                "transactions": 0,
            }
        total_issue_all = 0.0
        for tx in txs:
            code = tx.location_code
            b = st_agg.setdefault(
                code,
                {
                    "storage_code": code,
                    "name": code,
                    "storage_type": "STORAGE",
                    "capacity_liters": 0.0,
                    "receive_liters": 0.0,
                    "issue_liters": 0.0,
                    "transfer_out_liters": 0.0,
                    "transactions": 0,
                },
            )
            qty = abs(float(tx.qty_liters or 0.0))
            b["transactions"] += 1
            if tx.trx_type in ("GRV", "TFI"):
                b["receive_liters"] += qty
            elif tx.trx_type == "OFI":
                b["issue_liters"] += qty
                total_issue_all += qty
            elif tx.trx_type == "TFO":
                b["transfer_out_liters"] += qty

        rows = []
        for item in st_agg.values():
            share = round((item["issue_liters"] / total_issue_all) * 100.0, 1) if total_issue_all > 0 else 0.0
            net = item["receive_liters"] - item["issue_liters"] - item["transfer_out_liters"]
            rows.append({
                **item,
                "receive_liters": round(item["receive_liters"], 2),
                "issue_liters": round(item["issue_liters"], 2),
                "transfer_out_liters": round(item["transfer_out_liters"], 2),
                "net_flow_liters": round(net, 2),
                "issue_share_pct": share,
            })
        rows.sort(key=lambda r: r["issue_liters"] + r["transfer_out_liters"], reverse=True)
        return {
            "report_type": report_type,
            "title": "Tank & Mobile Bowser Allocation Distribution",
            "rows": rows,
        }

    if report_type == "vendor_inward_gr":
        gr_txs = [t for t in txs if t.trx_type == "GRV"]
        rows = [
            {
                "id": str(t.id),
                "transaction_code": t.transaction_code,
                "trx_date": t.trx_date.isoformat(),
                "jam_isi": t.jam_isi,
                "shift": t.shift,
                "location_code": t.location_code,
                "po_number": t.po_number or "-",
                "vendor_name": t.vendor_name or t.tech_id or "-",
                "vendor_delivery_order": t.vendor_delivery_order or "-",
                "qty_liters": round(float(t.qty_liters), 2),
                "flow_meter_start": t.flow_meter_start,
                "flow_meter_end": t.flow_meter_end,
                "screening_status": t.screening_status,
                "fuelman_name": t.fuelman_name,
                "foto_surat_jalan": t.foto_surat_jalan,
            }
            for t in gr_txs
        ]
        return {
            "report_type": report_type,
            "title": "Vendor Barge & Tanker Fuel Receipts (GRV)",
            "summary": {
                "total_deliveries": len(rows),
                "total_liters": round(sum(r["qty_liters"] for r in rows), 2),
            },
            "rows": rows,
        }

    if report_type == "audit_anomaly":
        anomalies = _detect_transaction_anomalies(txs, unit_by_sap)
        return {
            "report_type": report_type,
            "title": "Anomaly Audit, Over-Budget & AI Meter Validation",
            "summary": {
                "total_anomalies": len(anomalies),
                "critical_count": sum(1 for a in anomalies if a["severity"] == "CRITICAL"),
                "warning_count": sum(1 for a in anomalies if a["severity"] == "WARNING"),
            },
            "rows": anomalies,
        }

    if report_type == "fuelman_shift":
        fm_agg: dict[tuple[str, str], dict[str, Any]] = {}
        for tx in txs:
            key = (tx.fuelman_name or "Fuelman", tx.shift)
            b = fm_agg.setdefault(
                key,
                {
                    "fuelman_name": key[0],
                    "shift": key[1],
                    "trips": 0,
                    "total_liters": 0.0,
                    "with_photos": 0,
                    "ai_matched": 0,
                    "ai_checked": 0,
                },
            )
            b["trips"] += 1
            b["total_liters"] += abs(float(tx.qty_liters or 0.0))
            if tx.flow_meter_foto or tx.hm_foto or tx.foto_unit:
                b["with_photos"] += 1
            if tx.flow_status in ("MATCH", "MISMATCH"):
                b["ai_checked"] += 1
                if tx.flow_status == "MATCH":
                    b["ai_matched"] += 1

        rows = []
        for item in fm_agg.values():
            photo_pct = round((item["with_photos"] / item["trips"]) * 100.0, 1) if item["trips"] else 0.0
            ai_pct = round((item["ai_matched"] / item["ai_checked"]) * 100.0, 1) if item["ai_checked"] else 100.0
            rows.append({
                "fuelman_name": item["fuelman_name"],
                "shift": item["shift"],
                "trips": item["trips"],
                "total_liters": round(item["total_liters"], 2),
                "photo_compliance_pct": photo_pct,
                "ai_match_pct": ai_pct,
            })
        rows.sort(key=lambda r: r["total_liters"], reverse=True)
        return {
            "report_type": report_type,
            "title": "Fuelman Performance & Productivity per Shift",
            "rows": rows,
        }

    if report_type == "daily_reconciliation":
        opening_map = _get_opening_stock_map(db, filtered_storages, before_date=start_date)
        running_total = sum(opening_map.values())
        physical_rows = db.scalars(
            select(InitialStock).where(
                InitialStock.stock_date >= start_date,
                InitialStock.stock_date <= end_date,
                InitialStock.physical_stock_liters.is_not(None),
            )
        ).all()
        phys_by_date: dict[date, float] = defaultdict(float)
        for pr in physical_rows:
            if not storage_id or pr.storage_id == storage_id:
                phys_by_date[pr.stock_date] += float(pr.physical_stock_liters or 0.0)

        rows = []
        for d in days:
            d_txs = [t for t in txs if t.mining_date == d]
            inflow = sum(abs(float(t.qty_liters)) for t in d_txs if t.trx_type == "GRV")
            outflow = sum(abs(float(t.qty_liters)) for t in d_txs if t.trx_type == "OFI")
            tfi = sum(abs(float(t.qty_liters)) for t in d_txs if t.trx_type == "TFI")
            tfo = sum(abs(float(t.qty_liters)) for t in d_txs if t.trx_type == "TFO")
            opening = running_total
            closing = round(max(0.0, opening + inflow + tfi - outflow - tfo), 2)
            running_total = closing
            phys = round(phys_by_date[d], 2) if d in phys_by_date else None
            deviation = round(phys - closing, 2) if phys is not None else None
            rows.append({
                "date": d.isoformat(),
                "opening_stock": round(opening, 2),
                "inflow_grv": round(inflow, 2),
                "outflow_ofi": round(outflow, 2),
                "net_transfer": round(tfi - tfo, 2),
                "system_closing": closing,
                "physical_stock_take": phys,
                "deviation_liters": deviation,
                "transactions": len(d_txs),
            })
        return {
            "report_type": report_type,
            "title": "Daily Flow Reconciliation & Stock Take Deviation",
            "rows": rows,
        }

    if report_type == "unit_model_consumption":
        mod_agg: dict[str, dict[str, Any]] = {}
        for tx in txs:
            if tx.trx_type != "OFI":
                continue
            u = unit_by_sap.get(tx.no_unit_sap)
            model_name = u.model_name if u and u.model_name else (tx.tech_id or "Other Model")
            b = mod_agg.setdefault(
                model_name,
                {
                    "model_name": model_name,
                    "unit_type": u.unit_type if u else "EQUIPMENT",
                    "fleet_category": tx.fleet_category,
                    "units": set(),
                    "refuel_count": 0,
                    "total_liters": 0.0,
                    "hm_delta": 0.0,
                },
            )
            if tx.no_unit_sap:
                b["units"].add(tx.no_unit_sap)
            b["refuel_count"] += 1
            b["total_liters"] += abs(float(tx.qty_liters or 0.0))
            if tx.hm_delta and tx.hm_delta > 0:
                b["hm_delta"] += float(tx.hm_delta)

        rows = []
        for item in mod_agg.values():
            avg_rate = round(item["total_liters"] / item["hm_delta"], 2) if item["hm_delta"] > 0 else None
            rows.append({
                "model_name": item["model_name"],
                "unit_type": item["unit_type"],
                "fleet_category": item["fleet_category"],
                "unit_count": len(item["units"]),
                "refuel_count": item["refuel_count"],
                "total_liters": round(item["total_liters"], 2),
                "hm_delta": round(item["hm_delta"], 2),
                "avg_fuel_rate": avg_rate,
            })
        rows.sort(key=lambda r: r["total_liters"], reverse=True)
        return {
            "report_type": report_type,
            "title": "Fuel Consumption per Unit Model",
            "rows": rows,
        }

    raise ValueError(f"Unsupported report_type: {report_type}")
