from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from studyroom import api, booking, dependencies, notify, store

NOW = datetime(2026, 11, 3, 10)
BODY = {"room": "Α-1", "start": "2026-11-03T12:00:00"}


class FailingSender:
    def send(self, message):
        raise ConnectionError("SMTP unavailable")


class FailingIdentity:
    def __init__(self, error):
        self.error = error

    def current_user(self, token):
        if self.error:
            raise self.error
        return None


@pytest.fixture
def client():
    api.app.dependency_overrides[api.get_now] = lambda: NOW
    yield TestClient(api.app, raise_server_exceptions=False)
    api.app.dependency_overrides.clear()


@pytest.mark.xfail(strict=True, reason="INC-12: confirmation email failure has no specified rollback or retry policy")
def test_TC_IT_12_confirmation_email_failure_policy(client):
    dependencies.email_sender = FailingSender()
    before = len(store.all_bookings())
    response = client.post("/bookings", json=BODY, headers={"Authorization": "Bearer student-token"})
    assert response.status_code != 500
    assert len(store.all_bookings()) == before


@pytest.mark.xfail(strict=True, reason="INC-13: block notice failure has no specified delivery/retry policy")
def test_TC_IT_13_block_notice_failure_policy():
    dependencies.email_sender = FailingSender()
    now = datetime(2026, 11, 3, 10)
    for day in (1, 2, 3):
        start = datetime(2026, 11, day, 9)
        item = booking.create_booking("1001", "Α-1", start, now=start - timedelta(hours=1))
        item.status = "no_show"
    from studyroom.penalties import apply_penalties
    with pytest.raises(ConnectionError):
        apply_penalties("1001", now)
    assert store.get_student("1001").blocked_until is None


@pytest.mark.parametrize("error,expected", [(None, 401), (ConnectionError("offline"), 503), (TimeoutError("late"), 504)])
@pytest.mark.req("API6", "ΑΑ3")
def test_TC_IT_14_identity_401_503_timeout_no_mutation(client, error, expected):
    dependencies.identity_provider = FailingIdentity(error)
    before = len(store.all_bookings())
    response = client.post("/bookings", json=BODY, headers={"Authorization": "Bearer any"})
    assert response.status_code == expected
    assert len(store.all_bookings()) == before
