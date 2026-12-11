from datetime import date
import uuid
from pydantic import BaseModel, Field

from app.schemas.common import BaseSchema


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


class MasterStorageCreate(BaseModel):
    storage_code: str = Field(min_length=2, max_length=60)
    display_code: str = ""
    name: str = Field(min_length=2, max_length=150)
    storage_type: str = "PIT_TANK"
    capacity_liters: float = Field(default=50000.0, gt=0)
    gas_station: str = "GW01"
    tech_id: str | None = None
    code_sap: str | None = None
    aliases: str | None = None
    current_flowmeter_reading: float = Field(default=0.0, ge=0)
    is_main_hub: bool = False
    display_order: int = 0
    site_id: uuid.UUID | None = None
    parent_storage_id: uuid.UUID | None = None


class MasterStorageUpdate(BaseModel):
    display_code: str | None = None
    name: str | None = None
    storage_type: str | None = None
    capacity_liters: float | None = Field(default=None, gt=0)
    gas_station: str | None = None
    tech_id: str | None = None
    code_sap: str | None = None
    aliases: str | None = None
    current_flowmeter_reading: float | None = Field(default=None, ge=0)
    is_main_hub: bool | None = None
    display_order: int | None = None
    site_id: uuid.UUID | None = None
    is_active: bool | None = None


class MasterStorageOut(BaseSchema):
    id: uuid.UUID
    storage_code: str
    display_code: str
    name: str
    storage_type: str
    capacity_liters: float
    gas_station: str
    tech_id: str | None = None
    code_sap: str | None = None
    aliases: str | None = None
    current_flowmeter_reading: float
    is_main_hub: bool
    display_order: int
    site_id: uuid.UUID | None = None
    site_name: str | None = None
    parent_storage_id: uuid.UUID | None = None
    is_active: bool


class FleetUnitCreate(BaseModel):
    code_sap: str = Field(min_length=2, max_length=50)
    code_unit: str = Field(min_length=2, max_length=50)
    tech_id: str = ""
    unit_type: str = "DUMP TRUCK"
    brand: str = "KOMATSU"
    model_name: str = ""
    fleet_category: str = "PRODUCTION"
    tank_capacity_liters: float = Field(default=600.0, gt=0)
    budget_fuel_rate_l_per_hm: float = Field(default=45.0, ge=0)
    max_liters_per_interval: float = Field(default=1200.0, gt=0)
    interval_days: int = Field(default=1, ge=1)
    last_hm: float = Field(default=0.0, ge=0)
    kondisi: str = "RFU"
    location: str | None = None
    site_id: uuid.UUID | None = None


class FleetUnitUpdate(BaseModel):
    code_unit: str | None = None
    tech_id: str | None = None
    unit_type: str | None = None
    brand: str | None = None
    model_name: str | None = None
    fleet_category: str | None = None
    tank_capacity_liters: float | None = Field(default=None, gt=0)
    budget_fuel_rate_l_per_hm: float | None = Field(default=None, ge=0)
    max_liters_per_interval: float | None = Field(default=None, gt=0)
    interval_days: int | None = Field(default=None, ge=1)
    last_hm: float | None = Field(default=None, ge=0)
    kondisi: str | None = None
    location: str | None = None
    site_id: uuid.UUID | None = None
    is_active: bool | None = None


class FleetUnitOut(BaseSchema):
    id: uuid.UUID
    code_sap: str
    code_unit: str
    tech_id: str
    unit_type: str
    brand: str
    model_name: str
    fleet_category: str
    tank_capacity_liters: float
    budget_fuel_rate_l_per_hm: float
    max_liters_per_interval: float
    interval_days: int
    last_hm: float
    kondisi: str
    location: str | None = None
    site_id: uuid.UUID | None = None
    site_name: str | None = None
    is_active: bool


class InitialStockCreate(BaseModel):
    storage_id: uuid.UUID
    stock_date: date
    stock_time: str = "06:00"
    shift: str = "DAY"
    opening_qty_liters: float = Field(ge=0)
    physical_stock_liters: float | None = Field(default=None, ge=0)
    notes: str | None = None


class InitialStockUpdate(BaseModel):
    stock_time: str | None = None
    opening_qty_liters: float | None = Field(default=None, ge=0)
    physical_stock_liters: float | None = Field(default=None, ge=0)
    notes: str | None = None


class InitialStockOut(BaseSchema):
    id: uuid.UUID
    storage_id: uuid.UUID
    storage_code: str = ""
    storage_name: str = ""
    stock_date: date
    stock_time: str
    shift: str
    opening_qty_liters: float
    physical_stock_liters: float | None = None
    notes: str | None = None


class FillingActivityCreate(BaseModel):
    code: str = Field(min_length=2, max_length=40)
    name: str = Field(min_length=2, max_length=120)
    description: str | None = None


class FillingActivityOut(BaseSchema):
    id: uuid.UUID
    code: str
    name: str
    description: str | None = None
    is_active: bool
