import csv
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from studyroom import booking, penalties, store
from studyroom.models import ACTIVE, CANCELLED, LATE_CANCEL, NO_SHOW, Booking


@pytest.mark.req("FR-14", "FR-15", "FR-22", "ΚΡ11", "INC-02")
def test_pilot_history_does_not_block_after_two_recent_misses():
    """TC-INC02-01: replay the pilot's imported and current history."""
    now = datetime(2026, 11, 19, 12, 16)
    history = Path(__file__).parent / "data" / "student_1002_history.csv"
    with history.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            # Restore the state immediately before the pilot sweep.
            status = ACTIVE if row["id"] in {"b-51c3", "b-5208"} else row["status"]
            item = Booking(
                "1002", row["room"], datetime.fromisoformat(row["start"]),
                int(row["hours"]), [], datetime.fromisoformat(row["created_at"]),
                id=row["id"], status=status,
                cancelled_at=datetime.fromisoformat(row["cancelled_at"]) if row["cancelled_at"] else None,
                checked_in_at=datetime.fromisoformat(row["checked_in_at"]) if row["checked_in_at"] else None,
            )
            store.add_booking(item)

    booking.sweep_no_shows(now=now)

    assert penalties.count_missed("1002", now) == 2
    assert store.get_student("1002").blocked_until is None
    assert store.get_booking("b-5208").status == ACTIVE


@pytest.mark.req("FR-14", "FR-21", "ΚΡ11", "INC-02")
@pytest.mark.parametrize("age, status, expected", [
    (timedelta(days=30, seconds=1), NO_SHOW, 0),
    (timedelta(days=30), NO_SHOW, 1),
    (timedelta(days=30) - timedelta(seconds=1), LATE_CANCEL, 1),
    (timedelta(days=1), CANCELLED, 0),
    (-timedelta(seconds=1), NO_SHOW, 0),
    (-timedelta(minutes=30), LATE_CANCEL, 1),
])
def test_rolling_window_uses_start_time(age, status, expected):
    """TC-INC02-02: exercise exact boundaries and cancellation states."""
    now = datetime(2026, 11, 19, 12, 16)
    start = now - age
    store.add_booking(Booking("1002", "Α-1", start, 1, [], start - timedelta(days=2), status=status))
    assert penalties.count_missed("1002", now) == expected
