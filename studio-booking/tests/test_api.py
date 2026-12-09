"""HTTP layer: access rights, demo data, the main client and admin flows."""
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.main import create_app

NOW = datetime(2026, 12, 9, 12, 0)


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(str(tmp_path / "t.db"), clock=lambda: NOW))


def login(c, who):
    return {"Authorization": "Bearer " + c.post(f"/api/auth/demo/{who}").json()["token"]}


def test_schedule_is_public_and_seeded(client):
    classes = client.get("/api/schedule").json()
    assert len(classes) > 15
    assert all(0 <= c["booked"] <= c["capacity"] for c in classes)


def test_admin_endpoints_need_admin(client):
    assert client.get("/api/admin/stats").status_code == 401
    assert client.get("/api/admin/stats", headers=login(client, "client")).status_code == 403
    assert client.get("/api/admin/stats", headers=login(client, "admin")).status_code == 200


def test_phone_login_flow(client):
    r = client.post("/api/auth/request-code", json={"phone": "050 111 22 33"}).json()
    assert r["demo_code"]
    bad = client.post("/api/auth/verify", json={"phone": "0501112233", "code": "9999"})
    assert bad.status_code == 401 and "код" in bad.json()["detail"].lower()
    ok = client.post("/api/auth/verify", json={"phone": "0501112233", "code": r["demo_code"]}).json()
    assert ok["user"]["phone"] == "+380501112233"


def test_new_client_cannot_book_without_pass_then_admin_issues_one(client):
    r = client.post("/api/auth/request-code", json={"phone": "0501112233"}).json()
    me = client.post("/api/auth/verify", json={"phone": "0501112233", "code": r["demo_code"]}).json()
    h = {"Authorization": "Bearer " + me["token"]}
    future = [c for c in client.get("/api/schedule").json()
              if c["starts_at"] > (NOW + timedelta(hours=1)).isoformat() and c["booked"] < c["capacity"]]
    target = future[0]["id"]
    no_pass = client.post(f"/api/classes/{target}/book", headers=h)
    assert no_pass.status_code == 402

    admin = login(client, "admin")
    assert client.post(f"/api/admin/clients/{me['user']['id']}/passes", headers=admin,
                       json={"pass_type_id": 2}).status_code == 200
    assert client.post(f"/api/classes/{target}/book", headers=h).status_code == 200
    my = client.get("/api/my", headers=h).json()
    assert [b["class_id"] for b in my["upcoming"]] == [target]
    assert my["passes"][0]["visits_left"] == 3


def test_admin_creates_class_and_conflict_is_reported(client):
    admin = login(client, "admin")
    body = {"direction_id": 1, "coach_id": 1, "hall_id": 1, "starts_at": "2026-12-20T09:00", "capacity": 6}
    assert client.post("/api/admin/classes", headers=admin, json=body).status_code == 200
    clash = client.post("/api/admin/classes", headers=admin, json={**body, "starts_at": "2026-12-20T09:30"})
    assert clash.status_code == 409
    past = client.post("/api/admin/classes", headers=admin, json={**body, "starts_at": "2026-12-01T09:00"})
    assert past.status_code == 400


def test_stats_shape(client):
    st = client.get("/api/admin/stats", headers=login(client, "admin")).json()
    assert 0 <= st["occupancy_pct"] <= 100
    assert st["classes_this_week"] > 0 and st["active_passes"] > 0
    assert st["expiring_soon"], "seed has passes that expire this week"
