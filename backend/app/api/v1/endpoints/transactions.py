import csv
from datetime import date, datetime, timezone
import io
from pathlib import Path
import uuid

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import StreamingResponse
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.deps import PaginationParams, get_current_user, get_pagination, require_permission
from app.core.config import get_settings
from app.db.session import get_db
from app.models.fuel import AIScreeningLog, FuelTransaction
from app.models.master import FleetUnit, MasterStorage
from app.models.rbac import User
from app.schemas.common import MessageResponse, PaginatedResponse
from app.schemas.fuel import (
    AIScreeningLogOut,
    BulkDeleteRequest,
    FuelTransactionCreate,
    FuelTransactionOut,
    FuelTransactionUpdate,
    FuelTransactionValidateRequest,
)
from app.services.fuel_service import (
    compute_meter_match,
    derive_shift_and_mining_date,
    evaluate_screening_status,
    next_transaction_code,
    run_ai_screening_for_transaction,
    serialize_transaction,
)
from app.services.pagination import paginate_select

router = APIRouter(prefix="/transactions", tags=["Fuel Transactions"])

ALLOWED_PHOTO_EXT = {".jpg", ".jpeg", ".png", ".webp"}


@router.post("/upload-photo")
async def upload_transaction_photo(
    category: str = Query("flow", pattern="^(flow|hm|unit|do)$"),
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

    subdir = get_settings().upload_path / "fuel" / category
    subdir.mkdir(parents=True, exist_ok=True)
    filename = f"{category}_{uuid.uuid4().hex[:12]}{ext}"
    target = subdir / filename
    target.write_bytes(content)

    return {
        "url": f"/uploads/fuel/{category}/{filename}",
        "filename": filename,
        "category": category,
        "size_bytes": len(content),
    }


@router.get("", response_model=PaginatedResponse[FuelTransactionOut])
def list_transactions(
    search: str | None = Query(None),
    trx_type: str | None = Query(None),
    storage_id: uuid.UUID | None = Query(None),
    shift: str | None = Query(None),
    screening_status: str | None = Query(None),
    start_date: date | None = Query(None),
    end_date: date | None = Query(None),
    pagination: PaginationParams = Depends(get_pagination),
    _: User = Depends(require_permission("fuel:view")),
    db: Session = Depends(get_db),
):
    stmt = select(FuelTransaction).order_by(
        FuelTransaction.trx_date.desc(), FuelTransaction.jam_isi.desc(), FuelTransaction.created_at.desc()
    )
    if search:
        like = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                FuelTransaction.transaction_code.ilike(like),
                FuelTransaction.no_unit_sap.ilike(like),
                FuelTransaction.tech_id.ilike(like),
                FuelTransaction.location_code.ilike(like),
                FuelTransaction.vendor_name.ilike(like),
                FuelTransaction.po_number.ilike(like),
                FuelTransaction.fuelman_name.ilike(like),
            )
        )
    if trx_type and trx_type.upper() != "ALL":
        stmt = stmt.where(FuelTransaction.trx_type == trx_type.upper())
    if storage_id:
        stmt = stmt.where(FuelTransaction.storage_id == storage_id)
    if shift and shift.upper() in ("DAY", "NIGHT"):
        stmt = stmt.where(FuelTransaction.shift == shift.upper())
    if screening_status and screening_status != "ALL":
        stmt = stmt.where(FuelTransaction.screening_status == screening_status)
    if start_date:
        stmt = stmt.where(FuelTransaction.mining_date >= start_date)
    if end_date:
        stmt = stmt.where(FuelTransaction.mining_date <= end_date)

    rows, total = paginate_select(db, stmt, pagination.page, pagination.page_size)
    storages = db.scalars(select(MasterStorage)).all()
    storage_map = {s.id: s for s in storages}
    return PaginatedResponse.create(
        [FuelTransactionOut(**serialize_transaction(r, storage_map)) for r in rows],
        total,
        pagination.page,
        pagination.page_size,
    )


@router.get("/export/csv")
def export_transactions_csv(
    trx_type: str | None = Query(None),
    storage_id: uuid.UUID | None = Query(None),
    shift: str | None = Query(None),
    screening_status: str | None = Query(None),
    start_date: date | None = Query(None),
    end_date: date | None = Query(None),
    _: User = Depends(require_permission("fuel:view")),
    db: Session = Depends(get_db),
):
    stmt = select(FuelTransaction).order_by(FuelTransaction.trx_date.desc(), FuelTransaction.jam_isi.desc())
    if trx_type and trx_type.upper() != "ALL":
        stmt = stmt.where(FuelTransaction.trx_type == trx_type.upper())
    if storage_id:
        stmt = stmt.where(FuelTransaction.storage_id == storage_id)
    if shift and shift.upper() in ("DAY", "NIGHT"):
        stmt = stmt.where(FuelTransaction.shift == shift.upper())
    if screening_status and screening_status != "ALL":
        stmt = stmt.where(FuelTransaction.screening_status == screening_status)
    if start_date:
        stmt = stmt.where(FuelTransaction.mining_date >= start_date)
    if end_date:
        stmt = stmt.where(FuelTransaction.mining_date <= end_date)

    rows = db.scalars(stmt.limit(5000)).all()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "Transaction Code", "Type", "Date", "Time", "Mining Date", "Shift", "Storage",
        "Unit SAP / PO", "Tech ID / Vendor", "Category", "Qty (L)",
        "Flow Start", "Flow End", "Last HM", "Current HM", "HM Delta", "Rate (L/HM)",
        "AI Flow Read", "AI HM Read", "Flow Status", "HM Status", "Screening Status", "Fuelman",
    ])
    for r in rows:
        writer.writerow([
            r.transaction_code, r.trx_type, r.trx_date.isoformat(), r.jam_isi, r.mining_date.isoformat(),
            r.shift, r.location_code, r.no_unit_sap or r.po_number or "", r.tech_id or r.vendor_name or "",
            r.fleet_category, r.qty_liters, r.flow_meter_start or "", r.flow_meter_end or "",
            r.last_hm or "", r.hm_km_unit or "", r.hm_delta or "", r.fuel_rate_l_per_hm or "",
            r.ai_flow_read or "", r.ai_hm_read or "", r.flow_status, r.hm_status,
            r.screening_status, r.fuelman_name,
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
    storage = db.get(MasterStorage, payload.storage_id) if payload.storage_id else None
    if not storage and payload.location_code:
        storage = db.scalar(
            select(MasterStorage).where(MasterStorage.storage_code == payload.location_code.strip().upper())
        )
    if not storage:
        raise HTTPException(status_code=400, detail="Valid source storage is required")

    target_storage = db.get(MasterStorage, payload.target_storage_id) if payload.target_storage_id else None
    unit = db.get(FleetUnit, payload.unit_id) if payload.unit_id else None
    if not unit and payload.no_unit_sap and payload.trx_type == "OFI":
        unit = db.scalar(select(FleetUnit).where(FleetUnit.code_sap == payload.no_unit_sap.strip().upper()))

    shift, mining_date = derive_shift_and_mining_date(payload.trx_date, payload.jam_isi, payload.shift)
    trx_code = next_transaction_code(db, payload.trx_type, payload.trx_date)

    # Flowmeter continuity
    fm_start = payload.flow_meter_start if payload.flow_meter_start is not None else storage.current_flowmeter_reading
    fm_end = payload.flow_meter_end
    qty = float(payload.qty_liters)
    if fm_end is None and fm_start is not None:
        fm_end = round(fm_start + qty, 2)
    elif fm_start is not None and fm_end is not None and fm_end > fm_start:
        # Respect explicit qty if provided, otherwise derive from flowmeter delta
        if qty <= 0:
            qty = round(fm_end - fm_start, 2)

    # HM delta & Fuel Rate (L/HM)
    last_hm = payload.last_hm if payload.last_hm is not None else (unit.last_hm if unit else None)
    cur_hm = payload.hm_km_unit
    hm_delta = None
    fuel_rate = None
    if payload.trx_type == "OFI" and cur_hm is not None and last_hm is not None:
        hm_delta = round(cur_hm - last_hm, 2)
        if hm_delta > 0:
            fuel_rate = round(qty / hm_delta, 2)

    # Pre-evaluated AI match if AI values were read during form upload
    flow_status = "N/A"
    hm_status = "N/A"
    if payload.ai_flow_read is not None:
        flow_status, _ = compute_meter_match(fm_end, payload.ai_flow_read, tolerance=5.0)
    if payload.trx_type == "OFI" and payload.ai_hm_read is not None:
        hm_status, _ = compute_meter_match(cur_hm, payload.ai_hm_read, tolerance=2.0)

    screening_status = evaluate_screening_status(
        payload.trx_type, hm_status, flow_status, bool(payload.hm_foto), bool(payload.flow_meter_foto)
    )

    no_unit = (
        payload.no_unit_sap.strip().upper()
        if payload.no_unit_sap
        else (unit.code_sap if unit else (payload.po_number or ""))
    )
    tech_id = (
        payload.tech_id.strip()
        if payload.tech_id
        else (unit.tech_id if unit else (payload.vendor_name or (target_storage.storage_code if target_storage else "")))
    )
    fleet_cat = (
        payload.fleet_category.upper()
        if payload.fleet_category
        else (unit.fleet_category if unit else "NON_PRODUCTION")
    )

    trx = FuelTransaction(
        transaction_code=trx_code,
        trx_type=payload.trx_type,
        filling_activity=payload.filling_activity or payload.trx_type,
        entry_type=payload.entry_type,
        fluid_type=payload.fluid_type,
        trx_date=payload.trx_date,
        jam_isi=payload.jam_isi,
        mining_date=mining_date,
        shift=shift,
        storage_id=storage.id,
        location_code=storage.storage_code,
        gas_station=payload.gas_station or storage.gas_station,
        pit_location=payload.pit_location,
        target_storage_id=target_storage.id if target_storage else None,
        target_location_code=target_storage.storage_code if target_storage else payload.target_location_code,
        unit_id=unit.id if unit else None,
        no_unit_sap=no_unit,
        tech_id=tech_id,
        fleet_category=fleet_cat,
        po_number=payload.po_number,
        vendor_name=payload.vendor_name,
        vendor_delivery_order=payload.vendor_delivery_order,
        qty_liters=round(qty, 2),
        flow_meter_start=fm_start,
        flow_meter_end=fm_end,
        last_hm=last_hm,
        hm_km_unit=cur_hm,
        hm_delta=hm_delta,
        fuel_rate_l_per_hm=fuel_rate,
        flow_meter_foto=payload.flow_meter_foto,
        hm_foto=payload.hm_foto,
        foto_unit=payload.foto_unit,
        foto_surat_jalan=payload.foto_surat_jalan,
        ai_hm_read=payload.ai_hm_read,
        ai_flow_read=payload.ai_flow_read,
        ai_hm_confidence=payload.ai_hm_confidence,
        ai_flow_confidence=payload.ai_flow_confidence,
        hm_status=hm_status,
        flow_status=flow_status,
        screening_status=screening_status,
        date_screening=datetime.now(timezone.utc) if screening_status == "Validated" else None,
        remark_flow=payload.remark_flow,
        fuelman_name=(payload.fuelman_name or current_user.full_name).strip(),
        created_by_id=current_user.id,
    )
    db.add(trx)

    # Update live flowmeter & unit last_hm
    if fm_end is not None and fm_end > storage.current_flowmeter_reading:
        storage.current_flowmeter_reading = fm_end
    if unit and cur_hm is not None and cur_hm > unit.last_hm:
        unit.last_hm = cur_hm

    db.commit()
    db.refresh(trx)
    return FuelTransactionOut(**serialize_transaction(trx, {storage.id: storage}))


@router.get("/{trx_id}", response_model=FuelTransactionOut)
def get_transaction(
    trx_id: uuid.UUID,
    _: User = Depends(require_permission("fuel:view")),
    db: Session = Depends(get_db),
):
    trx = db.get(FuelTransaction, trx_id)
    if not trx:
        raise HTTPException(status_code=404, detail="Fuel transaction not found")
    return FuelTransactionOut(**serialize_transaction(trx))


@router.patch("/{trx_id}", response_model=FuelTransactionOut)
def update_transaction(
    trx_id: uuid.UUID,
    payload: FuelTransactionUpdate,
    _: User = Depends(require_permission("fuel:edit")),
    db: Session = Depends(get_db),
):
    trx = db.get(FuelTransaction, trx_id)
    if not trx:
        raise HTTPException(status_code=404, detail="Fuel transaction not found")

    updates = payload.model_dump(exclude_unset=True)
    for field, val in updates.items():
        setattr(trx, field, val)

    if "trx_date" in updates or "jam_isi" in updates or "shift" in updates:
        trx.shift, trx.mining_date = derive_shift_and_mining_date(
            trx.trx_date, trx.jam_isi, updates.get("shift")
        )

    if trx.trx_type == "OFI" and trx.hm_km_unit is not None and trx.last_hm is not None:
        trx.hm_delta = round(trx.hm_km_unit - trx.last_hm, 2)
        trx.fuel_rate_l_per_hm = round(trx.qty_liters / trx.hm_delta, 2) if trx.hm_delta > 0 else None

    db.commit()
    db.refresh(trx)
    return FuelTransactionOut(**serialize_transaction(trx))


@router.post("/{trx_id}/validate", response_model=FuelTransactionOut)
def validate_transaction(
    trx_id: uuid.UUID,
    payload: FuelTransactionValidateRequest,
    current_user: User = Depends(require_permission("fuel:validate")),
    db: Session = Depends(get_db),
):
    trx = db.get(FuelTransaction, trx_id)
    if not trx:
        raise HTTPException(status_code=404, detail="Fuel transaction not found")

    trx.screening_status = payload.screening_status
    if payload.final_hm_value is not None:
        trx.final_hm_value = payload.final_hm_value
        trx.hm_km_unit = payload.final_hm_value
    if payload.final_flow_value is not None:
        trx.final_flow_value = payload.final_flow_value
        trx.flow_meter_end = payload.final_flow_value
    if payload.hm_status is not None:
        trx.hm_status = payload.hm_status
    if payload.flow_status is not None:
        trx.flow_status = payload.flow_status
    if payload.remarks_validator is not None:
        trx.remarks_validator = payload.remarks_validator
    trx.validated_by_id = current_user.id
    trx.date_screening = datetime.now(timezone.utc)

    db.commit()
    db.refresh(trx)
    return FuelTransactionOut(**serialize_transaction(trx))


@router.post("/{trx_id}/ai-screen")
def ai_screen_transaction(
    trx_id: uuid.UUID,
    _: User = Depends(require_permission("fuel:ai_read")),
    db: Session = Depends(get_db),
):
    trx = db.get(FuelTransaction, trx_id)
    if not trx:
        raise HTTPException(status_code=404, detail="Fuel transaction not found")
    updated_trx, log = run_ai_screening_for_transaction(db, trx)
    return {
        "transaction": FuelTransactionOut(**serialize_transaction(updated_trx)),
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
    db.delete(trx)
    db.commit()
    return MessageResponse(message=f"Transaction {trx.transaction_code} deleted")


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
