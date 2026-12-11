from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.db.session import Base, SessionLocal, engine
import app.models  # noqa: F401
from app.models.fuel import FuelTransaction
from app.models.master import Department, FillingActivity, FleetUnit, InitialStock, MasterStorage, Site
from app.models.rbac import Permission, Role, RolePermission, User, UserRole
from app.services.fuel_service import derive_shift_and_mining_date


def _get_or_create(db: Session, model, unique_kwargs: dict, defaults: dict | None = None):
    obj = db.scalar(select(model).filter_by(**unique_kwargs))
    if obj:
        return obj, False
    obj = model(**{**unique_kwargs, **(defaults or {})})
    db.add(obj)
    db.flush()
    return obj, True


def seed() -> None:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        # 1. Dynamic Permissions (Zero Hardcoded Roles)
        perm_specs = [
            ("*", "system", "all", "Full unrestricted system access"),
            ("dashboard:view", "dashboard", "view", "View FIMCS KPI Summary & command dashboard"),
            ("fuel:view", "fuel", "view", "View fuel transactions and evidence photos"),
            ("fuel:create", "fuel", "create", "Create fuel transactions (OFI, GRV, TFI, TFO) & upload photos"),
            ("fuel:edit", "fuel", "edit", "Edit fuel transaction details"),
            ("fuel:delete", "fuel", "delete", "Delete fuel transactions"),
            ("fuel:validate", "fuel", "validate", "Validate/approve screening status & meter overrides"),
            ("fuel:report", "fuel", "report", "View and export FIMCS multi-station fuel reports"),
            ("fuel:ai_read", "fuel", "ai_read", "Run YOLOv8 + CRNN AI flowmeter & HM meter OCR"),
            ("master:manage", "master", "manage", "Manage storages, fleet units, initial stocks, and activities"),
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
                "Field Fuelman / Operator",
                "Dispenses fuel to equipment, captures flowmeter/HM photos, and runs AI meter reader",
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
            role, created = _get_or_create(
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

        # 3. Sites & Departments (aligned with Centralized Identity Provider)
        site_klm, _ = _get_or_create(
            db, Site, {"code": "SITE-KLM"}, {"name": "Kalimantan Main Pit", "region": "East Kalimantan"}
        )
        site_sul, _ = _get_or_create(
            db, Site, {"code": "SITE-SUL"}, {"name": "Sulawesi Nickel Site", "region": "Central Sulawesi"}
        )

        dept_ops, _ = _get_or_create(db, Department, {"code": "OPS"}, {"name": "Mining Operations"})
        dept_plant, _ = _get_or_create(db, Department, {"code": "PLANT"}, {"name": "Plant & Heavy Equipment"})
        dept_log, _ = _get_or_create(db, Department, {"code": "LOG"}, {"name": "Fuel & Supply Logistics"})

        # 4. Master Filling Activities
        for code, name, desc in [
            ("OFI", "Operational Fuel Issue", "Direct refueling to heavy equipment & support units"),
            ("GRV", "Goods Receipt Vendor", "Incoming barge / fuel tanker delivery from supplier"),
            ("TFI", "Transfer Fuel In", "Inter-storage fuel transfer received into tank/bowser"),
            ("TFO", "Transfer Fuel Out", "Inter-storage fuel transfer dispatched from hub/tank"),
            ("GENSET", "Powerhouse / Genset Supply", "Dedicated fuel issue for site generator sets"),
        ]:
            _get_or_create(db, FillingActivity, {"code": code}, {"name": name, "description": desc})

        # 5. Master Storages (FIMCS layout: Jetty Main Hub, PIT50, PIT55, Mobile Fuel Trucks)
        storages_spec = [
            ("JETTY", "TK-JETTY-01", "Jetty Bulk Terminal (Camar Laut)", "MAIN_HUB", 500000.0, "GW01", 634000.0, True, 1),
            ("PIT50L", "SKID-PIT50L", "Pit 50 Left Skid Tank", "PIT_TANK", 80000.0, "GW02", 412500.0, False, 2),
            ("PIT50R", "SKID-PIT50R", "Pit 50 Right Skid Tank", "PIT_TANK", 80000.0, "GW02", 389200.0, False, 3),
            ("PIT55", "SKID-PIT55", "Pit 55 Main Skid Tank", "PIT_TANK", 100000.0, "GW03", 521800.0, False, 4),
            ("FT01", "FT-2601", "Mobile Fuel Bowser FT2601 (20 kL)", "MOBILE_BOWSER", 20000.0, "FT01", 198400.0, False, 5),
            ("FT02", "FT-2602", "Mobile Fuel Bowser FT2602 (20 kL)", "MOBILE_BOWSER", 20000.0, "FT02", 174900.0, False, 6),
        ]
        storages_map = {}
        for code, dcode, name, stype, cap, gs, fm, is_hub, order in storages_spec:
            st, _ = _get_or_create(
                db,
                MasterStorage,
                {"storage_code": code},
                {
                    "display_code": dcode,
                    "name": name,
                    "storage_type": stype,
                    "capacity_liters": cap,
                    "gas_station": gs,
                    "current_flowmeter_reading": fm,
                    "is_main_hub": is_hub,
                    "display_order": order,
                    "site_id": site_klm.id,
                },
            )
            storages_map[code] = st

        # 6. Users (compatible with Centralized SSO + standalone demo login)
        users_spec = [
            ("EMP-001", "Budi Santoso (Admin)", "admin@mining.co.id", "ADMIN", dept_ops, storages_map["JETTY"]),
            ("EMP-006", "Hendra Wijaya (Superior)", "superior.ops@mining.co.id", "SUPERVISOR", dept_ops, storages_map["PIT50L"]),
            ("EMP-101", "Rudi Hartono (Fuelman)", "fuelman1@mining.co.id", "FUELMAN", dept_log, storages_map["PIT50L"]),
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

        # 7. Fleet Units (Production & Non-Production)
        units_spec = [
            ("HD785-01", "HD-01", "HD785-7", "DUMP TRUCK", "KOMATSU", "Komatsu HD785-7", "PRODUCTION", 1315.0, 72.0, 1400.0, 18420.0),
            ("HD785-02", "HD-02", "HD785-7", "DUMP TRUCK", "KOMATSU", "Komatsu HD785-7", "PRODUCTION", 1315.0, 72.0, 1400.0, 17950.0),
            ("HD785-03", "HD-03", "HD785-7", "DUMP TRUCK", "KOMATSU", "Komatsu HD785-7", "PRODUCTION", 1315.0, 72.0, 1400.0, 19110.0),
            ("PC1250-01", "EX-01", "PC1250-8", "EXCAVATOR", "KOMATSU", "Komatsu PC1250-8", "PRODUCTION", 1360.0, 95.0, 1500.0, 22480.0),
            ("PC400-01", "EX-02", "PC400-8", "EXCAVATOR", "KOMATSU", "Komatsu PC400-8", "PRODUCTION", 650.0, 42.0, 800.0, 14320.0),
            ("D10T-01", "DZ-01", "D10T", "DOZER", "CATERPILLAR", "CAT D10T", "PRODUCTION", 1200.0, 68.0, 1250.0, 15880.0),
            ("LV-01", "LV-01", "HILUX-4X4", "LIGHT VEHICLE", "TOYOTA", "Toyota Hilux 4x4", "NON_PRODUCTION", 80.0, 6.5, 100.0, 4210.0),
            ("WT-01", "WT-01", "HD465-WT", "WATER TRUCK", "KOMATSU", "Komatsu HD465 WT", "NON_PRODUCTION", 780.0, 46.0, 900.0, 11640.0),
            ("GS-500", "GS-01", "CAT-500KVA", "GENSET", "CATERPILLAR", "CAT C15 500kVA", "NON_PRODUCTION", 1000.0, 58.0, 1100.0, 9450.0),
        ]
        units_map = {}
        for sap, cunit, tid, utype, brand, mname, cat, cap, bud, max_l, lhm in units_spec:
            u, _ = _get_or_create(
                db,
                FleetUnit,
                {"code_sap": sap},
                {
                    "code_unit": cunit,
                    "tech_id": tid,
                    "unit_type": utype,
                    "brand": brand,
                    "model_name": mname,
                    "fleet_category": cat,
                    "tank_capacity_liters": cap,
                    "budget_fuel_rate_l_per_hm": bud,
                    "max_liters_per_interval": max_l,
                    "interval_days": 1,
                    "last_hm": lhm,
                    "kondisi": "RFU",
                    "location": "PIT 50",
                    "site_id": site_klm.id,
                },
            )
            units_map[sap] = u

        # 8. Opening Stock & Physical Stock Take Cutoffs (7 days ago + yesterday physical check)
        today = date.today()
        start_day = today - timedelta(days=6)
        initial_opening = {
            "JETTY": 310000.0,
            "PIT50L": 52000.0,
            "PIT50R": 46000.0,
            "PIT55": 68000.0,
            "FT01": 14500.0,
            "FT02": 12000.0,
        }
        admin_user = users_map["admin@mining.co.id"]
        for scode, qty in initial_opening.items():
            st = storages_map[scode]
            _get_or_create(
                db,
                InitialStock,
                {"storage_id": st.id, "stock_date": start_day, "shift": "DAY"},
                {
                    "stock_time": "06:00",
                    "opening_qty_liters": qty,
                    "physical_stock_liters": qty,
                    "notes": "Opening stock cutoff baseline",
                    "recorded_by_id": admin_user.id,
                },
            )

        # 9. Seed 7 days of realistic FIMCS transactions (idempotent — skip if already seeded)
        existing_count = db.scalar(select(FuelTransaction.id).limit(1))
        if not existing_count:
            fm_cursor = {k: v.current_flowmeter_reading for k, v in storages_map.items()}
            hm_cursor = {k: v.last_hm for k, v in units_map.items()}
            seq = 1

            def add_trx(
                *,
                trx_type: str,
                d: date,
                jam: str,
                st_code: str,
                qty: float,
                unit_sap: str = "",
                hm_inc: float | None = None,
                target_code: str | None = None,
                po: str | None = None,
                vendor: str | None = None,
                do_num: str | None = None,
                fuelman: str = "Rudi Hartono",
                ai_flow_offset: float | None = 0.0,
                ai_hm_offset: float | None = 0.0,
                screening: str = "Validated",
                remark: str | None = None,
            ):
                nonlocal seq
                st = storages_map[st_code]
                tgt = storages_map.get(target_code) if target_code else None
                u = units_map.get(unit_sap) if unit_sap else None
                shift, mdate = derive_shift_and_mining_date(d, jam)

                fm_start = round(fm_cursor[st_code], 2)
                fm_end = round(fm_start + qty, 2)
                fm_cursor[st_code] = fm_end

                last_hm = hm_cursor[unit_sap] if u else None
                cur_hm = round(last_hm + hm_inc, 1) if (u and hm_inc is not None) else None
                if u and cur_hm is not None and cur_hm > hm_cursor[unit_sap]:
                    hm_cursor[unit_sap] = cur_hm
                hm_delta = round(cur_hm - last_hm, 2) if (cur_hm is not None and last_hm is not None) else None
                rate = round(qty / hm_delta, 2) if (hm_delta and hm_delta > 0) else None

                ai_flow = round(fm_end + ai_flow_offset, 2) if ai_flow_offset is not None else None
                ai_hm = round(cur_hm + ai_hm_offset, 1) if (cur_hm is not None and ai_hm_offset is not None) else None
                flow_st = "MATCH" if (ai_flow is not None and abs(ai_flow - fm_end) <= 5) else ("MISMATCH" if ai_flow is not None else "N/A")
                hm_st = "MATCH" if (ai_hm is not None and cur_hm is not None and abs(ai_hm - cur_hm) <= 2) else ("MISMATCH" if ai_hm is not None else "N/A")

                code = f"{trx_type}-{d.strftime('%Y%m%d')}-{seq:04d}"
                seq += 1

                trx = FuelTransaction(
                    transaction_code=code,
                    trx_type=trx_type,
                    filling_activity=trx_type,
                    entry_type="NORMAL",
                    fluid_type="FUEL-DIESEL",
                    trx_date=d,
                    jam_isi=jam,
                    mining_date=mdate,
                    shift=shift,
                    storage_id=st.id,
                    location_code=st.storage_code,
                    gas_station=st.gas_station,
                    pit_location="PIT 50" if "50" in st_code else ("PIT 55" if "55" in st_code else "JETTY"),
                    target_storage_id=tgt.id if tgt else None,
                    target_location_code=tgt.storage_code if tgt else None,
                    unit_id=u.id if u else None,
                    no_unit_sap=u.code_sap if u else (po or ""),
                    tech_id=u.tech_id if u else (vendor or (tgt.storage_code if tgt else "")),
                    fleet_category=u.fleet_category if u else "NON_PRODUCTION",
                    po_number=po,
                    vendor_name=vendor,
                    vendor_delivery_order=do_num,
                    qty_liters=qty,
                    flow_meter_start=fm_start,
                    flow_meter_end=fm_end,
                    last_hm=last_hm,
                    hm_km_unit=cur_hm,
                    hm_delta=hm_delta,
                    fuel_rate_l_per_hm=rate,
                    ai_flow_read=ai_flow,
                    ai_hm_read=ai_hm,
                    ai_flow_confidence=0.97 if ai_flow is not None else None,
                    ai_hm_confidence=0.95 if ai_hm is not None else None,
                    final_flow_value=fm_end if screening == "Validated" else None,
                    final_hm_value=cur_hm if screening == "Validated" else None,
                    flow_status=flow_st,
                    hm_status=hm_st,
                    screening_status=screening,
                    date_screening=datetime.now(timezone.utc) if screening == "Validated" else None,
                    remark_flow=remark,
                    fuelman_name=fuelman,
                    created_by_id=admin_user.id,
                )
                db.add(trx)

            for offset in range(7):
                day = start_day + timedelta(days=offset)
                # Vendor Barge GRV every 3 days at JETTY
                if offset in (0, 3, 6):
                    add_trx(
                        trx_type="GRV",
                        d=day,
                        jam="07:30",
                        st_code="JETTY",
                        qty=85000.0 if offset != 6 else 60000.0,
                        po=f"PO-320001{offset+10}",
                        vendor="PT. AKR Corporindo Tbk" if offset % 2 == 0 else "PT. Pertamina Patra Niaga",
                        do_num=f"DO-BARGE-{day.strftime('%m%d')}",
                        fuelman="Agus Salim",
                    )

                # Daily Transfers from JETTY to PIT tanks & Mobile Fuel Trucks
                add_trx(trx_type="TFO", d=day, jam="08:15", st_code="JETTY", qty=14000.0, target_code="PIT50L", fuelman="Agus Salim")
                add_trx(trx_type="TFI", d=day, jam="08:45", st_code="PIT50L", qty=14000.0, target_code="JETTY", fuelman="Rudi Hartono")
                add_trx(trx_type="TFO", d=day, jam="09:10", st_code="JETTY", qty=12000.0, target_code="PIT55", fuelman="Agus Salim")
                add_trx(trx_type="TFI", d=day, jam="09:40", st_code="PIT55", qty=12000.0, target_code="JETTY", fuelman="Dedi Kurniawan")
                add_trx(trx_type="TFO", d=day, jam="13:00", st_code="PIT50L", qty=6500.0, target_code="FT01", fuelman="Rudi Hartono")
                add_trx(trx_type="TFI", d=day, jam="13:20", st_code="FT01", qty=6500.0, target_code="PIT50L", fuelman="Eko Prasetyo")

                # Day Shift OFI refueling
                add_trx(trx_type="OFI", d=day, jam="09:15", st_code="PIT50L", qty=680.0, unit_sap="HD785-01", hm_inc=9.5, fuelman="Rudi Hartono")
                add_trx(trx_type="OFI", d=day, jam="10:05", st_code="PIT50L", qty=710.0, unit_sap="HD785-02", hm_inc=9.8, fuelman="Rudi Hartono")
                add_trx(trx_type="OFI", d=day, jam="11:20", st_code="PIT55", qty=920.0, unit_sap="PC1250-01", hm_inc=9.6, fuelman="Dedi Kurniawan")
                add_trx(trx_type="OFI", d=day, jam="12:30", st_code="FT01", qty=410.0, unit_sap="PC400-01", hm_inc=9.4, fuelman="Eko Prasetyo")
                add_trx(trx_type="OFI", d=day, jam="14:15", st_code="PIT50R", qty=65.0, unit_sap="LV-01", hm_inc=10.0, fuelman="Rudi Hartono")

                # Night Shift OFI refueling
                add_trx(trx_type="OFI", d=day, jam="20:10", st_code="PIT50L", qty=720.0, unit_sap="HD785-03", hm_inc=10.1, fuelman="Joko Susilo")
                add_trx(trx_type="OFI", d=day, jam="21:30", st_code="PIT55", qty=690.0, unit_sap="D10T-01", hm_inc=9.8, fuelman="Dedi Kurniawan")
                add_trx(trx_type="OFI", d=day, jam="22:45", st_code="FT02", qty=440.0, unit_sap="WT-01", hm_inc=9.5, fuelman="Joko Susilo")
                add_trx(trx_type="OFI", d=day, jam="23:20", st_code="PIT50R", qty=560.0, unit_sap="GS-500", hm_inc=9.6, fuelman="Joko Susilo")

            # Add 3 intentional audit cases on today/yesterday for Anomaly Audit & AI Screening demo
            add_trx(
                trx_type="OFI",
                d=today,
                jam="10:45",
                st_code="PIT50L",
                qty=980.0,
                unit_sap="HD785-01",
                hm_inc=7.5,  # High L/HM rate (130.7 vs 72 budget)
                fuelman="Rudi Hartono",
                ai_flow_offset=45.0,  # Flowmeter AI mismatch
                screening="Mismatch",
                remark="Needs validator review — flowmeter glare suspected",
            )
            add_trx(
                trx_type="OFI",
                d=today,
                jam="11:30",
                st_code="FT01",
                qty=740.0,  # Exceeds PC400-01 tank capacity (650 L)
                unit_sap="PC400-01",
                hm_inc=28.0,  # HM jump > 24h
                fuelman="Eko Prasetyo",
                ai_flow_offset=None,
                ai_hm_offset=None,
                screening="Pending",
                remark="Awaiting AI screening verification",
            )

            # Persist updated flowmeters & last HMs
            for scode, val in fm_cursor.items():
                storages_map[scode].current_flowmeter_reading = round(val, 2)
            for sap, val in hm_cursor.items():
                units_map[sap].last_hm = round(val, 1)

            # Add a physical stock take snapshot yesterday for Daily Reconciliation deviation demo
            _get_or_create(
                db,
                InitialStock,
                {"storage_id": storages_map["JETTY"].id, "stock_date": today - timedelta(days=1), "shift": "NIGHT"},
                {
                    "stock_time": "23:55",
                    "opening_qty_liters": 325000.0,
                    "physical_stock_liters": 324620.0,
                    "notes": "End-of-shift dipping soundings at Camar Laut Jetty",
                    "recorded_by_id": admin_user.id,
                },
            )

        db.commit()
        print("FuelFlow database seeded successfully!")
    finally:
        db.close()


if __name__ == "__main__":
    seed()
