"""Core Fuel Management business rules, ledger posting, AI screening, and serialization helpers."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.core.config import get_settings
from app.models.fuel import (
    AIScreeningLog,
    FuelIssueDetail,
    FuelReceiptDetail,
    FuelStockLedger,
    FuelTransaction,
    FuelTransferDetail,
)
from app.models.master import EquipmentUnit, FuelStorage
from app.services.meter_ai import meter_ai_service


TRANSACTION_CODE_PREFIX: dict[str, str] = {
    "ISSUE": "ISS",
    "RECEIPT": "RCV",
    "TRANSFER_IN": "TFI",
    "TRANSFER_OUT": "TFO",
    "ADJUSTMENT": "ADJ",
}


def transaction_eager_options() -> list:
    """SQLAlchemy loader options to avoid N+1 queries when reading FuelTransaction graphs."""
    return [
        joinedload(FuelTransaction.site),
        joinedload(FuelTransaction.storage).joinedload(FuelStorage.pit_location),
        joinedload(FuelTransaction.fuel_type),
        joinedload(FuelTransaction.activity),
        joinedload(FuelTransaction.issue_detail)
        .joinedload(FuelIssueDetail.equipment_unit)
        .joinedload(EquipmentUnit.model),
        joinedload(FuelTransaction.issue_detail).joinedload(FuelIssueDetail.pit_location),
        joinedload(FuelTransaction.receipt_detail).joinedload(FuelReceiptDetail.vendor),
        joinedload(FuelTransaction.transfer_detail).joinedload(FuelTransferDetail.counterparty_storage),
        selectinload(FuelTransaction.attachments),
    ]


def to_decimal(val: float | Decimal | int | None, places: int = 2) -> Decimal | None:
    if val is None:
        return None
    q = Decimal(10) ** -places
    return Decimal(str(val)).quantize(q)


def to_float(val: Decimal | float | int | None, places: int = 2) -> float | None:
    if val is None:
        return None
    return round(float(val), places)


def resolve_stock_direction(transaction_type: str, explicit_direction: str | None = None) -> str:
    tt = transaction_type.upper()
    if tt in ("RECEIPT", "TRANSFER_IN"):
        return "IN"
    if tt in ("ISSUE", "TRANSFER_OUT"):
        return "OUT"
    if tt == "ADJUSTMENT":
        if explicit_direction and explicit_direction.upper() in ("IN", "OUT"):
            return explicit_direction.upper()
        return "IN"
    raise ValueError(f"Unsupported transaction_type: {transaction_type}")


def derive_shift_and_mining_date(
    transaction_at: datetime,
    explicit_shift: str | None = None,
) -> tuple[str, date]:
    """
    Mining operational shift rules:
      - DAY   (Shift 1): 06:00 - 17:59 -> mining_date = transaction_at.date()
      - NIGHT (Shift 2): 18:00 - 23:59 -> mining_date = transaction_at.date()
                         00:00 - 05:59 -> mining_date = transaction_at.date() - 1 day
    """
    hour = transaction_at.hour
    if explicit_shift and explicit_shift.upper() in ("DAY", "NIGHT"):
        shift = explicit_shift.upper()
    else:
        shift = "DAY" if 6 <= hour < 18 else "NIGHT"

    base_date = transaction_at.date()
    mining_date = base_date - timedelta(days=1) if (shift == "NIGHT" and hour < 6) else base_date
    return shift, mining_date


def next_transaction_code(db: Session, transaction_type: str, trx_date: date) -> str:
    prefix_code = TRANSACTION_CODE_PREFIX.get(transaction_type.upper(), "TRX")
    prefix = f"{prefix_code}-{trx_date.strftime('%Y%m%d')}-"
    count = (
        db.scalar(
            select(func.count(FuelTransaction.id)).where(
                FuelTransaction.transaction_code.like(f"{prefix}%")
            )
        )
        or 0
    )
    seq = count + 1
    while True:
        code = f"{prefix}{seq:04d}"
        exists = db.scalar(
            select(FuelTransaction.id).where(FuelTransaction.transaction_code == code)
        )
        if not exists:
            return code
        seq += 1


def post_ledger_entry(
    db: Session,
    trx: FuelTransaction,
    *,
    reverse: bool = False,
    actor_id: uuid.UUID | None = None,
    notes: str | None = None,
) -> FuelStockLedger:
    """Appends an immutable movement entry (+IN / -OUT) or VOID_REVERSAL to fuel_stock_ledger."""
    qty = abs(Decimal(str(trx.quantity_liters)))
    signed = qty if trx.stock_direction == "IN" else -qty
    if reverse:
        signed = -signed
        entry_type = "VOID_REVERSAL"
    else:
        entry_type = trx.transaction_type

    entry = FuelStockLedger(
        storage_id=trx.storage_id,
        fuel_type_id=trx.fuel_type_id,
        transaction_id=trx.id,
        entry_type=entry_type,
        mining_date=trx.mining_date,
        shift=trx.shift,
        movement_at=datetime.now(timezone.utc) if reverse else trx.transaction_at,
        delta_liters=signed,
        notes=notes or (f"Reversal of {trx.transaction_code}" if reverse else f"Posted {trx.transaction_code}"),
        created_by_id=actor_id or trx.created_by_id,
    )
    db.add(entry)
    return entry


def compute_meter_match(
    user_val: float | Decimal | None,
    ai_val: float | Decimal | None,
    tolerance: float = 2.0,
) -> tuple[str, bool]:
    if ai_val is None:
        return "UNREAD", False
    if user_val is None:
        return "MISMATCH", False
    if abs(float(user_val) - float(ai_val)) <= tolerance:
        return "MATCH", True
    return "MISMATCH", False


def evaluate_validation_status(
    transaction_type: str,
    hour_meter_match_status: str,
    flow_meter_match_status: str,
    has_hour_meter_photo: bool,
    has_flow_meter_photo: bool,
) -> str:
    if transaction_type == "ISSUE":
        if flow_meter_match_status == "MISMATCH" or hour_meter_match_status == "MISMATCH":
            return "MISMATCH"
        if flow_meter_match_status == "MATCH" and (
            hour_meter_match_status == "MATCH" or not has_hour_meter_photo
        ):
            return "VALIDATED"
        return "PENDING"

    if flow_meter_match_status == "MISMATCH":
        return "MISMATCH"
    if flow_meter_match_status == "MATCH" and has_flow_meter_photo:
        return "VALIDATED"
    return "PENDING"


def _resolve_uploaded_file(rel_url: str | None) -> Path | None:
    if not rel_url:
        return None
    cleaned = rel_url.strip().lstrip("/")
    if cleaned.startswith("uploads/"):
        cleaned = cleaned[len("uploads/") :]
    candidate = get_settings().upload_path / cleaned
    return candidate if candidate.is_file() else None


def run_ai_screening_for_transaction(
    db: Session,
    trx: FuelTransaction,
) -> tuple[FuelTransaction, AIScreeningLog]:
    """Runs the embedded YOLOv8 + CRNN models on a transaction's FLOW_METER & HOUR_METER attachments."""
    total_latency = 0.0
    hm_read_status = "SKIPPED"
    flow_read_status = "SKIPPED"
    hm_engine = None
    flow_engine = None

    flow_att = next((a for a in reversed(trx.attachments) if a.attachment_type == "FLOW_METER"), None)
    hm_att = next((a for a in reversed(trx.attachments) if a.attachment_type == "HOUR_METER"), None)

    flow_file = _resolve_uploaded_file(flow_att.file_url) if flow_att else None
    if flow_file:
        flow_res = meter_ai_service.read_flowmeter_path(flow_file)
        total_latency += float(flow_res.get("latency_ms") or 0.0)
        flow_engine = flow_res.get("engine")
        if flow_res.get("success") and flow_res.get("extracted_value") is not None:
            trx.ai_flow_meter_reading = to_decimal(flow_res["extracted_value"], 2)
            trx.ai_flow_meter_confidence = to_decimal(flow_res.get("confidence") or 0.0, 4)
            flow_read_status = "READ_OK"
        else:
            flow_read_status = str(flow_res.get("status") or "UNREAD").upper()

    issue = trx.issue_detail
    hm_file = _resolve_uploaded_file(hm_att.file_url) if hm_att else None
    if hm_file and trx.transaction_type == "ISSUE":
        prev_hm = float(issue.previous_hour_meter) if (issue and issue.previous_hour_meter is not None) else None
        hm_res = meter_ai_service.read_hm_path(hm_file, previous_hm=prev_hm)
        total_latency += float(hm_res.get("latency_ms") or 0.0)
        hm_engine = hm_res.get("engine")
        if hm_res.get("success") and hm_res.get("extracted_value") is not None:
            trx.ai_hour_meter_reading = to_decimal(hm_res["extracted_value"], 2)
            trx.ai_hour_meter_confidence = to_decimal(hm_res.get("recognition_confidence") or 0.0, 4)
            hm_read_status = "READ_OK"
        else:
            hm_read_status = str(hm_res.get("status") or "UNREAD").upper()

    submitted_hm = issue.current_hour_meter if issue else None
    flow_status, flow_match = compute_meter_match(trx.flow_meter_end, trx.ai_flow_meter_reading, tolerance=5.0)
    hm_status, hm_match = (
        compute_meter_match(submitted_hm, trx.ai_hour_meter_reading, tolerance=2.0)
        if trx.transaction_type == "ISSUE"
        else ("NOT_APPLICABLE", False)
    )

    if trx.ai_flow_meter_reading is not None:
        trx.flow_meter_match_status = flow_status
    if trx.transaction_type == "ISSUE" and trx.ai_hour_meter_reading is not None:
        trx.hour_meter_match_status = hm_status

    trx.validation_status = evaluate_validation_status(
        trx.transaction_type,
        trx.hour_meter_match_status,
        trx.flow_meter_match_status,
        bool(hm_att),
        bool(flow_att),
    )
    if trx.validation_status == "VALIDATED":
        trx.validated_at = datetime.now(timezone.utc)
        if trx.verified_flow_meter is None:
            trx.verified_flow_meter = trx.flow_meter_end
        if trx.verified_hour_meter is None and submitted_hm is not None:
            trx.verified_hour_meter = submitted_hm

    log = AIScreeningLog(
        transaction_id=trx.id,
        flow_meter_attachment_id=flow_att.id if flow_att else None,
        hour_meter_attachment_id=hm_att.id if hm_att else None,
        hour_meter_read_status=hm_read_status,
        flow_meter_read_status=flow_read_status,
        is_hour_meter_match=hm_match,
        is_flow_meter_match=flow_match,
        submitted_hour_meter=submitted_hm,
        detected_hour_meter=trx.ai_hour_meter_reading,
        submitted_flow_meter=trx.flow_meter_end,
        detected_flow_meter=trx.ai_flow_meter_reading,
        hour_meter_confidence=trx.ai_hour_meter_confidence,
        flow_meter_confidence=trx.ai_flow_meter_confidence,
        hour_meter_engine=hm_engine,
        flow_meter_engine=flow_engine,
        latency_ms=to_decimal(total_latency, 2),
    )
    db.add(log)
    db.commit()
    db.refresh(trx)
    db.refresh(log)
    return trx, log


def serialize_transaction(trx: FuelTransaction) -> dict:
    st = trx.storage
    st_name = f"{st.storage_code} — {st.name}" if st else None

    issue_out = None
    if trx.issue_detail:
        d = trx.issue_detail
        u = d.equipment_unit
        m = u.model if u else None
        p = d.pit_location
        issue_out = {
            "equipment_unit_id": d.equipment_unit_id,
            "equipment_sap_code": u.sap_code if u else None,
            "equipment_unit_code": u.unit_code if u else None,
            "equipment_technical_id": u.technical_id if u else None,
            "model_name": m.model_name if m else None,
            "equipment_type": m.equipment_type if m else None,
            "fleet_category": m.fleet_category if m else None,
            "pit_location_id": d.pit_location_id,
            "pit_location_code": p.code if p else None,
            "pit_location_name": p.name if p else None,
            "previous_hour_meter": to_float(d.previous_hour_meter),
            "current_hour_meter": to_float(d.current_hour_meter),
            "hour_meter_delta": to_float(d.hour_meter_delta),
            "fuel_rate_l_per_hm": to_float(d.fuel_rate_l_per_hm),
            "equipment_operator_name": d.equipment_operator_name,
        }

    receipt_out = None
    if trx.receipt_detail:
        d = trx.receipt_detail
        v = d.vendor
        receipt_out = {
            "vendor_id": d.vendor_id,
            "vendor_code": v.code if v else None,
            "vendor_name": v.name if v else None,
            "purchase_order_number": d.purchase_order_number,
            "delivery_order_number": d.delivery_order_number,
            "transport_mode": d.transport_mode,
            "vessel_or_vehicle_number": d.vessel_or_vehicle_number,
            "bill_of_lading_liters": to_float(d.bill_of_lading_liters),
            "delivery_variance_liters": to_float(d.delivery_variance_liters),
            "observed_density": to_float(d.observed_density, 4),
            "temperature_celsius": to_float(d.temperature_celsius),
        }

    transfer_out = None
    if trx.transfer_detail:
        d = trx.transfer_detail
        cp = d.counterparty_storage
        transfer_out = {
            "transfer_reference_code": d.transfer_reference_code,
            "counterparty_storage_id": d.counterparty_storage_id,
            "counterparty_storage_code": cp.storage_code if cp else None,
            "counterparty_storage_name": cp.name if cp else None,
            "paired_transaction_id": d.paired_transaction_id,
            "carrier_unit_id": d.carrier_unit_id,
            "transit_loss_liters": to_float(d.transit_loss_liters),
        }

    attachments_out = [
        {
            "id": a.id,
            "transaction_id": a.transaction_id,
            "attachment_type": a.attachment_type,
            "file_url": a.file_url,
            "file_name": a.file_name,
            "mime_type": a.mime_type,
            "file_size_bytes": a.file_size_bytes,
            "uploaded_by_id": a.uploaded_by_id,
            "created_at": a.created_at,
        }
        for a in (trx.attachments or [])
    ]

    return {
        "id": trx.id,
        "transaction_code": trx.transaction_code,
        "transaction_type": trx.transaction_type,
        "stock_direction": trx.stock_direction,
        "entry_source": trx.entry_source,
        "lifecycle_status": trx.lifecycle_status,
        "site_id": trx.site_id,
        "site_code": trx.site.code if trx.site else None,
        "storage_id": trx.storage_id,
        "storage_code": st.storage_code if st else None,
        "storage_name": st_name,
        "fuel_type_id": trx.fuel_type_id,
        "fuel_type_code": trx.fuel_type.code if trx.fuel_type else None,
        "activity_id": trx.activity_id,
        "activity_code": trx.activity.code if trx.activity else None,
        "activity_name": trx.activity.name if trx.activity else None,
        "transaction_at": trx.transaction_at,
        "mining_date": trx.mining_date,
        "shift": trx.shift,
        "quantity_liters": to_float(trx.quantity_liters) or 0.0,
        "flow_meter_start": to_float(trx.flow_meter_start),
        "flow_meter_end": to_float(trx.flow_meter_end),
        "flow_meter_delta": to_float(trx.flow_meter_delta),
        "validation_status": trx.validation_status,
        "flow_meter_match_status": trx.flow_meter_match_status,
        "hour_meter_match_status": trx.hour_meter_match_status,
        "ai_flow_meter_reading": to_float(trx.ai_flow_meter_reading),
        "ai_hour_meter_reading": to_float(trx.ai_hour_meter_reading),
        "ai_flow_meter_confidence": to_float(trx.ai_flow_meter_confidence, 4),
        "ai_hour_meter_confidence": to_float(trx.ai_hour_meter_confidence, 4),
        "verified_flow_meter": to_float(trx.verified_flow_meter),
        "verified_hour_meter": to_float(trx.verified_hour_meter),
        "validated_by_id": trx.validated_by_id,
        "validated_at": trx.validated_at,
        "operator_id": trx.operator_id,
        "operator_name": trx.operator_name,
        "operator_notes": trx.operator_notes,
        "validator_notes": trx.validator_notes,
        "voided_by_id": trx.voided_by_id,
        "voided_at": trx.voided_at,
        "void_reason": trx.void_reason,
        "issue_detail": issue_out,
        "receipt_detail": receipt_out,
        "transfer_detail": transfer_out,
        "attachments": attachments_out,
        "created_at": trx.created_at,
        "updated_at": trx.updated_at,
    }
