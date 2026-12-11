from datetime import date
import uuid

from sqlalchemy import Boolean, Date, Float, ForeignKey, Integer, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base, TimestampMixin, UUIDPrimaryKeyMixin


class Site(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "sites"

    code: Mapped[str] = mapped_column(String(30), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    region: Mapped[str | None] = mapped_column(String(120), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class Department(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "departments"

    code: Mapped[str] = mapped_column(String(30), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class MasterStorage(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Master fuel storage tanks, shore hubs, pit tanks, and mobile fuel bowsers (FIMCS MasterStorage)."""

    __tablename__ = "master_storages"

    storage_code: Mapped[str] = mapped_column(String(60), unique=True, nullable=False, index=True)
    display_code: Mapped[str] = mapped_column(String(60), nullable=False, default="")
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    storage_type: Mapped[str] = mapped_column(
        String(40), nullable=False, default="PIT_TANK", index=True
    )  # MAIN_HUB | PIT_TANK | MOBILE_BOWSER | DAY_TANK
    capacity_liters: Mapped[float] = mapped_column(Float, nullable=False, default=50000.0)
    gas_station: Mapped[str] = mapped_column(String(50), nullable=False, default="GW01")
    tech_id: Mapped[str | None] = mapped_column(String(60), nullable=True)
    code_sap: Mapped[str | None] = mapped_column(String(60), nullable=True)
    aliases: Mapped[str | None] = mapped_column(String(255), nullable=True)
    current_flowmeter_reading: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    is_main_hub: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    display_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    site_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("sites.id", ondelete="SET NULL"), nullable=True, index=True
    )
    parent_storage_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("master_storages.id", ondelete="SET NULL"), nullable=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    site: Mapped["Site | None"] = relationship()


class FleetUnit(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Master heavy equipment & support fleet units (FIMCS Unit + Model + FuelBudgetInterval)."""

    __tablename__ = "fleet_units"

    code_sap: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    code_unit: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    tech_id: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    unit_type: Mapped[str] = mapped_column(String(60), nullable=False, default="DUMP TRUCK", index=True)
    brand: Mapped[str] = mapped_column(String(60), nullable=False, default="KOMATSU")
    model_name: Mapped[str] = mapped_column(String(120), nullable=False, default="", index=True)
    fleet_category: Mapped[str] = mapped_column(
        String(30), nullable=False, default="PRODUCTION", index=True
    )  # PRODUCTION | NON_PRODUCTION
    tank_capacity_liters: Mapped[float] = mapped_column(Float, nullable=False, default=600.0)
    budget_fuel_rate_l_per_hm: Mapped[float] = mapped_column(Float, nullable=False, default=45.0)
    max_liters_per_interval: Mapped[float] = mapped_column(Float, nullable=False, default=1200.0)
    interval_days: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    last_hm: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    kondisi: Mapped[str] = mapped_column(String(15), nullable=False, default="RFU")  # RFU | BD | LBD
    location: Mapped[str | None] = mapped_column(String(100), nullable=True)
    site_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("sites.id", ondelete="SET NULL"), nullable=True, index=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    site: Mapped["Site | None"] = relationship()


class InitialStock(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Opening stock / physical stock take cutoff per storage tank (FIMCS InitialStock)."""

    __tablename__ = "initial_stocks"
    __table_args__ = (
        UniqueConstraint("storage_id", "stock_date", "shift", name="uq_initial_stock_storage_date_shift"),
    )

    storage_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("master_storages.id", ondelete="CASCADE"), nullable=False, index=True
    )
    stock_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    stock_time: Mapped[str] = mapped_column(String(10), nullable=False, default="06:00")
    shift: Mapped[str] = mapped_column(String(20), nullable=False, default="DAY")
    opening_qty_liters: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    physical_stock_liters: Mapped[float | None] = mapped_column(Float, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    recorded_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    storage: Mapped["MasterStorage"] = relationship()


class FillingActivity(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Master filling activity codes (OFI, TFI, TFO, GRV, GENSET, etc.)."""

    __tablename__ = "filling_activities"

    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
