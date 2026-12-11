from datetime import date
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

    # Fuelman cannot access RBAC or delete transactions
    fm_hdr = _login(client, "fuelman1@mining.co.id")
    fm_me = client.get("/api/v1/auth/me", headers=fm_hdr).json()
    assert "fuel:create" in fm_me["permissions"]
    assert "fuel:delete" not in fm_me["permissions"]
    assert client.get("/api/v1/reports/unit_consumption", headers=fm_hdr).status_code == 403


def test_fuel_transaction_lifecycle_and_validation(client: TestClient):
    admin_hdr = _login(client, "admin@mining.co.id")

    storages = client.get("/api/v1/masters/storages", headers=admin_hdr).json()["items"]
    units = client.get("/api/v1/masters/units", headers=admin_hdr).json()["items"]
    pit50 = next(s for s in storages if s["storage_code"] == "PIT50L")
    hd01 = next(u for u in units if u["code_sap"] == "HD785-01")

    start_fm = pit50["current_flowmeter_reading"]
    prev_hm = hd01["last_hm"]

    # 1. Create OFI transaction (Night shift before 06:00 -> mining_date is previous day)
    create_res = client.post(
        "/api/v1/transactions",
        headers=admin_hdr,
        json={
            "trx_type": "OFI",
            "filling_activity": "OFI",
            "trx_date": date.today().isoformat(),
            "jam_isi": "02:30",
            "storage_id": pit50["id"],
            "unit_id": hd01["id"],
            "qty_liters": 500.0,
            "flow_meter_start": start_fm,
            "flow_meter_end": start_fm + 500.0,
            "last_hm": prev_hm,
            "hm_km_unit": prev_hm + 8.0,
            "fuelman_name": "Pytest Operator",
        },
    )
    assert create_res.status_code == 201, create_res.text
    trx = create_res.json()
    assert trx["transaction_code"].startswith("OFI-")
    assert trx["shift"] == "NIGHT"
    assert trx["hm_delta"] == 8.0
    assert trx["fuel_rate_l_per_hm"] == 62.5
    assert trx["screening_status"] == "Pending"

    # 2. Validate screening status
    val_res = client.post(
        f"/api/v1/transactions/{trx['id']}/validate",
        headers=admin_hdr,
        json={
            "screening_status": "Validated",
            "final_flow_value": start_fm + 500.0,
            "final_hm_value": prev_hm + 8.0,
            "remarks_validator": "Verified by pytest",
        },
    )
    assert val_res.status_code == 200
    assert val_res.json()["screening_status"] == "Validated"

    # 3. Export CSV
    csv_res = client.get("/api/v1/transactions/export/csv", headers=admin_hdr)
    assert csv_res.status_code == 200
    assert "Transaction Code" in csv_res.text

    # 4. Cleanup test transaction
    del_res = client.delete(f"/api/v1/transactions/{trx['id']}", headers=admin_hdr)
    assert del_res.status_code == 200


def test_kpi_summary_and_all_eight_fuel_reports(client: TestClient):
    admin_hdr = _login(client, "admin@mining.co.id")

    # KPI Summary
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

    # All 8 Fuel Reports
    types_res = client.get("/api/v1/reports/types", headers=admin_hdr)
    assert types_res.status_code == 200
    report_ids = [item["id"] for item in types_res.json()["items"]]
    assert len(report_ids) == 8

    for rid in report_ids:
        rep = client.get(f"/api/v1/reports/{rid}", headers=admin_hdr)
        assert rep.status_code == 200, f"Report {rid} failed: {rep.text}"
        assert "rows" in rep.json()

    # Balance CSV export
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

    # Test real YOLOv8 + TotalizerCRNN inference on a sample flowmeter image if present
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

    # Test real YOLOv8 + HourMeterCRNN inference on a sample HM image if present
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
