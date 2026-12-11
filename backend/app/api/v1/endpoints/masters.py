from datetime import datetime, timezone
from decimal import Decimal
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, joinedload

from app.api.deps import PaginationParams, get_current_user, get_pagination, require_permission
from app.db.session import get_db
from app.models.fuel import StorageStockTake
from app.models.master import (
    Department,
    EquipmentModel,
    EquipmentUnit,
    FillingActivity,
    FuelStorage,
    FuelType,
    PitLocation,
    Site,
    Vendor,
)
from app.models.rbac import User
from app.schemas.common import PaginatedResponse
from app.schemas.master import (
    DepartmentCreate,
    DepartmentOut,
    EquipmentModelCreate,
    EquipmentModelOut,
    EquipmentModelUpdate,
    EquipmentUnitCreate,
    EquipmentUnitOut,
    EquipmentUnitUpdate,
    FillingActivityCreate,
    FillingActivityOut,
    FuelStorageCreate,
    FuelStorageOut,
    FuelStorageUpdate,
    FuelTypeCreate,
    FuelTypeOut,
    FuelTypeUpdate,
    PitLocationCreate,
    PitLocationOut,
    PitLocationUpdate,
    SiteCreate,
    SiteOut,
    SiteUpdate,
    StorageStockTakeCreate,
    StorageStockTakeOut,
    StorageStockTakeUpdate,
    VendorCreate,
    VendorOut,
    VendorUpdate,
)
from app.services.fuel_service import to_float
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


# ─── PIT LOCATIONS ───────────────────────────────────────────────────────────

def _serialize_pit_location(p: PitLocation) -> PitLocationOut:
    return PitLocationOut(
        id=p.id,
        site_id=p.site_id,
        site_code=p.site.code if p.site else None,
        site_name=p.site.name if p.site else None,
        code=p.code,
        name=p.name,
        area_type=p.area_type,
        is_active=p.is_active,
    )


@router.get("/pit-locations", response_model=PaginatedResponse[PitLocationOut])
def list_pit_locations(
    site_id: uuid.UUID | None = Query(None),
    area_type: str | None = Query(None),
    pagination: PaginationParams = Depends(get_pagination),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(PitLocation).options(joinedload(PitLocation.site)).order_by(PitLocation.code)
    if site_id:
        stmt = stmt.where(PitLocation.site_id == site_id)
    if area_type:
        stmt = stmt.where(PitLocation.area_type == area_type.upper())
    rows, total = paginate_select(db, stmt, pagination.page, pagination.page_size)
    return PaginatedResponse.create(
        [_serialize_pit_location(r) for r in rows], total, pagination.page, pagination.page_size
    )


@router.post("/pit-locations", response_model=PitLocationOut, status_code=status.HTTP_201_CREATED)
def create_pit_location(
    payload: PitLocationCreate,
    _: User = Depends(require_permission("master:manage")),
    db: Session = Depends(get_db),
):
    if not db.get(Site, payload.site_id):
        raise HTTPException(status_code=404, detail="Site not found")
    code = payload.code.strip().upper()
    if db.scalar(select(PitLocation).where(PitLocation.code == code)):
        raise HTTPException(status_code=409, detail="Pit location code already exists")
    obj = PitLocation(
        site_id=payload.site_id,
        code=code,
        name=payload.name.strip(),
        area_type=payload.area_type,
    )
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return _serialize_pit_location(obj)


@router.patch("/pit-locations/{pit_location_id}", response_model=PitLocationOut)
def update_pit_location(
    pit_location_id: uuid.UUID,
    payload: PitLocationUpdate,
    _: User = Depends(require_permission("master:manage")),
    db: Session = Depends(get_db),
):
    obj = db.get(PitLocation, pit_location_id)
    if not obj:
        raise HTTPException(status_code=404, detail="Pit location not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(obj, k, v)
    db.commit()
    db.refresh(obj)
    return _serialize_pit_location(obj)


# ─── FUEL TYPES ──────────────────────────────────────────────────────────────

@router.get("/fuel-types", response_model=list[FuelTypeOut])
def list_fuel_types(
    active_only: bool = Query(False),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(FuelType).order_by(FuelType.code)
    if active_only:
        stmt = stmt.where(FuelType.is_active.is_(True))
    rows = db.scalars(stmt).all()
    return [
        FuelTypeOut(
            id=r.id,
            code=r.code,
            name=r.name,
            category=r.category,
            standard_density=to_float(r.standard_density, 4),
            is_active=r.is_active,
        )
        for r in rows
    ]


@router.post("/fuel-types", response_model=FuelTypeOut, status_code=status.HTTP_201_CREATED)
def create_fuel_type(
    payload: FuelTypeCreate,
    _: User = Depends(require_permission("master:manage")),
    db: Session = Depends(get_db),
):
    code = payload.code.strip().upper()
    if db.scalar(select(FuelType).where(FuelType.code == code)):
        raise HTTPException(status_code=409, detail="Fuel type code already exists")
    obj = FuelType(
        code=code,
        name=payload.name.strip(),
        category=payload.category,
        standard_density=payload.standard_density,
    )
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return FuelTypeOut(
        id=obj.id,
        code=obj.code,
        name=obj.name,
        category=obj.category,
        standard_density=to_float(obj.standard_density, 4),
        is_active=obj.is_active,
    )


@router.patch("/fuel-types/{fuel_type_id}", response_model=FuelTypeOut)
def update_fuel_type(
    fuel_type_id: uuid.UUID,
    payload: FuelTypeUpdate,
    _: User = Depends(require_permission("master:manage")),
    db: Session = Depends(get_db),
):
    obj = db.get(FuelType, fuel_type_id)
    if not obj:
        raise HTTPException(status_code=404, detail="Fuel type not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(obj, k, v)
    db.commit()
    db.refresh(obj)
    return FuelTypeOut(
        id=obj.id,
        code=obj.code,
        name=obj.name,
        category=obj.category,
        standard_density=to_float(obj.standard_density, 4),
        is_active=obj.is_active,
    )


# ─── VENDORS ─────────────────────────────────────────────────────────────────

@router.get("/vendors", response_model=PaginatedResponse[VendorOut])
def list_vendors(
    search: str | None = Query(None),
    active_only: bool = Query(False),
    pagination: PaginationParams = Depends(get_pagination),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(Vendor).order_by(Vendor.code)
    if search:
        like = f"%{search.strip()}%"
        stmt = stmt.where(or_(Vendor.code.ilike(like), Vendor.name.ilike(like)))
    if active_only:
        stmt = stmt.where(Vendor.is_active.is_(True))
    rows, total = paginate_select(db, stmt, pagination.page, pagination.page_size)
    return PaginatedResponse.create([VendorOut.model_validate(r) for r in rows], total, pagination.page, pagination.page_size)


@router.post("/vendors", response_model=VendorOut, status_code=status.HTTP_201_CREATED)
def create_vendor(
    payload: VendorCreate,
    _: User = Depends(require_permission("master:manage")),
    db: Session = Depends(get_db),
):
    code = payload.code.strip().upper()
    if db.scalar(select(Vendor).where(Vendor.code == code)):
        raise HTTPException(status_code=409, detail="Vendor code already exists")
    obj = Vendor(
        code=code,
        name=payload.name.strip(),
        tax_id=payload.tax_id,
        contact_person=payload.contact_person,
        contact_phone=payload.contact_phone,
        contact_email=payload.contact_email,
        address=payload.address,
    )
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return VendorOut.model_validate(obj)


@router.patch("/vendors/{vendor_id}", response_model=VendorOut)
def update_vendor(
    vendor_id: uuid.UUID,
    payload: VendorUpdate,
    _: User = Depends(require_permission("master:manage")),
    db: Session = Depends(get_db),
):
    obj = db.get(Vendor, vendor_id)
    if not obj:
        raise HTTPException(status_code=404, detail="Vendor not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(obj, k, v)
    db.commit()
    db.refresh(obj)
    return VendorOut.model_validate(obj)


# ─── FUEL STORAGES ───────────────────────────────────────────────────────────

def _serialize_storage(st: FuelStorage) -> FuelStorageOut:
    return FuelStorageOut(
        id=st.id,
        site_id=st.site_id,
        site_name=st.site.name if st.site else None,
        pit_location_id=st.pit_location_id,
        pit_location_code=st.pit_location.code if st.pit_location else None,
        fuel_type_id=st.fuel_type_id,
        fuel_type_code=st.fuel_type.code if st.fuel_type else None,
        fuel_type_name=st.fuel_type.name if st.fuel_type else None,
        parent_storage_id=st.parent_storage_id,
        parent_storage_code=st.parent_storage.storage_code if st.parent_storage else None,
        storage_code=st.storage_code,
        display_code=st.display_code,
        name=st.name,
        storage_type=st.storage_type,
        station_code=st.station_code,
        sap_code=st.sap_code,
        technical_id=st.technical_id,
        capacity_liters=float(st.capacity_liters),
        minimum_stock_liters=float(st.minimum_stock_liters),
        current_flow_meter=float(st.current_flow_meter),
        is_main_hub=st.is_main_hub,
        display_order=st.display_order,
        is_active=st.is_active,
    )


@router.get("/storages", response_model=PaginatedResponse[FuelStorageOut])
def list_storages(
    search: str | None = Query(None),
    storage_type: str | None = Query(None),
    site_id: uuid.UUID | None = Query(None),
    active_only: bool = Query(False),
    pagination: PaginationParams = Depends(get_pagination),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = (
        select(FuelStorage)
        .options(
            joinedload(FuelStorage.site),
            joinedload(FuelStorage.pit_location),
            joinedload(FuelStorage.fuel_type),
            joinedload(FuelStorage.parent_storage),
        )
        .order_by(FuelStorage.display_order, FuelStorage.storage_code)
    )
    if search:
        like = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                FuelStorage.storage_code.ilike(like),
                FuelStorage.name.ilike(like),
                FuelStorage.display_code.ilike(like),
            )
        )
    if storage_type:
        stmt = stmt.where(FuelStorage.storage_type == storage_type.upper())
    if site_id:
        stmt = stmt.where(FuelStorage.site_id == site_id)
    if active_only:
        stmt = stmt.where(FuelStorage.is_active.is_(True))
    rows, total = paginate_select(db, stmt, pagination.page, pagination.page_size)
    return PaginatedResponse.create(
        [_serialize_storage(r) for r in rows], total, pagination.page, pagination.page_size
    )


@router.post("/storages", response_model=FuelStorageOut, status_code=status.HTTP_201_CREATED)
def create_storage(
    payload: FuelStorageCreate,
    _: User = Depends(require_permission("master:manage")),
    db: Session = Depends(get_db),
):
    if not db.get(Site, payload.site_id):
        raise HTTPException(status_code=404, detail="Site not found")
    if not db.get(FuelType, payload.fuel_type_id):
        raise HTTPException(status_code=404, detail="Fuel type not found")
    code = payload.storage_code.strip().upper()
    if db.scalar(select(FuelStorage).where(FuelStorage.storage_code == code)):
        raise HTTPException(status_code=409, detail="Storage code already exists")

    obj = FuelStorage(
        site_id=payload.site_id,
        pit_location_id=payload.pit_location_id,
        fuel_type_id=payload.fuel_type_id,
        parent_storage_id=payload.parent_storage_id,
        storage_code=code,
        display_code=payload.display_code.strip() or code,
        name=payload.name.strip(),
        storage_type=payload.storage_type,
        station_code=payload.station_code.strip() or "GW01",
        sap_code=payload.sap_code,
        technical_id=payload.technical_id,
        capacity_liters=payload.capacity_liters,
        minimum_stock_liters=payload.minimum_stock_liters,
        current_flow_meter=payload.current_flow_meter,
        is_main_hub=payload.is_main_hub,
        display_order=payload.display_order,
    )
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return _serialize_storage(obj)


@router.patch("/storages/{storage_id}", response_model=FuelStorageOut)
def update_storage(
    storage_id: uuid.UUID,
    payload: FuelStorageUpdate,
    _: User = Depends(require_permission("master:manage")),
    db: Session = Depends(get_db),
):
    obj = db.get(FuelStorage, storage_id)
    if not obj:
        raise HTTPException(status_code=404, detail="Storage not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(obj, k, v)
    db.commit()
    db.refresh(obj)
    return _serialize_storage(obj)


# ─── EQUIPMENT MODELS ────────────────────────────────────────────────────────

@router.get("/equipment-models", response_model=PaginatedResponse[EquipmentModelOut])
def list_equipment_models(
    search: str | None = Query(None),
    fleet_category: str | None = Query(None),
    active_only: bool = Query(False),
    pagination: PaginationParams = Depends(get_pagination),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(EquipmentModel).order_by(EquipmentModel.brand, EquipmentModel.model_code)
    if search:
        like = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                EquipmentModel.model_code.ilike(like),
                EquipmentModel.brand.ilike(like),
                EquipmentModel.model_name.ilike(like),
            )
        )
    if fleet_category:
        stmt = stmt.where(EquipmentModel.fleet_category == fleet_category.upper())
    if active_only:
        stmt = stmt.where(EquipmentModel.is_active.is_(True))
    rows, total = paginate_select(db, stmt, pagination.page, pagination.page_size)
    return PaginatedResponse.create(
        [
            EquipmentModelOut(
                id=r.id,
                model_code=r.model_code,
                brand=r.brand,
                model_name=r.model_name,
                equipment_type=r.equipment_type,
                fleet_category=r.fleet_category,
                tank_capacity_liters=float(r.tank_capacity_liters),
                budget_fuel_rate_l_per_hm=float(r.budget_fuel_rate_l_per_hm),
                max_liters_per_interval=float(r.max_liters_per_interval),
                refuel_interval_days=r.refuel_interval_days,
                is_active=r.is_active,
            )
            for r in rows
        ],
        total,
        pagination.page,
        pagination.page_size,
    )


@router.post("/equipment-models", response_model=EquipmentModelOut, status_code=status.HTTP_201_CREATED)
def create_equipment_model(
    payload: EquipmentModelCreate,
    _: User = Depends(require_permission("master:manage")),
    db: Session = Depends(get_db),
):
    code = payload.model_code.strip().upper()
    if db.scalar(select(EquipmentModel).where(EquipmentModel.model_code == code)):
        raise HTTPException(status_code=409, detail="Equipment model code already exists")
    obj = EquipmentModel(
        model_code=code,
        brand=payload.brand.strip().upper(),
        model_name=payload.model_name.strip(),
        equipment_type=payload.equipment_type.strip().upper(),
        fleet_category=payload.fleet_category,
        tank_capacity_liters=payload.tank_capacity_liters,
        budget_fuel_rate_l_per_hm=payload.budget_fuel_rate_l_per_hm,
        max_liters_per_interval=payload.max_liters_per_interval,
        refuel_interval_days=payload.refuel_interval_days,
    )
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return EquipmentModelOut(
        id=obj.id,
        model_code=obj.model_code,
        brand=obj.brand,
        model_name=obj.model_name,
        equipment_type=obj.equipment_type,
        fleet_category=obj.fleet_category,
        tank_capacity_liters=float(obj.tank_capacity_liters),
        budget_fuel_rate_l_per_hm=float(obj.budget_fuel_rate_l_per_hm),
        max_liters_per_interval=float(obj.max_liters_per_interval),
        refuel_interval_days=obj.refuel_interval_days,
        is_active=obj.is_active,
    )


@router.patch("/equipment-models/{model_id}", response_model=EquipmentModelOut)
def update_equipment_model(
    model_id: uuid.UUID,
    payload: EquipmentModelUpdate,
    _: User = Depends(require_permission("master:manage")),
    db: Session = Depends(get_db),
):
    obj = db.get(EquipmentModel, model_id)
    if not obj:
        raise HTTPException(status_code=404, detail="Equipment model not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(obj, k, v)
    db.commit()
    db.refresh(obj)
    return EquipmentModelOut(
        id=obj.id,
        model_code=obj.model_code,
        brand=obj.brand,
        model_name=obj.model_name,
        equipment_type=obj.equipment_type,
        fleet_category=obj.fleet_category,
        tank_capacity_liters=float(obj.tank_capacity_liters),
        budget_fuel_rate_l_per_hm=float(obj.budget_fuel_rate_l_per_hm),
        max_liters_per_interval=float(obj.max_liters_per_interval),
        refuel_interval_days=obj.refuel_interval_days,
        is_active=obj.is_active,
    )


# ─── EQUIPMENT UNITS ─────────────────────────────────────────────────────────

def _serialize_unit(u: EquipmentUnit) -> EquipmentUnitOut:
    m = u.model
    return EquipmentUnitOut(
        id=u.id,
        site_id=u.site_id,
        site_name=u.site.name if u.site else None,
        model_id=u.model_id,
        model_code=m.model_code if m else None,
        model_name=m.model_name if m else None,
        brand=m.brand if m else None,
        equipment_type=m.equipment_type if m else None,
        fleet_category=m.fleet_category if m else None,
        default_pit_location_id=u.default_pit_location_id,
        default_pit_location_code=u.default_pit_location.code if u.default_pit_location else None,
        sap_code=u.sap_code,
        unit_code=u.unit_code,
        technical_id=u.technical_id,
        current_hour_meter=float(u.current_hour_meter),
        operational_status=u.operational_status,
        tank_capacity_liters=u.effective_tank_capacity_liters,
        budget_fuel_rate_l_per_hm=u.effective_budget_fuel_rate,
        override_tank_capacity_liters=to_float(u.override_tank_capacity_liters),
        override_budget_fuel_rate=to_float(u.override_budget_fuel_rate),
        is_active=u.is_active,
    )


@router.get("/units", response_model=PaginatedResponse[EquipmentUnitOut])
def list_units(
    search: str | None = Query(None),
    fleet_category: str | None = Query(None),
    operational_status: str | None = Query(None),
    active_only: bool = Query(False),
    pagination: PaginationParams = Depends(get_pagination),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = (
        select(EquipmentUnit)
        .join(EquipmentModel, EquipmentModel.id == EquipmentUnit.model_id)
        .options(
            joinedload(EquipmentUnit.site),
            joinedload(EquipmentUnit.model),
            joinedload(EquipmentUnit.default_pit_location),
        )
        .order_by(EquipmentUnit.sap_code)
    )
    if search:
        like = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                EquipmentUnit.sap_code.ilike(like),
                EquipmentUnit.unit_code.ilike(like),
                EquipmentUnit.technical_id.ilike(like),
                EquipmentModel.model_name.ilike(like),
            )
        )
    if fleet_category:
        stmt = stmt.where(EquipmentModel.fleet_category == fleet_category.upper())
    if operational_status:
        stmt = stmt.where(EquipmentUnit.operational_status == operational_status.upper())
    if active_only:
        stmt = stmt.where(EquipmentUnit.is_active.is_(True))
    rows, total = paginate_select(db, stmt, pagination.page, pagination.page_size)
    return PaginatedResponse.create(
        [_serialize_unit(r) for r in rows], total, pagination.page, pagination.page_size
    )


@router.post("/units", response_model=EquipmentUnitOut, status_code=status.HTTP_201_CREATED)
def create_unit(
    payload: EquipmentUnitCreate,
    _: User = Depends(require_permission("master:manage")),
    db: Session = Depends(get_db),
):
    if not db.get(Site, payload.site_id):
        raise HTTPException(status_code=404, detail="Site not found")
    model = db.get(EquipmentModel, payload.model_id)
    if not model:
        raise HTTPException(status_code=404, detail="Equipment model not found")
    sap_code = payload.sap_code.strip().upper()
    if db.scalar(select(EquipmentUnit).where(EquipmentUnit.sap_code == sap_code)):
        raise HTTPException(status_code=409, detail="Equipment SAP code already exists")

    obj = EquipmentUnit(
        site_id=payload.site_id,
        model_id=payload.model_id,
        default_pit_location_id=payload.default_pit_location_id,
        sap_code=sap_code,
        unit_code=payload.unit_code.strip().upper(),
        technical_id=payload.technical_id.strip() or model.model_code,
        current_hour_meter=payload.current_hour_meter,
        operational_status=payload.operational_status,
        override_tank_capacity_liters=payload.override_tank_capacity_liters,
        override_budget_fuel_rate=payload.override_budget_fuel_rate,
    )
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return _serialize_unit(obj)


@router.patch("/units/{unit_id}", response_model=EquipmentUnitOut)
def update_unit(
    unit_id: uuid.UUID,
    payload: EquipmentUnitUpdate,
    _: User = Depends(require_permission("master:manage")),
    db: Session = Depends(get_db),
):
    obj = db.get(EquipmentUnit, unit_id)
    if not obj:
        raise HTTPException(status_code=404, detail="Equipment unit not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(obj, k, v)
    db.commit()
    db.refresh(obj)
    return _serialize_unit(obj)


# ─── STORAGE STOCK TAKES (OPENING CUTOFF / SOUNDINGS / PHYSICAL AUDITS) ──────

def _serialize_stock_take(row: StorageStockTake) -> StorageStockTakeOut:
    return StorageStockTakeOut(
        id=row.id,
        storage_id=row.storage_id,
        storage_code=row.storage.storage_code if row.storage else "",
        storage_name=row.storage.name if row.storage else "",
        fuel_type_id=row.fuel_type_id,
        fuel_type_code=row.fuel_type.code if row.fuel_type else "",
        stock_take_type=row.stock_take_type,
        recorded_at=row.recorded_at,
        mining_date=row.mining_date,
        shift=row.shift,
        opening_quantity_liters=float(row.opening_quantity_liters),
        system_book_liters=to_float(row.system_book_liters),
        physical_sounding_liters=to_float(row.physical_sounding_liters),
        variance_liters=to_float(row.variance_liters),
        sounding_mm=to_float(row.sounding_mm),
        temperature_celsius=to_float(row.temperature_celsius),
        notes=row.notes,
        recorded_by_id=row.recorded_by_id,
    )


@router.get("/stock-takes", response_model=PaginatedResponse[StorageStockTakeOut])
def list_stock_takes(
    storage_id: uuid.UUID | None = Query(None),
    stock_take_type: str | None = Query(None),
    pagination: PaginationParams = Depends(get_pagination),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = (
        select(StorageStockTake)
        .options(joinedload(StorageStockTake.storage), joinedload(StorageStockTake.fuel_type))
        .order_by(StorageStockTake.mining_date.desc(), StorageStockTake.recorded_at.desc())
    )
    if storage_id:
        stmt = stmt.where(StorageStockTake.storage_id == storage_id)
    if stock_take_type:
        stmt = stmt.where(StorageStockTake.stock_take_type == stock_take_type.upper())
    rows, total = paginate_select(db, stmt, pagination.page, pagination.page_size)
    return PaginatedResponse.create(
        [_serialize_stock_take(r) for r in rows], total, pagination.page, pagination.page_size
    )


@router.post("/stock-takes", response_model=StorageStockTakeOut, status_code=status.HTTP_201_CREATED)
def upsert_stock_take(
    payload: StorageStockTakeCreate,
    current_user: User = Depends(require_permission("master:manage")),
    db: Session = Depends(get_db),
):
    st = db.get(FuelStorage, payload.storage_id)
    if not st:
        raise HTTPException(status_code=404, detail="Storage not found")

    recorded_at = payload.recorded_at or datetime.now(timezone.utc)
    variance = None
    if payload.physical_sounding_liters is not None and payload.system_book_liters is not None:
        variance = Decimal(payload.physical_sounding_liters) - Decimal(payload.system_book_liters)

    existing = db.scalar(
        select(StorageStockTake).where(
            StorageStockTake.storage_id == payload.storage_id,
            StorageStockTake.mining_date == payload.mining_date,
            StorageStockTake.shift == payload.shift,
            StorageStockTake.stock_take_type == payload.stock_take_type,
        )
    )
    if existing:
        existing.recorded_at = recorded_at
        existing.opening_quantity_liters = payload.opening_quantity_liters
        existing.system_book_liters = payload.system_book_liters
        existing.physical_sounding_liters = payload.physical_sounding_liters
        existing.variance_liters = variance
        existing.sounding_mm = payload.sounding_mm
        existing.temperature_celsius = payload.temperature_celsius
        existing.notes = payload.notes
        existing.recorded_by_id = current_user.id
        db.commit()
        db.refresh(existing)
        return _serialize_stock_take(existing)

    obj = StorageStockTake(
        storage_id=payload.storage_id,
        fuel_type_id=st.fuel_type_id,
        stock_take_type=payload.stock_take_type,
        recorded_at=recorded_at,
        mining_date=payload.mining_date,
        shift=payload.shift,
        opening_quantity_liters=payload.opening_quantity_liters,
        system_book_liters=payload.system_book_liters,
        physical_sounding_liters=payload.physical_sounding_liters,
        variance_liters=variance,
        sounding_mm=payload.sounding_mm,
        temperature_celsius=payload.temperature_celsius,
        notes=payload.notes,
        recorded_by_id=current_user.id,
    )
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return _serialize_stock_take(obj)


@router.patch("/stock-takes/{stock_take_id}", response_model=StorageStockTakeOut)
def update_stock_take(
    stock_take_id: uuid.UUID,
    payload: StorageStockTakeUpdate,
    _: User = Depends(require_permission("master:manage")),
    db: Session = Depends(get_db),
):
    obj = db.get(StorageStockTake, stock_take_id)
    if not obj:
        raise HTTPException(status_code=404, detail="Stock take record not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(obj, k, v)
    if obj.physical_sounding_liters is not None and obj.system_book_liters is not None:
        obj.variance_liters = obj.physical_sounding_liters - obj.system_book_liters
    db.commit()
    db.refresh(obj)
    return _serialize_stock_take(obj)


# ─── FILLING ACTIVITIES ──────────────────────────────────────────────────────

@router.get("/activities", response_model=list[FillingActivityOut])
def list_activities(
    transaction_type: str | None = Query(None),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(FillingActivity).where(FillingActivity.is_active.is_(True)).order_by(FillingActivity.code)
    if transaction_type:
        stmt = stmt.where(FillingActivity.transaction_type == transaction_type.upper())
    rows = db.scalars(stmt).all()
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
    obj = FillingActivity(
        code=code,
        name=payload.name.strip(),
        transaction_type=payload.transaction_type,
        description=payload.description,
    )
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return FillingActivityOut.model_validate(obj)
