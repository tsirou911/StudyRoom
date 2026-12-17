import pytest

from datetime import timedelta

from studyroom.models import (
    ACTIVE,
    CANCELLED,
    LATE_CANCEL,
    NO_SHOW,
)
from studyroom.penalties import count_missed


def test_empty_bookings(wb_now):
    """TC-WB-01: Μηδενικές επαναλήψεις."""
    assert count_missed("1001", wb_now) == 0


def test_active_booking(wb_now, make_booking):
    """TC-WB-02: Ενεργή κράτηση δεν προσμετράται."""
    make_booking(
        wb_now - timedelta(days=1),
        status=ACTIVE,
    )

    assert count_missed("1001", wb_now) == 0


def test_old_missed_booking(wb_now, make_booking):
    """TC-WB-03: Χαμένη εκτός παραθύρου."""
    make_booking(
        wb_now - timedelta(days=32),
        status=NO_SHOW,
    )

    assert count_missed("1001", wb_now) == 0


def test_recent_missed_booking(wb_now, make_booking):
    """TC-WB-04: Χαμένη εντός παραθύρου."""
    make_booking(
        wb_now - timedelta(days=20),
        status=NO_SHOW,
    )

    assert count_missed("1001", wb_now) == 1


def test_exact_30_days(wb_now, make_booking):
    """TC-WB-05: Ακριβώς 30 ημέρες."""
    make_booking(
        wb_now - timedelta(days=30),
        status=NO_SHOW,
    )

    assert count_missed("1001", wb_now) == 1

@pytest.mark.xfail(strict=True, reason="INC-08")
def test_older_than_30_days(wb_now, make_booking):
    """TC-WB-06: 30 ημέρες και 1 δευτερόλεπτο."""
    make_booking(
        wb_now - timedelta(days=30, seconds=1),
        status=NO_SHOW,
    )

    assert count_missed("1001", wb_now) == 0


def test_younger_than_30_days(wb_now, make_booking):
    """TC-WB-07: 30 ημέρες μείον 1 δευτερόλεπτο."""
    make_booking(
        wb_now - timedelta(days=30)
        + timedelta(seconds=1),
        status=NO_SHOW,
    )

    assert count_missed("1001", wb_now) == 1


def test_two_missed_bookings(wb_now, make_booking):
    """TC-WB-08: Δύο επαναλήψεις."""
    for days in (1, 2):
        make_booking(
            wb_now - timedelta(days=days),
            status=NO_SHOW,
        )

    assert count_missed("1001", wb_now) == 2


def test_five_missed_bookings(wb_now, make_booking):
    """TC-WB-09: Τυπικό πλήθος επαναλήψεων."""
    for days in range(1, 6):
        make_booking(
            wb_now - timedelta(days=days),
            status=NO_SHOW,
        )

    assert count_missed("1001", wb_now) == 5


def test_mixed_statuses(wb_now, make_booking):
    """TC-WB-10: Μικτές καταστάσεις κρατήσεων."""
    statuses = (NO_SHOW, LATE_CANCEL, CANCELLED)

    for days, status in enumerate(statuses, start=1):
        make_booking(
            wb_now - timedelta(days=days),
            status=status,
        )

    assert count_missed("1001", wb_now) == 2

@pytest.mark.xfail(strict=True, reason="INC-08")
def test_exact_31_days(wb_now, make_booking):
    """TC-WB-92: Ακριβώς 31 ημέρες."""
    make_booking(
        wb_now - timedelta(days=31),
        status=NO_SHOW,
    )

    assert count_missed("1001", wb_now) == 0


def test_older_than_31_days(wb_now, make_booking):
    """TC-WB-93: 31 ημέρες και 1 δευτερόλεπτο."""
    make_booking(
        wb_now - timedelta(days=31, seconds=1),
        status=NO_SHOW,
    )

    assert count_missed("1001", wb_now) == 0

@pytest.mark.xfail(strict=True, reason="INC-08")
def test_younger_than_31_days(wb_now, make_booking):
    """TC-WB-94: 31 ημέρες μείον 1 δευτερόλεπτο."""
    make_booking(
        wb_now - timedelta(days=31)
        + timedelta(seconds=1),
        status=NO_SHOW,
    )

    assert count_missed("1001", wb_now) == 0
