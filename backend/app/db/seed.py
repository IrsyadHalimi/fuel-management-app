from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.db.session import Base, SessionLocal, engine
import app.models  # noqa: F401
from app.models.fuel import (
    FuelIssueDetail,
    FuelReceiptDetail,
    FuelTransaction,
    FuelTransferDetail,
    StorageStockTake,
)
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
from app.models.rbac import Permission, Role, RolePermission, User, UserRole
from app.services.fuel_service import (
    derive_shift_and_mining_date,
    post_ledger_entry,
    resolve_stock_direction,
    to_decimal,
)


def _get_or_create(db: Session, model, unique_kwargs: dict, defaults: dict | None = None):
    obj = db.scalar(select(model).filter_by(**unique_kwargs))
    if obj:
        return obj, False
    obj = model(**{**unique_kwargs, **(defaults or {})})
    db.add(obj)
    db.flush()
    return obj, True


def _dt(d: date, hhmm: str) -> datetime:
    h, m = (int(x) for x in hhmm.split(":"))
    return datetime(d.year, d.month, d.day, h, m, tzinfo=timezone.utc)


def seed() -> None:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        # 1. Dynamic Permissions
        perm_specs = [
            ("*", "system", "all", "Full unrestricted system access"),
            ("dashboard:view", "dashboard", "view", "View FIMCS KPI Summary & command dashboard"),
            ("fuel:view", "fuel", "view", "View fuel transactions, ledger, and evidence attachments"),
            ("fuel:create", "fuel", "create", "Create fuel transactions (ISSUE, RECEIPT, TRANSFER) & upload attachments"),
            ("fuel:edit", "fuel", "edit", "Edit fuel transaction details"),
            ("fuel:delete", "fuel", "delete", "Void or delete fuel transactions"),
            ("fuel:validate", "fuel", "validate", "Validate/approve screening status & meter overrides"),
            ("fuel:report", "fuel", "report", "View and export FIMCS multi-station fuel reports"),
            ("fuel:ai_read", "fuel", "ai_read", "Run YOLOv8 + CRNN AI flowmeter & HM meter OCR"),
            ("master:manage", "master", "manage", "Manage storages, equipment models/units, vendors, stock takes, and activities"),
            ("rbac:manage", "rbac", "manage", "Manage roles, permission matrix, and operators"),
        ]
        perms_by_code = {}
        for code, mod, act, desc in perm_specs:
            p, created = _get_or_create(
                db, Permission, {"code": code}, {"module": mod, "action": act, "description": desc}
            )
            if not created and p.description != desc:
                p.description = desc
            perms_by_code[code] = p

        # 2. Roles
        role_specs = [
            ("ADMIN", "Fuel Superintendent / Admin", "Full access to FIMCS Fuel Operations, AI & RBAC", True, ["*"]),
            (
                "FUELMAN",
                "Field Fuel Operator",
                "Dispenses fuel to equipment, captures meter photos, and runs AI meter reader",
                True,
                ["dashboard:view", "fuel:view", "fuel:create", "fuel:ai_read"],
            ),
            (
                "FUEL_VALIDATOR",
                "Fuel Control Validator",
                "Screens transactions, resolves AI flowmeter/HM mismatches, and exports FIMCS reports",
                True,
                ["dashboard:view", "fuel:view", "fuel:create", "fuel:edit", "fuel:validate", "fuel:report", "fuel:ai_read"],
            ),
            (
                "SUPERVISOR",
                "Operations / Plant Supervisor",
                "Monitors KPI Summary, fuel rate L/HM efficiency, anomalies, and fuel reports",
                True,
                ["dashboard:view", "fuel:view", "fuel:report", "fuel:ai_read"],
            ),
        ]
        roles_by_code = {}
        for code, name, desc, is_sys, pcodes in role_specs:
            role, _ = _get_or_create(
                db, Role, {"code": code}, {"name": name, "description": desc, "is_system": is_sys}
            )
            roles_by_code[code] = role
            existing_pids = set(
                db.scalars(select(RolePermission.permission_id).where(RolePermission.role_id == role.id)).all()
            )
            for pcode in pcodes:
                pid = perms_by_code[pcode].id
                if pid not in existing_pids:
                    db.add(RolePermission(role_id=role.id, permission_id=pid))

        # 3. Sites, Departments & Pit Locations
        site_klm, _ = _get_or_create(
            db, Site, {"code": "SITE-KLM"}, {"name": "Kalimantan Main Pit", "region": "East Kalimantan"}
        )
        _get_or_create(
            db, Site, {"code": "SITE-SUL"}, {"name": "Sulawesi Nickel Site", "region": "Central Sulawesi"}
        )

        dept_ops, _ = _get_or_create(db, Department, {"code": "OPS"}, {"name": "Mining Operations"})
        _get_or_create(db, Department, {"code": "PLANT"}, {"name": "Plant & Heavy Equipment"})
        dept_log, _ = _get_or_create(db, Department, {"code": "LOG"}, {"name": "Fuel & Supply Logistics"})

        pit_map = {}
        for pcode, pname, atype in [
            ("JETTY", "Camar Laut Jetty Terminal", "JETTY"),
            ("PIT-50", "Mining Pit 50 Production Zone", "PIT"),
            ("PIT-55", "Mining Pit 55 Production Zone", "PIT"),
            ("WORKSHOP", "Central Heavy Equipment Workshop", "WORKSHOP"),
        ]:
            p, _ = _get_or_create(
                db,
                PitLocation,
                {"code": pcode},
                {"site_id": site_klm.id, "name": pname, "area_type": atype},
            )
            pit_map[pcode] = p

        # 4. Fuel Types
        fuel_b35, _ = _get_or_create(
            db,
            FuelType,
            {"code": "HSD-B35"},
            {"name": "High Speed Diesel (B35)", "category": "DIESEL", "standard_density": Decimal("0.8450")},
        )
        _get_or_create(
            db,
            FuelType,
            {"code": "HSD-B40"},
            {"name": "High Speed Diesel (B40)", "category": "DIESEL", "standard_density": Decimal("0.8480")},
        )

        # 5. Approved Vendors
        vendors_map = {}
        for vcode, vname, tax_id in [
            ("VND-AKR", "PT. AKR Corporindo Tbk", "01.308.449.6-054.000"),
            ("VND-PERTAMINA", "PT. Pertamina Patra Niaga", "01.001.608.7-093.000"),
        ]:
            v, _ = _get_or_create(db, Vendor, {"code": vcode}, {"name": vname, "tax_id": tax_id})
            vendors_map[vcode] = v

        # 6. Filling Activities (linked via FK to fuel_transactions)
        activities_map = {}
        for code, name, ttype, desc in [
            ("OFI", "Operational Fuel Issue", "ISSUE", "Direct refueling to heavy equipment & support units"),
            ("GRV", "Goods Receipt Vendor", "RECEIPT", "Incoming barge / fuel tanker delivery from approved supplier"),
            ("TFI", "Transfer Fuel In", "TRANSFER_IN", "Inter-storage fuel transfer received into tank/bowser"),
            ("TFO", "Transfer Fuel Out", "TRANSFER_OUT", "Inter-storage fuel transfer dispatched from hub/tank"),
            ("GENSET", "Powerhouse / Genset Supply", "ISSUE", "Dedicated fuel issue for site generator sets"),
            ("ADJ", "Stock Reconciliation Adjustment", "ADJUSTMENT", "Inventory gain/loss adjustment after physical sounding"),
        ]:
            act, _ = _get_or_create(
                db,
                FillingActivity,
                {"code": code},
                {"name": name, "transaction_type": ttype, "description": desc},
            )
            activities_map[code] = act

        # 7. Fuel Storages (with parent hub hierarchy)
        storages_spec = [
            ("JETTY", "TK-JETTY-01", "Jetty Bulk Terminal (Camar Laut)", "MAIN_HUB", "GW01", "JETTY", None, Decimal("500000.00"), Decimal("75000.00"), Decimal("634000.00"), True, 1),
            ("PIT50L", "SKID-PIT50L", "Pit 50 Left Skid Tank", "PIT_TANK", "GW02", "PIT-50", "JETTY", Decimal("80000.00"), Decimal("15000.00"), Decimal("412500.00"), False, 2),
            ("PIT50R", "SKID-PIT50R", "Pit 50 Right Skid Tank", "PIT_TANK", "GW02", "PIT-50", "JETTY", Decimal("80000.00"), Decimal("15000.00"), Decimal("389200.00"), False, 3),
            ("PIT55", "SKID-PIT55", "Pit 55 Main Skid Tank", "PIT_TANK", "GW03", "PIT-55", "JETTY", Decimal("100000.00"), Decimal("20000.00"), Decimal("521800.00"), False, 4),
            ("FT01", "FT-2601", "Mobile Fuel Bowser FT2601 (20 kL)", "MOBILE_BOWSER", "FT01", "PIT-50", "PIT50L", Decimal("20000.00"), Decimal("3000.00"), Decimal("198400.00"), False, 5),
            ("FT02", "FT-2602", "Mobile Fuel Bowser FT2602 (20 kL)", "MOBILE_BOWSER", "FT02", "PIT-55", "PIT55", Decimal("20000.00"), Decimal("3000.00"), Decimal("174900.00"), False, 6),
        ]
        storages_map = {}
        for code, dcode, name, stype, station, pit_code, parent_code, cap, min_stk, fm, is_hub, order in storages_spec:
            parent_id = storages_map[parent_code].id if parent_code else None
            st, _ = _get_or_create(
                db,
                FuelStorage,
                {"storage_code": code},
                {
                    "site_id": site_klm.id,
                    "pit_location_id": pit_map[pit_code].id,
                    "fuel_type_id": fuel_b35.id,
                    "parent_storage_id": parent_id,
                    "display_code": dcode,
                    "name": name,
                    "storage_type": stype,
                    "station_code": station,
                    "capacity_liters": cap,
                    "minimum_stock_liters": min_stk,
                    "current_flow_meter": fm,
                    "is_main_hub": is_hub,
                    "display_order": order,
                },
            )
            storages_map[code] = st

        # 8. Users
        users_spec = [
            ("EMP-001", "Budi Santoso (Admin)", "admin@mining.co.id", "ADMIN", dept_ops, storages_map["JETTY"]),
            ("EMP-006", "Hendra Wijaya (Supervisor)", "superior.ops@mining.co.id", "SUPERVISOR", dept_ops, storages_map["PIT50L"]),
            ("EMP-101", "Rudi Hartono (Fuel Operator)", "fuelman1@mining.co.id", "FUELMAN", dept_log, storages_map["PIT50L"]),
            ("EMP-102", "Siti Rahma (Validator)", "validator.fuel@mining.co.id", "FUEL_VALIDATOR", dept_log, storages_map["JETTY"]),
        ]
        users_map = {}
        for emp_code, fname, email, rcode, dept, assigned_st in users_spec:
            u, created = _get_or_create(
                db,
                User,
                {"email": email},
                {
                    "employee_code": emp_code,
                    "full_name": fname,
                    "password_hash": hash_password("password123"),
                    "site_id": site_klm.id,
                    "department_id": dept.id,
                    "assigned_storage_id": assigned_st.id,
                    "is_active": True,
                },
            )
            users_map[email] = u
            if created:
                db.add(UserRole(user_id=u.id, role_id=roles_by_code[rcode].id, scope_site_id=site_klm.id))

        # 9. Normalized Equipment Models
        models_spec = [
            ("HD785-7", "KOMATSU", "Komatsu HD785-7", "DUMP_TRUCK", "PRODUCTION", Decimal("1315.00"), Decimal("72.00"), Decimal("1400.00")),
            ("PC1250-8", "KOMATSU", "Komatsu PC1250-8", "EXCAVATOR", "PRODUCTION", Decimal("1360.00"), Decimal("95.00"), Decimal("1500.00")),
            ("PC400-8", "KOMATSU", "Komatsu PC400-8", "EXCAVATOR", "PRODUCTION", Decimal("650.00"), Decimal("42.00"), Decimal("800.00")),
            ("D10T", "CATERPILLAR", "CAT D10T", "DOZER", "PRODUCTION", Decimal("1200.00"), Decimal("68.00"), Decimal("1250.00")),
            ("HILUX-4X4", "TOYOTA", "Toyota Hilux 4x4", "LIGHT_VEHICLE", "NON_PRODUCTION", Decimal("80.00"), Decimal("6.50"), Decimal("100.00")),
            ("HD465-WT", "KOMATSU", "Komatsu HD465 Water Truck", "WATER_TRUCK", "NON_PRODUCTION", Decimal("780.00"), Decimal("46.00"), Decimal("900.00")),
            ("CAT-500KVA", "CATERPILLAR", "CAT C15 500kVA Genset", "GENSET", "NON_PRODUCTION", Decimal("1000.00"), Decimal("58.00"), Decimal("1100.00")),
        ]
        models_map = {}
        for mcode, brand, mname, etype, cat, cap, bud, max_l in models_spec:
            m, _ = _get_or_create(
                db,
                EquipmentModel,
                {"model_code": mcode},
                {
                    "brand": brand,
                    "model_name": mname,
                    "equipment_type": etype,
                    "fleet_category": cat,
                    "tank_capacity_liters": cap,
                    "budget_fuel_rate_l_per_hm": bud,
                    "max_liters_per_interval": max_l,
                    "refuel_interval_days": 1,
                },
            )
            models_map[mcode] = m

        # 10. Equipment Units (normalized FK -> equipment_models)
        units_spec = [
            ("HD785-01", "HD-01", "HD785-7", "PIT-50", Decimal("18420.00")),
            ("HD785-02", "HD-02", "HD785-7", "PIT-50", Decimal("17950.00")),
            ("HD785-03", "HD-03", "HD785-7", "PIT-50", Decimal("19110.00")),
            ("PC1250-01", "EX-01", "PC1250-8", "PIT-55", Decimal("22480.00")),
            ("PC400-01", "EX-02", "PC400-8", "PIT-50", Decimal("14320.00")),
            ("D10T-01", "DZ-01", "D10T", "PIT-55", Decimal("15880.00")),
            ("LV-01", "LV-01", "HILUX-4X4", "PIT-50", Decimal("4210.00")),
            ("WT-01", "WT-01", "HD465-WT", "PIT-55", Decimal("11640.00")),
            ("GS-500", "GS-01", "CAT-500KVA", "WORKSHOP", Decimal("9450.00")),
        ]
        units_map = {}
        for sap, ucode, mcode, pit_code, cur_hm in units_spec:
            u, _ = _get_or_create(
                db,
                EquipmentUnit,
                {"sap_code": sap},
                {
                    "site_id": site_klm.id,
                    "model_id": models_map[mcode].id,
                    "default_pit_location_id": pit_map[pit_code].id,
                    "unit_code": ucode,
                    "technical_id": mcode,
                    "current_hour_meter": cur_hm,
                    "operational_status": "READY",
                },
            )
            units_map[sap] = u

        # 11. Opening Stock Cutoffs (7 days ago)
        today = date.today()
        start_day = today - timedelta(days=6)
        admin_user = users_map["admin@mining.co.id"]
        fuelman_user = users_map["fuelman1@mining.co.id"]
        validator_user = users_map["validator.fuel@mining.co.id"]

        initial_opening = {
            "JETTY": Decimal("310000.00"),
            "PIT50L": Decimal("52000.00"),
            "PIT50R": Decimal("46000.00"),
            "PIT55": Decimal("68000.00"),
            "FT01": Decimal("14500.00"),
            "FT02": Decimal("12000.00"),
        }
        for scode, qty in initial_opening.items():
            st = storages_map[scode]
            _get_or_create(
                db,
                StorageStockTake,
                {
                    "storage_id": st.id,
                    "mining_date": start_day,
                    "shift": "DAY",
                    "stock_take_type": "OPENING_CUTOFF",
                },
                {
                    "fuel_type_id": st.fuel_type_id,
                    "recorded_at": _dt(start_day, "06:00"),
                    "opening_quantity_liters": qty,
                    "system_book_liters": qty,
                    "physical_sounding_liters": qty,
                    "variance_liters": Decimal("0.00"),
                    "notes": "Opening stock cutoff baseline",
                    "recorded_by_id": admin_user.id,
                },
            )

        # 12. Seed 7 days of normalized Fuel Transactions + 1:1 Details + Immutable Ledger
        existing_count = db.scalar(select(FuelTransaction.id).limit(1))
        if not existing_count:
            fm_cursor = {k: float(v.current_flow_meter) for k, v in storages_map.items()}
            hm_cursor = {k: float(v.current_hour_meter) for k, v in units_map.items()}
            seq = 1

            def add_trx(
                *,
                transaction_type: str,
                activity_code: str,
                d: date,
                hhmm: str,
                st_code: str,
                qty: float,
                unit_sap: str | None = None,
                hm_inc: float | None = None,
                counterparty_code: str | None = None,
                paired_tx: FuelTransaction | None = None,
                transfer_ref: str | None = None,
                vendor_code: str | None = None,
                po: str | None = None,
                do_num: str | None = None,
                bol_liters: float | None = None,
                operator_name: str = "Rudi Hartono",
                ai_flow_offset: float | None = 0.0,
                ai_hm_offset: float | None = 0.0,
                validation_status: str = "VALIDATED",
                notes: str | None = None,
            ) -> FuelTransaction:
                nonlocal seq
                st = storages_map[st_code]
                ts = _dt(d, hhmm)
                shift, mdate = derive_shift_and_mining_date(ts)
                direction = resolve_stock_direction(transaction_type)

                fm_start = round(fm_cursor[st_code], 2)
                fm_end = round(fm_start + qty, 2)
                fm_cursor[st_code] = fm_end

                u = units_map.get(unit_sap) if unit_sap else None
                last_hm = hm_cursor[unit_sap] if u else None
                cur_hm = round(last_hm + hm_inc, 1) if (u and hm_inc is not None) else None
                if u and cur_hm is not None and cur_hm > hm_cursor[unit_sap]:
                    hm_cursor[unit_sap] = cur_hm
                hm_delta = round(cur_hm - last_hm, 2) if (cur_hm is not None and last_hm is not None) else None
                rate = round(qty / hm_delta, 2) if (hm_delta and hm_delta > 0) else None

                ai_flow = round(fm_end + ai_flow_offset, 2) if ai_flow_offset is not None else None
                ai_hm = round(cur_hm + ai_hm_offset, 1) if (cur_hm is not None and ai_hm_offset is not None) else None
                flow_st = (
                    "MATCH"
                    if (ai_flow is not None and abs(ai_flow - fm_end) <= 5)
                    else ("MISMATCH" if ai_flow is not None else "NOT_APPLICABLE")
                )
                hm_st = (
                    "MATCH"
                    if (ai_hm is not None and cur_hm is not None and abs(ai_hm - cur_hm) <= 2)
                    else ("MISMATCH" if ai_hm is not None else "NOT_APPLICABLE")
                )

                prefix = {"ISSUE": "ISS", "RECEIPT": "RCV", "TRANSFER_IN": "TFI", "TRANSFER_OUT": "TFO"}.get(
                    transaction_type, "ADJ"
                )
                code = f"{prefix}-{d.strftime('%Y%m%d')}-{seq:04d}"
                seq += 1

                trx = FuelTransaction(
                    transaction_code=code,
                    transaction_type=transaction_type,
                    stock_direction=direction,
                    entry_source="NORMAL",
                    lifecycle_status="POSTED",
                    site_id=st.site_id,
                    storage_id=st.id,
                    fuel_type_id=st.fuel_type_id,
                    activity_id=activities_map[activity_code].id,
                    transaction_at=ts,
                    mining_date=mdate,
                    shift=shift,
                    quantity_liters=to_decimal(qty, 2),
                    flow_meter_start=to_decimal(fm_start, 2),
                    flow_meter_end=to_decimal(fm_end, 2),
                    flow_meter_delta=to_decimal(qty, 2),
                    validation_status=validation_status,
                    flow_meter_match_status=flow_st,
                    hour_meter_match_status=hm_st,
                    ai_flow_meter_reading=to_decimal(ai_flow, 2),
                    ai_hour_meter_reading=to_decimal(ai_hm, 2),
                    ai_flow_meter_confidence=Decimal("0.9700") if ai_flow is not None else None,
                    ai_hour_meter_confidence=Decimal("0.9500") if ai_hm is not None else None,
                    verified_flow_meter=to_decimal(fm_end, 2) if validation_status == "VALIDATED" else None,
                    verified_hour_meter=to_decimal(cur_hm, 2) if (validation_status == "VALIDATED" and cur_hm is not None) else None,
                    validated_by_id=validator_user.id if validation_status == "VALIDATED" else None,
                    validated_at=datetime.now(timezone.utc) if validation_status == "VALIDATED" else None,
                    operator_id=fuelman_user.id if operator_name == "Rudi Hartono" else None,
                    operator_name=operator_name,
                    operator_notes=notes,
                    created_by_id=admin_user.id,
                )
                db.add(trx)
                db.flush()

                if transaction_type == "ISSUE" and u:
                    db.add(
                        FuelIssueDetail(
                            transaction_id=trx.id,
                            equipment_unit_id=u.id,
                            pit_location_id=u.default_pit_location_id,
                            previous_hour_meter=to_decimal(last_hm, 2),
                            current_hour_meter=to_decimal(cur_hm, 2),
                            hour_meter_delta=to_decimal(hm_delta, 2),
                            fuel_rate_l_per_hm=to_decimal(rate, 2),
                        )
                    )
                elif transaction_type == "RECEIPT" and vendor_code:
                    bol = to_decimal(bol_liters if bol_liters is not None else qty, 2)
                    db.add(
                        FuelReceiptDetail(
                            transaction_id=trx.id,
                            vendor_id=vendors_map[vendor_code].id,
                            purchase_order_number=po,
                            delivery_order_number=do_num,
                            transport_mode="BARGE",
                            vessel_or_vehicle_number="SPOB CAMAR 08",
                            bill_of_lading_liters=bol,
                            delivery_variance_liters=to_decimal(qty, 2) - bol,
                            observed_density=Decimal("0.8445"),
                            temperature_celsius=Decimal("29.50"),
                        )
                    )
                elif transaction_type in ("TRANSFER_OUT", "TRANSFER_IN") and counterparty_code:
                    cp = storages_map[counterparty_code]
                    loss = None
                    if transaction_type == "TRANSFER_IN" and paired_tx is not None:
                        loss = to_decimal(float(paired_tx.quantity_liters) - qty, 2)
                    db.add(
                        FuelTransferDetail(
                            transaction_id=trx.id,
                            transfer_reference_code=transfer_ref,
                            counterparty_storage_id=cp.id,
                            paired_transaction_id=paired_tx.id if paired_tx else None,
                            transit_loss_liters=loss,
                        )
                    )

                post_ledger_entry(db, trx, actor_id=admin_user.id)
                return trx

            for offset in range(7):
                day = start_day + timedelta(days=offset)
                # Vendor Barge Receipts at JETTY
                if offset in (0, 3, 6):
                    qty_rcv = 85000.0 if offset != 6 else 60000.0
                    add_trx(
                        transaction_type="RECEIPT",
                        activity_code="GRV",
                        d=day,
                        hhmm="07:30",
                        st_code="JETTY",
                        qty=qty_rcv,
                        vendor_code="VND-AKR" if offset % 2 == 0 else "VND-PERTAMINA",
                        po=f"PO-320001{offset + 10}",
                        do_num=f"DO-BARGE-{day.strftime('%m%d')}",
                        bol_liters=qty_rcv + 120.0,
                        operator_name="Agus Salim",
                    )

                # Daily Paired Transfers (TFO <-> TFI)
                ref1 = f"TRF-{day.strftime('%Y%m%d')}-A"
                tfo1 = add_trx(
                    transaction_type="TRANSFER_OUT",
                    activity_code="TFO",
                    d=day,
                    hhmm="08:15",
                    st_code="JETTY",
                    qty=14000.0,
                    counterparty_code="PIT50L",
                    transfer_ref=ref1,
                    operator_name="Agus Salim",
                )
                add_trx(
                    transaction_type="TRANSFER_IN",
                    activity_code="TFI",
                    d=day,
                    hhmm="08:45",
                    st_code="PIT50L",
                    qty=14000.0,
                    counterparty_code="JETTY",
                    paired_tx=tfo1,
                    transfer_ref=ref1,
                    operator_name="Rudi Hartono",
                )

                ref2 = f"TRF-{day.strftime('%Y%m%d')}-B"
                tfo2 = add_trx(
                    transaction_type="TRANSFER_OUT",
                    activity_code="TFO",
                    d=day,
                    hhmm="09:10",
                    st_code="JETTY",
                    qty=12000.0,
                    counterparty_code="PIT55",
                    transfer_ref=ref2,
                    operator_name="Agus Salim",
                )
                add_trx(
                    transaction_type="TRANSFER_IN",
                    activity_code="TFI",
                    d=day,
                    hhmm="09:40",
                    st_code="PIT55",
                    qty=12000.0,
                    counterparty_code="JETTY",
                    paired_tx=tfo2,
                    transfer_ref=ref2,
                    operator_name="Dedi Kurniawan",
                )

                ref3 = f"TRF-{day.strftime('%Y%m%d')}-C"
                tfo3 = add_trx(
                    transaction_type="TRANSFER_OUT",
                    activity_code="TFO",
                    d=day,
                    hhmm="13:00",
                    st_code="PIT50L",
                    qty=6500.0,
                    counterparty_code="FT01",
                    transfer_ref=ref3,
                    operator_name="Rudi Hartono",
                )
                add_trx(
                    transaction_type="TRANSFER_IN",
                    activity_code="TFI",
                    d=day,
                    hhmm="13:20",
                    st_code="FT01",
                    qty=6500.0,
                    counterparty_code="PIT50L",
                    paired_tx=tfo3,
                    transfer_ref=ref3,
                    operator_name="Eko Prasetyo",
                )

                # Day Shift Equipment Issues
                add_trx(transaction_type="ISSUE", activity_code="OFI", d=day, hhmm="09:15", st_code="PIT50L", qty=680.0, unit_sap="HD785-01", hm_inc=9.5, operator_name="Rudi Hartono")
                add_trx(transaction_type="ISSUE", activity_code="OFI", d=day, hhmm="10:05", st_code="PIT50L", qty=710.0, unit_sap="HD785-02", hm_inc=9.8, operator_name="Rudi Hartono")
                add_trx(transaction_type="ISSUE", activity_code="OFI", d=day, hhmm="11:20", st_code="PIT55", qty=920.0, unit_sap="PC1250-01", hm_inc=9.6, operator_name="Dedi Kurniawan")
                add_trx(transaction_type="ISSUE", activity_code="OFI", d=day, hhmm="12:30", st_code="FT01", qty=410.0, unit_sap="PC400-01", hm_inc=9.4, operator_name="Eko Prasetyo")
                add_trx(transaction_type="ISSUE", activity_code="OFI", d=day, hhmm="14:15", st_code="PIT50R", qty=65.0, unit_sap="LV-01", hm_inc=10.0, operator_name="Rudi Hartono")

                # Night Shift Equipment Issues
                add_trx(transaction_type="ISSUE", activity_code="OFI", d=day, hhmm="20:10", st_code="PIT50L", qty=720.0, unit_sap="HD785-03", hm_inc=10.1, operator_name="Joko Susilo")
                add_trx(transaction_type="ISSUE", activity_code="OFI", d=day, hhmm="21:30", st_code="PIT55", qty=690.0, unit_sap="D10T-01", hm_inc=9.8, operator_name="Dedi Kurniawan")
                add_trx(transaction_type="ISSUE", activity_code="OFI", d=day, hhmm="22:45", st_code="FT02", qty=440.0, unit_sap="WT-01", hm_inc=9.5, operator_name="Joko Susilo")
                add_trx(transaction_type="ISSUE", activity_code="GENSET", d=day, hhmm="23:20", st_code="PIT50R", qty=560.0, unit_sap="GS-500", hm_inc=9.6, operator_name="Joko Susilo")

            # Intentional anomaly cases for Audit & AI Screening demo
            add_trx(
                transaction_type="ISSUE",
                activity_code="OFI",
                d=today,
                hhmm="10:45",
                st_code="PIT50L",
                qty=980.0,
                unit_sap="HD785-01",
                hm_inc=7.5,  # High L/HM rate (130.7 vs 72 budget)
                operator_name="Rudi Hartono",
                ai_flow_offset=45.0,  # Flowmeter AI mismatch
                validation_status="MISMATCH",
                notes="Needs validator review — flowmeter glare suspected",
            )
            add_trx(
                transaction_type="ISSUE",
                activity_code="OFI",
                d=today,
                hhmm="11:30",
                st_code="FT01",
                qty=740.0,  # Exceeds PC400-01 tank capacity (650 L)
                unit_sap="PC400-01",
                hm_inc=28.0,  # HM jump > 24h
                operator_name="Eko Prasetyo",
                ai_flow_offset=None,
                ai_hm_offset=None,
                validation_status="PENDING",
                notes="Awaiting AI screening verification",
            )

            # Persist updated flowmeters & unit hour meters
            for scode, val in fm_cursor.items():
                storages_map[scode].current_flow_meter = to_decimal(val, 2)
            for sap, val in hm_cursor.items():
                units_map[sap].current_hour_meter = to_decimal(val, 2)

            # Physical sounding snapshot yesterday for Daily Reconciliation deviation demo
            yesterday = today - timedelta(days=1)
            jetty = storages_map["JETTY"]
            _get_or_create(
                db,
                StorageStockTake,
                {
                    "storage_id": jetty.id,
                    "mining_date": yesterday,
                    "shift": "NIGHT",
                    "stock_take_type": "SHIFT_SOUNDING",
                },
                {
                    "fuel_type_id": jetty.fuel_type_id,
                    "recorded_at": _dt(yesterday, "23:55"),
                    "opening_quantity_liters": Decimal("325000.00"),
                    "system_book_liters": Decimal("325000.00"),
                    "physical_sounding_liters": Decimal("324620.00"),
                    "variance_liters": Decimal("-380.00"),
                    "sounding_mm": Decimal("4120.00"),
                    "temperature_celsius": Decimal("28.40"),
                    "notes": "End-of-shift dipping sounding at Camar Laut Jetty",
                    "recorded_by_id": admin_user.id,
                },
            )

        db.commit()
        print("FuelFlow normalized database seeded successfully!")
    finally:
        db.close()


if __name__ == "__main__":
    seed()
