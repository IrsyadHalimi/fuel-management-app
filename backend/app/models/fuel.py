from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING
import uuid

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.master import (
        EquipmentUnit,
        FillingActivity,
        FuelStorage,
        FuelType,
        PitLocation,
        Site,
        Vendor,
    )
    from app.models.rbac import User


class FuelTransaction(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """
    Normalized core fuel transaction header supporting:
      - ISSUE        (OFI): Operational fuel issue to heavy equipment / support units
      - RECEIPT      (GRV): Inbound goods receipt from fuel vendor (barge / tanker)
      - TRANSFER_OUT (TFO): Outbound inter-storage transfer dispatched from a storage
      - TRANSFER_IN  (TFI): Inbound inter-storage transfer received into a storage
      - ADJUSTMENT   (ADJ): Stock reconciliation / calibration gain or loss

    Domain-specific fields live in dedicated 1:1 extension tables:
      - fuel_issue_details
      - fuel_receipt_details
      - fuel_transfer_details
    Evidence photos live in `transaction_attachments`, AI audit runs in `ai_screening_logs`,
    and immutable inventory movements in `fuel_stock_ledger`.
    """

    __tablename__ = "fuel_transactions"
    __table_args__ = (
        CheckConstraint(
            "transaction_type IN ('ISSUE', 'RECEIPT', 'TRANSFER_IN', 'TRANSFER_OUT', 'ADJUSTMENT')",
            name="ck_fuel_transactions_type",
        ),
        CheckConstraint(
            "stock_direction IN ('IN', 'OUT')",
            name="ck_fuel_transactions_direction",
        ),
        CheckConstraint(
            "entry_source IN ('NORMAL', 'MANUAL', 'INJECT', 'MOBILE', 'IOT')",
            name="ck_fuel_transactions_entry_source",
        ),
        CheckConstraint(
            "lifecycle_status IN ('DRAFT', 'POSTED', 'VOIDED')",
            name="ck_fuel_transactions_lifecycle_status",
        ),
        CheckConstraint(
            "shift IN ('DAY', 'NIGHT')",
            name="ck_fuel_transactions_shift",
        ),
        CheckConstraint(
            "validation_status IN ('PENDING', 'VALIDATED', 'MISMATCH', 'FLAGGED')",
            name="ck_fuel_transactions_validation_status",
        ),
        CheckConstraint(
            "flow_meter_match_status IN ('MATCH', 'MISMATCH', 'UNREAD', 'NOT_APPLICABLE')",
            name="ck_fuel_transactions_flow_match",
        ),
        CheckConstraint(
            "hour_meter_match_status IN ('MATCH', 'MISMATCH', 'UNREAD', 'NOT_APPLICABLE')",
            name="ck_fuel_transactions_hm_match",
        ),
        CheckConstraint("quantity_liters > 0", name="ck_fuel_transactions_qty_positive"),
        Index("ix_fuel_tx_mining_date_shift_storage", "mining_date", "shift", "storage_id"),
        Index("ix_fuel_tx_storage_transaction_at", "storage_id", "transaction_at"),
        Index("ix_fuel_tx_type_mining_date", "transaction_type", "mining_date"),
    )

    transaction_code: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    transaction_type: Mapped[str] = mapped_column(String(20), nullable=False, default="ISSUE", index=True)
    stock_direction: Mapped[str] = mapped_column(String(5), nullable=False, default="OUT", index=True)
    entry_source: Mapped[str] = mapped_column(String(20), nullable=False, default="NORMAL")
    lifecycle_status: Mapped[str] = mapped_column(String(20), nullable=False, default="POSTED", index=True)

    # Core Relational Context
    site_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("sites.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    storage_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("fuel_storages.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    fuel_type_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("fuel_types.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    activity_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("filling_activities.id", ondelete="RESTRICT"), nullable=False, index=True
    )

    # Operational Timestamp & Mining Shift (Day 06:00-17:59, Night 18:00-05:59)
    transaction_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    mining_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    shift: Mapped[str] = mapped_column(String(10), nullable=False, default="DAY", index=True)

    # Volume & Flowmeter Readings
    quantity_liters: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    flow_meter_start: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    flow_meter_end: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    flow_meter_delta: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)

    # AI Screening Summary & Validator Approval
    validation_status: Mapped[str] = mapped_column(String(20), nullable=False, default="PENDING", index=True)
    flow_meter_match_status: Mapped[str] = mapped_column(String(20), nullable=False, default="NOT_APPLICABLE")
    hour_meter_match_status: Mapped[str] = mapped_column(String(20), nullable=False, default="NOT_APPLICABLE")
    ai_flow_meter_reading: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    ai_hour_meter_reading: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    ai_flow_meter_confidence: Mapped[Decimal | None] = mapped_column(Numeric(5, 4), nullable=True)
    ai_hour_meter_confidence: Mapped[Decimal | None] = mapped_column(Numeric(5, 4), nullable=True)
    verified_flow_meter: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    verified_hour_meter: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    validated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Notes & Personnel Audit
    operator_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    validator_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    operator_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    operator_name: Mapped[str] = mapped_column(String(120), nullable=False, default="Operator")
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    validated_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    voided_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    voided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    void_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Relationships
    site: Mapped["Site"] = relationship(foreign_keys=[site_id])
    storage: Mapped["FuelStorage"] = relationship(foreign_keys=[storage_id])
    fuel_type: Mapped["FuelType"] = relationship(foreign_keys=[fuel_type_id])
    activity: Mapped["FillingActivity"] = relationship(foreign_keys=[activity_id])
    operator: Mapped["User | None"] = relationship(foreign_keys=[operator_id])
    created_by: Mapped["User | None"] = relationship(foreign_keys=[created_by_id])
    validated_by: Mapped["User | None"] = relationship(foreign_keys=[validated_by_id])
    voided_by: Mapped["User | None"] = relationship(foreign_keys=[voided_by_id])

    issue_detail: Mapped["FuelIssueDetail | None"] = relationship(
        back_populates="transaction",
        uselist=False,
        cascade="all, delete-orphan",
    )
    receipt_detail: Mapped["FuelReceiptDetail | None"] = relationship(
        back_populates="transaction",
        uselist=False,
        cascade="all, delete-orphan",
    )
    transfer_detail: Mapped["FuelTransferDetail | None"] = relationship(
        back_populates="transaction",
        uselist=False,
        cascade="all, delete-orphan",
        foreign_keys="FuelTransferDetail.transaction_id",
    )
    attachments: Mapped[list["TransactionAttachment"]] = relationship(
        back_populates="transaction",
        cascade="all, delete-orphan",
    )
    ai_screening_logs: Mapped[list["AIScreeningLog"]] = relationship(
        back_populates="transaction",
        cascade="all, delete-orphan",
    )
    ledger_entries: Mapped[list["FuelStockLedger"]] = relationship(
        back_populates="transaction",
        cascade="all, delete-orphan",
    )


class FuelIssueDetail(TimestampMixin, Base):
    """1:1 detail extension for ISSUE (OFI) equipment refueling transactions."""

    __tablename__ = "fuel_issue_details"
    __table_args__ = (
        Index("ix_fuel_issue_unit_tx", "equipment_unit_id", "transaction_id"),
    )

    transaction_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("fuel_transactions.id", ondelete="CASCADE"),
        primary_key=True,
    )
    equipment_unit_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("equipment_units.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    pit_location_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("pit_locations.id", ondelete="SET NULL"), nullable=True, index=True
    )
    previous_hour_meter: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    current_hour_meter: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    hour_meter_delta: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    fuel_rate_l_per_hm: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    equipment_operator_name: Mapped[str | None] = mapped_column(String(120), nullable=True)

    transaction: Mapped["FuelTransaction"] = relationship(back_populates="issue_detail")
    equipment_unit: Mapped["EquipmentUnit"] = relationship()
    pit_location: Mapped["PitLocation | None"] = relationship()


class FuelReceiptDetail(TimestampMixin, Base):
    """1:1 detail extension for RECEIPT (GRV) vendor fuel delivery transactions."""

    __tablename__ = "fuel_receipt_details"
    __table_args__ = (
        CheckConstraint(
            "transport_mode IN ('BARGE', 'TANKER_TRUCK', 'PIPELINE', 'ISO_TANK')",
            name="ck_fuel_receipt_details_transport_mode",
        ),
    )

    transaction_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("fuel_transactions.id", ondelete="CASCADE"),
        primary_key=True,
    )
    vendor_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("vendors.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    purchase_order_number: Mapped[str | None] = mapped_column(String(60), nullable=True, index=True)
    delivery_order_number: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    transport_mode: Mapped[str] = mapped_column(String(30), nullable=False, default="BARGE")
    vessel_or_vehicle_number: Mapped[str | None] = mapped_column(String(80), nullable=True)
    bill_of_lading_liters: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    delivery_variance_liters: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    observed_density: Mapped[Decimal | None] = mapped_column(Numeric(6, 4), nullable=True)
    temperature_celsius: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)

    transaction: Mapped["FuelTransaction"] = relationship(back_populates="receipt_detail")
    vendor: Mapped["Vendor"] = relationship()


class FuelTransferDetail(TimestampMixin, Base):
    """1:1 detail extension for TRANSFER_OUT (TFO) and TRANSFER_IN (TFI) inter-storage transfers."""

    __tablename__ = "fuel_transfer_details"

    transaction_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("fuel_transactions.id", ondelete="CASCADE"),
        primary_key=True,
    )
    transfer_reference_code: Mapped[str | None] = mapped_column(String(60), nullable=True, index=True)
    counterparty_storage_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("fuel_storages.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    paired_transaction_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("fuel_transactions.id", ondelete="SET NULL"),
        nullable=True,
        unique=True,
        index=True,
    )
    carrier_unit_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("equipment_units.id", ondelete="SET NULL"), nullable=True
    )
    transit_loss_liters: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)

    transaction: Mapped["FuelTransaction"] = relationship(
        back_populates="transfer_detail",
        foreign_keys=[transaction_id],
    )
    counterparty_storage: Mapped["FuelStorage"] = relationship(foreign_keys=[counterparty_storage_id])
    paired_transaction: Mapped["FuelTransaction | None"] = relationship(foreign_keys=[paired_transaction_id])
    carrier_unit: Mapped["EquipmentUnit | None"] = relationship(foreign_keys=[carrier_unit_id])


class TransactionAttachment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Normalized photo / document evidence attached to a fuel transaction."""

    __tablename__ = "transaction_attachments"
    __table_args__ = (
        CheckConstraint(
            "attachment_type IN ('FLOW_METER', 'HOUR_METER', 'EQUIPMENT_UNIT', 'DELIVERY_ORDER', 'TANK_SOUNDING', 'OTHER')",
            name="ck_transaction_attachments_type",
        ),
    )

    transaction_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("fuel_transactions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    attachment_type: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    file_url: Mapped[str] = mapped_column(String(255), nullable=False)
    file_name: Mapped[str | None] = mapped_column(String(180), nullable=True)
    mime_type: Mapped[str | None] = mapped_column(String(80), nullable=True)
    file_size_bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    uploaded_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    transaction: Mapped["FuelTransaction"] = relationship(back_populates="attachments")
    uploaded_by: Mapped["User | None"] = relationship(foreign_keys=[uploaded_by_id])


class AIScreeningLog(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Audit trail of YOLOv8 + CRNN AI meter reading comparisons per transaction."""

    __tablename__ = "ai_screening_logs"

    transaction_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("fuel_transactions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    flow_meter_attachment_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("transaction_attachments.id", ondelete="SET NULL"), nullable=True
    )
    hour_meter_attachment_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("transaction_attachments.id", ondelete="SET NULL"), nullable=True
    )

    hour_meter_read_status: Mapped[str] = mapped_column(String(30), nullable=False, default="SKIPPED")
    flow_meter_read_status: Mapped[str] = mapped_column(String(30), nullable=False, default="SKIPPED")
    is_hour_meter_match: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_flow_meter_match: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    submitted_hour_meter: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    detected_hour_meter: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    submitted_flow_meter: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    detected_flow_meter: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    hour_meter_confidence: Mapped[Decimal | None] = mapped_column(Numeric(5, 4), nullable=True)
    flow_meter_confidence: Mapped[Decimal | None] = mapped_column(Numeric(5, 4), nullable=True)

    hour_meter_engine: Mapped[str | None] = mapped_column(String(60), nullable=True)
    flow_meter_engine: Mapped[str | None] = mapped_column(String(60), nullable=True)
    latency_ms: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)

    transaction: Mapped["FuelTransaction"] = relationship(back_populates="ai_screening_logs")
    flow_meter_attachment: Mapped["TransactionAttachment | None"] = relationship(
        foreign_keys=[flow_meter_attachment_id]
    )
    hour_meter_attachment: Mapped["TransactionAttachment | None"] = relationship(
        foreign_keys=[hour_meter_attachment_id]
    )


class StorageStockTake(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Opening stock cutoffs, shift tank soundings (dipping), and physical audit snapshots."""

    __tablename__ = "storage_stock_takes"
    __table_args__ = (
        CheckConstraint(
            "stock_take_type IN ('OPENING_CUTOFF', 'SHIFT_SOUNDING', 'PHYSICAL_AUDIT')",
            name="ck_storage_stock_takes_type",
        ),
        CheckConstraint("shift IN ('DAY', 'NIGHT')", name="ck_storage_stock_takes_shift"),
        CheckConstraint("opening_quantity_liters >= 0", name="ck_storage_stock_takes_opening_nonneg"),
        UniqueConstraint(
            "storage_id",
            "mining_date",
            "shift",
            "stock_take_type",
            name="uq_stock_take_storage_date_shift_type",
        ),
    )

    storage_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("fuel_storages.id", ondelete="CASCADE"), nullable=False, index=True
    )
    fuel_type_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("fuel_types.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    stock_take_type: Mapped[str] = mapped_column(String(30), nullable=False, default="OPENING_CUTOFF", index=True)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    mining_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    shift: Mapped[str] = mapped_column(String(10), nullable=False, default="DAY")

    opening_quantity_liters: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("0.00"))
    system_book_liters: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    physical_sounding_liters: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    variance_liters: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    sounding_mm: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    temperature_celsius: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    recorded_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    storage: Mapped["FuelStorage"] = relationship()
    fuel_type: Mapped["FuelType"] = relationship()
    recorded_by: Mapped["User | None"] = relationship(foreign_keys=[recorded_by_id])


class FuelStockLedger(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """
    Immutable inventory movement ledger per storage tank.
    Every posted fuel transaction appends a signed delta (+IN / -OUT);
    voiding a transaction appends a compensating VOID_REVERSAL entry rather than deleting history.
    """

    __tablename__ = "fuel_stock_ledger"
    __table_args__ = (
        CheckConstraint(
            "entry_type IN ('OPENING_BALANCE', 'RECEIPT', 'ISSUE', 'TRANSFER_IN', 'TRANSFER_OUT', 'ADJUSTMENT', 'VOID_REVERSAL')",
            name="ck_fuel_stock_ledger_entry_type",
        ),
        CheckConstraint("shift IN ('DAY', 'NIGHT')", name="ck_fuel_stock_ledger_shift"),
        Index("ix_stock_ledger_storage_date_at", "storage_id", "mining_date", "movement_at"),
    )

    storage_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("fuel_storages.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    fuel_type_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("fuel_types.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    transaction_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("fuel_transactions.id", ondelete="CASCADE"), nullable=True, index=True
    )
    stock_take_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("storage_stock_takes.id", ondelete="CASCADE"), nullable=True, index=True
    )

    entry_type: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    mining_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    shift: Mapped[str] = mapped_column(String(10), nullable=False, default="DAY")
    movement_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    delta_liters: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    notes: Mapped[str | None] = mapped_column(String(255), nullable=True)

    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    storage: Mapped["FuelStorage"] = relationship()
    fuel_type: Mapped["FuelType"] = relationship()
    transaction: Mapped["FuelTransaction | None"] = relationship(back_populates="ledger_entries")
    stock_take: Mapped["StorageStockTake | None"] = relationship()
    created_by: Mapped["User | None"] = relationship(foreign_keys=[created_by_id])
