from datetime import date, datetime, timedelta

import pytest

from studyroom import store, seed, notify
from studyroom.models import ACTIVE, CHECKED_IN, Booking


@pytest.fixture
def wb_now():
    return datetime(2026, 12, 2, 12)


@pytest.fixture
def wb_week():
    return date(2026, 11, 30)


@pytest.fixture
def wb_day():
    return date(2026, 12, 1)


@pytest.fixture(autouse=True, scope="function")
def wb_reset_store():
    store.reset()
    seed.load()

    yield

    store.reset()


@pytest.fixture(autouse=True)
def isolate_notifications(monkeypatch):
    # Αποφυγή πραγματικής αποστολής email.
    monkeypatch.setattr(notify, "SMTP_HOST", "")
    notify.SENT.clear()
    yield
    notify.SENT.clear()


@pytest.fixture
def make_booking():
    def factory(
        start,
        hours=1,
        status=ACTIVE,
        student_id="1001",
        room_code="Β-1",
        created_at=None,
        checked_in_at=None,
        members=None,
    ):
        # Απευθείας κατασκευή ιστορικών δεδομένων
        # για απομόνωση της εξεταζόμενης μονάδας.
        if created_at is None:
            created_at = start - timedelta(hours=2)

        if status == CHECKED_IN and checked_in_at is None:
            checked_in_at = start

        booking = Booking(
            student_id=student_id,
            room_code=room_code,
            start=start,
            hours=hours,
            members=list(members or []),
            created_at=created_at,
            status=status,
            checked_in_at=checked_in_at,
        )

        store.add_booking(booking)
        return booking

    return factory