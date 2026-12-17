from datetime import date, datetime

from studyroom.models import (
    ACTIVE,
    AUTO_CANCELLED,
    CANCELLED,
    CHECKED_IN,
    LATE_CANCEL,
    NO_SHOW,
)
from studyroom.reports import hourly_grid


ROOM = "Β-1"


def test_sunday():
    """TC-WB-51: Κλειστή βιβλιοθήκη την Κυριακή."""
    assert hourly_grid(
        ROOM, date(2026, 12, 6)
    ) == {}


def test_empty_weekday(wb_day):
    """TC-WB-52: Δεκατέσσερις ελεύθερες ώρες."""
    assert hourly_grid(ROOM, wb_day) == {
        hour: "free" for hour in range(8, 22)
    }


def test_checked_in_one_hour(wb_day, make_booking):
    """TC-WB-53: Μία ώρα used."""
    make_booking(
        datetime(2026, 12, 1, 12),
        status=CHECKED_IN,
        room_code=ROOM,
    )

    expected = {
        hour: "free" for hour in range(8, 22)
    }
    expected[12] = "used"

    assert hourly_grid(ROOM, wb_day) == expected


def test_active_one_hour(wb_day, make_booking):
    """TC-WB-54: Μία ώρα booked."""
    make_booking(
        datetime(2026, 12, 1, 12),
        room_code=ROOM,
    )

    expected = {
        hour: "free" for hour in range(8, 22)
    }
    expected[12] = "booked"

    assert hourly_grid(ROOM, wb_day) == expected


def test_cancelled_booking(wb_day, make_booking):
    """TC-WB-55: Ακυρωμένη κράτηση."""
    make_booking(
        datetime(2026, 12, 1, 12),
        status=CANCELLED,
        room_code=ROOM,
    )

    assert hourly_grid(ROOM, wb_day) == {
        hour: "free" for hour in range(8, 22)
    }


def test_active_two_hours(wb_day, make_booking):
    """TC-WB-56: Δύο ώρες booked."""
    make_booking(
        datetime(2026, 12, 1, 12),
        hours=2,
        room_code=ROOM,
    )

    expected = {
        hour: "free" for hour in range(8, 22)
    }
    expected[12] = "booked"
    expected[13] = "booked"

    assert hourly_grid(ROOM, wb_day) == expected


def test_checked_in_two_hours(wb_day, make_booking):
    """TC-WB-57: Δύο ώρες used."""
    make_booking(
        datetime(2026, 12, 1, 12),
        hours=2,
        status=CHECKED_IN,
        room_code=ROOM,
    )

    expected = {
        hour: "free" for hour in range(8, 22)
    }
    expected[12] = "used"
    expected[13] = "used"

    assert hourly_grid(ROOM, wb_day) == expected


def test_adjacent_bookings(wb_day, make_booking):
    """TC-WB-58: Δύο διαδοχικές κρατήσεις."""
    make_booking(
        datetime(2026, 12, 1, 12),
        status=CHECKED_IN,
        room_code=ROOM,
    )

    make_booking(
        datetime(2026, 12, 1, 13),
        status=ACTIVE,
        room_code=ROOM,
    )

    expected = {
        hour: "free" for hour in range(8, 22)
    }
    expected[12] = "used"
    expected[13] = "booked"

    assert hourly_grid(ROOM, wb_day) == expected


def test_saturday():
    """TC-WB-59: Οκτώ ώρες λειτουργίας."""
    assert hourly_grid(
        ROOM, date(2026, 12, 5)
    ) == {
        hour: "free" for hour in range(10, 18)
    }


def test_missed_and_auto_cancelled(wb_day, make_booking):
    """TC-WB-60: Μη επιλέξιμες καταστάσεις."""
    statuses = (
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

    assert hourly_grid(ROOM, wb_day) == {
        hour: "free" for hour in range(8, 22)
    }


def test_full_day(wb_day, make_booking):
    """TC-WB-61: Πλήρης κάλυψη καθημερινής."""
    # Συνθετικά δεδομένα για έλεγχο του βρόχου.
    for hour in range(8, 22):
        make_booking(
            datetime(2026, 12, 1, hour),
            room_code=ROOM,
        )

    assert hourly_grid(ROOM, wb_day) == {
        hour: "booked" for hour in range(8, 22)
    }


def test_three_hour_synthetic_booking(
    wb_day, make_booking
):
    """TC-WB-62: Συνθετική τρίωρη κράτηση."""
    # Μη έγκυρη διάρκεια κατά ΚΡ2.
    # Έλεγχος του εσωτερικού βρόχου της αναφοράς.
    make_booking(
        datetime(2026, 12, 1, 12),
        hours=3,
        room_code=ROOM,
    )

    expected = {
        hour: "free" for hour in range(8, 22)
    }

    for hour in (12, 13, 14):
        expected[hour] = "booked"

    assert hourly_grid(ROOM, wb_day) == expected


def test_other_room_and_day(wb_day, make_booking):
    """TC-WB-63: Απομόνωση αίθουσας και ημέρας."""
    make_booking(
        datetime(2026, 12, 1, 12),
        room_code="Β-2",
    )

    make_booking(
        datetime(2026, 12, 2, 12),
        room_code=ROOM,
    )

    assert hourly_grid(ROOM, wb_day) == {
        hour: "free" for hour in range(8, 22)
    }


def test_five_mixed_bookings(wb_day, make_booking):
    """TC-WB-84: Πέντε επαναλήψεις εξωτερικού βρόχου."""
    statuses = (
        ACTIVE,
        CHECKED_IN,
        CANCELLED,
        NO_SHOW,
        AUTO_CANCELLED,
    )

    for hour, status in enumerate(statuses, start=10):
        make_booking(
            datetime(2026, 12, 1, hour),
            status=status,
            room_code=ROOM,
        )

    expected = {
        hour: "free" for hour in range(8, 22)
    }

    expected[10] = "booked"
    expected[11] = "used"

    assert hourly_grid(ROOM, wb_day) == expected
