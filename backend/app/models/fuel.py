from datetime import date, datetime
import uuid

from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, Index, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base, TimestampMixin, UUIDPrimaryKeyMixin


class FuelTransaction(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """
    Core FIMCS Fuel Transaction entity supporting:
      - OFI : Operational Fuel Issue (dispensing to heavy equipment / support units)
      - GRV : Goods Receipt Vendor (barge / fuel tanker delivery into Jetty / Main Hub)
      - TFI : Transfer Fuel In (receiving transfer into pit tank or mobile bowser)
      - TFO : Transfer Fuel Out (dispatching transfer from hub/tank to another storage)
    Includes Flowmeter continuity, Hour Meter (HM) tracking, evidence photos,
    and automated YOLOv8 + CRNN AI Screening fields.
    """

    __tablename__ = "fuel_transactions"
    __table_args__ = (
        Index("ix_fuel_trx_date_shift_storage", "mining_date", "shift", "storage_id"),
        Index("ix_fuel_trx_unit_date", "no_unit_sap", "trx_date", "jam_isi"),
    )

    transaction_code: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    trx_type: Mapped[str] = mapped_column(
        String(15), nullable=False, default="OFI", index=True
    )  # OFI | GRV | TFI | TFO
    filling_activity: Mapped[str] = mapped_column(String(60), nullable=False, default="OFI")
    entry_type: Mapped[str] = mapped_column(String(20), nullable=False, default="NORMAL")  # NORMAL | MANUAL | INJECT
    fluid_type: Mapped[str] = mapped_column(String(40), nullable=False, default="FUEL-DIESEL")

    # Operational date & shift (Mining Day: Day 06:00-17:59, Night 18:00-05:59)
    trx_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    jam_isi: Mapped[str] = mapped_column(String(10), nullable=False, default="08:00")
    mining_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    shift: Mapped[str] = mapped_column(String(15), nullable=False, default="DAY", index=True)  # DAY | NIGHT

    # Storage & Location
    storage_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("master_storages.id", ondelete="SET NULL"), nullable=True, index=True
    )
    location_code: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    gas_station: Mapped[str] = mapped_column(String(50), nullable=False, default="GW01")
    pit_location: Mapped[str | None] = mapped_column(String(60), nullable=True)
    target_storage_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("master_storages.id", ondelete="SET NULL"), nullable=True
    )
    target_location_code: Mapped[str | None] = mapped_column(String(60), nullable=True)

    # Equipment / Unit (for OFI) or Vendor (for GRV)
    unit_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("fleet_units.id", ondelete="SET NULL"), nullable=True, index=True
    )
    no_unit_sap: Mapped[str] = mapped_column(String(60), nullable=False, default="", index=True)
    tech_id: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    fleet_category: Mapped[str] = mapped_column(String(30), nullable=False, default="PRODUCTION")

    # Vendor / GR fields
    po_number: Mapped[str | None] = mapped_column(String(60), nullable=True)
    vendor_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    vendor_delivery_order: Mapped[str | None] = mapped_column(String(100), nullable=True)

    # Volume, Flowmeter & Hour Meter (HM)
    qty_liters: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    flow_meter_start: Mapped[float | None] = mapped_column(Float, nullable=True)
    flow_meter_end: Mapped[float | None] = mapped_column(Float, nullable=True)
    last_hm: Mapped[float | None] = mapped_column(Float, nullable=True)
    hm_km_unit: Mapped[float | None] = mapped_column(Float, nullable=True)
    hm_delta: Mapped[float | None] = mapped_column(Float, nullable=True)
    fuel_rate_l_per_hm: Mapped[float | None] = mapped_column(Float, nullable=True)

    # Evidence Photos (relative URL paths under /uploads/fuel/...)
    flow_meter_foto: Mapped[str | None] = mapped_column(String(255), nullable=True)
    hm_foto: Mapped[str | None] = mapped_column(String(255), nullable=True)
    foto_unit: Mapped[str | None] = mapped_column(String(255), nullable=True)
    foto_surat_jalan: Mapped[str | None] = mapped_column(String(255), nullable=True)

    # AI Meter Reading & Validation Screening
    ai_hm_read: Mapped[float | None] = mapped_column(Float, nullable=True)
    ai_flow_read: Mapped[float | None] = mapped_column(Float, nullable=True)
    ai_hm_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    ai_flow_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    final_hm_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    final_flow_value: Mapped[float | None] = mapped_column(Float, nullable=True)

    hm_status: Mapped[str] = mapped_column(String(25), nullable=False, default="N/A")  # MATCH | MISMATCH | UNREAD | N/A
    flow_status: Mapped[str] = mapped_column(String(25), nullable=False, default="N/A")  # MATCH | MISMATCH | UNREAD | N/A
    screening_status: Mapped[str] = mapped_column(
        String(25), nullable=False, default="Pending", index=True
    )  # Pending | Validated | Mismatch | Flagged
    date_screening: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Remarks & Operator Audit
    remark_flow: Mapped[str | None] = mapped_column(Text, nullable=True)
    remarks_validator: Mapped[str | None] = mapped_column(Text, nullable=True)
    fuelman_name: Mapped[str] = mapped_column(String(120), nullable=False, default="Fuelman")
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    validated_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    storage: Mapped["MasterStorage | None"] = relationship(foreign_keys=[storage_id])
    target_storage: Mapped["MasterStorage | None"] = relationship(foreign_keys=[target_storage_id])
    unit: Mapped["FleetUnit | None"] = relationship()
    ai_logs: Mapped[list["AIScreeningLog"]] = relationship(
        back_populates="transaction", cascade="all, delete-orphan"
    )


class AIScreeningLog(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Audit trail of YOLOv8 + CRNN AI meter reading comparisons per transaction."""

    __tablename__ = "ai_screening_logs"

    transaction_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("fuel_transactions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    hm_read_status: Mapped[str] = mapped_column(String(30), nullable=False, default="SKIPPED")
    flow_read_status: Mapped[str] = mapped_column(String(30), nullable=False, default="SKIPPED")
    hm_is_match: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    flow_is_match: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    user_hm: Mapped[float | None] = mapped_column(Float, nullable=True)
    ai_hm: Mapped[float | None] = mapped_column(Float, nullable=True)
    user_flow: Mapped[float | None] = mapped_column(Float, nullable=True)
    ai_flow: Mapped[float | None] = mapped_column(Float, nullable=True)
    hm_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    flow_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    hm_engine: Mapped[str | None] = mapped_column(String(60), nullable=True)
    flow_engine: Mapped[str | None] = mapped_column(String(60), nullable=True)
    latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)

    transaction: Mapped["FuelTransaction"] = relationship(back_populates="ai_logs")
