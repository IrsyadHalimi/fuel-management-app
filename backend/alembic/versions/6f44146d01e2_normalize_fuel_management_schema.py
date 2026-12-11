"""normalize_fuel_management_schema

Revision ID: 6f44146d01e2
Revises: e70f22d82774
Create Date: 2026-12-11 10:13:36.536246

Replaces the legacy fmsbot-style flat schema with a normalized, 100% English
relational schema for Fuel Management (FIMCS):
  - Master Data: pit_locations, fuel_types, vendors, fuel_storages, equipment_models, equipment_units
  - Transactions: fuel_transactions + 1:1 domain detail tables (fuel_issue_details, fuel_receipt_details, fuel_transfer_details)
  - Evidence & AI: transaction_attachments, ai_screening_logs
  - Inventory: storage_stock_takes, fuel_stock_ledger
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "6f44146d01e2"
down_revision: Union[str, Sequence[str], None] = "e70f22d82774"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade from legacy fmsbot-style schema to normalized English fuel management schema."""
    # 1. Detach users.assigned_storage_id from legacy master_storages
    op.drop_constraint("users_assigned_storage_id_fkey", "users", type_="foreignkey")
    op.execute("UPDATE users SET assigned_storage_id = NULL")

    # 2. Drop legacy tables in dependency order
    op.drop_table("ai_screening_logs")
    op.drop_table("fuel_transactions")
    op.drop_table("initial_stocks")
    op.drop_table("fleet_units")
    op.drop_table("master_storages")

    # 3. Enhance filling_activities with transaction_type
    op.add_column(
        "filling_activities",
        sa.Column("transaction_type", sa.String(length=20), nullable=False, server_default="ISSUE"),
    )
    op.execute("UPDATE filling_activities SET transaction_type = 'RECEIPT' WHERE code = 'GRV'")
    op.execute("UPDATE filling_activities SET transaction_type = 'TRANSFER_IN' WHERE code = 'TFI'")
    op.execute("UPDATE filling_activities SET transaction_type = 'TRANSFER_OUT' WHERE code = 'TFO'")
    op.alter_column("filling_activities", "transaction_type", server_default=None)
    op.create_index(op.f("ix_filling_activities_transaction_type"), "filling_activities", ["transaction_type"], unique=False)
    op.create_check_constraint(
        "ck_filling_activities_transaction_type",
        "filling_activities",
        "transaction_type IN ('ISSUE', 'RECEIPT', 'TRANSFER_IN', 'TRANSFER_OUT', 'ADJUSTMENT')",
    )

    # 4. Create normalized master tables
    op.create_table(
        "fuel_types",
        sa.Column("code", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("category", sa.String(length=30), nullable=False),
        sa.Column("standard_density", sa.Numeric(precision=6, scale=4), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("category IN ('DIESEL', 'GASOLINE', 'LUBRICANT', 'COOLANT')", name="ck_fuel_types_category"),
        sa.CheckConstraint("standard_density IS NULL OR standard_density > 0", name="ck_fuel_types_standard_density"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_fuel_types_category"), "fuel_types", ["category"], unique=False)
    op.create_index(op.f("ix_fuel_types_code"), "fuel_types", ["code"], unique=True)

    op.create_table(
        "vendors",
        sa.Column("code", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("tax_id", sa.String(length=50), nullable=True),
        sa.Column("contact_person", sa.String(length=120), nullable=True),
        sa.Column("contact_phone", sa.String(length=40), nullable=True),
        sa.Column("contact_email", sa.String(length=160), nullable=True),
        sa.Column("address", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_vendors_code"), "vendors", ["code"], unique=True)
    op.create_index(op.f("ix_vendors_name"), "vendors", ["name"], unique=False)

    op.create_table(
        "pit_locations",
        sa.Column("site_id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("area_type", sa.String(length=30), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "area_type IN ('PIT', 'JETTY', 'WORKSHOP', 'HAUL_ROAD', 'CAMP', 'STORAGE_YARD')",
            name="ck_pit_locations_area_type",
        ),
        sa.ForeignKeyConstraint(["site_id"], ["sites.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_pit_locations_area_type"), "pit_locations", ["area_type"], unique=False)
    op.create_index(op.f("ix_pit_locations_code"), "pit_locations", ["code"], unique=True)
    op.create_index(op.f("ix_pit_locations_site_id"), "pit_locations", ["site_id"], unique=False)

    op.create_table(
        "equipment_models",
        sa.Column("model_code", sa.String(length=60), nullable=False),
        sa.Column("brand", sa.String(length=60), nullable=False),
        sa.Column("model_name", sa.String(length=120), nullable=False),
        sa.Column("equipment_type", sa.String(length=60), nullable=False),
        sa.Column("fleet_category", sa.String(length=30), nullable=False),
        sa.Column("tank_capacity_liters", sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column("budget_fuel_rate_l_per_hm", sa.Numeric(precision=8, scale=2), nullable=False),
        sa.Column("max_liters_per_interval", sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column("refuel_interval_days", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("fleet_category IN ('PRODUCTION', 'NON_PRODUCTION')", name="ck_equipment_models_fleet_category"),
        sa.CheckConstraint("tank_capacity_liters > 0", name="ck_equipment_models_tank_positive"),
        sa.CheckConstraint("budget_fuel_rate_l_per_hm >= 0", name="ck_equipment_models_budget_nonneg"),
        sa.CheckConstraint("max_liters_per_interval > 0", name="ck_equipment_models_max_interval_positive"),
        sa.CheckConstraint("refuel_interval_days >= 1", name="ck_equipment_models_interval_days_positive"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_equipment_models_brand"), "equipment_models", ["brand"], unique=False)
    op.create_index(op.f("ix_equipment_models_equipment_type"), "equipment_models", ["equipment_type"], unique=False)
    op.create_index(op.f("ix_equipment_models_fleet_category"), "equipment_models", ["fleet_category"], unique=False)
    op.create_index(op.f("ix_equipment_models_model_code"), "equipment_models", ["model_code"], unique=True)
    op.create_index(op.f("ix_equipment_models_model_name"), "equipment_models", ["model_name"], unique=False)

    op.create_table(
        "equipment_units",
        sa.Column("site_id", sa.Uuid(), nullable=False),
        sa.Column("model_id", sa.Uuid(), nullable=False),
        sa.Column("default_pit_location_id", sa.Uuid(), nullable=True),
        sa.Column("sap_code", sa.String(length=50), nullable=False),
        sa.Column("unit_code", sa.String(length=50), nullable=False),
        sa.Column("technical_id", sa.String(length=80), nullable=False),
        sa.Column("current_hour_meter", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("operational_status", sa.String(length=20), nullable=False),
        sa.Column("override_tank_capacity_liters", sa.Numeric(precision=10, scale=2), nullable=True),
        sa.Column("override_budget_fuel_rate", sa.Numeric(precision=8, scale=2), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "operational_status IN ('READY', 'BREAKDOWN', 'LONG_BREAKDOWN', 'STANDBY')",
            name="ck_equipment_units_operational_status",
        ),
        sa.CheckConstraint("current_hour_meter >= 0", name="ck_equipment_units_hm_nonneg"),
        sa.CheckConstraint(
            "override_tank_capacity_liters IS NULL OR override_tank_capacity_liters > 0",
            name="ck_equipment_units_override_tank_positive",
        ),
        sa.CheckConstraint(
            "override_budget_fuel_rate IS NULL OR override_budget_fuel_rate >= 0",
            name="ck_equipment_units_override_budget_nonneg",
        ),
        sa.ForeignKeyConstraint(["default_pit_location_id"], ["pit_locations.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["model_id"], ["equipment_models.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["site_id"], ["sites.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_equipment_units_default_pit_location_id"), "equipment_units", ["default_pit_location_id"], unique=False)
    op.create_index(op.f("ix_equipment_units_model_id"), "equipment_units", ["model_id"], unique=False)
    op.create_index(op.f("ix_equipment_units_operational_status"), "equipment_units", ["operational_status"], unique=False)
    op.create_index(op.f("ix_equipment_units_sap_code"), "equipment_units", ["sap_code"], unique=True)
    op.create_index(op.f("ix_equipment_units_site_id"), "equipment_units", ["site_id"], unique=False)
    op.create_index(op.f("ix_equipment_units_unit_code"), "equipment_units", ["unit_code"], unique=False)

    op.create_table(
        "fuel_storages",
        sa.Column("site_id", sa.Uuid(), nullable=False),
        sa.Column("pit_location_id", sa.Uuid(), nullable=True),
        sa.Column("fuel_type_id", sa.Uuid(), nullable=False),
        sa.Column("parent_storage_id", sa.Uuid(), nullable=True),
        sa.Column("storage_code", sa.String(length=60), nullable=False),
        sa.Column("display_code", sa.String(length=60), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("storage_type", sa.String(length=30), nullable=False),
        sa.Column("station_code", sa.String(length=50), nullable=False),
        sa.Column("sap_code", sa.String(length=60), nullable=True),
        sa.Column("technical_id", sa.String(length=60), nullable=True),
        sa.Column("capacity_liters", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("minimum_stock_liters", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("current_flow_meter", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("is_main_hub", sa.Boolean(), nullable=False),
        sa.Column("display_order", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "storage_type IN ('MAIN_HUB', 'PIT_TANK', 'MOBILE_BOWSER', 'DAY_TANK')",
            name="ck_fuel_storages_storage_type",
        ),
        sa.CheckConstraint("capacity_liters > 0", name="ck_fuel_storages_capacity_positive"),
        sa.CheckConstraint("minimum_stock_liters >= 0", name="ck_fuel_storages_min_stock_nonneg"),
        sa.CheckConstraint("current_flow_meter >= 0", name="ck_fuel_storages_flow_meter_nonneg"),
        sa.ForeignKeyConstraint(["fuel_type_id"], ["fuel_types.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["parent_storage_id"], ["fuel_storages.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["pit_location_id"], ["pit_locations.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["site_id"], ["sites.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_fuel_storages_fuel_type_id"), "fuel_storages", ["fuel_type_id"], unique=False)
    op.create_index(op.f("ix_fuel_storages_parent_storage_id"), "fuel_storages", ["parent_storage_id"], unique=False)
    op.create_index(op.f("ix_fuel_storages_pit_location_id"), "fuel_storages", ["pit_location_id"], unique=False)
    op.create_index(op.f("ix_fuel_storages_sap_code"), "fuel_storages", ["sap_code"], unique=False)
    op.create_index(op.f("ix_fuel_storages_site_id"), "fuel_storages", ["site_id"], unique=False)
    op.create_index(op.f("ix_fuel_storages_storage_code"), "fuel_storages", ["storage_code"], unique=True)
    op.create_index(op.f("ix_fuel_storages_storage_type"), "fuel_storages", ["storage_type"], unique=False)

    # Re-attach users.assigned_storage_id FK -> fuel_storages & index user_roles.scope_site_id
    op.create_foreign_key(
        "fk_users_assigned_storage_id",
        "users",
        "fuel_storages",
        ["assigned_storage_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(op.f("ix_user_roles_scope_site_id"), "user_roles", ["scope_site_id"], unique=False)

    # 5. Create normalized transaction & inventory tables
    op.create_table(
        "fuel_transactions",
        sa.Column("transaction_code", sa.String(length=80), nullable=False),
        sa.Column("transaction_type", sa.String(length=20), nullable=False),
        sa.Column("stock_direction", sa.String(length=5), nullable=False),
        sa.Column("entry_source", sa.String(length=20), nullable=False),
        sa.Column("lifecycle_status", sa.String(length=20), nullable=False),
        sa.Column("site_id", sa.Uuid(), nullable=False),
        sa.Column("storage_id", sa.Uuid(), nullable=False),
        sa.Column("fuel_type_id", sa.Uuid(), nullable=False),
        sa.Column("activity_id", sa.Uuid(), nullable=False),
        sa.Column("transaction_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("mining_date", sa.Date(), nullable=False),
        sa.Column("shift", sa.String(length=10), nullable=False),
        sa.Column("quantity_liters", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("flow_meter_start", sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column("flow_meter_end", sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column("flow_meter_delta", sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column("validation_status", sa.String(length=20), nullable=False),
        sa.Column("flow_meter_match_status", sa.String(length=20), nullable=False),
        sa.Column("hour_meter_match_status", sa.String(length=20), nullable=False),
        sa.Column("ai_flow_meter_reading", sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column("ai_hour_meter_reading", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column("ai_flow_meter_confidence", sa.Numeric(precision=5, scale=4), nullable=True),
        sa.Column("ai_hour_meter_confidence", sa.Numeric(precision=5, scale=4), nullable=True),
        sa.Column("verified_flow_meter", sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column("verified_hour_meter", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column("validated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("operator_notes", sa.Text(), nullable=True),
        sa.Column("validator_notes", sa.Text(), nullable=True),
        sa.Column("operator_id", sa.Uuid(), nullable=True),
        sa.Column("operator_name", sa.String(length=120), nullable=False),
        sa.Column("created_by_id", sa.Uuid(), nullable=True),
        sa.Column("validated_by_id", sa.Uuid(), nullable=True),
        sa.Column("voided_by_id", sa.Uuid(), nullable=True),
        sa.Column("voided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("void_reason", sa.Text(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "transaction_type IN ('ISSUE', 'RECEIPT', 'TRANSFER_IN', 'TRANSFER_OUT', 'ADJUSTMENT')",
            name="ck_fuel_transactions_type",
        ),
        sa.CheckConstraint("stock_direction IN ('IN', 'OUT')", name="ck_fuel_transactions_direction"),
        sa.CheckConstraint(
            "entry_source IN ('NORMAL', 'MANUAL', 'INJECT', 'MOBILE', 'IOT')",
            name="ck_fuel_transactions_entry_source",
        ),
        sa.CheckConstraint("lifecycle_status IN ('DRAFT', 'POSTED', 'VOIDED')", name="ck_fuel_transactions_lifecycle_status"),
        sa.CheckConstraint("shift IN ('DAY', 'NIGHT')", name="ck_fuel_transactions_shift"),
        sa.CheckConstraint(
            "validation_status IN ('PENDING', 'VALIDATED', 'MISMATCH', 'FLAGGED')",
            name="ck_fuel_transactions_validation_status",
        ),
        sa.CheckConstraint(
            "flow_meter_match_status IN ('MATCH', 'MISMATCH', 'UNREAD', 'NOT_APPLICABLE')",
            name="ck_fuel_transactions_flow_match",
        ),
        sa.CheckConstraint(
            "hour_meter_match_status IN ('MATCH', 'MISMATCH', 'UNREAD', 'NOT_APPLICABLE')",
            name="ck_fuel_transactions_hm_match",
        ),
        sa.CheckConstraint("quantity_liters > 0", name="ck_fuel_transactions_qty_positive"),
        sa.ForeignKeyConstraint(["activity_id"], ["filling_activities.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["fuel_type_id"], ["fuel_types.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["operator_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["site_id"], ["sites.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["storage_id"], ["fuel_storages.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["validated_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["voided_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_fuel_transactions_activity_id"), "fuel_transactions", ["activity_id"], unique=False)
    op.create_index(op.f("ix_fuel_transactions_fuel_type_id"), "fuel_transactions", ["fuel_type_id"], unique=False)
    op.create_index(op.f("ix_fuel_transactions_lifecycle_status"), "fuel_transactions", ["lifecycle_status"], unique=False)
    op.create_index(op.f("ix_fuel_transactions_mining_date"), "fuel_transactions", ["mining_date"], unique=False)
    op.create_index(op.f("ix_fuel_transactions_operator_id"), "fuel_transactions", ["operator_id"], unique=False)
    op.create_index(op.f("ix_fuel_transactions_shift"), "fuel_transactions", ["shift"], unique=False)
    op.create_index(op.f("ix_fuel_transactions_site_id"), "fuel_transactions", ["site_id"], unique=False)
    op.create_index(op.f("ix_fuel_transactions_stock_direction"), "fuel_transactions", ["stock_direction"], unique=False)
    op.create_index(op.f("ix_fuel_transactions_storage_id"), "fuel_transactions", ["storage_id"], unique=False)
    op.create_index(op.f("ix_fuel_transactions_transaction_at"), "fuel_transactions", ["transaction_at"], unique=False)
    op.create_index(op.f("ix_fuel_transactions_transaction_code"), "fuel_transactions", ["transaction_code"], unique=True)
    op.create_index(op.f("ix_fuel_transactions_transaction_type"), "fuel_transactions", ["transaction_type"], unique=False)
    op.create_index(op.f("ix_fuel_transactions_validation_status"), "fuel_transactions", ["validation_status"], unique=False)
    op.create_index("ix_fuel_tx_mining_date_shift_storage", "fuel_transactions", ["mining_date", "shift", "storage_id"], unique=False)
    op.create_index("ix_fuel_tx_storage_transaction_at", "fuel_transactions", ["storage_id", "transaction_at"], unique=False)
    op.create_index("ix_fuel_tx_type_mining_date", "fuel_transactions", ["transaction_type", "mining_date"], unique=False)

    op.create_table(
        "fuel_issue_details",
        sa.Column("transaction_id", sa.Uuid(), nullable=False),
        sa.Column("equipment_unit_id", sa.Uuid(), nullable=False),
        sa.Column("pit_location_id", sa.Uuid(), nullable=True),
        sa.Column("previous_hour_meter", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column("current_hour_meter", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column("hour_meter_delta", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column("fuel_rate_l_per_hm", sa.Numeric(precision=10, scale=2), nullable=True),
        sa.Column("equipment_operator_name", sa.String(length=120), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["equipment_unit_id"], ["equipment_units.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["pit_location_id"], ["pit_locations.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["transaction_id"], ["fuel_transactions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("transaction_id"),
    )
    op.create_index(op.f("ix_fuel_issue_details_equipment_unit_id"), "fuel_issue_details", ["equipment_unit_id"], unique=False)
    op.create_index(op.f("ix_fuel_issue_details_pit_location_id"), "fuel_issue_details", ["pit_location_id"], unique=False)
    op.create_index("ix_fuel_issue_unit_tx", "fuel_issue_details", ["equipment_unit_id", "transaction_id"], unique=False)

    op.create_table(
        "fuel_receipt_details",
        sa.Column("transaction_id", sa.Uuid(), nullable=False),
        sa.Column("vendor_id", sa.Uuid(), nullable=False),
        sa.Column("purchase_order_number", sa.String(length=60), nullable=True),
        sa.Column("delivery_order_number", sa.String(length=100), nullable=True),
        sa.Column("transport_mode", sa.String(length=30), nullable=False),
        sa.Column("vessel_or_vehicle_number", sa.String(length=80), nullable=True),
        sa.Column("bill_of_lading_liters", sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column("delivery_variance_liters", sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column("observed_density", sa.Numeric(precision=6, scale=4), nullable=True),
        sa.Column("temperature_celsius", sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "transport_mode IN ('BARGE', 'TANKER_TRUCK', 'PIPELINE', 'ISO_TANK')",
            name="ck_fuel_receipt_details_transport_mode",
        ),
        sa.ForeignKeyConstraint(["transaction_id"], ["fuel_transactions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["vendor_id"], ["vendors.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("transaction_id"),
    )
    op.create_index(op.f("ix_fuel_receipt_details_delivery_order_number"), "fuel_receipt_details", ["delivery_order_number"], unique=False)
    op.create_index(op.f("ix_fuel_receipt_details_purchase_order_number"), "fuel_receipt_details", ["purchase_order_number"], unique=False)
    op.create_index(op.f("ix_fuel_receipt_details_vendor_id"), "fuel_receipt_details", ["vendor_id"], unique=False)

    op.create_table(
        "fuel_transfer_details",
        sa.Column("transaction_id", sa.Uuid(), nullable=False),
        sa.Column("transfer_reference_code", sa.String(length=60), nullable=True),
        sa.Column("counterparty_storage_id", sa.Uuid(), nullable=False),
        sa.Column("paired_transaction_id", sa.Uuid(), nullable=True),
        sa.Column("carrier_unit_id", sa.Uuid(), nullable=True),
        sa.Column("transit_loss_liters", sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["carrier_unit_id"], ["equipment_units.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["counterparty_storage_id"], ["fuel_storages.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["paired_transaction_id"], ["fuel_transactions.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["transaction_id"], ["fuel_transactions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("transaction_id"),
    )
    op.create_index(op.f("ix_fuel_transfer_details_counterparty_storage_id"), "fuel_transfer_details", ["counterparty_storage_id"], unique=False)
    op.create_index(op.f("ix_fuel_transfer_details_paired_transaction_id"), "fuel_transfer_details", ["paired_transaction_id"], unique=True)
    op.create_index(op.f("ix_fuel_transfer_details_transfer_reference_code"), "fuel_transfer_details", ["transfer_reference_code"], unique=False)

    op.create_table(
        "transaction_attachments",
        sa.Column("transaction_id", sa.Uuid(), nullable=False),
        sa.Column("attachment_type", sa.String(length=30), nullable=False),
        sa.Column("file_url", sa.String(length=255), nullable=False),
        sa.Column("file_name", sa.String(length=180), nullable=True),
        sa.Column("mime_type", sa.String(length=80), nullable=True),
        sa.Column("file_size_bytes", sa.Integer(), nullable=True),
        sa.Column("uploaded_by_id", sa.Uuid(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "attachment_type IN ('FLOW_METER', 'HOUR_METER', 'EQUIPMENT_UNIT', 'DELIVERY_ORDER', 'TANK_SOUNDING', 'OTHER')",
            name="ck_transaction_attachments_type",
        ),
        sa.ForeignKeyConstraint(["transaction_id"], ["fuel_transactions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["uploaded_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_transaction_attachments_attachment_type"), "transaction_attachments", ["attachment_type"], unique=False)
    op.create_index(op.f("ix_transaction_attachments_transaction_id"), "transaction_attachments", ["transaction_id"], unique=False)

    op.create_table(
        "ai_screening_logs",
        sa.Column("transaction_id", sa.Uuid(), nullable=False),
        sa.Column("flow_meter_attachment_id", sa.Uuid(), nullable=True),
        sa.Column("hour_meter_attachment_id", sa.Uuid(), nullable=True),
        sa.Column("hour_meter_read_status", sa.String(length=30), nullable=False),
        sa.Column("flow_meter_read_status", sa.String(length=30), nullable=False),
        sa.Column("is_hour_meter_match", sa.Boolean(), nullable=False),
        sa.Column("is_flow_meter_match", sa.Boolean(), nullable=False),
        sa.Column("submitted_hour_meter", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column("detected_hour_meter", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column("submitted_flow_meter", sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column("detected_flow_meter", sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column("hour_meter_confidence", sa.Numeric(precision=5, scale=4), nullable=True),
        sa.Column("flow_meter_confidence", sa.Numeric(precision=5, scale=4), nullable=True),
        sa.Column("hour_meter_engine", sa.String(length=60), nullable=True),
        sa.Column("flow_meter_engine", sa.String(length=60), nullable=True),
        sa.Column("latency_ms", sa.Numeric(precision=10, scale=2), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["flow_meter_attachment_id"], ["transaction_attachments.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["hour_meter_attachment_id"], ["transaction_attachments.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["transaction_id"], ["fuel_transactions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_ai_screening_logs_transaction_id"), "ai_screening_logs", ["transaction_id"], unique=False)

    op.create_table(
        "storage_stock_takes",
        sa.Column("storage_id", sa.Uuid(), nullable=False),
        sa.Column("fuel_type_id", sa.Uuid(), nullable=False),
        sa.Column("stock_take_type", sa.String(length=30), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("mining_date", sa.Date(), nullable=False),
        sa.Column("shift", sa.String(length=10), nullable=False),
        sa.Column("opening_quantity_liters", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("system_book_liters", sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column("physical_sounding_liters", sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column("variance_liters", sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column("sounding_mm", sa.Numeric(precision=10, scale=2), nullable=True),
        sa.Column("temperature_celsius", sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("recorded_by_id", sa.Uuid(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("shift IN ('DAY', 'NIGHT')", name="ck_storage_stock_takes_shift"),
        sa.CheckConstraint(
            "stock_take_type IN ('OPENING_CUTOFF', 'SHIFT_SOUNDING', 'PHYSICAL_AUDIT')",
            name="ck_storage_stock_takes_type",
        ),
        sa.CheckConstraint("opening_quantity_liters >= 0", name="ck_storage_stock_takes_opening_nonneg"),
        sa.ForeignKeyConstraint(["fuel_type_id"], ["fuel_types.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["recorded_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["storage_id"], ["fuel_storages.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "storage_id", "mining_date", "shift", "stock_take_type", name="uq_stock_take_storage_date_shift_type"
        ),
    )
    op.create_index(op.f("ix_storage_stock_takes_fuel_type_id"), "storage_stock_takes", ["fuel_type_id"], unique=False)
    op.create_index(op.f("ix_storage_stock_takes_mining_date"), "storage_stock_takes", ["mining_date"], unique=False)
    op.create_index(op.f("ix_storage_stock_takes_recorded_at"), "storage_stock_takes", ["recorded_at"], unique=False)
    op.create_index(op.f("ix_storage_stock_takes_stock_take_type"), "storage_stock_takes", ["stock_take_type"], unique=False)
    op.create_index(op.f("ix_storage_stock_takes_storage_id"), "storage_stock_takes", ["storage_id"], unique=False)

    op.create_table(
        "fuel_stock_ledger",
        sa.Column("storage_id", sa.Uuid(), nullable=False),
        sa.Column("fuel_type_id", sa.Uuid(), nullable=False),
        sa.Column("transaction_id", sa.Uuid(), nullable=True),
        sa.Column("stock_take_id", sa.Uuid(), nullable=True),
        sa.Column("entry_type", sa.String(length=30), nullable=False),
        sa.Column("mining_date", sa.Date(), nullable=False),
        sa.Column("shift", sa.String(length=10), nullable=False),
        sa.Column("movement_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("delta_liters", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("notes", sa.String(length=255), nullable=True),
        sa.Column("created_by_id", sa.Uuid(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "entry_type IN ('OPENING_BALANCE', 'RECEIPT', 'ISSUE', 'TRANSFER_IN', 'TRANSFER_OUT', 'ADJUSTMENT', 'VOID_REVERSAL')",
            name="ck_fuel_stock_ledger_entry_type",
        ),
        sa.CheckConstraint("shift IN ('DAY', 'NIGHT')", name="ck_fuel_stock_ledger_shift"),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["fuel_type_id"], ["fuel_types.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["stock_take_id"], ["storage_stock_takes.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["storage_id"], ["fuel_storages.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["transaction_id"], ["fuel_transactions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_fuel_stock_ledger_entry_type"), "fuel_stock_ledger", ["entry_type"], unique=False)
    op.create_index(op.f("ix_fuel_stock_ledger_fuel_type_id"), "fuel_stock_ledger", ["fuel_type_id"], unique=False)
    op.create_index(op.f("ix_fuel_stock_ledger_mining_date"), "fuel_stock_ledger", ["mining_date"], unique=False)
    op.create_index(op.f("ix_fuel_stock_ledger_movement_at"), "fuel_stock_ledger", ["movement_at"], unique=False)
    op.create_index(op.f("ix_fuel_stock_ledger_stock_take_id"), "fuel_stock_ledger", ["stock_take_id"], unique=False)
    op.create_index(op.f("ix_fuel_stock_ledger_storage_id"), "fuel_stock_ledger", ["storage_id"], unique=False)
    op.create_index(op.f("ix_fuel_stock_ledger_transaction_id"), "fuel_stock_ledger", ["transaction_id"], unique=False)
    op.create_index("ix_stock_ledger_storage_date_at", "fuel_stock_ledger", ["storage_id", "mining_date", "movement_at"], unique=False)


def downgrade() -> None:
    """Downgrade back to initial_fuel_schema (e70f22d82774)."""
    op.drop_table("fuel_stock_ledger")
    op.drop_table("storage_stock_takes")
    op.drop_table("ai_screening_logs")
    op.drop_table("transaction_attachments")
    op.drop_table("fuel_transfer_details")
    op.drop_table("fuel_receipt_details")
    op.drop_table("fuel_issue_details")
    op.drop_table("fuel_transactions")

    op.drop_index(op.f("ix_user_roles_scope_site_id"), table_name="user_roles")
    op.drop_constraint("fk_users_assigned_storage_id", "users", type_="foreignkey")
    op.execute("UPDATE users SET assigned_storage_id = NULL")

    op.drop_table("fuel_storages")
    op.drop_table("equipment_units")
    op.drop_table("equipment_models")
    op.drop_table("pit_locations")
    op.drop_table("vendors")
    op.drop_table("fuel_types")

    op.drop_constraint("ck_filling_activities_transaction_type", "filling_activities", type_="check")
    op.drop_index(op.f("ix_filling_activities_transaction_type"), table_name="filling_activities")
    op.drop_column("filling_activities", "transaction_type")

    # Recreate minimal legacy tables for structural downgrade consistency
    op.create_table(
        "master_storages",
        sa.Column("storage_code", sa.String(length=60), nullable=False),
        sa.Column("display_code", sa.String(length=60), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("storage_type", sa.String(length=40), nullable=False),
        sa.Column("capacity_liters", sa.Float(), nullable=False),
        sa.Column("gas_station", sa.String(length=50), nullable=False),
        sa.Column("tech_id", sa.String(length=60), nullable=True),
        sa.Column("code_sap", sa.String(length=60), nullable=True),
        sa.Column("aliases", sa.String(length=255), nullable=True),
        sa.Column("current_flowmeter_reading", sa.Float(), nullable=False),
        sa.Column("is_main_hub", sa.Boolean(), nullable=False),
        sa.Column("display_order", sa.Integer(), nullable=False),
        sa.Column("site_id", sa.Uuid(), nullable=True),
        sa.Column("parent_storage_id", sa.Uuid(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["parent_storage_id"], ["master_storages.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["site_id"], ["sites.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_foreign_key(
        "users_assigned_storage_id_fkey",
        "users",
        "master_storages",
        ["assigned_storage_id"],
        ["id"],
        ondelete="SET NULL",
    )
