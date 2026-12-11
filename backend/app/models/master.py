from __future__ import annotations

from decimal import Decimal
import uuid

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base, TimestampMixin, UUIDPrimaryKeyMixin


class Site(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Mining operational site / concession."""

    __tablename__ = "sites"

    code: Mapped[str] = mapped_column(String(30), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    region: Mapped[str | None] = mapped_column(String(120), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    pit_locations: Mapped[list["PitLocation"]] = relationship(back_populates="site")
    storages: Mapped[list["FuelStorage"]] = relationship(back_populates="site")
    equipment_units: Mapped[list["EquipmentUnit"]] = relationship(back_populates="site")


class Department(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Organizational department."""

    __tablename__ = "departments"

    code: Mapped[str] = mapped_column(String(30), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class PitLocation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Operational mining area, pit, jetty, or workshop belonging to a site."""

    __tablename__ = "pit_locations"
    __table_args__ = (
        CheckConstraint(
            "area_type IN ('PIT', 'JETTY', 'WORKSHOP', 'HAUL_ROAD', 'CAMP', 'STORAGE_YARD')",
            name="ck_pit_locations_area_type",
        ),
    )

    site_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("sites.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    area_type: Mapped[str] = mapped_column(String(30), nullable=False, default="PIT", index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    site: Mapped["Site"] = relationship(back_populates="pit_locations")


class FuelType(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Master fuel / fluid grades (e.g., HSD B35, HSD B40, Gasoline)."""

    __tablename__ = "fuel_types"
    __table_args__ = (
        CheckConstraint(
            "category IN ('DIESEL', 'GASOLINE', 'LUBRICANT', 'COOLANT')",
            name="ck_fuel_types_category",
        ),
        CheckConstraint(
            "standard_density IS NULL OR standard_density > 0",
            name="ck_fuel_types_standard_density",
        ),
    )

    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    category: Mapped[str] = mapped_column(String(30), nullable=False, default="DIESEL", index=True)
    standard_density: Mapped[Decimal | None] = mapped_column(Numeric(6, 4), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class Vendor(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Approved fuel supplier / vendor for inbound fuel receipts."""

    __tablename__ = "vendors"

    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False, index=True)
    tax_id: Mapped[str | None] = mapped_column(String(50), nullable=True)
    contact_person: Mapped[str | None] = mapped_column(String(120), nullable=True)
    contact_phone: Mapped[str | None] = mapped_column(String(40), nullable=True)
    contact_email: Mapped[str | None] = mapped_column(String(160), nullable=True)
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class FillingActivity(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Master operational activity codes linked to fuel transactions."""

    __tablename__ = "filling_activities"
    __table_args__ = (
        CheckConstraint(
            "transaction_type IN ('ISSUE', 'RECEIPT', 'TRANSFER_IN', 'TRANSFER_OUT', 'ADJUSTMENT')",
            name="ck_filling_activities_transaction_type",
        ),
    )

    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    transaction_type: Mapped[str] = mapped_column(String(20), nullable=False, default="ISSUE", index=True)
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class FuelStorage(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Fuel storage facilities: shore bulk hubs, pit skid tanks, day tanks, and mobile fuel bowsers."""

    __tablename__ = "fuel_storages"
    __table_args__ = (
        CheckConstraint(
            "storage_type IN ('MAIN_HUB', 'PIT_TANK', 'MOBILE_BOWSER', 'DAY_TANK')",
            name="ck_fuel_storages_storage_type",
        ),
        CheckConstraint("capacity_liters > 0", name="ck_fuel_storages_capacity_positive"),
        CheckConstraint("minimum_stock_liters >= 0", name="ck_fuel_storages_min_stock_nonneg"),
        CheckConstraint("current_flow_meter >= 0", name="ck_fuel_storages_flow_meter_nonneg"),
    )

    site_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("sites.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    pit_location_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("pit_locations.id", ondelete="SET NULL"), nullable=True, index=True
    )
    fuel_type_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("fuel_types.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    parent_storage_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("fuel_storages.id", ondelete="SET NULL"), nullable=True, index=True
    )

    storage_code: Mapped[str] = mapped_column(String(60), unique=True, nullable=False, index=True)
    display_code: Mapped[str] = mapped_column(String(60), nullable=False, default="")
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    storage_type: Mapped[str] = mapped_column(String(30), nullable=False, default="PIT_TANK", index=True)
    station_code: Mapped[str] = mapped_column(String(50), nullable=False, default="GW01")
    sap_code: Mapped[str | None] = mapped_column(String(60), nullable=True, index=True)
    technical_id: Mapped[str | None] = mapped_column(String(60), nullable=True)

    capacity_liters: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("50000.00"))
    minimum_stock_liters: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("0.00"))
    current_flow_meter: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("0.00"))

    is_main_hub: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    display_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    site: Mapped["Site"] = relationship(back_populates="storages")
    pit_location: Mapped["PitLocation | None"] = relationship()
    fuel_type: Mapped["FuelType"] = relationship()
    parent_storage: Mapped["FuelStorage | None"] = relationship(
        remote_side="FuelStorage.id",
        back_populates="child_storages",
        foreign_keys=[parent_storage_id],
    )
    child_storages: Mapped[list["FuelStorage"]] = relationship(
        back_populates="parent_storage",
        foreign_keys=[parent_storage_id],
    )


class EquipmentModel(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Normalized heavy equipment / vehicle model specifications and fuel consumption budgets."""

    __tablename__ = "equipment_models"
    __table_args__ = (
        CheckConstraint(
            "fleet_category IN ('PRODUCTION', 'NON_PRODUCTION')",
            name="ck_equipment_models_fleet_category",
        ),
        CheckConstraint("tank_capacity_liters > 0", name="ck_equipment_models_tank_positive"),
        CheckConstraint("budget_fuel_rate_l_per_hm >= 0", name="ck_equipment_models_budget_nonneg"),
        CheckConstraint("max_liters_per_interval > 0", name="ck_equipment_models_max_interval_positive"),
        CheckConstraint("refuel_interval_days >= 1", name="ck_equipment_models_interval_days_positive"),
    )

    model_code: Mapped[str] = mapped_column(String(60), unique=True, nullable=False, index=True)
    brand: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    model_name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    equipment_type: Mapped[str] = mapped_column(String(60), nullable=False, default="DUMP_TRUCK", index=True)
    fleet_category: Mapped[str] = mapped_column(String(30), nullable=False, default="PRODUCTION", index=True)

    tank_capacity_liters: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=Decimal("600.00"))
    budget_fuel_rate_l_per_hm: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False, default=Decimal("45.00"))
    max_liters_per_interval: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=Decimal("1200.00"))
    refuel_interval_days: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    units: Mapped[list["EquipmentUnit"]] = relationship(back_populates="model")


class EquipmentUnit(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Individual heavy equipment or support vehicle instance."""

    __tablename__ = "equipment_units"
    __table_args__ = (
        CheckConstraint(
            "operational_status IN ('READY', 'BREAKDOWN', 'LONG_BREAKDOWN', 'STANDBY')",
            name="ck_equipment_units_operational_status",
        ),
        CheckConstraint("current_hour_meter >= 0", name="ck_equipment_units_hm_nonneg"),
        CheckConstraint(
            "override_tank_capacity_liters IS NULL OR override_tank_capacity_liters > 0",
            name="ck_equipment_units_override_tank_positive",
        ),
        CheckConstraint(
            "override_budget_fuel_rate IS NULL OR override_budget_fuel_rate >= 0",
            name="ck_equipment_units_override_budget_nonneg",
        ),
    )

    site_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("sites.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    model_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("equipment_models.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    default_pit_location_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("pit_locations.id", ondelete="SET NULL"), nullable=True, index=True
    )

    sap_code: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    unit_code: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    technical_id: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    current_hour_meter: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    operational_status: Mapped[str] = mapped_column(String(20), nullable=False, default="READY", index=True)

    override_tank_capacity_liters: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    override_budget_fuel_rate: Mapped[Decimal | None] = mapped_column(Numeric(8, 2), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    site: Mapped["Site"] = relationship(back_populates="equipment_units")
    model: Mapped["EquipmentModel"] = relationship(back_populates="units")
    default_pit_location: Mapped["PitLocation | None"] = relationship()

    @property
    def effective_tank_capacity_liters(self) -> float:
        if self.override_tank_capacity_liters is not None:
            return float(self.override_tank_capacity_liters)
        return float(self.model.tank_capacity_liters) if self.model else 0.0

    @property
    def effective_budget_fuel_rate(self) -> float:
        if self.override_budget_fuel_rate is not None:
            return float(self.override_budget_fuel_rate)
        return float(self.model.budget_fuel_rate_l_per_hm) if self.model else 0.0
