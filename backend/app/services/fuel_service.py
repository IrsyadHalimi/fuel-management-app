"""Core FIMCS Fuel Transaction business rules & helpers."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.fuel import AIScreeningLog, FuelTransaction
from app.models.master import FleetUnit, MasterStorage
from app.services.meter_ai import meter_ai_service


def derive_shift_and_mining_date(trx_date: date, jam_isi: str, explicit_shift: str | None = None) -> tuple[str, date]:
    """
    Mining operational shift rules (from fmsbot-backend):
      - Day Shift (Shift 1)   : 06:00 - 17:59 -> mining_date = trx_date
      - Night Shift (Shift 2) : 18:00 - 23:59 -> mining_date = trx_date
                                00:00 - 05:59 -> mining_date = trx_date - 1 day
    """
    hour = 8
    raw = (jam_isi or "").strip()
    if len(raw) >= 2 and raw[:2].isdigit():
        hour = int(raw[:2])

    if explicit_shift and explicit_shift.upper() in ("DAY", "NIGHT"):
        shift = explicit_shift.upper()
    else:
        shift = "DAY" if 6 <= hour < 18 else "NIGHT"

    mining_date = trx_date - timedelta(days=1) if (shift == "NIGHT" and hour < 6) else trx_date
    return shift, mining_date


def next_transaction_code(db: Session, trx_type: str, trx_date: date) -> str:
    prefix = f"{trx_type.upper()}-{trx_date.strftime('%Y%m%d')}-"
    count = db.scalar(
        select(func.count(FuelTransaction.id)).where(FuelTransaction.transaction_code.like(f"{prefix}%"))
    ) or 0
    seq = count + 1
    while True:
        code = f"{prefix}{seq:04d}"
        exists = db.scalar(select(FuelTransaction.id).where(FuelTransaction.transaction_code == code))
        if not exists:
            return code
        seq += 1


def compute_meter_match(user_val: float | None, ai_val: float | None, tolerance: float = 2.0) -> tuple[str, bool]:
    if ai_val is None:
        return "UNREAD", False
    if user_val is None:
        return "MISMATCH", False
    if abs(float(user_val) - float(ai_val)) <= tolerance:
        return "MATCH", True
    return "MISMATCH", False


def evaluate_screening_status(
    trx_type: str,
    hm_status: str,
    flow_status: str,
    has_hm_photo: bool,
    has_flow_photo: bool,
) -> str:
    if trx_type == "OFI":
        if flow_status == "MISMATCH" or hm_status == "MISMATCH":
            return "Mismatch"
        if flow_status == "MATCH" and (hm_status == "MATCH" or not has_hm_photo):
            return "Validated"
        return "Pending"
    # GRV / TFI / TFO only check flowmeter
    if flow_status == "MISMATCH":
        return "Mismatch"
    if flow_status == "MATCH":
        return "Validated"
    return "Pending"


def _resolve_uploaded_file(rel_url: str | None) -> Path | None:
    if not rel_url:
        return None
    cleaned = rel_url.strip().lstrip("/")
    if cleaned.startswith("uploads/"):
        cleaned = cleaned[len("uploads/") :]
    candidate = get_settings().upload_path / cleaned
    return candidate if candidate.is_file() else None


def run_ai_screening_for_transaction(db: Session, trx: FuelTransaction) -> tuple[FuelTransaction, AIScreeningLog]:
    """Runs the embedded YOLOv8 + CRNN models on a transaction's flowmeter & HM photos."""
    total_latency = 0.0
    hm_read_status = "SKIPPED"
    flow_read_status = "SKIPPED"
    hm_engine = None
    flow_engine = None

    flow_file = _resolve_uploaded_file(trx.flow_meter_foto)
    if flow_file:
        flow_res = meter_ai_service.read_flowmeter_path(flow_file)
        total_latency += float(flow_res.get("latency_ms") or 0.0)
        flow_engine = flow_res.get("engine")
        if flow_res.get("success") and flow_res.get("extracted_value") is not None:
            trx.ai_flow_read = float(flow_res["extracted_value"])
            trx.ai_flow_confidence = float(flow_res.get("confidence") or 0.0)
            flow_read_status = "READ_OK"
        else:
            flow_read_status = str(flow_res.get("status") or "UNREAD").upper()

    hm_file = _resolve_uploaded_file(trx.hm_foto)
    if hm_file and trx.trx_type == "OFI":
        hm_res = meter_ai_service.read_hm_path(hm_file, previous_hm=trx.last_hm)
        total_latency += float(hm_res.get("latency_ms") or 0.0)
        hm_engine = hm_res.get("engine")
        if hm_res.get("success") and hm_res.get("extracted_value") is not None:
            trx.ai_hm_read = float(hm_res["extracted_value"])
            trx.ai_hm_confidence = float(hm_res.get("recognition_confidence") or 0.0)
            hm_read_status = "READ_OK"
        else:
            hm_read_status = str(hm_res.get("status") or "UNREAD").upper()

    flow_status, flow_match = compute_meter_match(trx.flow_meter_end, trx.ai_flow_read, tolerance=5.0)
    hm_status, hm_match = (
        compute_meter_match(trx.hm_km_unit, trx.ai_hm_read, tolerance=2.0)
        if trx.trx_type == "OFI"
        else ("N/A", False)
    )

    if trx.ai_flow_read is not None:
        trx.flow_status = flow_status
    if trx.trx_type == "OFI" and trx.ai_hm_read is not None:
        trx.hm_status = hm_status

    trx.screening_status = evaluate_screening_status(
        trx.trx_type,
        trx.hm_status,
        trx.flow_status,
        bool(trx.hm_foto),
        bool(trx.flow_meter_foto),
    )
    if trx.screening_status == "Validated":
        trx.date_screening = datetime.now(timezone.utc)
        if trx.final_flow_value is None:
            trx.final_flow_value = trx.flow_meter_end
        if trx.final_hm_value is None:
            trx.final_hm_value = trx.hm_km_unit

    log = AIScreeningLog(
        transaction_id=trx.id,
        hm_read_status=hm_read_status,
        flow_read_status=flow_read_status,
        hm_is_match=hm_match,
        flow_is_match=flow_match,
        user_hm=trx.hm_km_unit,
        ai_hm=trx.ai_hm_read,
        user_flow=trx.flow_meter_end,
        ai_flow=trx.ai_flow_read,
        hm_confidence=trx.ai_hm_confidence,
        flow_confidence=trx.ai_flow_confidence,
        hm_engine=hm_engine,
        flow_engine=flow_engine,
        latency_ms=round(total_latency, 1),
    )
    db.add(log)
    db.commit()
    db.refresh(trx)
    db.refresh(log)
    return trx, log


def serialize_transaction(trx: FuelTransaction, storage_map: dict[uuid.UUID, MasterStorage] | None = None) -> dict:
    st_name = None
    if storage_map and trx.storage_id and trx.storage_id in storage_map:
        st = storage_map[trx.storage_id]
        st_name = f"{st.storage_code} — {st.name}"
    elif trx.storage is not None:
        st_name = f"{trx.storage.storage_code} — {trx.storage.name}"

    return {
        "id": trx.id,
        "transaction_code": trx.transaction_code,
        "trx_type": trx.trx_type,
        "filling_activity": trx.filling_activity,
        "entry_type": trx.entry_type,
        "fluid_type": trx.fluid_type,
        "trx_date": trx.trx_date,
        "jam_isi": trx.jam_isi,
        "mining_date": trx.mining_date,
        "shift": trx.shift,
        "storage_id": trx.storage_id,
        "storage_name": st_name,
        "location_code": trx.location_code,
        "gas_station": trx.gas_station,
        "pit_location": trx.pit_location,
        "target_storage_id": trx.target_storage_id,
        "target_location_code": trx.target_location_code,
        "unit_id": trx.unit_id,
        "no_unit_sap": trx.no_unit_sap,
        "tech_id": trx.tech_id,
        "fleet_category": trx.fleet_category,
        "po_number": trx.po_number,
        "vendor_name": trx.vendor_name,
        "vendor_delivery_order": trx.vendor_delivery_order,
        "qty_liters": round(float(trx.qty_liters or 0.0), 2),
        "flow_meter_start": trx.flow_meter_start,
        "flow_meter_end": trx.flow_meter_end,
        "last_hm": trx.last_hm,
        "hm_km_unit": trx.hm_km_unit,
        "hm_delta": round(float(trx.hm_delta), 2) if trx.hm_delta is not None else None,
        "fuel_rate_l_per_hm": round(float(trx.fuel_rate_l_per_hm), 2) if trx.fuel_rate_l_per_hm is not None else None,
        "flow_meter_foto": trx.flow_meter_foto,
        "hm_foto": trx.hm_foto,
        "foto_unit": trx.foto_unit,
        "foto_surat_jalan": trx.foto_surat_jalan,
        "ai_hm_read": trx.ai_hm_read,
        "ai_flow_read": trx.ai_flow_read,
        "ai_hm_confidence": trx.ai_hm_confidence,
        "ai_flow_confidence": trx.ai_flow_confidence,
        "final_hm_value": trx.final_hm_value,
        "final_flow_value": trx.final_flow_value,
        "hm_status": trx.hm_status,
        "flow_status": trx.flow_status,
        "screening_status": trx.screening_status,
        "date_screening": trx.date_screening,
        "remark_flow": trx.remark_flow,
        "remarks_validator": trx.remarks_validator,
        "fuelman_name": trx.fuelman_name,
        "created_at": trx.created_at,
        "updated_at": trx.updated_at,
    }
