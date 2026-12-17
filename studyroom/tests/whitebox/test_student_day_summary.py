from datetime import datetime, timedelta

import pytest

from studyroom import rules
from studyroom.models import (
    ACTIVE,
    AUTO_CANCELLED,
    CANCELLED,
    CHECKED_IN,
    LATE_CANCEL,
    NO_SHOW,
)
from studyroom.reports import student_day_summary


def assert_summary(student_id, day, used, remaining):
    assert student_day_summary(student_id, day) == {
        "student": student_id,
        "day": day.isoformat(),
        "used": used,
        "remaining": remaining,
    }


def set_exam_period(day, monkeypatch):
    monkeypatch.setattr(
        rules, "EXAM_PERIODS", [(day, day)]
    )


def test_regular_student(wb_day):
    """TC-WB-64: Κανονικό ημερήσιο όριο."""
    assert_summary("1001", wb_day, 0, 2)


def test_exam_period(wb_day, monkeypatch):
    """TC-WB-65: Όριο εξεταστικής."""
    set_exam_period(wb_day, monkeypatch)

    assert_summary("1001", wb_day, 0, 3)


def test_unknown_student(wb_day):
    """TC-WB-66: Χαρακτηρισμός άγνωστου φοιτητή."""
    # Δεν υπάρχει ρητή απαίτηση για άγνωστο ID.
    # Characterization test, όχι έλεγχος συμμόρφωσης.
    assert_summary("9999", wb_day, 0, 2)


def test_accessibility(wb_day):
    """TC-WB-67: Όριο δικαιούχου προσβασιμότητας."""
    assert_summary("1004", wb_day, 0, 3)


def test_cancelled_booking(wb_day, make_booking):
    """TC-WB-68: Ακυρωμένη κράτηση."""
    make_booking(
        datetime(2026, 12, 1, 12),
        status=CANCELLED,
    )

    assert_summary("1001", wb_day, 0, 2)


def test_booking_on_another_day(wb_day, make_booking):
    """TC-WB-69: Κράτηση διαφορετικής ημέρας."""
    make_booking(
        datetime(2026, 12, 2, 12),
        created_at=datetime(2026, 12, 2, 10),
    )

    assert_summary("1001", wb_day, 0, 2)


def test_one_hour(wb_day, make_booking):
    """TC-WB-70: Μία χρησιμοποιημένη ώρα."""
    make_booking(
        datetime(2026, 12, 1, 12),
        created_at=datetime(2026, 12, 1, 10),
    )

    assert_summary("1001", wb_day, 1, 1)

@pytest.mark.xfail(strict=True, reason="INC-10")
def test_created_previous_day(wb_day, make_booking):
    """TC-WB-71: Δημιουργία προηγούμενη ημέρα."""
    make_booking(
        datetime(2026, 12, 1, 12),
        created_at=datetime(2026, 11, 30, 10),
    )

    # ΚΡ3 και ΚΡ16: ημέρα χρήσης, όχι δημιουργίας.
    assert_summary("1001", wb_day, 1, 1)


@pytest.mark.xfail(strict=True, reason="INC-10")
def test_future_booking_created_today(
    wb_day, make_booking
):
    """TC-WB-72: Μελλοντική κράτηση."""
    make_booking(
        datetime(2026, 12, 2, 12),
        created_at=datetime(2026, 12, 1, 10),
    )

    assert_summary("1001", wb_day, 0, 2)


def test_exact_daily_limit(wb_day, make_booking):
    """TC-WB-73: Ακριβώς δύο ώρες."""
    for hour in (12, 13):
        make_booking(
            datetime(2026, 12, 1, hour),
            created_at=datetime(2026, 12, 1, 10),
        )

    assert_summary("1001", wb_day, 2, 0)


def test_above_regular_limit(wb_day, make_booking):
    """TC-WB-74: Συνθετική υπέρβαση ορίου."""
    for hour in (12, 13, 14):
        make_booking(
            datetime(2026, 12, 1, hour),
            created_at=datetime(2026, 12, 1, 10),
        )

    assert_summary("1001", wb_day, 3, 0)


def test_checked_in_booking(wb_day, make_booking):
    """TC-WB-75: Checked-in κράτηση προσμετράται."""
    make_booking(
        datetime(2026, 12, 1, 12),
        status=CHECKED_IN,
        created_at=datetime(2026, 12, 1, 10),
    )

    assert_summary("1001", wb_day, 1, 1)


def test_excluded_statuses(wb_day, make_booking):
    """TC-WB-76: Χαμένες και αυτόματα ακυρωμένες."""
    statuses = (
        LATE_CANCEL,
        NO_SHOW,
        AUTO_CANCELLED,
    )

    for hour, status in enumerate(statuses, start=12):
        make_booking(
            datetime(2026, 12, 1, hour),
            status=status,
            created_at=datetime(2026, 12, 1, 10),
        )

    assert_summary("1001", wb_day, 0, 2)


def test_five_mixed_bookings(wb_day, make_booking):
    """TC-WB-77: Πέντε μικτές κρατήσεις."""
    statuses = (
        ACTIVE,
        CHECKED_IN,
        CANCELLED,
        NO_SHOW,
        LATE_CANCEL,
    )

    for hour, status in enumerate(statuses, start=12):
        make_booking(
            datetime(2026, 12, 1, hour),
            status=status,
            created_at=datetime(2026, 12, 1, 10),
        )

    assert_summary("1001", wb_day, 2, 0)


def test_member_not_booker(wb_day, make_booking):
    """TC-WB-78: Συμμετέχων χωρίς χρέωση ωρών."""
    make_booking(
        datetime(2026, 12, 1, 12),
        student_id="1002",
        members=["1001"],
        created_at=datetime(2026, 12, 1, 10),
    )

    assert_summary("1001", wb_day, 0, 2)
    assert_summary("1002", wb_day, 1, 1)


def test_below_exam_limit(
    wb_day, make_booking, monkeypatch
):
    """TC-WB-89: Δύο από τις τρεις ώρες."""
    set_exam_period(wb_day, monkeypatch)

    make_booking(
        datetime(2026, 12, 1, 12),
        hours=2,
        created_at=datetime(2026, 12, 1, 10),
    )

    assert_summary("1001", wb_day, 2, 1)


def test_exact_exam_limit(
    wb_day, make_booking, monkeypatch
):
    """TC-WB-90: Ακριβώς τρεις ώρες."""
    set_exam_period(wb_day, monkeypatch)

    for hour in (12, 13, 14):
        make_booking(
            datetime(2026, 12, 1, hour),
            created_at=datetime(2026, 12, 1, 10),
        )

    assert_summary("1001", wb_day, 3, 0)


def test_above_exam_limit(
    wb_day, make_booking, monkeypatch
):
    """TC-WB-91: Συνθετική υπέρβαση τριών ωρών."""
    set_exam_period(wb_day, monkeypatch)

    for hour in (12, 13, 14, 15):
        make_booking(
            datetime(2026, 12, 1, hour),
            created_at=datetime(2026, 12, 1, 10),
        )

    assert_summary("1001", wb_day, 4, 0)
