from datetime import date, datetime
from decimal import Decimal
import uuid
from pydantic import BaseModel, Field

from app.schemas.common import BaseSchema


# ─── ATTACHMENTS ─────────────────────────────────────────────────────────────

class TransactionAttachmentInput(BaseModel):
    attachment_type: str = Field(
        pattern="^(FLOW_METER|HOUR_METER|EQUIPMENT_UNIT|DELIVERY_ORDER|TANK_SOUNDING|OTHER)$"
    )
    file_url: str = Field(min_length=1, max_length=255)
    file_name: str | None = None
    mime_type: str | None = None
    file_size_bytes: int | None = Field(default=None, ge=0)


class TransactionAttachmentOut(BaseSchema):
    id: uuid.UUID
    transaction_id: uuid.UUID
    attachment_type: str
    file_url: str
    file_name: str | None = None
    mime_type: str | None = None
    file_size_bytes: int | None = None
    uploaded_by_id: uuid.UUID | None = None
    created_at: datetime


# ─── TYPE-SPECIFIC DETAIL INPUTS & OUTPUTS ───────────────────────────────────

class FuelIssueDetailInput(BaseModel):
    equipment_unit_id: uuid.UUID
    pit_location_id: uuid.UUID | None = None
    previous_hour_meter: Decimal | None = Field(default=None, ge=0)
    current_hour_meter: Decimal | None = Field(default=None, ge=0)
    equipment_operator_name: str | None = None


class FuelIssueDetailOut(BaseSchema):
    equipment_unit_id: uuid.UUID
    equipment_sap_code: str | None = None
    equipment_unit_code: str | None = None
    equipment_technical_id: str | None = None
    model_name: str | None = None
    equipment_type: str | None = None
    fleet_category: str | None = None
    pit_location_id: uuid.UUID | None = None
    pit_location_code: str | None = None
    pit_location_name: str | None = None
    previous_hour_meter: float | None = None
    current_hour_meter: float | None = None
    hour_meter_delta: float | None = None
    fuel_rate_l_per_hm: float | None = None
    equipment_operator_name: str | None = None


class FuelReceiptDetailInput(BaseModel):
    vendor_id: uuid.UUID
    purchase_order_number: str | None = None
    delivery_order_number: str | None = None
    transport_mode: str = Field(default="BARGE", pattern="^(BARGE|TANKER_TRUCK|PIPELINE|ISO_TANK)$")
    vessel_or_vehicle_number: str | None = None
    bill_of_lading_liters: Decimal | None = Field(default=None, gt=0)
    observed_density: Decimal | None = Field(default=None, gt=0)
    temperature_celsius: Decimal | None = None


class FuelReceiptDetailOut(BaseSchema):
    vendor_id: uuid.UUID
    vendor_code: str | None = None
    vendor_name: str | None = None
    purchase_order_number: str | None = None
    delivery_order_number: str | None = None
    transport_mode: str
    vessel_or_vehicle_number: str | None = None
    bill_of_lading_liters: float | None = None
    delivery_variance_liters: float | None = None
    observed_density: float | None = None
    temperature_celsius: float | None = None


class FuelTransferDetailInput(BaseModel):
    counterparty_storage_id: uuid.UUID
    transfer_reference_code: str | None = None
    paired_transaction_id: uuid.UUID | None = None
    carrier_unit_id: uuid.UUID | None = None


class FuelTransferDetailOut(BaseSchema):
    transfer_reference_code: str | None = None
    counterparty_storage_id: uuid.UUID
    counterparty_storage_code: str | None = None
    counterparty_storage_name: str | None = None
    paired_transaction_id: uuid.UUID | None = None
    carrier_unit_id: uuid.UUID | None = None
    transit_loss_liters: float | None = None


# ─── CORE TRANSACTION CREATE / UPDATE / VALIDATE / VOID ──────────────────────

class FuelTransactionCreate(BaseModel):
    transaction_type: str = Field(
        default="ISSUE",
        pattern="^(ISSUE|RECEIPT|TRANSFER_IN|TRANSFER_OUT|ADJUSTMENT)$",
    )
    stock_direction: str | None = Field(default=None, pattern="^(IN|OUT)$")
    entry_source: str = Field(default="NORMAL", pattern="^(NORMAL|MANUAL|INJECT|MOBILE|IOT)$")
    storage_id: uuid.UUID
    fuel_type_id: uuid.UUID | None = None
    activity_id: uuid.UUID | None = None
    activity_code: str | None = None

    transaction_at: datetime
    shift: str | None = Field(default=None, pattern="^(DAY|NIGHT)$")

    quantity_liters: Decimal = Field(gt=0)
    flow_meter_start: Decimal | None = Field(default=None, ge=0)
    flow_meter_end: Decimal | None = Field(default=None, ge=0)

    # Optional pre-scanned AI readings from upload step
    ai_flow_meter_reading: Decimal | None = Field(default=None, ge=0)
    ai_hour_meter_reading: Decimal | None = Field(default=None, ge=0)
    ai_flow_meter_confidence: Decimal | None = Field(default=None, ge=0, le=1)
    ai_hour_meter_confidence: Decimal | None = Field(default=None, ge=0, le=1)

    operator_id: uuid.UUID | None = None
    operator_name: str | None = None
    operator_notes: str | None = None

    # Type-specific details (provide the one matching transaction_type)
    issue_detail: FuelIssueDetailInput | None = None
    receipt_detail: FuelReceiptDetailInput | None = None
    transfer_detail: FuelTransferDetailInput | None = None

    # Normalized attachments
    attachments: list[TransactionAttachmentInput] = []


class FuelTransactionUpdate(BaseModel):
    activity_id: uuid.UUID | None = None
    transaction_at: datetime | None = None
    shift: str | None = Field(default=None, pattern="^(DAY|NIGHT)$")
    quantity_liters: Decimal | None = Field(default=None, gt=0)
    flow_meter_start: Decimal | None = Field(default=None, ge=0)
    flow_meter_end: Decimal | None = Field(default=None, ge=0)
    operator_id: uuid.UUID | None = None
    operator_name: str | None = None
    operator_notes: str | None = None

    issue_detail: FuelIssueDetailInput | None = None
    receipt_detail: FuelReceiptDetailInput | None = None
    transfer_detail: FuelTransferDetailInput | None = None
    attachments: list[TransactionAttachmentInput] | None = None


class FuelTransactionValidateRequest(BaseModel):
    validation_status: str = Field(pattern="^(PENDING|VALIDATED|MISMATCH|FLAGGED)$")
    verified_flow_meter: Decimal | None = Field(default=None, ge=0)
    verified_hour_meter: Decimal | None = Field(default=None, ge=0)
    flow_meter_match_status: str | None = Field(default=None, pattern="^(MATCH|MISMATCH|UNREAD|NOT_APPLICABLE)$")
    hour_meter_match_status: str | None = Field(default=None, pattern="^(MATCH|MISMATCH|UNREAD|NOT_APPLICABLE)$")
    validator_notes: str | None = None


class FuelTransactionVoidRequest(BaseModel):
    void_reason: str = Field(min_length=3, max_length=500)


# ─── AI SCREENING & LEDGER OUTPUTS ───────────────────────────────────────────

class AIScreeningLogOut(BaseSchema):
    id: uuid.UUID
    transaction_id: uuid.UUID
    flow_meter_attachment_id: uuid.UUID | None = None
    hour_meter_attachment_id: uuid.UUID | None = None
    hour_meter_read_status: str
    flow_meter_read_status: str
    is_hour_meter_match: bool
    is_flow_meter_match: bool
    submitted_hour_meter: float | None = None
    detected_hour_meter: float | None = None
    submitted_flow_meter: float | None = None
    detected_flow_meter: float | None = None
    hour_meter_confidence: float | None = None
    flow_meter_confidence: float | None = None
    hour_meter_engine: str | None = None
    flow_meter_engine: str | None = None
    latency_ms: float | None = None
    created_at: datetime


class FuelStockLedgerOut(BaseSchema):
    id: uuid.UUID
    storage_id: uuid.UUID
    storage_code: str | None = None
    fuel_type_id: uuid.UUID
    transaction_id: uuid.UUID | None = None
    stock_take_id: uuid.UUID | None = None
    entry_type: str
    mining_date: date
    shift: str
    movement_at: datetime
    delta_liters: float
    notes: str | None = None
    created_at: datetime


class FuelTransactionOut(BaseSchema):
    id: uuid.UUID
    transaction_code: str
    transaction_type: str
    stock_direction: str
    entry_source: str
    lifecycle_status: str

    site_id: uuid.UUID
    site_code: str | None = None
    storage_id: uuid.UUID
    storage_code: str | None = None
    storage_name: str | None = None
    fuel_type_id: uuid.UUID
    fuel_type_code: str | None = None
    activity_id: uuid.UUID
    activity_code: str | None = None
    activity_name: str | None = None

    transaction_at: datetime
    mining_date: date
    shift: str

    quantity_liters: float
    flow_meter_start: float | None = None
    flow_meter_end: float | None = None
    flow_meter_delta: float | None = None

    validation_status: str
    flow_meter_match_status: str
    hour_meter_match_status: str
    ai_flow_meter_reading: float | None = None
    ai_hour_meter_reading: float | None = None
    ai_flow_meter_confidence: float | None = None
    ai_hour_meter_confidence: float | None = None
    verified_flow_meter: float | None = None
    verified_hour_meter: float | None = None
    validated_by_id: uuid.UUID | None = None
    validated_at: datetime | None = None

    operator_id: uuid.UUID | None = None
    operator_name: str
    operator_notes: str | None = None
    validator_notes: str | None = None
    voided_by_id: uuid.UUID | None = None
    voided_at: datetime | None = None
    void_reason: str | None = None

    issue_detail: FuelIssueDetailOut | None = None
    receipt_detail: FuelReceiptDetailOut | None = None
    transfer_detail: FuelTransferDetailOut | None = None
    attachments: list[TransactionAttachmentOut] = []

    created_at: datetime
    updated_at: datetime


class BulkDeleteRequest(BaseModel):
    ids: list[uuid.UUID] = Field(min_length=1)
