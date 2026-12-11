import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.deps import PaginationParams, get_current_user, get_pagination, require_permission
from app.db.session import get_db
from app.models.master import Department, FillingActivity, FleetUnit, InitialStock, MasterStorage, Site
from app.models.rbac import User
from app.schemas.common import PaginatedResponse
from app.schemas.master import (
    DepartmentCreate,
    DepartmentOut,
    FillingActivityCreate,
    FillingActivityOut,
    FleetUnitCreate,
    FleetUnitOut,
    FleetUnitUpdate,
    InitialStockCreate,
    InitialStockOut,
    InitialStockUpdate,
    MasterStorageCreate,
    MasterStorageOut,
    MasterStorageUpdate,
    SiteCreate,
    SiteOut,
    SiteUpdate,
)
from app.services.pagination import paginate_select

router = APIRouter(prefix="/masters", tags=["Masters"])


# ─── SITES & DEPARTMENTS ─────────────────────────────────────────────────────

@router.get("/sites", response_model=PaginatedResponse[SiteOut])
def list_sites(
    search: str | None = Query(None),
    pagination: PaginationParams = Depends(get_pagination),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(Site).order_by(Site.code)
    if search:
        like = f"%{search.strip()}%"
        stmt = stmt.where(or_(Site.code.ilike(like), Site.name.ilike(like)))
    rows, total = paginate_select(db, stmt, pagination.page, pagination.page_size)
    return PaginatedResponse.create([SiteOut.model_validate(r) for r in rows], total, pagination.page, pagination.page_size)


@router.post("/sites", response_model=SiteOut, status_code=status.HTTP_201_CREATED)
def create_site(
    payload: SiteCreate,
    _: User = Depends(require_permission("master:manage")),
    db: Session = Depends(get_db),
):
    code = payload.code.strip().upper()
    if db.scalar(select(Site).where(Site.code == code)):
        raise HTTPException(status_code=409, detail="Site code already exists")
    obj = Site(code=code, name=payload.name.strip(), region=payload.region)
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return SiteOut.model_validate(obj)


@router.patch("/sites/{site_id}", response_model=SiteOut)
def update_site(
    site_id: uuid.UUID,
    payload: SiteUpdate,
    _: User = Depends(require_permission("master:manage")),
    db: Session = Depends(get_db),
):
    obj = db.get(Site, site_id)
    if not obj:
        raise HTTPException(status_code=404, detail="Site not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(obj, k, v)
    db.commit()
    db.refresh(obj)
    return SiteOut.model_validate(obj)


@router.get("/departments", response_model=PaginatedResponse[DepartmentOut])
def list_departments(
    pagination: PaginationParams = Depends(get_pagination),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(Department).order_by(Department.code)
    rows, total = paginate_select(db, stmt, pagination.page, pagination.page_size)
    return PaginatedResponse.create(
        [DepartmentOut.model_validate(r) for r in rows], total, pagination.page, pagination.page_size
    )


@router.post("/departments", response_model=DepartmentOut, status_code=status.HTTP_201_CREATED)
def create_department(
    payload: DepartmentCreate,
    _: User = Depends(require_permission("master:manage")),
    db: Session = Depends(get_db),
):
    code = payload.code.strip().upper()
    if db.scalar(select(Department).where(Department.code == code)):
        raise HTTPException(status_code=409, detail="Department code already exists")
    obj = Department(code=code, name=payload.name.strip())
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return DepartmentOut.model_validate(obj)


# ─── MASTER STORAGES (TANKS / HUBS / BOWSERS) ────────────────────────────────

def _serialize_storage(db: Session, st: MasterStorage) -> MasterStorageOut:
    site = db.get(Site, st.site_id) if st.site_id else None
    return MasterStorageOut(
        id=st.id,
        storage_code=st.storage_code,
        display_code=st.display_code,
        name=st.name,
        storage_type=st.storage_type,
        capacity_liters=st.capacity_liters,
        gas_station=st.gas_station,
        tech_id=st.tech_id,
        code_sap=st.code_sap,
        aliases=st.aliases,
        current_flowmeter_reading=st.current_flowmeter_reading,
        is_main_hub=st.is_main_hub,
        display_order=st.display_order,
        site_id=st.site_id,
        site_name=site.name if site else None,
        parent_storage_id=st.parent_storage_id,
        is_active=st.is_active,
    )


@router.get("/storages", response_model=PaginatedResponse[MasterStorageOut])
def list_storages(
    search: str | None = Query(None),
    storage_type: str | None = Query(None),
    active_only: bool = Query(False),
    pagination: PaginationParams = Depends(get_pagination),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(MasterStorage).order_by(MasterStorage.display_order, MasterStorage.storage_code)
    if search:
        like = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                MasterStorage.storage_code.ilike(like),
                MasterStorage.name.ilike(like),
                MasterStorage.display_code.ilike(like),
            )
        )
    if storage_type:
        stmt = stmt.where(MasterStorage.storage_type == storage_type)
    if active_only:
        stmt = stmt.where(MasterStorage.is_active.is_(True))
    rows, total = paginate_select(db, stmt, pagination.page, pagination.page_size)
    return PaginatedResponse.create(
        [_serialize_storage(db, r) for r in rows], total, pagination.page, pagination.page_size
    )


@router.post("/storages", response_model=MasterStorageOut, status_code=status.HTTP_201_CREATED)
def create_storage(
    payload: MasterStorageCreate,
    _: User = Depends(require_permission("master:manage")),
    db: Session = Depends(get_db),
):
    code = payload.storage_code.strip().upper()
    if db.scalar(select(MasterStorage).where(MasterStorage.storage_code == code)):
        raise HTTPException(status_code=409, detail="Storage code already exists")
    obj = MasterStorage(
        storage_code=code,
        display_code=payload.display_code.strip() or code,
        name=payload.name.strip(),
        storage_type=payload.storage_type,
        capacity_liters=payload.capacity_liters,
        gas_station=payload.gas_station.strip() or "GW01",
        tech_id=payload.tech_id,
        code_sap=payload.code_sap,
        aliases=payload.aliases,
        current_flowmeter_reading=payload.current_flowmeter_reading,
        is_main_hub=payload.is_main_hub,
        display_order=payload.display_order,
        site_id=payload.site_id,
        parent_storage_id=payload.parent_storage_id,
    )
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return _serialize_storage(db, obj)


@router.patch("/storages/{storage_id}", response_model=MasterStorageOut)
def update_storage(
    storage_id: uuid.UUID,
    payload: MasterStorageUpdate,
    _: User = Depends(require_permission("master:manage")),
    db: Session = Depends(get_db),
):
    obj = db.get(MasterStorage, storage_id)
    if not obj:
        raise HTTPException(status_code=404, detail="Storage not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(obj, k, v)
    db.commit()
    db.refresh(obj)
    return _serialize_storage(db, obj)


# ─── FLEET UNITS (HEAVY EQUIPMENT & SUPPORT) ─────────────────────────────────

def _serialize_unit(db: Session, u: FleetUnit) -> FleetUnitOut:
    site = db.get(Site, u.site_id) if u.site_id else None
    return FleetUnitOut(
        id=u.id,
        code_sap=u.code_sap,
        code_unit=u.code_unit,
        tech_id=u.tech_id,
        unit_type=u.unit_type,
        brand=u.brand,
        model_name=u.model_name,
        fleet_category=u.fleet_category,
        tank_capacity_liters=u.tank_capacity_liters,
        budget_fuel_rate_l_per_hm=u.budget_fuel_rate_l_per_hm,
        max_liters_per_interval=u.max_liters_per_interval,
        interval_days=u.interval_days,
        last_hm=u.last_hm,
        kondisi=u.kondisi,
        location=u.location,
        site_id=u.site_id,
        site_name=site.name if site else None,
        is_active=u.is_active,
    )


@router.get("/units", response_model=PaginatedResponse[FleetUnitOut])
def list_units(
    search: str | None = Query(None),
    fleet_category: str | None = Query(None),
    active_only: bool = Query(False),
    pagination: PaginationParams = Depends(get_pagination),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(FleetUnit).order_by(FleetUnit.code_sap)
    if search:
        like = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                FleetUnit.code_sap.ilike(like),
                FleetUnit.code_unit.ilike(like),
                FleetUnit.tech_id.ilike(like),
                FleetUnit.model_name.ilike(like),
            )
        )
    if fleet_category:
        stmt = stmt.where(FleetUnit.fleet_category == fleet_category)
    if active_only:
        stmt = stmt.where(FleetUnit.is_active.is_(True))
    rows, total = paginate_select(db, stmt, pagination.page, pagination.page_size)
    return PaginatedResponse.create(
        [_serialize_unit(db, r) for r in rows], total, pagination.page, pagination.page_size
    )


@router.post("/units", response_model=FleetUnitOut, status_code=status.HTTP_201_CREATED)
def create_unit(
    payload: FleetUnitCreate,
    _: User = Depends(require_permission("master:manage")),
    db: Session = Depends(get_db),
):
    code_sap = payload.code_sap.strip().upper()
    if db.scalar(select(FleetUnit).where(FleetUnit.code_sap == code_sap)):
        raise HTTPException(status_code=409, detail="Unit SAP code already exists")
    obj = FleetUnit(
        code_sap=code_sap,
        code_unit=payload.code_unit.strip().upper(),
        tech_id=payload.tech_id.strip() or payload.model_name.strip(),
        unit_type=payload.unit_type.strip().upper(),
        brand=payload.brand.strip().upper(),
        model_name=payload.model_name.strip(),
        fleet_category=payload.fleet_category.strip().upper(),
        tank_capacity_liters=payload.tank_capacity_liters,
        budget_fuel_rate_l_per_hm=payload.budget_fuel_rate_l_per_hm,
        max_liters_per_interval=payload.max_liters_per_interval,
        interval_days=payload.interval_days,
        last_hm=payload.last_hm,
        kondisi=payload.kondisi,
        location=payload.location,
        site_id=payload.site_id,
    )
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return _serialize_unit(db, obj)


@router.patch("/units/{unit_id}", response_model=FleetUnitOut)
def update_unit(
    unit_id: uuid.UUID,
    payload: FleetUnitUpdate,
    _: User = Depends(require_permission("master:manage")),
    db: Session = Depends(get_db),
):
    obj = db.get(FleetUnit, unit_id)
    if not obj:
        raise HTTPException(status_code=404, detail="Fleet unit not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(obj, k, v)
    db.commit()
    db.refresh(obj)
    return _serialize_unit(db, obj)


# ─── INITIAL STOCK / STOCK TAKE CUTOFF ───────────────────────────────────────

def _serialize_initial_stock(db: Session, row: InitialStock) -> InitialStockOut:
    st = db.get(MasterStorage, row.storage_id)
    return InitialStockOut(
        id=row.id,
        storage_id=row.storage_id,
        storage_code=st.storage_code if st else "",
        storage_name=st.name if st else "",
        stock_date=row.stock_date,
        stock_time=row.stock_time,
        shift=row.shift,
        opening_qty_liters=row.opening_qty_liters,
        physical_stock_liters=row.physical_stock_liters,
        notes=row.notes,
    )


@router.get("/initial-stocks", response_model=PaginatedResponse[InitialStockOut])
def list_initial_stocks(
    storage_id: uuid.UUID | None = Query(None),
    pagination: PaginationParams = Depends(get_pagination),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(InitialStock).order_by(InitialStock.stock_date.desc(), InitialStock.stock_time.desc())
    if storage_id:
        stmt = stmt.where(InitialStock.storage_id == storage_id)
    rows, total = paginate_select(db, stmt, pagination.page, pagination.page_size)
    return PaginatedResponse.create(
        [_serialize_initial_stock(db, r) for r in rows], total, pagination.page, pagination.page_size
    )


@router.post("/initial-stocks", response_model=InitialStockOut, status_code=status.HTTP_201_CREATED)
def create_initial_stock(
    payload: InitialStockCreate,
    current_user: User = Depends(require_permission("master:manage")),
    db: Session = Depends(get_db),
):
    st = db.get(MasterStorage, payload.storage_id)
    if not st:
        raise HTTPException(status_code=404, detail="Storage not found")
    existing = db.scalar(
        select(InitialStock).where(
            InitialStock.storage_id == payload.storage_id,
            InitialStock.stock_date == payload.stock_date,
            InitialStock.shift == payload.shift.upper(),
        )
    )
    if existing:
        existing.opening_qty_liters = payload.opening_qty_liters
        existing.physical_stock_liters = payload.physical_stock_liters
        existing.stock_time = payload.stock_time
        existing.notes = payload.notes
        existing.recorded_by_id = current_user.id
        db.commit()
        db.refresh(existing)
        return _serialize_initial_stock(db, existing)

    obj = InitialStock(
        storage_id=payload.storage_id,
        stock_date=payload.stock_date,
        stock_time=payload.stock_time,
        shift=payload.shift.upper(),
        opening_qty_liters=payload.opening_qty_liters,
        physical_stock_liters=payload.physical_stock_liters,
        notes=payload.notes,
        recorded_by_id=current_user.id,
    )
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return _serialize_initial_stock(db, obj)


@router.patch("/initial-stocks/{stock_id}", response_model=InitialStockOut)
def update_initial_stock(
    stock_id: uuid.UUID,
    payload: InitialStockUpdate,
    _: User = Depends(require_permission("master:manage")),
    db: Session = Depends(get_db),
):
    obj = db.get(InitialStock, stock_id)
    if not obj:
        raise HTTPException(status_code=404, detail="Initial stock record not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(obj, k, v)
    db.commit()
    db.refresh(obj)
    return _serialize_initial_stock(db, obj)


# ─── FILLING ACTIVITIES ──────────────────────────────────────────────────────

@router.get("/activities", response_model=list[FillingActivityOut])
def list_activities(
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = db.scalars(select(FillingActivity).where(FillingActivity.is_active.is_(True)).order_by(FillingActivity.code)).all()
    return [FillingActivityOut.model_validate(r) for r in rows]


@router.post("/activities", response_model=FillingActivityOut, status_code=status.HTTP_201_CREATED)
def create_activity(
    payload: FillingActivityCreate,
    _: User = Depends(require_permission("master:manage")),
    db: Session = Depends(get_db),
):
    code = payload.code.strip().upper()
    if db.scalar(select(FillingActivity).where(FillingActivity.code == code)):
        raise HTTPException(status_code=409, detail="Activity code already exists")
    obj = FillingActivity(code=code, name=payload.name.strip(), description=payload.description)
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return FillingActivityOut.model_validate(obj)
