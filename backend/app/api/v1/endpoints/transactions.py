import csv
from datetime import date, datetime, timezone
from decimal import Decimal
import io
from pathlib import Path
import uuid

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import StreamingResponse
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.deps import PaginationParams, get_pagination, require_permission
from app.core.config import get_settings
from app.db.session import get_db
from app.models.fuel import (
    AIScreeningLog,
    FuelIssueDetail,
    FuelReceiptDetail,
    FuelStockLedger,
    FuelTransaction,
    FuelTransferDetail,
    TransactionAttachment,
)
from app.models.master import (
    EquipmentUnit,
    FillingActivity,
    FuelStorage,
    FuelType,
    PitLocation,
    Vendor,
)
from app.models.rbac import User
from app.schemas.common import MessageResponse, PaginatedResponse
from app.schemas.fuel import (
    AIScreeningLogOut,
    BulkDeleteRequest,
    FuelStockLedgerOut,
    FuelTransactionCreate,
    FuelTransactionOut,
    FuelTransactionUpdate,
    FuelTransactionValidateRequest,
    FuelTransactionVoidRequest,
)
from app.services.fuel_service import (
    compute_meter_match,
    derive_shift_and_mining_date,
    evaluate_validation_status,
    next_transaction_code,
    post_ledger_entry,
    resolve_stock_direction,
    run_ai_screening_for_transaction,
    serialize_transaction,
    to_decimal,
    to_float,
    transaction_eager_options,
)
from app.services.pagination import paginate_select

router = APIRouter(prefix="/transactions", tags=["Fuel Transactions"])

ALLOWED_PHOTO_EXT = {".jpg", ".jpeg", ".png", ".webp"}
ATTACHMENT_SUBDIR_MAP = {
    "FLOW_METER": "flow",
    "HOUR_METER": "hm",
    "EQUIPMENT_UNIT": "unit",
    "DELIVERY_ORDER": "do",
    "TANK_SOUNDING": "sounding",
    "OTHER": "other",
}


def _load_transaction(db: Session, trx_id: uuid.UUID) -> FuelTransaction | None:
    stmt = (
        select(FuelTransaction)
        .options(*transaction_eager_options())
        .where(FuelTransaction.id == trx_id)
    )
    return db.scalars(stmt).unique().first()


def _resolve_activity(
    db: Session,
    transaction_type: str,
    activity_id: uuid.UUID | None,
    activity_code: str | None,
) -> FillingActivity:
    if activity_id:
        act = db.get(FillingActivity, activity_id)
        if act:
            return act
        raise HTTPException(status_code=404, detail="Filling activity not found")
    if activity_code:
        act = db.scalar(select(FillingActivity).where(FillingActivity.code == activity_code.strip().upper()))
        if act:
            return act
        raise HTTPException(status_code=404, detail=f"Filling activity '{activity_code}' not found")
    act = db.scalar(
        select(FillingActivity)
        .where(FillingActivity.transaction_type == transaction_type, FillingActivity.is_active.is_(True))
        .order_by(FillingActivity.code)
    )
    if not act:
        raise HTTPException(
            status_code=400,
            detail=f"No active filling activity configured for transaction type '{transaction_type}'",
        )
    return act


@router.post("/upload-attachment")
async def upload_transaction_attachment(
    attachment_type: str = Query(
        "FLOW_METER",
        pattern="^(FLOW_METER|HOUR_METER|EQUIPMENT_UNIT|DELIVERY_ORDER|TANK_SOUNDING|OTHER)$",
    ),
    file: UploadFile = File(...),
    _: User = Depends(require_permission("fuel:create")),
):
    if not file.filename:
        raise HTTPException(status_code=400, detail="Uploaded file has no filename")
    ext = Path(file.filename).suffix.lower()
    if ext not in ALLOWED_PHOTO_EXT:
        raise HTTPException(status_code=400, detail="Unsupported image format. Use JPG, JPEG, PNG, or WEBP.")

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty")
    if len(content) > 10 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Image exceeds 10 MB limit")

    sub = ATTACHMENT_SUBDIR_MAP[attachment_type]
    subdir = get_settings().upload_path / "fuel" / sub
    subdir.mkdir(parents=True, exist_ok=True)
    filename = f"{sub}_{uuid.uuid4().hex[:12]}{ext}"
    target = subdir / filename
    target.write_bytes(content)

    return {
        "attachment_type": attachment_type,
        "file_url": f"/uploads/fuel/{sub}/{filename}",
        "file_name": filename,
        "mime_type": file.content_type,
        "file_size_bytes": len(content),
    }


@router.get("", response_model=PaginatedResponse[FuelTransactionOut])
def list_transactions(
    search: str | None = Query(None),
    transaction_type: str | None = Query(None),
    lifecycle_status: str | None = Query(None),
    storage_id: uuid.UUID | None = Query(None),
    site_id: uuid.UUID | None = Query(None),
    shift: str | None = Query(None),
    validation_status: str | None = Query(None),
    start_date: date | None = Query(None),
    end_date: date | None = Query(None),
    pagination: PaginationParams = Depends(get_pagination),
    _: User = Depends(require_permission("fuel:view")),
    db: Session = Depends(get_db),
):
    stmt = (
        select(FuelTransaction)
        .options(*transaction_eager_options())
        .outerjoin(FuelStorage, FuelStorage.id == FuelTransaction.storage_id)
        .outerjoin(FuelIssueDetail, FuelIssueDetail.transaction_id == FuelTransaction.id)
        .outerjoin(EquipmentUnit, EquipmentUnit.id == FuelIssueDetail.equipment_unit_id)
        .outerjoin(FuelReceiptDetail, FuelReceiptDetail.transaction_id == FuelTransaction.id)
        .outerjoin(Vendor, Vendor.id == FuelReceiptDetail.vendor_id)
        .order_by(FuelTransaction.transaction_at.desc(), FuelTransaction.created_at.desc())
    )
    if search:
        like = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                FuelTransaction.transaction_code.ilike(like),
                FuelTransaction.operator_name.ilike(like),
                FuelStorage.storage_code.ilike(like),
                EquipmentUnit.sap_code.ilike(like),
                EquipmentUnit.unit_code.ilike(like),
                Vendor.name.ilike(like),
                FuelReceiptDetail.purchase_order_number.ilike(like),
                FuelReceiptDetail.delivery_order_number.ilike(like),
            )
        )
    if transaction_type and transaction_type.upper() != "ALL":
        stmt = stmt.where(FuelTransaction.transaction_type == transaction_type.upper())
    if lifecycle_status and lifecycle_status.upper() != "ALL":
        stmt = stmt.where(FuelTransaction.lifecycle_status == lifecycle_status.upper())
    if storage_id:
        stmt = stmt.where(FuelTransaction.storage_id == storage_id)
    if site_id:
        stmt = stmt.where(FuelTransaction.site_id == site_id)
    if shift and shift.upper() in ("DAY", "NIGHT"):
        stmt = stmt.where(FuelTransaction.shift == shift.upper())
    if validation_status and validation_status.upper() != "ALL":
        stmt = stmt.where(FuelTransaction.validation_status == validation_status.upper())
    if start_date:
        stmt = stmt.where(FuelTransaction.mining_date >= start_date)
    if end_date:
        stmt = stmt.where(FuelTransaction.mining_date <= end_date)

    rows, total = paginate_select(db, stmt, pagination.page, pagination.page_size)
    return PaginatedResponse.create(
        [FuelTransactionOut(**serialize_transaction(r)) for r in rows],
        total,
        pagination.page,
        pagination.page_size,
    )


@router.get("/export/csv")
def export_transactions_csv(
    transaction_type: str | None = Query(None),
    storage_id: uuid.UUID | None = Query(None),
    shift: str | None = Query(None),
    validation_status: str | None = Query(None),
    start_date: date | None = Query(None),
    end_date: date | None = Query(None),
    _: User = Depends(require_permission("fuel:view")),
    db: Session = Depends(get_db),
):
    stmt = (
        select(FuelTransaction)
        .options(*transaction_eager_options())
        .where(FuelTransaction.lifecycle_status == "POSTED")
        .order_by(FuelTransaction.transaction_at.desc())
    )
    if transaction_type and transaction_type.upper() != "ALL":
        stmt = stmt.where(FuelTransaction.transaction_type == transaction_type.upper())
    if storage_id:
        stmt = stmt.where(FuelTransaction.storage_id == storage_id)
    if shift and shift.upper() in ("DAY", "NIGHT"):
        stmt = stmt.where(FuelTransaction.shift == shift.upper())
    if validation_status and validation_status.upper() != "ALL":
        stmt = stmt.where(FuelTransaction.validation_status == validation_status.upper())
    if start_date:
        stmt = stmt.where(FuelTransaction.mining_date >= start_date)
    if end_date:
        stmt = stmt.where(FuelTransaction.mining_date <= end_date)

    rows = db.scalars(stmt.limit(5000)).unique().all()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "Transaction Code", "Type", "Direction", "Transaction At", "Mining Date", "Shift",
        "Storage Code", "Equipment SAP / Vendor / Counterparty", "Quantity (L)",
        "Flow Start", "Flow End", "Previous HM", "Current HM", "HM Delta", "Fuel Rate (L/HM)",
        "AI Flow Read", "AI HM Read", "Flow Match", "HM Match", "Validation Status", "Operator",
    ])
    for r in rows:
        subject = ""
        prev_hm = cur_hm = hm_delta = rate = ""
        if r.issue_detail and r.issue_detail.equipment_unit:
            subject = r.issue_detail.equipment_unit.sap_code
            prev_hm = to_float(r.issue_detail.previous_hour_meter) or ""
            cur_hm = to_float(r.issue_detail.current_hour_meter) or ""
            hm_delta = to_float(r.issue_detail.hour_meter_delta) or ""
            rate = to_float(r.issue_detail.fuel_rate_l_per_hm) or ""
        elif r.receipt_detail and r.receipt_detail.vendor:
            subject = f"{r.receipt_detail.vendor.name} ({r.receipt_detail.purchase_order_number or '-'})"
        elif r.transfer_detail and r.transfer_detail.counterparty_storage:
            subject = r.transfer_detail.counterparty_storage.storage_code

        writer.writerow([
            r.transaction_code,
            r.transaction_type,
            r.stock_direction,
            r.transaction_at.isoformat(),
            r.mining_date.isoformat(),
            r.shift,
            r.storage.storage_code if r.storage else "",
            subject,
            to_float(r.quantity_liters) or 0.0,
            to_float(r.flow_meter_start) or "",
            to_float(r.flow_meter_end) or "",
            prev_hm,
            cur_hm,
            hm_delta,
            rate,
            to_float(r.ai_flow_meter_reading) or "",
            to_float(r.ai_hour_meter_reading) or "",
            r.flow_meter_match_status,
            r.hour_meter_match_status,
            r.validation_status,
            r.operator_name,
        ])
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=fuel_transactions.csv"},
    )


@router.post("", response_model=FuelTransactionOut, status_code=status.HTTP_201_CREATED)
def create_transaction(
    payload: FuelTransactionCreate,
    current_user: User = Depends(require_permission("fuel:create")),
    db: Session = Depends(get_db),
):
    storage = db.get(FuelStorage, payload.storage_id)
    if not storage:
        raise HTTPException(status_code=404, detail="Source storage not found")

    fuel_type_id = payload.fuel_type_id or storage.fuel_type_id
    if not db.get(FuelType, fuel_type_id):
        raise HTTPException(status_code=404, detail="Fuel type not found")

    activity = _resolve_activity(db, payload.transaction_type, payload.activity_id, payload.activity_code)
    stock_direction = resolve_stock_direction(payload.transaction_type, payload.stock_direction)
    shift, mining_date = derive_shift_and_mining_date(payload.transaction_at, payload.shift)
    trx_code = next_transaction_code(db, payload.transaction_type, payload.transaction_at.date())

    # Validate required domain detail per transaction_type
    if payload.transaction_type == "ISSUE" and not payload.issue_detail:
        raise HTTPException(status_code=400, detail="issue_detail is required for ISSUE transactions")
    if payload.transaction_type == "RECEIPT" and not payload.receipt_detail:
        raise HTTPException(status_code=400, detail="receipt_detail is required for RECEIPT transactions")
    if payload.transaction_type in ("TRANSFER_IN", "TRANSFER_OUT") and not payload.transfer_detail:
        raise HTTPException(status_code=400, detail="transfer_detail is required for TRANSFER transactions")

    qty = to_decimal(payload.quantity_liters, 2)
    fm_start = (
        to_decimal(payload.flow_meter_start, 2)
        if payload.flow_meter_start is not None
        else storage.current_flow_meter
    )
    fm_end = to_decimal(payload.flow_meter_end, 2)
    if fm_end is None and fm_start is not None:
        fm_end = fm_start + qty
    fm_delta = (fm_end - fm_start) if (fm_start is not None and fm_end is not None) else None

    # Pre-resolve unit for AI HM check
    unit: EquipmentUnit | None = None
    cur_hm: Decimal | None = None
    prev_hm: Decimal | None = None
    hm_delta: Decimal | None = None
    fuel_rate: Decimal | None = None
    if payload.transaction_type == "ISSUE" and payload.issue_detail:
        unit = db.get(EquipmentUnit, payload.issue_detail.equipment_unit_id)
        if not unit:
            raise HTTPException(status_code=404, detail="Equipment unit not found")
        if payload.issue_detail.pit_location_id and not db.get(PitLocation, payload.issue_detail.pit_location_id):
            raise HTTPException(status_code=404, detail="Pit location not found")
        prev_hm = (
            to_decimal(payload.issue_detail.previous_hour_meter, 2)
            if payload.issue_detail.previous_hour_meter is not None
            else unit.current_hour_meter
        )
        cur_hm = to_decimal(payload.issue_detail.current_hour_meter, 2)
        if cur_hm is not None and prev_hm is not None:
            hm_delta = cur_hm - prev_hm
            if hm_delta > 0:
                fuel_rate = to_decimal(float(qty) / float(hm_delta), 2)

    has_flow_photo = any(a.attachment_type == "FLOW_METER" for a in payload.attachments)
    has_hm_photo = any(a.attachment_type == "HOUR_METER" for a in payload.attachments)

    flow_match_status = "NOT_APPLICABLE"
    hm_match_status = "NOT_APPLICABLE"
    if payload.ai_flow_meter_reading is not None:
        flow_match_status, _ = compute_meter_match(fm_end, payload.ai_flow_meter_reading, tolerance=5.0)
    if payload.transaction_type == "ISSUE" and payload.ai_hour_meter_reading is not None:
        hm_match_status, _ = compute_meter_match(cur_hm, payload.ai_hour_meter_reading, tolerance=2.0)

    validation_status = evaluate_validation_status(
        payload.transaction_type,
        hm_match_status,
        flow_match_status,
        has_hm_photo,
        has_flow_photo,
    )

    operator_id = payload.operator_id or current_user.id
    operator_user = db.get(User, operator_id) if operator_id else None
    operator_name = (
        payload.operator_name.strip()
        if payload.operator_name
        else (operator_user.full_name if operator_user else current_user.full_name)
    )

    trx = FuelTransaction(
        transaction_code=trx_code,
        transaction_type=payload.transaction_type,
        stock_direction=stock_direction,
        entry_source=payload.entry_source,
        lifecycle_status="POSTED",
        site_id=storage.site_id,
        storage_id=storage.id,
        fuel_type_id=fuel_type_id,
        activity_id=activity.id,
        transaction_at=payload.transaction_at,
        mining_date=mining_date,
        shift=shift,
        quantity_liters=qty,
        flow_meter_start=fm_start,
        flow_meter_end=fm_end,
        flow_meter_delta=fm_delta,
        validation_status=validation_status,
        flow_meter_match_status=flow_match_status,
        hour_meter_match_status=hm_match_status,
        ai_flow_meter_reading=to_decimal(payload.ai_flow_meter_reading, 2),
        ai_hour_meter_reading=to_decimal(payload.ai_hour_meter_reading, 2),
        ai_flow_meter_confidence=to_decimal(payload.ai_flow_meter_confidence, 4),
        ai_hour_meter_confidence=to_decimal(payload.ai_hour_meter_confidence, 4),
        validated_at=datetime.now(timezone.utc) if validation_status == "VALIDATED" else None,
        operator_id=operator_id,
        operator_name=operator_name,
        operator_notes=payload.operator_notes,
        created_by_id=current_user.id,
    )
    db.add(trx)
    db.flush()

    # Attach 1:1 domain detail
    if payload.transaction_type == "ISSUE" and payload.issue_detail and unit:
        db.add(
            FuelIssueDetail(
                transaction_id=trx.id,
                equipment_unit_id=unit.id,
                pit_location_id=payload.issue_detail.pit_location_id or unit.default_pit_location_id,
                previous_hour_meter=prev_hm,
                current_hour_meter=cur_hm,
                hour_meter_delta=hm_delta,
                fuel_rate_l_per_hm=fuel_rate,
                equipment_operator_name=payload.issue_detail.equipment_operator_name,
            )
        )
    elif payload.transaction_type == "RECEIPT" and payload.receipt_detail:
        vendor = db.get(Vendor, payload.receipt_detail.vendor_id)
        if not vendor:
            raise HTTPException(status_code=404, detail="Vendor not found")
        bol = to_decimal(payload.receipt_detail.bill_of_lading_liters, 2)
        variance = (qty - bol) if bol is not None else None
        db.add(
            FuelReceiptDetail(
                transaction_id=trx.id,
                vendor_id=vendor.id,
                purchase_order_number=payload.receipt_detail.purchase_order_number,
                delivery_order_number=payload.receipt_detail.delivery_order_number,
                transport_mode=payload.receipt_detail.transport_mode,
                vessel_or_vehicle_number=payload.receipt_detail.vessel_or_vehicle_number,
                bill_of_lading_liters=bol,
                delivery_variance_liters=variance,
                observed_density=to_decimal(payload.receipt_detail.observed_density, 4),
                temperature_celsius=to_decimal(payload.receipt_detail.temperature_celsius, 2),
            )
        )
    elif payload.transaction_type in ("TRANSFER_IN", "TRANSFER_OUT") and payload.transfer_detail:
        cp_storage = db.get(FuelStorage, payload.transfer_detail.counterparty_storage_id)
        if not cp_storage:
            raise HTTPException(status_code=404, detail="Counterparty storage not found")
        if cp_storage.id == storage.id:
            raise HTTPException(status_code=400, detail="Source and counterparty storage cannot be identical")

        paired_tx = (
            db.get(FuelTransaction, payload.transfer_detail.paired_transaction_id)
            if payload.transfer_detail.paired_transaction_id
            else None
        )
        transit_loss = None
        if payload.transaction_type == "TRANSFER_IN" and paired_tx is not None:
            transit_loss = to_decimal(Decimal(paired_tx.quantity_liters) - qty, 2)

        ref_code = payload.transfer_detail.transfer_reference_code
        if not ref_code and paired_tx and paired_tx.transfer_detail:
            ref_code = paired_tx.transfer_detail.transfer_reference_code
        if not ref_code:
            ref_code = f"TRF-{payload.transaction_at.strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"

        db.add(
            FuelTransferDetail(
                transaction_id=trx.id,
                transfer_reference_code=ref_code,
                counterparty_storage_id=cp_storage.id,
                paired_transaction_id=paired_tx.id if paired_tx else None,
                carrier_unit_id=payload.transfer_detail.carrier_unit_id,
                transit_loss_liters=transit_loss,
            )
        )

    # Attachments
    for att in payload.attachments:
        db.add(
            TransactionAttachment(
                transaction_id=trx.id,
                attachment_type=att.attachment_type,
                file_url=att.file_url,
                file_name=att.file_name,
                mime_type=att.mime_type,
                file_size_bytes=att.file_size_bytes,
                uploaded_by_id=current_user.id,
            )
        )

    # Append immutable stock ledger movement
    post_ledger_entry(db, trx, actor_id=current_user.id)

    # Advance live flowmeter & equipment hour meter
    if fm_end is not None and fm_end > storage.current_flow_meter:
        storage.current_flow_meter = fm_end
    if unit and cur_hm is not None and cur_hm > unit.current_hour_meter:
        unit.current_hour_meter = cur_hm

    db.commit()
    loaded = _load_transaction(db, trx.id)
    return FuelTransactionOut(**serialize_transaction(loaded))


@router.get("/{trx_id}", response_model=FuelTransactionOut)
def get_transaction(
    trx_id: uuid.UUID,
    _: User = Depends(require_permission("fuel:view")),
    db: Session = Depends(get_db),
):
    trx = _load_transaction(db, trx_id)
    if not trx:
        raise HTTPException(status_code=404, detail="Fuel transaction not found")
    return FuelTransactionOut(**serialize_transaction(trx))


@router.patch("/{trx_id}", response_model=FuelTransactionOut)
def update_transaction(
    trx_id: uuid.UUID,
    payload: FuelTransactionUpdate,
    current_user: User = Depends(require_permission("fuel:edit")),
    db: Session = Depends(get_db),
):
    trx = _load_transaction(db, trx_id)
    if not trx:
        raise HTTPException(status_code=404, detail="Fuel transaction not found")
    if trx.lifecycle_status == "VOIDED":
        raise HTTPException(status_code=400, detail="Cannot edit a voided fuel transaction")

    old_qty = Decimal(trx.quantity_liters)
    updates = payload.model_dump(exclude_unset=True)

    for simple_field in ("activity_id", "transaction_at", "quantity_liters", "flow_meter_start", "flow_meter_end", "operator_id", "operator_name", "operator_notes"):
        if simple_field in updates and updates[simple_field] is not None:
            setattr(trx, simple_field, updates[simple_field])

    if "transaction_at" in updates or "shift" in updates:
        trx.shift, trx.mining_date = derive_shift_and_mining_date(
            trx.transaction_at, updates.get("shift")
        )

    if trx.flow_meter_start is not None and trx.flow_meter_end is not None:
        trx.flow_meter_delta = trx.flow_meter_end - trx.flow_meter_start

    if payload.issue_detail and trx.issue_detail:
        d = trx.issue_detail
        d.equipment_unit_id = payload.issue_detail.equipment_unit_id
        d.pit_location_id = payload.issue_detail.pit_location_id
        if payload.issue_detail.previous_hour_meter is not None:
            d.previous_hour_meter = to_decimal(payload.issue_detail.previous_hour_meter, 2)
        if payload.issue_detail.current_hour_meter is not None:
            d.current_hour_meter = to_decimal(payload.issue_detail.current_hour_meter, 2)
        d.equipment_operator_name = payload.issue_detail.equipment_operator_name

    if trx.issue_detail and trx.issue_detail.current_hour_meter is not None and trx.issue_detail.previous_hour_meter is not None:
        hm_d = trx.issue_detail.current_hour_meter - trx.issue_detail.previous_hour_meter
        trx.issue_detail.hour_meter_delta = hm_d
        trx.issue_detail.fuel_rate_l_per_hm = (
            to_decimal(float(trx.quantity_liters) / float(hm_d), 2) if hm_d > 0 else None
        )

    if payload.receipt_detail and trx.receipt_detail:
        r = trx.receipt_detail
        r.vendor_id = payload.receipt_detail.vendor_id
        r.purchase_order_number = payload.receipt_detail.purchase_order_number
        r.delivery_order_number = payload.receipt_detail.delivery_order_number
        r.transport_mode = payload.receipt_detail.transport_mode
        r.vessel_or_vehicle_number = payload.receipt_detail.vessel_or_vehicle_number
        r.bill_of_lading_liters = to_decimal(payload.receipt_detail.bill_of_lading_liters, 2)
        r.delivery_variance_liters = (
            (Decimal(trx.quantity_liters) - r.bill_of_lading_liters)
            if r.bill_of_lading_liters is not None
            else None
        )
        r.observed_density = to_decimal(payload.receipt_detail.observed_density, 4)
        r.temperature_celsius = to_decimal(payload.receipt_detail.temperature_celsius, 2)

    if payload.attachments is not None:
        trx.attachments.clear()
        for att in payload.attachments:
            trx.attachments.append(
                TransactionAttachment(
                    transaction_id=trx.id,
                    attachment_type=att.attachment_type,
                    file_url=att.file_url,
                    file_name=att.file_name,
                    mime_type=att.mime_type,
                    file_size_bytes=att.file_size_bytes,
                    uploaded_by_id=current_user.id,
                )
            )

    # Reconcile ledger delta if quantity changed on a POSTED transaction
    new_qty = Decimal(trx.quantity_liters)
    if trx.lifecycle_status == "POSTED" and new_qty != old_qty:
        diff = new_qty - old_qty
        signed_diff = diff if trx.stock_direction == "IN" else -diff
        db.add(
            FuelStockLedger(
                storage_id=trx.storage_id,
                fuel_type_id=trx.fuel_type_id,
                transaction_id=trx.id,
                entry_type="ADJUSTMENT",
                mining_date=trx.mining_date,
                shift=trx.shift,
                movement_at=datetime.now(timezone.utc),
                delta_liters=signed_diff,
                notes=f"Quantity edit adjustment on {trx.transaction_code} ({old_qty} -> {new_qty})",
                created_by_id=current_user.id,
            )
        )

    db.commit()
    loaded = _load_transaction(db, trx.id)
    return FuelTransactionOut(**serialize_transaction(loaded))


@router.post("/{trx_id}/validate", response_model=FuelTransactionOut)
def validate_transaction(
    trx_id: uuid.UUID,
    payload: FuelTransactionValidateRequest,
    current_user: User = Depends(require_permission("fuel:validate")),
    db: Session = Depends(get_db),
):
    trx = _load_transaction(db, trx_id)
    if not trx:
        raise HTTPException(status_code=404, detail="Fuel transaction not found")
    if trx.lifecycle_status == "VOIDED":
        raise HTTPException(status_code=400, detail="Cannot validate a voided transaction")

    trx.validation_status = payload.validation_status
    if payload.verified_flow_meter is not None:
        trx.verified_flow_meter = to_decimal(payload.verified_flow_meter, 2)
        trx.flow_meter_end = trx.verified_flow_meter
        if trx.flow_meter_start is not None:
            trx.flow_meter_delta = trx.flow_meter_end - trx.flow_meter_start
    if payload.verified_hour_meter is not None:
        trx.verified_hour_meter = to_decimal(payload.verified_hour_meter, 2)
        if trx.issue_detail:
            trx.issue_detail.current_hour_meter = trx.verified_hour_meter
            if trx.issue_detail.previous_hour_meter is not None:
                hm_d = trx.issue_detail.current_hour_meter - trx.issue_detail.previous_hour_meter
                trx.issue_detail.hour_meter_delta = hm_d
                trx.issue_detail.fuel_rate_l_per_hm = (
                    to_decimal(float(trx.quantity_liters) / float(hm_d), 2) if hm_d > 0 else None
                )
    if payload.flow_meter_match_status is not None:
        trx.flow_meter_match_status = payload.flow_meter_match_status
    if payload.hour_meter_match_status is not None:
        trx.hour_meter_match_status = payload.hour_meter_match_status
    if payload.validator_notes is not None:
        trx.validator_notes = payload.validator_notes

    trx.validated_by_id = current_user.id
    trx.validated_at = datetime.now(timezone.utc)

    db.commit()
    loaded = _load_transaction(db, trx.id)
    return FuelTransactionOut(**serialize_transaction(loaded))


@router.post("/{trx_id}/void", response_model=FuelTransactionOut)
def void_transaction(
    trx_id: uuid.UUID,
    payload: FuelTransactionVoidRequest,
    current_user: User = Depends(require_permission("fuel:delete")),
    db: Session = Depends(get_db),
):
    """Audit-safe transaction voiding: marks status VOIDED and posts a compensating VOID_REVERSAL ledger entry."""
    trx = _load_transaction(db, trx_id)
    if not trx:
        raise HTTPException(status_code=404, detail="Fuel transaction not found")
    if trx.lifecycle_status == "VOIDED":
        raise HTTPException(status_code=400, detail="Transaction is already voided")

    trx.lifecycle_status = "VOIDED"
    trx.voided_by_id = current_user.id
    trx.voided_at = datetime.now(timezone.utc)
    trx.void_reason = payload.void_reason.strip()

    post_ledger_entry(
        db,
        trx,
        reverse=True,
        actor_id=current_user.id,
        notes=f"Void reversal: {trx.void_reason}",
    )

    db.commit()
    loaded = _load_transaction(db, trx.id)
    return FuelTransactionOut(**serialize_transaction(loaded))


@router.get("/{trx_id}/ledger", response_model=list[FuelStockLedgerOut])
def get_transaction_ledger(
    trx_id: uuid.UUID,
    _: User = Depends(require_permission("fuel:view")),
    db: Session = Depends(get_db),
):
    rows = db.scalars(
        select(FuelStockLedger)
        .where(FuelStockLedger.transaction_id == trx_id)
        .order_by(FuelStockLedger.created_at.asc())
    ).all()
    return [
        FuelStockLedgerOut(
            id=r.id,
            storage_id=r.storage_id,
            storage_code=r.storage.storage_code if r.storage else None,
            fuel_type_id=r.fuel_type_id,
            transaction_id=r.transaction_id,
            stock_take_id=r.stock_take_id,
            entry_type=r.entry_type,
            mining_date=r.mining_date,
            shift=r.shift,
            movement_at=r.movement_at,
            delta_liters=float(r.delta_liters),
            notes=r.notes,
            created_at=r.created_at,
        )
        for r in rows
    ]


@router.post("/{trx_id}/ai-screen")
def ai_screen_transaction(
    trx_id: uuid.UUID,
    _: User = Depends(require_permission("fuel:ai_read")),
    db: Session = Depends(get_db),
):
    trx = _load_transaction(db, trx_id)
    if not trx:
        raise HTTPException(status_code=404, detail="Fuel transaction not found")
    updated_trx, log = run_ai_screening_for_transaction(db, trx)
    loaded = _load_transaction(db, updated_trx.id)
    return {
        "transaction": FuelTransactionOut(**serialize_transaction(loaded)),
        "screening_log": AIScreeningLogOut.model_validate(log),
    }


@router.get("/{trx_id}/ai-logs", response_model=list[AIScreeningLogOut])
def get_transaction_ai_logs(
    trx_id: uuid.UUID,
    _: User = Depends(require_permission("fuel:view")),
    db: Session = Depends(get_db),
):
    rows = db.scalars(
        select(AIScreeningLog)
        .where(AIScreeningLog.transaction_id == trx_id)
        .order_by(AIScreeningLog.created_at.desc())
    ).all()
    return [AIScreeningLogOut.model_validate(r) for r in rows]


@router.delete("/{trx_id}", response_model=MessageResponse)
def delete_transaction(
    trx_id: uuid.UUID,
    _: User = Depends(require_permission("fuel:delete")),
    db: Session = Depends(get_db),
):
    trx = db.get(FuelTransaction, trx_id)
    if not trx:
        raise HTTPException(status_code=404, detail="Fuel transaction not found")
    code = trx.transaction_code
    db.delete(trx)
    db.commit()
    return MessageResponse(message=f"Transaction {code} deleted")


@router.post("/bulk-delete", response_model=MessageResponse)
def bulk_delete_transactions(
    payload: BulkDeleteRequest,
    _: User = Depends(require_permission("fuel:delete")),
    db: Session = Depends(get_db),
):
    rows = db.scalars(select(FuelTransaction).where(FuelTransaction.id.in_(payload.ids))).all()
    count = len(rows)
    for r in rows:
        db.delete(r)
    db.commit()
    return MessageResponse(message=f"Deleted {count} fuel transaction(s)")
