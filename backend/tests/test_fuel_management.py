from datetime import date, datetime, timezone
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from app.db.seed import seed
from app.main import app


@pytest.fixture(scope="module")
def client():
    seed()
    with TestClient(app) as c:
        yield c


def _login(client: TestClient, email: str, password: str = "password123") -> dict[str, str]:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_health_and_auth_rbac(client: TestClient):
    h = client.get("/health")
    assert h.status_code == 200
    assert h.json()["status"] == "ok"

    # Unauthenticated request rejected
    assert client.get("/api/v1/transactions").status_code == 401

    admin_hdr = _login(client, "admin@mining.co.id")
    me = client.get("/api/v1/auth/me", headers=admin_hdr)
    assert me.status_code == 200
    assert "*" in me.json()["permissions"]

    # Fuel operator cannot access reports or delete transactions
    fm_hdr = _login(client, "fuelman1@mining.co.id")
    fm_me = client.get("/api/v1/auth/me", headers=fm_hdr).json()
    assert "fuel:create" in fm_me["permissions"]
    assert "fuel:delete" not in fm_me["permissions"]
    assert client.get("/api/v1/reports/unit_consumption", headers=fm_hdr).status_code == 403


def test_normalized_masters_endpoints(client: TestClient):
    admin_hdr = _login(client, "admin@mining.co.id")

    for path in (
        "/api/v1/masters/sites",
        "/api/v1/masters/pit-locations",
        "/api/v1/masters/fuel-types",
        "/api/v1/masters/vendors",
        "/api/v1/masters/storages",
        "/api/v1/masters/equipment-models",
        "/api/v1/masters/units",
        "/api/v1/masters/stock-takes",
        "/api/v1/masters/activities",
    ):
        res = client.get(path, headers=admin_hdr)
        assert res.status_code == 200, f"GET {path} failed: {res.text}"


def test_fuel_transaction_issue_validate_void_and_ledger(client: TestClient):
    admin_hdr = _login(client, "admin@mining.co.id")

    storages = client.get("/api/v1/masters/storages", headers=admin_hdr).json()["items"]
    units = client.get("/api/v1/masters/units", headers=admin_hdr).json()["items"]
    pit50 = next(s for s in storages if s["storage_code"] == "PIT50L")
    hd01 = next(u for u in units if u["sap_code"] == "HD785-01")

    start_fm = pit50["current_flow_meter"]
    prev_hm = hd01["current_hour_meter"]
    today = date.today()
    ts_night = datetime(today.year, today.month, today.day, 2, 30, tzinfo=timezone.utc)

    # 1. Create ISSUE transaction (Night shift 02:30 -> mining_date is previous day)
    create_res = client.post(
        "/api/v1/transactions",
        headers=admin_hdr,
        json={
            "transaction_type": "ISSUE",
            "activity_code": "OFI",
            "storage_id": pit50["id"],
            "transaction_at": ts_night.isoformat(),
            "quantity_liters": 500.0,
            "flow_meter_start": start_fm,
            "flow_meter_end": start_fm + 500.0,
            "operator_name": "Pytest Operator",
            "issue_detail": {
                "equipment_unit_id": hd01["id"],
                "previous_hour_meter": prev_hm,
                "current_hour_meter": prev_hm + 8.0,
                "equipment_operator_name": "Driver A",
            },
            "attachments": [
                {
                    "attachment_type": "FLOW_METER",
                    "file_url": "/uploads/fuel/flow/pytest_sample.jpg",
                    "file_name": "pytest_sample.jpg",
                }
            ],
        },
    )
    assert create_res.status_code == 201, create_res.text
    trx = create_res.json()
    assert trx["transaction_code"].startswith("ISS-")
    assert trx["stock_direction"] == "OUT"
    assert trx["shift"] == "NIGHT"
    assert trx["validation_status"] == "PENDING"
    assert trx["issue_detail"]["hour_meter_delta"] == 8.0
    assert trx["issue_detail"]["fuel_rate_l_per_hm"] == 62.5
    assert len(trx["attachments"]) == 1

    # 2. Check ledger entry was posted (-500 L)
    ledger_res = client.get(f"/api/v1/transactions/{trx['id']}/ledger", headers=admin_hdr)
    assert ledger_res.status_code == 200
    assert len(ledger_res.json()) == 1
    assert ledger_res.json()[0]["delta_liters"] == -500.0

    # 3. Validate transaction
    val_res = client.post(
        f"/api/v1/transactions/{trx['id']}/validate",
        headers=admin_hdr,
        json={
            "validation_status": "VALIDATED",
            "verified_flow_meter": start_fm + 500.0,
            "verified_hour_meter": prev_hm + 8.0,
            "validator_notes": "Verified by pytest",
        },
    )
    assert val_res.status_code == 200, val_res.text
    assert val_res.json()["validation_status"] == "VALIDATED"

    # 4. Void transaction -> appends compensating +500 L VOID_REVERSAL ledger entry
    void_res = client.post(
        f"/api/v1/transactions/{trx['id']}/void",
        headers=admin_hdr,
        json={"void_reason": "Duplicate entry test reversal"},
    )
    assert void_res.status_code == 200, void_res.text
    assert void_res.json()["lifecycle_status"] == "VOIDED"

    ledger_after_void = client.get(f"/api/v1/transactions/{trx['id']}/ledger", headers=admin_hdr).json()
    assert len(ledger_after_void) == 2
    assert sum(e["delta_liters"] for e in ledger_after_void) == 0.0

    # 5. Export CSV
    csv_res = client.get("/api/v1/transactions/export/csv", headers=admin_hdr)
    assert csv_res.status_code == 200
    assert "Transaction Code" in csv_res.text

    # 6. Cleanup test transaction
    del_res = client.delete(f"/api/v1/transactions/{trx['id']}", headers=admin_hdr)
    assert del_res.status_code == 200


def test_paired_transfer_and_transit_loss(client: TestClient):
    admin_hdr = _login(client, "admin@mining.co.id")
    storages = client.get("/api/v1/masters/storages", headers=admin_hdr).json()["items"]
    jetty = next(s for s in storages if s["storage_code"] == "JETTY")
    pit55 = next(s for s in storages if s["storage_code"] == "PIT55")
    now = datetime.now(timezone.utc)

    tfo = client.post(
        "/api/v1/transactions",
        headers=admin_hdr,
        json={
            "transaction_type": "TRANSFER_OUT",
            "activity_code": "TFO",
            "storage_id": jetty["id"],
            "transaction_at": now.isoformat(),
            "quantity_liters": 5000.0,
            "transfer_detail": {"counterparty_storage_id": pit55["id"]},
        },
    )
    assert tfo.status_code == 201, tfo.text
    tfo_data = tfo.json()

    tfi = client.post(
        "/api/v1/transactions",
        headers=admin_hdr,
        json={
            "transaction_type": "TRANSFER_IN",
            "activity_code": "TFI",
            "storage_id": pit55["id"],
            "transaction_at": now.isoformat(),
            "quantity_liters": 4960.0,
            "transfer_detail": {
                "counterparty_storage_id": jetty["id"],
                "paired_transaction_id": tfo_data["id"],
            },
        },
    )
    assert tfi.status_code == 201, tfi.text
    tfi_data = tfi.json()
    assert tfi_data["transfer_detail"]["paired_transaction_id"] == tfo_data["id"]
    assert tfi_data["transfer_detail"]["transit_loss_liters"] == 40.0

    # Cleanup
    assert client.delete(f"/api/v1/transactions/{tfi_data['id']}", headers=admin_hdr).status_code == 200
    assert client.delete(f"/api/v1/transactions/{tfo_data['id']}", headers=admin_hdr).status_code == 200


def test_kpi_summary_and_all_eight_fuel_reports(client: TestClient):
    admin_hdr = _login(client, "admin@mining.co.id")

    kpi = client.get("/api/v1/kpi/summary", headers=admin_hdr)
    assert kpi.status_code == 200, kpi.text
    body = kpi.json()
    assert body["kpis"]["total_dispensed_liters"] > 0
    assert body["kpis"]["total_received_liters"] > 0
    assert body["kpis"]["current_soh_liters"] > 0
    assert len(body["storages"]) >= 6
    assert len(body["shift_summary"]) == 2
    assert len(body["top_consumers"]) > 0
    assert len(body["suspicious_alerts"]) >= 1

    types_res = client.get("/api/v1/reports/types", headers=admin_hdr)
    assert types_res.status_code == 200
    report_ids = [item["id"] for item in types_res.json()["items"]]
    assert len(report_ids) == 8

    for rid in report_ids:
        rep = client.get(f"/api/v1/reports/{rid}", headers=admin_hdr)
        assert rep.status_code == 200, f"Report {rid} failed: {rep.text}"
        assert "rows" in rep.json()

    rep_csv = client.get("/api/v1/reports/multi_station_fuel_balance/export/csv", headers=admin_hdr)
    assert rep_csv.status_code == 200
    assert "Total Closing Stock" in rep_csv.text


def test_embedded_meter_ai_models_and_live_inference(client: TestClient):
    admin_hdr = _login(client, "admin@mining.co.id")

    st = client.get("/api/v1/meter-ai/status", headers=admin_hdr)
    assert st.status_code == 200
    status_data = st.json()
    assert status_data["models"]["yolo_detector"]["present"] is True
    assert status_data["models"]["flowmeter_sequence"]["present"] is True
    assert status_data["models"]["hm_sequence"]["present"] is True
    assert status_data["ready"] is True

    flow_samples = list(Path(r"D:\newprojects\smj-github\meter-ai\test-images").glob("*.jpg"))
    if flow_samples:
        sample = flow_samples[0]
        with open(sample, "rb") as f:
            res = client.post(
                "/api/v1/meter-ai/read-flowmeter",
                headers=admin_hdr,
                files={"file": (sample.name, f, "image/jpeg")},
            )
        assert res.status_code == 200, res.text
        data = res.json()
        assert data["engine"] == "Meter-AI-Embedded-YOLOv8-CRNN"
        assert data["latency_ms"] > 0

    hm_samples = list(Path(r"D:\newprojects\smj-github\meter-ai\dataset-hm-exca\images").glob("*.jpg"))
    if hm_samples:
        sample = hm_samples[0]
        with open(sample, "rb") as f:
            res = client.post(
                "/api/v1/meter-ai/read-hm",
                headers=admin_hdr,
                files={"file": (sample.name, f, "image/jpeg")},
            )
        assert res.status_code == 200, res.text
        data = res.json()
        assert data["engine"] == "Meter-AI-Embedded-YOLOv8-CRNN"
        assert data["latency_ms"] > 0
