from datetime import datetime, timedelta

import pytest

from studyroom import store
from studyroom.models import (
    ACTIVE,
    AUTO_CANCELLED,
    CANCELLED,
    CHECKED_IN,
    LATE_CANCEL,
    NO_SHOW,
)
from studyroom.reports import weekly_occupancy


ROOM = "Β-1"


def test_no_rooms(wb_week, monkeypatch):
    """TC-WB-38: Μηδέν αίθουσες."""
    monkeypatch.setattr(store, "all_rooms", lambda: [])

    assert weekly_occupancy(wb_week) == {}


def test_one_empty_room(wb_week, monkeypatch):
    """TC-WB-39: Μία αίθουσα χωρίς κρατήσεις."""
    room = store.get_room(ROOM)

    monkeypatch.setattr(
        store, "all_rooms", lambda: [room]
    )

    assert weekly_occupancy(wb_week) == {ROOM: 0.0}


def test_active_two_hours(wb_week, make_booking):
    """TC-WB-40: Ενεργή κράτηση δύο ωρών."""
    make_booking(
        datetime(2026, 12, 1, 12),
        hours=2,
        room_code=ROOM,
    )

    assert weekly_occupancy(wb_week)[ROOM] == 2.6


def test_cancelled_booking(wb_week, make_booking):
    """TC-WB-41: Ακυρωμένη κράτηση δεν προσμετράται."""
    make_booking(
        datetime(2026, 12, 1, 12),
        status=CANCELLED,
        room_code=ROOM,
    )

    assert weekly_occupancy(wb_week)[ROOM] == 0.0

@pytest.mark.xfail(strict=True, reason="INC-11")
def test_cancelled_with_checkin(wb_week, make_booking):
    """TC-WB-42: Συνθετική ασυνεπής κατάσταση."""
    start = datetime(2026, 12, 1, 12)

    # Συνθετική εγγραφή για έλεγχο ανθεκτικότητας.
    make_booking(
        start,
        status=CANCELLED,
        checked_in_at=start,
        room_code=ROOM,
    )

    assert weekly_occupancy(wb_week)[ROOM] == 0.0


def test_two_rooms(
    wb_week, make_booking, monkeypatch
):
    """TC-WB-43: Ανεξάρτητα ποσοστά δύο αιθουσών."""
    rooms = [
        store.get_room("Β-1"),
        store.get_room("Β-2"),
    ]

    monkeypatch.setattr(
        store, "all_rooms", lambda: rooms
    )

    start = datetime(2026, 12, 1, 12)

    make_booking(start, hours=1, room_code="Β-1")
    make_booking(start, hours=2, room_code="Β-2")

    assert weekly_occupancy(wb_week) == {
        "Β-1": 1.3,
        "Β-2": 2.6,
    }


def test_checked_in_booking(wb_week, make_booking):
    """TC-WB-44: Checked-in κράτηση μίας ώρας."""
    make_booking(
        datetime(2026, 12, 1, 12),
        status=CHECKED_IN,
        room_code=ROOM,
    )

    assert weekly_occupancy(wb_week)[ROOM] == 1.3


def test_active_and_checked_in(wb_week, make_booking):
    """TC-WB-45: Δύο επιλέξιμες κρατήσεις."""
    make_booking(
        datetime(2026, 12, 1, 10),
        hours=2,
        status=ACTIVE,
        room_code=ROOM,
    )

    make_booking(
        datetime(2026, 12, 1, 12),
        status=CHECKED_IN,
        room_code=ROOM,
    )

    assert weekly_occupancy(wb_week)[ROOM] == 3.8


def test_excluded_statuses(wb_week, make_booking):
    """TC-WB-46: Όλες οι μη επιλέξιμες καταστάσεις."""
    statuses = (
        CANCELLED,
        LATE_CANCEL,
        NO_SHOW,
        AUTO_CANCELLED,
    )

    for hour, status in enumerate(statuses, start=10):
        make_booking(
            datetime(2026, 12, 1, hour),
            status=status,
            room_code=ROOM,
        )

    assert weekly_occupancy(wb_week)[ROOM] == 0.0


def test_outside_week(wb_week, make_booking):
    """TC-WB-47: Κρατήσεις εκτός εβδομάδας."""
    for start in (
        datetime(2026, 11, 28, 12),
        datetime(2026, 12, 7, 12),
    ):
        make_booking(start, room_code=ROOM)

    assert weekly_occupancy(wb_week)[ROOM] == 0.0


def test_saturday_booking(wb_week, make_booking):
    """TC-WB-48: Κράτηση Σαββάτου."""
    make_booking(
        datetime(2026, 12, 5, 10),
        hours=2,
        room_code=ROOM,
    )

    assert weekly_occupancy(wb_week)[ROOM] == 2.6


def test_full_week(wb_week, make_booking):
    """TC-WB-49: Πλήρης κάλυψη 78 ωρών."""
    # Συνθετικό σύνολο κρατήσεων για πλήρη πληρότητα.
    for offset in range(6):
        day = wb_week + timedelta(days=offset)

        hours = (
            range(10, 18)
            if offset == 5
            else range(8, 22)
        )

        for hour in hours:
            make_booking(
                datetime.combine(
                    day, datetime.min.time()
                ).replace(hour=hour),
                room_code=ROOM,
            )

    assert weekly_occupancy(wb_week)[ROOM] == 100.0


def test_five_rooms(
    wb_week, make_booking, monkeypatch
):
    """TC-WB-50: Πέντε ανεξάρτητες αίθουσες."""
    rooms = store.all_rooms()[:5]

    assert len(rooms) == 5

    monkeypatch.setattr(
        store, "all_rooms", lambda: rooms
    )

    expected = {}

    for index, room in enumerate(rooms):
        for hour in range(8, 8 + index):
            make_booking(
                datetime(2026, 12, 1, hour),
                room_code=room.code,
            )

        expected[room.code] = round(
            100 * index / 78, 1
        )

    assert weekly_occupancy(wb_week) == expected


def test_five_daily_bookings(wb_week, make_booking):
    """TC-WB-82: Πέντε κρατήσεις ίδιας ημέρας."""
    for hour in range(8, 13):
        make_booking(
            datetime(2026, 12, 1, hour),
            room_code=ROOM,
        )

    assert weekly_occupancy(wb_week)[ROOM] == 6.4


def test_full_weekday(wb_week, make_booking):
    """TC-WB-83: Δεκατέσσερις μονόωρες κρατήσεις."""
    for hour in range(8, 22):
        make_booking(
            datetime(2026, 12, 1, hour),
            room_code=ROOM,
        )

    assert weekly_occupancy(wb_week)[ROOM] == 17.9


def test_all_days_closed(wb_week, monkeypatch):
    """TC-WB-095: Synthetic closed-week defensive branch."""
    from studyroom import rules

    # Συνθετικό σενάριο για έλεγχο αμυντικού κώδικα.
    # Δεν αποτελεί κανονικό ωράριο σύμφωνα με τον ΚΡ14.
    monkeypatch.setattr(
        rules,
        "opening_hours",
        lambda day: None,
    )

    result = weekly_occupancy(wb_week)

    assert result
    assert all(value == 0.0 for value in result.values())
