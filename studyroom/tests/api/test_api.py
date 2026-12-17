from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from studyroom import api, booking, dependencies, store, waitlist

NOW = datetime(2026, 11, 3, 10)
AUTH = {"Authorization": "Bearer uid:1001"}


@pytest.fixture
def client():
    api.app.dependency_overrides[api.get_now] = lambda: NOW
    dependencies.identity_provider.users.update({
        "uid:1001": store.get_student("1001"),
        "uid:1002": store.get_student("1002"),
    })
    with TestClient(api.app) as test_client:
        yield test_client
    api.app.dependency_overrides.clear()


def req(start="2026-11-03T12:00:00", **kwargs):
    return {"room": "Α-1", "start": start, **kwargs}


@pytest.mark.smoke
@pytest.mark.req("API1", "ΚΡ1", "ΚΡ4", "ΑΛ2")
def test_TC_IT_01_create_booking(client):
    response = client.post("/bookings", json=req(), headers=AUTH)
    assert response.status_code == 201
    assert response.json()["id"].startswith("BK-")
    assert {k: response.json()[k] for k in ("room", "start", "hours", "status")} == {
        "room": "Α-1", "start": "2026-11-03T12:00:00", "hours": 1, "status": "active"
    }
    assert client.post("/bookings", json=req(), headers=AUTH).status_code == 409
    assert len(store.all_bookings()) == 1


@pytest.mark.smoke
@pytest.mark.req("API2", "ΚΡ1")
def test_TC_IT_02_list_bookings(client):
    created = client.post("/bookings", json=req(), headers=AUTH).json()
    response = client.get("/bookings", headers=AUTH)
    assert response.status_code == 200 and [item["id"] for item in response.json()] == [created["id"]]


@pytest.mark.req("API3", "ΚΡ8")
def test_TC_IT_03_cancel_and_repeat(client):
    item = client.post("/bookings", json=req(), headers=AUTH).json()
    response = client.delete(f"/bookings/{item['id']}", headers=AUTH)
    assert response.status_code == 200 and response.json() == {"id": item["id"], "status": "cancelled"}
    assert client.delete(f"/bookings/{item['id']}", headers=AUTH).status_code == 409


@pytest.mark.req("API4", "ΚΡ9")
def test_TC_IT_04_checkin(client):
    item = client.post("/bookings", json=req(), headers=AUTH).json()
    api.app.dependency_overrides[api.get_now] = lambda: datetime(2026, 11, 3, 12)
    response = client.post(f"/bookings/{item['id']}/checkin", headers=AUTH)
    assert response.status_code == 200 and response.json() == {"id": item["id"], "status": "checked_in"}
    assert client.post(f"/bookings/{item['id']}/checkin", headers=AUTH).status_code == 409


@pytest.mark.req("API4", "ΚΡ9")
def test_TC_IT_04b_early_checkin_rejected_without_state_change(client):
    item = client.post("/bookings", json=req(), headers=AUTH).json()
    booking = store.get_booking(item["id"])
    before = (booking.status, booking.checked_in_at)
    response = client.post(f"/bookings/{item['id']}/checkin", headers=AUTH)
    assert response.status_code == 409
    assert (booking.status, booking.checked_in_at) == before


@pytest.mark.req("API5", "ΚΡ17", "ΚΡ20")
def test_TC_IT_05_waitlist_join_leave_repeat(client):
    booking.create_booking("1001", "Α-1", datetime(2026, 11, 3, 12), now=NOW)
    body = {"room": "Α-1", "start": "2026-11-03T12:00:00"}
    other = {"Authorization": "Bearer uid:1002"}
    joined = client.post("/waitlist", json=body, headers=other)
    assert joined.status_code == 201 and joined.json()["status"] == "waiting"
    assert client.post("/waitlist", json=body, headers=other).status_code == 409
    entry_id = joined.json()["id"]
    assert client.delete(f"/waitlist/{entry_id}", headers=other).json() == {"id": entry_id, "status": "left"}
    assert client.delete(f"/waitlist/{entry_id}", headers=other).status_code == 409


@pytest.mark.req("API5", "ΚΡ17")
def test_TC_IT_05b_free_room_rejected_without_mutation(client):
    before = len(waitlist.entries("Α-1", datetime(2026, 11, 3).date()))
    response = client.post("/waitlist", json=req(), headers=AUTH)
    assert response.status_code == 409
    assert len(waitlist.entries("Α-1", datetime(2026, 11, 3).date())) == before


@pytest.mark.parametrize("method,path,kwargs", [
    ("post", "/bookings", {"json": req()}),
    ("get", "/bookings", {}),
    ("delete", "/bookings/BK-99999", {}),
    ("post", "/bookings/BK-99999/checkin", {}),
    ("post", "/waitlist", {"json": req()}),
    ("delete", "/waitlist/WL-99999", {}),
])
@pytest.mark.req("API6")
def test_TC_IT_06_auth_required_no_mutation(client, method, path, kwargs):
    before = (len(store.all_bookings()), len(waitlist.entries("Α-1", datetime(2026, 11, 3).date())))
    assert getattr(client, method)(path, **kwargs).status_code == 401
    assert before == (len(store.all_bookings()), len(waitlist.entries("Α-1", datetime(2026, 11, 3).date())))


@pytest.mark.req("API6")
def test_TC_IT_07_invalid_token_no_mutation(client):
    before = len(store.all_bookings())
    assert client.post("/bookings", json=req(), headers={"Authorization": "Bearer bad"}).status_code == 401
    assert len(store.all_bookings()) == before


@pytest.mark.parametrize("body", [{"room": "Α-1"}, {"room": "Α-1", "start": "bad"},
                                     {"room": "Α-1", "start": "2026-11-03T12:00:00", "hours": 3}])
@pytest.mark.req("API6")
def test_TC_IT_08_invalid_body_422_no_mutation(client, body):
    before = len(store.all_bookings())
    assert client.post("/bookings", json=body, headers=AUTH).status_code == 422
    assert len(store.all_bookings()) == before


@pytest.mark.req("API1", "ΚΡ13")
def test_TC_IT_09_rule_conflict_409_no_mutation(client):
    body = req(start="2026-11-03T09:00:00")
    before = len(store.all_bookings())
    response = client.post("/bookings", json=body, headers=AUTH)
    assert response.status_code == 409 and "detail" in response.json()
    assert len(store.all_bookings()) == before


@pytest.mark.req("API3", "ΚΡ8", "API6")
def test_TC_IT_10_foreign_or_missing_booking_404(client):
    item = client.post("/bookings", json=req(), headers=AUTH).json()
    foreign = client.delete(f"/bookings/{item['id']}", headers={"Authorization": "Bearer uid:1002"})
    missing = client.delete("/bookings/BK-99999", headers=AUTH)
    assert foreign.status_code == missing.status_code == 404
    assert store.get_booking(item["id"]).status == "active"


@pytest.mark.req("API1", "API5", "ΚΡ17", "ΚΡ20")
def test_TC_IT_11_end_to_end_cancel_promotes_waitlist(client):
    body = req(start="2026-11-03T12:00:00")
    owner = client.post("/bookings", json=body, headers=AUTH).json()
    other = {"Authorization": "Bearer uid:1002"}
    queued = client.post("/waitlist", json=body, headers=other).json()
    result = client.delete(f"/bookings/{owner['id']}", headers=AUTH)
    assert result.status_code == 200
    entry = waitlist.entries("Α-1", datetime(2026, 11, 3).date())[0]
    assert entry.id == queued["id"] and entry.status == "booked" and entry.booking_id
    assert store.get_booking(entry.booking_id).student_id == "1002"
