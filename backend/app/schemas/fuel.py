from datetime import date, datetime
import uuid
from pydantic import BaseModel, Field

from app.schemas.common import BaseSchema


class FuelTransactionCreate(BaseModel):
    trx_type: str = Field(default="OFI", pattern="^(OFI|GRV|TFI|TFO)$")
    filling_activity: str = "OFI"
    entry_type: str = "NORMAL"
    fluid_type: str = "FUEL-DIESEL"
    trx_date: date
    jam_isi: str = Field(default="08:00", max_length=10)
    shift: str | None = None  # Auto-derived from jam_isi if omitted

    storage_id: uuid.UUID | None = None
    location_code: str | None = None
    gas_station: str | None = None
    pit_location: str | None = None
    target_storage_id: uuid.UUID | None = None
    target_location_code: str | None = None

    unit_id: uuid.UUID | None = None
    no_unit_sap: str = ""
    tech_id: str = ""
    fleet_category: str | None = None

    po_number: str | None = None
    vendor_name: str | None = None
    vendor_delivery_order: str | None = None

    qty_liters: float = Field(gt=0)
    flow_meter_start: float | None = Field(default=None, ge=0)
    flow_meter_end: float | None = Field(default=None, ge=0)
    last_hm: float | None = Field(default=None, ge=0)
    hm_km_unit: float | None = Field(default=None, ge=0)

    flow_meter_foto: str | None = None
    hm_foto: str | None = None
    foto_unit: str | None = None
    foto_surat_jalan: str | None = None

    ai_hm_read: float | None = None
    ai_flow_read: float | None = None
    ai_hm_confidence: float | None = None
    ai_flow_confidence: float | None = None

    remark_flow: str | None = None
    fuelman_name: str | None = None


class FuelTransactionUpdate(BaseModel):
    filling_activity: str | None = None
    trx_date: date | None = None
    jam_isi: str | None = None
    shift: str | None = None
    pit_location: str | None = None
    target_storage_id: uuid.UUID | None = None
    target_location_code: str | None = None
    unit_id: uuid.UUID | None = None
    no_unit_sap: str | None = None
    tech_id: str | None = None
    po_number: str | None = None
    vendor_name: str | None = None
    vendor_delivery_order: str | None = None
    qty_liters: float | None = Field(default=None, gt=0)
    flow_meter_start: float | None = Field(default=None, ge=0)
    flow_meter_end: float | None = Field(default=None, ge=0)
    last_hm: float | None = Field(default=None, ge=0)
    hm_km_unit: float | None = Field(default=None, ge=0)
    flow_meter_foto: str | None = None
    hm_foto: str | None = None
    foto_unit: str | None = None
    foto_surat_jalan: str | None = None
    remark_flow: str | None = None
    fuelman_name: str | None = None


class FuelTransactionValidateRequest(BaseModel):
    screening_status: str = Field(pattern="^(Pending|Validated|Mismatch|Flagged)$")
    final_hm_value: float | None = Field(default=None, ge=0)
    final_flow_value: float | None = Field(default=None, ge=0)
    hm_status: str | None = None
    flow_status: str | None = None
    remarks_validator: str | None = None


class AIScreeningLogOut(BaseSchema):
    id: uuid.UUID
    transaction_id: uuid.UUID
    hm_read_status: str
    flow_read_status: str
    hm_is_match: bool
    flow_is_match: bool
    user_hm: float | None = None
    ai_hm: float | None = None
    user_flow: float | None = None
    ai_flow: float | None = None
    hm_confidence: float | None = None
    flow_confidence: float | None = None
    hm_engine: str | None = None
    flow_engine: str | None = None
    latency_ms: float | None = None
    created_at: datetime


class FuelTransactionOut(BaseSchema):
    id: uuid.UUID
    transaction_code: str
    trx_type: str
    filling_activity: str
    entry_type: str
    fluid_type: str
    trx_date: date
    jam_isi: str
    mining_date: date
    shift: str

    storage_id: uuid.UUID | None = None
    storage_name: str | None = None
    location_code: str
    gas_station: str
    pit_location: str | None = None
    target_storage_id: uuid.UUID | None = None
    target_location_code: str | None = None

    unit_id: uuid.UUID | None = None
    no_unit_sap: str
    tech_id: str
    fleet_category: str

    po_number: str | None = None
    vendor_name: str | None = None
    vendor_delivery_order: str | None = None

    qty_liters: float
    flow_meter_start: float | None = None
    flow_meter_end: float | None = None
    last_hm: float | None = None
    hm_km_unit: float | None = None
    hm_delta: float | None = None
    fuel_rate_l_per_hm: float | None = None

    flow_meter_foto: str | None = None
    hm_foto: str | None = None
    foto_unit: str | None = None
    foto_surat_jalan: str | None = None

    ai_hm_read: float | None = None
    ai_flow_read: float | None = None
    ai_hm_confidence: float | None = None
    ai_flow_confidence: float | None = None
    final_hm_value: float | None = None
    final_flow_value: float | None = None

    hm_status: str
    flow_status: str
    screening_status: str
    date_screening: datetime | None = None

    remark_flow: str | None = None
    remarks_validator: str | None = None
    fuelman_name: str
    created_at: datetime
    updated_at: datetime


class BulkDeleteRequest(BaseModel):
    ids: list[uuid.UUID] = Field(min_length=1)
