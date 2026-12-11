from datetime import date, datetime
from decimal import Decimal
import uuid
from pydantic import BaseModel, Field

from app.schemas.common import BaseSchema


# ─── SITES & DEPARTMENTS ─────────────────────────────────────────────────────

class SiteCreate(BaseModel):
    code: str = Field(min_length=2, max_length=30)
    name: str = Field(min_length=2, max_length=120)
    region: str | None = None


class SiteUpdate(BaseModel):
    name: str | None = None
    region: str | None = None
    is_active: bool | None = None


class SiteOut(BaseSchema):
    id: uuid.UUID
    code: str
    name: str
    region: str | None = None
    is_active: bool


class DepartmentCreate(BaseModel):
    code: str = Field(min_length=2, max_length=30)
    name: str = Field(min_length=2, max_length=120)


class DepartmentOut(BaseSchema):
    id: uuid.UUID
    code: str
    name: str
    is_active: bool


# ─── PIT LOCATIONS ───────────────────────────────────────────────────────────

class PitLocationCreate(BaseModel):
    site_id: uuid.UUID
    code: str = Field(min_length=2, max_length=40)
    name: str = Field(min_length=2, max_length=120)
    area_type: str = Field(default="PIT", pattern="^(PIT|JETTY|WORKSHOP|HAUL_ROAD|CAMP|STORAGE_YARD)$")


class PitLocationUpdate(BaseModel):
    name: str | None = None
    area_type: str | None = Field(default=None, pattern="^(PIT|JETTY|WORKSHOP|HAUL_ROAD|CAMP|STORAGE_YARD)$")
    is_active: bool | None = None


class PitLocationOut(BaseSchema):
    id: uuid.UUID
    site_id: uuid.UUID
    site_code: str | None = None
    site_name: str | None = None
    code: str
    name: str
    area_type: str
    is_active: bool


# ─── FUEL TYPES ──────────────────────────────────────────────────────────────

class FuelTypeCreate(BaseModel):
    code: str = Field(min_length=2, max_length=40)
    name: str = Field(min_length=2, max_length=120)
    category: str = Field(default="DIESEL", pattern="^(DIESEL|GASOLINE|LUBRICANT|COOLANT)$")
    standard_density: Decimal | None = Field(default=None, gt=0)


class FuelTypeUpdate(BaseModel):
    name: str | None = None
    category: str | None = Field(default=None, pattern="^(DIESEL|GASOLINE|LUBRICANT|COOLANT)$")
    standard_density: Decimal | None = Field(default=None, gt=0)
    is_active: bool | None = None


class FuelTypeOut(BaseSchema):
    id: uuid.UUID
    code: str
    name: str
    category: str
    standard_density: float | None = None
    is_active: bool


# ─── VENDORS ─────────────────────────────────────────────────────────────────

class VendorCreate(BaseModel):
    code: str = Field(min_length=2, max_length=40)
    name: str = Field(min_length=2, max_length=150)
    tax_id: str | None = None
    contact_person: str | None = None
    contact_phone: str | None = None
    contact_email: str | None = None
    address: str | None = None


class VendorUpdate(BaseModel):
    name: str | None = None
    tax_id: str | None = None
    contact_person: str | None = None
    contact_phone: str | None = None
    contact_email: str | None = None
    address: str | None = None
    is_active: bool | None = None


class VendorOut(BaseSchema):
    id: uuid.UUID
    code: str
    name: str
    tax_id: str | None = None
    contact_person: str | None = None
    contact_phone: str | None = None
    contact_email: str | None = None
    address: str | None = None
    is_active: bool


# ─── FILLING ACTIVITIES ──────────────────────────────────────────────────────

class FillingActivityCreate(BaseModel):
    code: str = Field(min_length=2, max_length=40)
    name: str = Field(min_length=2, max_length=120)
    transaction_type: str = Field(default="ISSUE", pattern="^(ISSUE|RECEIPT|TRANSFER_IN|TRANSFER_OUT|ADJUSTMENT)$")
    description: str | None = None


class FillingActivityOut(BaseSchema):
    id: uuid.UUID
    code: str
    name: str
    transaction_type: str
    description: str | None = None
    is_active: bool


# ─── FUEL STORAGES ───────────────────────────────────────────────────────────

class FuelStorageCreate(BaseModel):
    site_id: uuid.UUID
    pit_location_id: uuid.UUID | None = None
    fuel_type_id: uuid.UUID
    parent_storage_id: uuid.UUID | None = None
    storage_code: str = Field(min_length=2, max_length=60)
    display_code: str = ""
    name: str = Field(min_length=2, max_length=150)
    storage_type: str = Field(default="PIT_TANK", pattern="^(MAIN_HUB|PIT_TANK|MOBILE_BOWSER|DAY_TANK)$")
    station_code: str = "GW01"
    sap_code: str | None = None
    technical_id: str | None = None
    capacity_liters: Decimal = Field(default=Decimal("50000.00"), gt=0)
    minimum_stock_liters: Decimal = Field(default=Decimal("0.00"), ge=0)
    current_flow_meter: Decimal = Field(default=Decimal("0.00"), ge=0)
    is_main_hub: bool = False
    display_order: int = 0


class FuelStorageUpdate(BaseModel):
    site_id: uuid.UUID | None = None
    pit_location_id: uuid.UUID | None = None
    fuel_type_id: uuid.UUID | None = None
    parent_storage_id: uuid.UUID | None = None
    display_code: str | None = None
    name: str | None = None
    storage_type: str | None = Field(default=None, pattern="^(MAIN_HUB|PIT_TANK|MOBILE_BOWSER|DAY_TANK)$")
    station_code: str | None = None
    sap_code: str | None = None
    technical_id: str | None = None
    capacity_liters: Decimal | None = Field(default=None, gt=0)
    minimum_stock_liters: Decimal | None = Field(default=None, ge=0)
    current_flow_meter: Decimal | None = Field(default=None, ge=0)
    is_main_hub: bool | None = None
    display_order: int | None = None
    is_active: bool | None = None


class FuelStorageOut(BaseSchema):
    id: uuid.UUID
    site_id: uuid.UUID
    site_name: str | None = None
    pit_location_id: uuid.UUID | None = None
    pit_location_code: str | None = None
    fuel_type_id: uuid.UUID
    fuel_type_code: str | None = None
    fuel_type_name: str | None = None
    parent_storage_id: uuid.UUID | None = None
    parent_storage_code: str | None = None
    storage_code: str
    display_code: str
    name: str
    storage_type: str
    station_code: str
    sap_code: str | None = None
    technical_id: str | None = None
    capacity_liters: float
    minimum_stock_liters: float
    current_flow_meter: float
    is_main_hub: bool
    display_order: int
    is_active: bool


# ─── EQUIPMENT MODELS & UNITS ────────────────────────────────────────────────

class EquipmentModelCreate(BaseModel):
    model_code: str = Field(min_length=2, max_length=60)
    brand: str = Field(min_length=2, max_length=60)
    model_name: str = Field(min_length=2, max_length=120)
    equipment_type: str = "DUMP_TRUCK"
    fleet_category: str = Field(default="PRODUCTION", pattern="^(PRODUCTION|NON_PRODUCTION)$")
    tank_capacity_liters: Decimal = Field(default=Decimal("600.00"), gt=0)
    budget_fuel_rate_l_per_hm: Decimal = Field(default=Decimal("45.00"), ge=0)
    max_liters_per_interval: Decimal = Field(default=Decimal("1200.00"), gt=0)
    refuel_interval_days: int = Field(default=1, ge=1)


class EquipmentModelUpdate(BaseModel):
    brand: str | None = None
    model_name: str | None = None
    equipment_type: str | None = None
    fleet_category: str | None = Field(default=None, pattern="^(PRODUCTION|NON_PRODUCTION)$")
    tank_capacity_liters: Decimal | None = Field(default=None, gt=0)
    budget_fuel_rate_l_per_hm: Decimal | None = Field(default=None, ge=0)
    max_liters_per_interval: Decimal | None = Field(default=None, gt=0)
    refuel_interval_days: int | None = Field(default=None, ge=1)
    is_active: bool | None = None


class EquipmentModelOut(BaseSchema):
    id: uuid.UUID
    model_code: str
    brand: str
    model_name: str
    equipment_type: str
    fleet_category: str
    tank_capacity_liters: float
    budget_fuel_rate_l_per_hm: float
    max_liters_per_interval: float
    refuel_interval_days: int
    is_active: bool


class EquipmentUnitCreate(BaseModel):
    site_id: uuid.UUID
    model_id: uuid.UUID
    default_pit_location_id: uuid.UUID | None = None
    sap_code: str = Field(min_length=2, max_length=50)
    unit_code: str = Field(min_length=2, max_length=50)
    technical_id: str = ""
    current_hour_meter: Decimal = Field(default=Decimal("0.00"), ge=0)
    operational_status: str = Field(default="READY", pattern="^(READY|BREAKDOWN|LONG_BREAKDOWN|STANDBY)$")
    override_tank_capacity_liters: Decimal | None = Field(default=None, gt=0)
    override_budget_fuel_rate: Decimal | None = Field(default=None, ge=0)


class EquipmentUnitUpdate(BaseModel):
    site_id: uuid.UUID | None = None
    model_id: uuid.UUID | None = None
    default_pit_location_id: uuid.UUID | None = None
    unit_code: str | None = None
    technical_id: str | None = None
    current_hour_meter: Decimal | None = Field(default=None, ge=0)
    operational_status: str | None = Field(default=None, pattern="^(READY|BREAKDOWN|LONG_BREAKDOWN|STANDBY)$")
    override_tank_capacity_liters: Decimal | None = Field(default=None, gt=0)
    override_budget_fuel_rate: Decimal | None = Field(default=None, ge=0)
    is_active: bool | None = None


class EquipmentUnitOut(BaseSchema):
    id: uuid.UUID
    site_id: uuid.UUID
    site_name: str | None = None
    model_id: uuid.UUID
    model_code: str | None = None
    model_name: str | None = None
    brand: str | None = None
    equipment_type: str | None = None
    fleet_category: str | None = None
    default_pit_location_id: uuid.UUID | None = None
    default_pit_location_code: str | None = None
    sap_code: str
    unit_code: str
    technical_id: str
    current_hour_meter: float
    operational_status: str
    tank_capacity_liters: float
    budget_fuel_rate_l_per_hm: float
    override_tank_capacity_liters: float | None = None
    override_budget_fuel_rate: float | None = None
    is_active: bool


# ─── STORAGE STOCK TAKES (OPENING CUTOFF / SOUNDING / AUDIT) ─────────────────

class StorageStockTakeCreate(BaseModel):
    storage_id: uuid.UUID
    stock_take_type: str = Field(default="OPENING_CUTOFF", pattern="^(OPENING_CUTOFF|SHIFT_SOUNDING|PHYSICAL_AUDIT)$")
    recorded_at: datetime | None = None
    mining_date: date
    shift: str = Field(default="DAY", pattern="^(DAY|NIGHT)$")
    opening_quantity_liters: Decimal = Field(default=Decimal("0.00"), ge=0)
    system_book_liters: Decimal | None = Field(default=None, ge=0)
    physical_sounding_liters: Decimal | None = Field(default=None, ge=0)
    sounding_mm: Decimal | None = Field(default=None, ge=0)
    temperature_celsius: Decimal | None = None
    notes: str | None = None


class StorageStockTakeUpdate(BaseModel):
    recorded_at: datetime | None = None
    opening_quantity_liters: Decimal | None = Field(default=None, ge=0)
    system_book_liters: Decimal | None = Field(default=None, ge=0)
    physical_sounding_liters: Decimal | None = Field(default=None, ge=0)
    sounding_mm: Decimal | None = Field(default=None, ge=0)
    temperature_celsius: Decimal | None = None
    notes: str | None = None


class StorageStockTakeOut(BaseSchema):
    id: uuid.UUID
    storage_id: uuid.UUID
    storage_code: str = ""
    storage_name: str = ""
    fuel_type_id: uuid.UUID
    fuel_type_code: str = ""
    stock_take_type: str
    recorded_at: datetime
    mining_date: date
    shift: str
    opening_quantity_liters: float
    system_book_liters: float | None = None
    physical_sounding_liters: float | None = None
    variance_liters: float | None = None
    sounding_mm: float | None = None
    temperature_celsius: float | None = None
    notes: str | None = None
    recorded_by_id: uuid.UUID | None = None
