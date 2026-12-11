"""
FIMCS KPI Summary & Operational Fuel Reports Analytics Service.
Powered by the normalized relational schema (FuelTransaction + 1:1 details + FuelStockLedger + StorageStockTake).
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from typing import Any
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.fuel import (
    FuelStockLedger,
    FuelTransaction,
    StorageStockTake,
)
from app.models.master import FuelStorage
from app.services.fuel_service import to_float, transaction_eager_options


def _date_range(start_date: date, end_date: date) -> list[date]:
    days: list[date] = []
    cur = start_date
    while cur <= end_date:
        days.append(cur)
        cur += timedelta(days=1)
    return days


def _get_opening_stock_map(
    db: Session,
    storages: list[FuelStorage],
    before_date: date,
) -> dict[uuid.UUID, float]:
    """
    Computes Opening Stock on Hand (SOH) per storage right before `before_date`:
      latest OPENING_CUTOFF stock take (mining_date <= before_date)
      + net FuelStockLedger delta_liters between cutoff mining_date and before_date - 1.
    """
    cutoff_rows = db.scalars(
        select(StorageStockTake)
        .where(
            StorageStockTake.stock_take_type == "OPENING_CUTOFF",
            StorageStockTake.mining_date <= before_date,
        )
        .order_by(StorageStockTake.mining_date.desc(), StorageStockTake.recorded_at.desc())
    ).all()

    latest_cutoff: dict[uuid.UUID, StorageStockTake] = {}
    for row in cutoff_rows:
        if row.storage_id not in latest_cutoff:
            latest_cutoff[row.storage_id] = row

    earliest_cutoff = min(
        (r.mining_date for r in latest_cutoff.values()),
        default=before_date - timedelta(days=30),
    )

    prior_ledger = db.scalars(
        select(FuelStockLedger).where(
            FuelStockLedger.mining_date >= earliest_cutoff,
            FuelStockLedger.mining_date < before_date,
            FuelStockLedger.entry_type != "OPENING_BALANCE",
        )
    ).all()

    opening: dict[uuid.UUID, float] = {}
    for st in storages:
        init = latest_cutoff.get(st.id)
        base_qty = float(init.opening_quantity_liters) if init else 0.0
        cutoff_date = init.mining_date if init else earliest_cutoff
        delta = 0.0
        for entry in prior_ledger:
            if entry.storage_id != st.id or entry.mining_date < cutoff_date:
                continue
            delta += float(entry.delta_liters or 0)
        opening[st.id] = round(max(0.0, base_qty + delta), 2)
    return opening


def _filter_posted_transactions(
    db: Session,
    start_date: date,
    end_date: date,
    shift: str | None = None,
    storage_id: uuid.UUID | None = None,
) -> list[FuelTransaction]:
    stmt = (
        select(FuelTransaction)
        .options(*transaction_eager_options())
        .where(
            FuelTransaction.lifecycle_status == "POSTED",
            FuelTransaction.mining_date >= start_date,
            FuelTransaction.mining_date <= end_date,
        )
        .order_by(FuelTransaction.transaction_at.desc())
    )
    if shift and shift.upper() in ("DAY", "NIGHT"):
        stmt = stmt.where(FuelTransaction.shift == shift.upper())
    if storage_id:
        stmt = stmt.where(FuelTransaction.storage_id == storage_id)
    return list(db.scalars(stmt).unique().all())


def _detect_transaction_anomalies(txs: list[FuelTransaction]) -> list[dict[str, Any]]:
    anomalies: list[dict[str, Any]] = []
    for tx in txs:
        flags: list[str] = []
        severity = "WARNING"
        qty = float(tx.quantity_liters or 0)
        issue = tx.issue_detail
        unit = issue.equipment_unit if issue else None
        transfer = tx.transfer_detail

        if tx.flow_meter_match_status == "MISMATCH":
            flags.append(
                f"AI Flowmeter Mismatch (Submitted: {to_float(tx.flow_meter_end)} vs AI: {to_float(tx.ai_flow_meter_reading)})"
            )
            severity = "CRITICAL"
        if tx.hour_meter_match_status == "MISMATCH":
            cur_hm = to_float(issue.current_hour_meter) if issue else None
            flags.append(
                f"AI Hour Meter Mismatch (Submitted: {cur_hm} vs AI: {to_float(tx.ai_hour_meter_reading)})"
            )
            severity = "CRITICAL"

        if tx.transaction_type == "ISSUE" and issue:
            tank_cap = unit.effective_tank_capacity_liters if unit else 0.0
            budget_rate = unit.effective_budget_fuel_rate if unit else 0.0
            if tank_cap > 0 and qty > tank_cap * 1.05:
                flags.append(f"Over Tank Capacity ({qty:.0f}L > {tank_cap:.0f}L)")
                severity = "CRITICAL"

            hm_delta = to_float(issue.hour_meter_delta)
            if hm_delta is not None:
                if hm_delta < 0:
                    flags.append(
                        f"Hour Meter Regression ({to_float(issue.previous_hour_meter)} -> {to_float(issue.current_hour_meter)})"
                    )
                    severity = "CRITICAL"
                elif hm_delta == 0 and qty >= 100:
                    flags.append("Stagnant Hour Meter (0h delta with >=100L refuel)")
                elif hm_delta > 24:
                    flags.append(f"Hour Meter Jump > 24h (+{hm_delta:.1f}h)")

            fuel_rate = to_float(issue.fuel_rate_l_per_hm)
            if fuel_rate is not None and budget_rate > 0 and fuel_rate > budget_rate * 1.35:
                flags.append(f"High Fuel Rate ({fuel_rate:.1f} vs budget {budget_rate:.1f} L/HM)")

        if tx.transaction_type == "TRANSFER_IN" and transfer and transfer.transit_loss_liters is not None:
            loss = float(transfer.transit_loss_liters)
            if loss > max(50.0, qty * 0.01):
                flags.append(f"High Transfer Transit Loss ({loss:.1f}L)")
                severity = "CRITICAL"

        if flags:
            anomalies.append({
                "id": str(tx.id),
                "transaction_code": tx.transaction_code,
                "transaction_type": tx.transaction_type,
                "transaction_at": tx.transaction_at.isoformat(),
                "mining_date": tx.mining_date.isoformat(),
                "shift": tx.shift,
                "storage_code": tx.storage.storage_code if tx.storage else None,
                "equipment_sap_code": unit.sap_code if unit else None,
                "equipment_technical_id": unit.technical_id if unit else None,
                "quantity_liters": round(qty, 2),
                "current_hour_meter": to_float(issue.current_hour_meter) if issue else None,
                "previous_hour_meter": to_float(issue.previous_hour_meter) if issue else None,
                "hour_meter_delta": to_float(issue.hour_meter_delta) if issue else None,
                "fuel_rate_l_per_hm": to_float(issue.fuel_rate_l_per_hm) if issue else None,
                "flow_meter_end": to_float(tx.flow_meter_end),
                "ai_flow_meter_reading": to_float(tx.ai_flow_meter_reading),
                "ai_hour_meter_reading": to_float(tx.ai_hour_meter_reading),
                "validation_status": tx.validation_status,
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
            select(FuelStorage)
            .where(FuelStorage.is_active.is_(True))
            .order_by(FuelStorage.display_order, FuelStorage.storage_code)
        ).all()
    )
    filtered_storages = [s for s in storages if not storage_id or s.id == storage_id]
    txs = _filter_posted_transactions(db, start_date, end_date, shift=shift, storage_id=storage_id)
    opening_map = _get_opening_stock_map(db, filtered_storages, before_date=start_date)

    total_dispensed = 0.0
    dispensed_count = 0
    total_received = 0.0
    received_count = 0
    total_transfer_in = 0.0
    total_transfer_out = 0.0
    total_adjustment_net = 0.0
    production_liters = 0.0
    non_production_liters = 0.0
    unique_unit_ids: set[uuid.UUID] = set()

    st_in: dict[uuid.UUID, float] = defaultdict(float)
    st_out: dict[uuid.UUID, float] = defaultdict(float)
    st_receipt: dict[uuid.UUID, float] = defaultdict(float)
    st_issue: dict[uuid.UUID, float] = defaultdict(float)
    st_tfi: dict[uuid.UUID, float] = defaultdict(float)
    st_tfo: dict[uuid.UUID, float] = defaultdict(float)

    days = _date_range(start_date, end_date)
    daily_map: dict[str, dict[str, float]] = {
        d.isoformat(): {"date": d.isoformat(), "receipt": 0.0, "issue": 0.0, "transfer": 0.0}
        for d in days
    }

    shift_stats = {
        "DAY": {
            "shift": "DAY",
            "label": "Shift 1 (Day 06:00–17:59)",
            "liters": 0.0,
            "transactions": 0,
            "units": set(),
        },
        "NIGHT": {
            "shift": "NIGHT",
            "label": "Shift 2 (Night 18:00–05:59)",
            "liters": 0.0,
            "transactions": 0,
            "units": set(),
        },
    }

    unit_agg: dict[uuid.UUID, dict[str, Any]] = {}

    for tx in txs:
        qty = abs(float(tx.quantity_liters or 0))
        d_key = tx.mining_date.isoformat()

        if tx.transaction_type == "RECEIPT":
            total_received += qty
            received_count += 1
            st_in[tx.storage_id] += qty
            st_receipt[tx.storage_id] += qty
            if d_key in daily_map:
                daily_map[d_key]["receipt"] += qty
        elif tx.transaction_type == "TRANSFER_IN":
            total_transfer_in += qty
            st_in[tx.storage_id] += qty
            st_tfi[tx.storage_id] += qty
        elif tx.transaction_type == "TRANSFER_OUT":
            total_transfer_out += qty
            st_out[tx.storage_id] += qty
            st_tfo[tx.storage_id] += qty
            if d_key in daily_map:
                daily_map[d_key]["transfer"] += qty
        elif tx.transaction_type == "ADJUSTMENT":
            if tx.stock_direction == "IN":
                total_adjustment_net += qty
                st_in[tx.storage_id] += qty
            else:
                total_adjustment_net -= qty
                st_out[tx.storage_id] += qty
        elif tx.transaction_type == "ISSUE":
            total_dispensed += qty
            dispensed_count += 1
            st_out[tx.storage_id] += qty
            st_issue[tx.storage_id] += qty
            if d_key in daily_map:
                daily_map[d_key]["issue"] += qty

            issue = tx.issue_detail
            unit = issue.equipment_unit if issue else None
            model = unit.model if unit else None
            fleet_cat = model.fleet_category if model else "NON_PRODUCTION"

            if fleet_cat == "PRODUCTION":
                production_liters += qty
            else:
                non_production_liters += qty

            if unit:
                unique_unit_ids.add(unit.id)
                bucket = unit_agg.setdefault(
                    unit.id,
                    {
                        "equipment_unit_id": str(unit.id),
                        "sap_code": unit.sap_code,
                        "unit_code": unit.unit_code,
                        "technical_id": unit.technical_id,
                        "model_name": model.model_name if model else unit.technical_id,
                        "fleet_category": fleet_cat,
                        "total_liters": 0.0,
                        "refuel_count": 0,
                        "hour_meter_delta_total": 0.0,
                        "budget_fuel_rate": unit.effective_budget_fuel_rate,
                    },
                )
                bucket["total_liters"] += qty
                bucket["refuel_count"] += 1
                if issue and issue.hour_meter_delta and float(issue.hour_meter_delta) > 0:
                    bucket["hour_meter_delta_total"] += float(issue.hour_meter_delta)

            sh_key = "NIGHT" if tx.shift == "NIGHT" else "DAY"
            shift_stats[sh_key]["liters"] += qty
            shift_stats[sh_key]["transactions"] += 1
            if unit:
                shift_stats[sh_key]["units"].add(unit.id)

    storage_cards = []
    total_opening = 0.0
    total_closing_soh = 0.0
    total_capacity = 0.0
    for st in filtered_storages:
        op = opening_map.get(st.id, 0.0)
        closing = round(max(0.0, op + st_in[st.id] - st_out[st.id]), 2)
        cap = float(st.capacity_liters or 1)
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
            "minimum_stock_liters": round(float(st.minimum_stock_liters or 0), 2),
            "opening_stock_liters": round(op, 2),
            "received_liters": round(st_receipt[st.id] + st_tfi[st.id], 2),
            "issued_liters": round(st_issue[st.id], 2),
            "transfer_out_liters": round(st_tfo[st.id], 2),
            "closing_soh_liters": closing,
            "fill_percentage": fill_pct,
            "status": "LOW" if fill_pct < 20 else ("MEDIUM" if fill_pct < 45 else "HEALTHY"),
        })

    unit_list = []
    for item in unit_agg.values():
        hm_d = item["hour_meter_delta_total"]
        actual_rate = round(item["total_liters"] / hm_d, 2) if hm_d > 0 else None
        budget = float(item["budget_fuel_rate"] or 0.0)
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
            "hour_meter_delta_total": round(hm_d, 2),
            "actual_fuel_rate": actual_rate,
            "variance_percentage": variance_pct,
            "rate_status": rate_status,
        })

    top_consumers = sorted(unit_list, key=lambda x: x["total_liters"], reverse=True)[:10]
    fuel_rate_monitoring = sorted(
        [u for u in unit_list if u["actual_fuel_rate"] is not None],
        key=lambda x: (x["variance_percentage"] if x["variance_percentage"] is not None else -999),
        reverse=True,
    )[:12]

    anomalies = _detect_transaction_anomalies(txs)

    live_feed = []
    for tx in txs[:15]:
        issue = tx.issue_detail
        unit = issue.equipment_unit if issue else None
        flow_att = next((a.file_url for a in tx.attachments if a.attachment_type == "FLOW_METER"), None)
        hm_att = next((a.file_url for a in tx.attachments if a.attachment_type == "HOUR_METER"), None)
        live_feed.append({
            "id": str(tx.id),
            "transaction_code": tx.transaction_code,
            "transaction_type": tx.transaction_type,
            "transaction_at": tx.transaction_at.isoformat(),
            "mining_date": tx.mining_date.isoformat(),
            "shift": tx.shift,
            "storage_code": tx.storage.storage_code if tx.storage else None,
            "equipment_sap_code": unit.sap_code if unit else None,
            "equipment_technical_id": unit.technical_id if unit else None,
            "quantity_liters": to_float(tx.quantity_liters) or 0.0,
            "current_hour_meter": to_float(issue.current_hour_meter) if issue else None,
            "flow_meter_end": to_float(tx.flow_meter_end),
            "validation_status": tx.validation_status,
            "operator_name": tx.operator_name,
            "flow_meter_photo_url": flow_att,
            "hour_meter_photo_url": hm_att,
        })

    overall_fill_pct = round((total_closing_soh / total_capacity) * 100.0, 1) if total_capacity > 0 else 0.0
    prod_share = round((production_liters / total_dispensed) * 100.0, 1) if total_dispensed > 0 else 0.0
    non_prod_share = round((non_production_liters / total_dispensed) * 100.0, 1) if total_dispensed > 0 else 0.0
    avg_per_unit = round(total_dispensed / len(unique_unit_ids), 1) if unique_unit_ids else 0.0

    shift_summary = [
        {
            "shift": v["shift"],
            "label": v["label"],
            "liters": round(v["liters"], 2),
            "transactions": v["transactions"],
            "unique_units": len(v["units"]),
            "share_percentage": round((v["liters"] / total_dispensed) * 100.0, 1) if total_dispensed > 0 else 0.0,
        }
        for v in shift_stats.values()
    ]

    return {
        "period": {
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
            "shift": shift or "ALL",
        },
        "kpis": {
            "total_dispensed_liters": round(total_dispensed, 2),
            "dispensed_transactions": dispensed_count,
            "total_received_liters": round(total_received, 2),
            "received_transactions": received_count,
            "current_soh_liters": round(total_closing_soh, 2),
            "total_capacity_liters": round(total_capacity, 2),
            "soh_fill_percentage": overall_fill_pct,
            "active_units_served": len(unique_unit_ids),
            "avg_liters_per_unit": avg_per_unit,
            "production_liters": round(production_liters, 2),
            "production_share_percentage": prod_share,
            "non_production_liters": round(non_production_liters, 2),
            "non_production_share_percentage": non_prod_share,
            "anomaly_count": len(anomalies),
            "pending_validation_count": sum(1 for t in txs if t.validation_status == "PENDING"),
        },
        "fuel_movement": {
            "opening_stock_liters": round(total_opening, 2),
            "vendor_receipt_liters": round(total_received, 2),
            "transfer_in_liters": round(total_transfer_in, 2),
            "equipment_issue_liters": round(total_dispensed, 2),
            "transfer_out_liters": round(total_transfer_out, 2),
            "adjustment_net_liters": round(total_adjustment_net, 2),
            "closing_soh_liters": round(total_closing_soh, 2),
        },
        "daily_trend": [
            {
                "date": v["date"],
                "receipt": round(v["receipt"], 2),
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
            select(FuelStorage)
            .where(FuelStorage.is_active.is_(True))
            .order_by(FuelStorage.display_order, FuelStorage.storage_code)
        ).all()
    )
    filtered_storages = [s for s in storages if not storage_id or s.id == storage_id]
    txs = _filter_posted_transactions(db, start_date, end_date, shift=shift, storage_id=storage_id)
    days = _date_range(start_date, end_date)

    if report_type == "multi_station_fuel_balance":
        running_stock = _get_opening_stock_map(db, filtered_storages, before_date=start_date)
        by_date_storage: dict[tuple[date, uuid.UUID], dict[str, float]] = defaultdict(
            lambda: {"receipt": 0.0, "issue": 0.0, "transfer": 0.0, "adjustment": 0.0}
        )
        for tx in txs:
            qty = abs(float(tx.quantity_liters or 0))
            b = by_date_storage[(tx.mining_date, tx.storage_id)]
            if tx.transaction_type in ("RECEIPT", "TRANSFER_IN"):
                b["receipt"] += qty
            elif tx.transaction_type == "ISSUE":
                b["issue"] += qty
            elif tx.transaction_type == "TRANSFER_OUT":
                b["transfer"] += qty
            elif tx.transaction_type == "ADJUSTMENT":
                b["adjustment"] += qty if tx.stock_direction == "IN" else -qty

        rows = []
        for d in days:
            stations_day = {}
            tot_rec = tot_iss = tot_tf = tot_stk = 0.0
            for st in filtered_storages:
                op = running_stock[st.id]
                mov = by_date_storage[(d, st.id)]
                rec = round(mov["receipt"], 2)
                iss = round(mov["issue"], 2)
                tf = round(mov["transfer"], 2)
                adj = round(mov["adjustment"], 2)
                closing = round(max(0.0, op + rec - iss - tf + adj), 2)
                running_stock[st.id] = closing
                stations_day[st.storage_code] = {
                    "storage_id": str(st.id),
                    "opening": round(op, 2),
                    "receipt": rec,
                    "issue": iss,
                    "transfer": tf,
                    "adjustment": adj,
                    "closing": closing,
                }
                tot_rec += rec
                tot_iss += iss
                tot_tf += tf
                tot_stk += closing
            rows.append({
                "date": d.isoformat(),
                "stations": stations_day,
                "total_receipt": round(tot_rec, 2),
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
                    "capacity_liters": float(s.capacity_liters),
                }
                for s in filtered_storages
            ],
            "rows": rows,
        }

    if report_type == "unit_consumption":
        agg: dict[uuid.UUID, dict[str, Any]] = {}
        for tx in txs:
            if tx.transaction_type != "ISSUE" or not tx.issue_detail or not tx.issue_detail.equipment_unit:
                continue
            issue = tx.issue_detail
            u = issue.equipment_unit
            m = u.model
            b = agg.setdefault(
                u.id,
                {
                    "equipment_unit_id": str(u.id),
                    "sap_code": u.sap_code,
                    "unit_code": u.unit_code,
                    "technical_id": u.technical_id,
                    "model_name": m.model_name if m else "",
                    "equipment_type": m.equipment_type if m else "EQUIPMENT",
                    "fleet_category": m.fleet_category if m else "NON_PRODUCTION",
                    "refuel_count": 0,
                    "total_liters": 0.0,
                    "hour_meter_delta": 0.0,
                    "budget_fuel_rate": u.effective_budget_fuel_rate,
                    "last_hour_meter": to_float(issue.current_hour_meter) or 0.0,
                },
            )
            b["refuel_count"] += 1
            b["total_liters"] += abs(float(tx.quantity_liters or 0))
            if issue.hour_meter_delta and float(issue.hour_meter_delta) > 0:
                b["hour_meter_delta"] += float(issue.hour_meter_delta)
            cur_hm = to_float(issue.current_hour_meter)
            if cur_hm and cur_hm > b["last_hour_meter"]:
                b["last_hour_meter"] = cur_hm

        rows = []
        for item in agg.values():
            rate = round(item["total_liters"] / item["hour_meter_delta"], 2) if item["hour_meter_delta"] > 0 else None
            bud = item["budget_fuel_rate"]
            var_pct = round(((rate - bud) / bud) * 100.0, 1) if rate is not None and bud > 0 else None
            rows.append({
                **item,
                "total_liters": round(item["total_liters"], 2),
                "hour_meter_delta": round(item["hour_meter_delta"], 2),
                "fuel_rate_l_per_hm": rate,
                "variance_percentage": var_pct,
            })
        rows.sort(key=lambda r: r["total_liters"], reverse=True)
        return {
            "report_type": report_type,
            "title": "Fuel Consumption per Equipment Unit & Category",
            "summary": {
                "total_units": len(rows),
                "total_liters": round(sum(r["total_liters"] for r in rows), 2),
                "total_refuels": sum(r["refuel_count"] for r in rows),
            },
            "rows": rows,
        }

    if report_type == "station_distribution":
        st_agg: dict[uuid.UUID, dict[str, Any]] = {}
        for st in filtered_storages:
            st_agg[st.id] = {
                "storage_id": str(st.id),
                "storage_code": st.storage_code,
                "name": st.name,
                "storage_type": st.storage_type,
                "capacity_liters": float(st.capacity_liters),
                "receipt_liters": 0.0,
                "issue_liters": 0.0,
                "transfer_out_liters": 0.0,
                "transactions": 0,
            }
        total_issue_all = 0.0
        for tx in txs:
            if tx.storage_id not in st_agg:
                continue
            b = st_agg[tx.storage_id]
            qty = abs(float(tx.quantity_liters or 0))
            b["transactions"] += 1
            if tx.transaction_type in ("RECEIPT", "TRANSFER_IN"):
                b["receipt_liters"] += qty
            elif tx.transaction_type == "ISSUE":
                b["issue_liters"] += qty
                total_issue_all += qty
            elif tx.transaction_type == "TRANSFER_OUT":
                b["transfer_out_liters"] += qty

        rows = []
        for item in st_agg.values():
            share = round((item["issue_liters"] / total_issue_all) * 100.0, 1) if total_issue_all > 0 else 0.0
            net = item["receipt_liters"] - item["issue_liters"] - item["transfer_out_liters"]
            rows.append({
                **item,
                "receipt_liters": round(item["receipt_liters"], 2),
                "issue_liters": round(item["issue_liters"], 2),
                "transfer_out_liters": round(item["transfer_out_liters"], 2),
                "net_flow_liters": round(net, 2),
                "issue_share_percentage": share,
            })
        rows.sort(key=lambda r: r["issue_liters"] + r["transfer_out_liters"], reverse=True)
        return {
            "report_type": report_type,
            "title": "Tank & Mobile Bowser Allocation Distribution",
            "rows": rows,
        }

    if report_type == "vendor_inward_gr":
        gr_txs = [t for t in txs if t.transaction_type == "RECEIPT"]
        rows = []
        for t in gr_txs:
            rd = t.receipt_detail
            v = rd.vendor if rd else None
            do_att = next((a.file_url for a in t.attachments if a.attachment_type == "DELIVERY_ORDER"), None)
            rows.append({
                "id": str(t.id),
                "transaction_code": t.transaction_code,
                "transaction_at": t.transaction_at.isoformat(),
                "mining_date": t.mining_date.isoformat(),
                "shift": t.shift,
                "storage_code": t.storage.storage_code if t.storage else None,
                "vendor_code": v.code if v else None,
                "vendor_name": v.name if v else "-",
                "purchase_order_number": (rd.purchase_order_number if rd else None) or "-",
                "delivery_order_number": (rd.delivery_order_number if rd else None) or "-",
                "transport_mode": rd.transport_mode if rd else "BARGE",
                "bill_of_lading_liters": to_float(rd.bill_of_lading_liters) if rd else None,
                "quantity_liters": to_float(t.quantity_liters) or 0.0,
                "delivery_variance_liters": to_float(rd.delivery_variance_liters) if rd else None,
                "flow_meter_start": to_float(t.flow_meter_start),
                "flow_meter_end": to_float(t.flow_meter_end),
                "validation_status": t.validation_status,
                "operator_name": t.operator_name,
                "delivery_order_photo_url": do_att,
            })
        return {
            "report_type": report_type,
            "title": "Vendor Barge & Tanker Fuel Receipts",
            "summary": {
                "total_deliveries": len(rows),
                "total_liters": round(sum(r["quantity_liters"] for r in rows), 2),
            },
            "rows": rows,
        }

    if report_type == "audit_anomaly":
        anomalies = _detect_transaction_anomalies(txs)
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
            key = (tx.operator_name or "Operator", tx.shift)
            b = fm_agg.setdefault(
                key,
                {
                    "operator_name": key[0],
                    "shift": key[1],
                    "trips": 0,
                    "total_liters": 0.0,
                    "with_attachments": 0,
                    "ai_matched": 0,
                    "ai_checked": 0,
                },
            )
            b["trips"] += 1
            b["total_liters"] += abs(float(tx.quantity_liters or 0))
            if tx.attachments:
                b["with_attachments"] += 1
            if tx.flow_meter_match_status in ("MATCH", "MISMATCH"):
                b["ai_checked"] += 1
                if tx.flow_meter_match_status == "MATCH":
                    b["ai_matched"] += 1

        rows = []
        for item in fm_agg.values():
            photo_pct = round((item["with_attachments"] / item["trips"]) * 100.0, 1) if item["trips"] else 0.0
            ai_pct = round((item["ai_matched"] / item["ai_checked"]) * 100.0, 1) if item["ai_checked"] else 100.0
            rows.append({
                "operator_name": item["operator_name"],
                "shift": item["shift"],
                "trips": item["trips"],
                "total_liters": round(item["total_liters"], 2),
                "attachment_compliance_percentage": photo_pct,
                "ai_match_percentage": ai_pct,
            })
        rows.sort(key=lambda r: r["total_liters"], reverse=True)
        return {
            "report_type": report_type,
            "title": "Fuel Operator Performance & Productivity per Shift",
            "rows": rows,
        }

    if report_type == "daily_reconciliation":
        opening_map = _get_opening_stock_map(db, filtered_storages, before_date=start_date)
        running_total = sum(opening_map.values())
        physical_rows = db.scalars(
            select(StorageStockTake).where(
                StorageStockTake.mining_date >= start_date,
                StorageStockTake.mining_date <= end_date,
                StorageStockTake.physical_sounding_liters.is_not(None),
            )
        ).all()
        phys_by_date: dict[date, float] = defaultdict(float)
        for pr in physical_rows:
            if not storage_id or pr.storage_id == storage_id:
                phys_by_date[pr.mining_date] += float(pr.physical_sounding_liters or 0)

        rows = []
        for d in days:
            d_txs = [t for t in txs if t.mining_date == d]
            inflow = sum(abs(float(t.quantity_liters)) for t in d_txs if t.transaction_type == "RECEIPT")
            outflow = sum(abs(float(t.quantity_liters)) for t in d_txs if t.transaction_type == "ISSUE")
            tfi = sum(abs(float(t.quantity_liters)) for t in d_txs if t.transaction_type == "TRANSFER_IN")
            tfo = sum(abs(float(t.quantity_liters)) for t in d_txs if t.transaction_type == "TRANSFER_OUT")
            adj = sum(
                (abs(float(t.quantity_liters)) if t.stock_direction == "IN" else -abs(float(t.quantity_liters)))
                for t in d_txs
                if t.transaction_type == "ADJUSTMENT"
            )
            opening = running_total
            closing = round(max(0.0, opening + inflow + tfi - outflow - tfo + adj), 2)
            running_total = closing
            phys = round(phys_by_date[d], 2) if d in phys_by_date else None
            deviation = round(phys - closing, 2) if phys is not None else None
            rows.append({
                "date": d.isoformat(),
                "opening_stock_liters": round(opening, 2),
                "receipt_inflow_liters": round(inflow, 2),
                "issue_outflow_liters": round(outflow, 2),
                "net_transfer_liters": round(tfi - tfo, 2),
                "adjustment_net_liters": round(adj, 2),
                "system_closing_liters": closing,
                "physical_sounding_liters": phys,
                "deviation_liters": deviation,
                "transactions": len(d_txs),
            })
        return {
            "report_type": report_type,
            "title": "Daily Flow Reconciliation & Stock Take Deviation",
            "rows": rows,
        }

    if report_type == "unit_model_consumption":
        mod_agg: dict[uuid.UUID, dict[str, Any]] = {}
        for tx in txs:
            if tx.transaction_type != "ISSUE" or not tx.issue_detail or not tx.issue_detail.equipment_unit:
                continue
            issue = tx.issue_detail
            u = issue.equipment_unit
            m = u.model
            if not m:
                continue
            b = mod_agg.setdefault(
                m.id,
                {
                    "equipment_model_id": str(m.id),
                    "model_code": m.model_code,
                    "brand": m.brand,
                    "model_name": m.model_name,
                    "equipment_type": m.equipment_type,
                    "fleet_category": m.fleet_category,
                    "budget_fuel_rate": float(m.budget_fuel_rate_l_per_hm),
                    "units": set(),
                    "refuel_count": 0,
                    "total_liters": 0.0,
                    "hour_meter_delta": 0.0,
                },
            )
            b["units"].add(u.id)
            b["refuel_count"] += 1
            b["total_liters"] += abs(float(tx.quantity_liters or 0))
            if issue.hour_meter_delta and float(issue.hour_meter_delta) > 0:
                b["hour_meter_delta"] += float(issue.hour_meter_delta)

        rows = []
        for item in mod_agg.values():
            avg_rate = (
                round(item["total_liters"] / item["hour_meter_delta"], 2)
                if item["hour_meter_delta"] > 0
                else None
            )
            rows.append({
                "equipment_model_id": item["equipment_model_id"],
                "model_code": item["model_code"],
                "brand": item["brand"],
                "model_name": item["model_name"],
                "equipment_type": item["equipment_type"],
                "fleet_category": item["fleet_category"],
                "budget_fuel_rate": item["budget_fuel_rate"],
                "unit_count": len(item["units"]),
                "refuel_count": item["refuel_count"],
                "total_liters": round(item["total_liters"], 2),
                "hour_meter_delta": round(item["hour_meter_delta"], 2),
                "average_fuel_rate_l_per_hm": avg_rate,
            })
        rows.sort(key=lambda r: r["total_liters"], reverse=True)
        return {
            "report_type": report_type,
            "title": "Fuel Consumption per Equipment Model",
            "rows": rows,
        }

    raise ValueError(f"Unsupported report_type: {report_type}")
