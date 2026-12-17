from datetime import datetime, timedelta

from studyroom import booking, store
from studyroom.models import (
    ACTIVE,
    CANCELLED,
    CHECKED_IN,
    NO_SHOW,
    Student,
)


def test_empty_store(wb_now):
    """TC-WB-26: Καμία κράτηση."""
    assert booking.sweep_no_shows(now=wb_now) == []


def test_default_now(wb_now, make_booking):
    """TC-WB-27: Ελεγχόμενο ρολόι για now=None."""
    from studyroom import dependencies

    class FixedClock:
        def now(self):
            return wb_now

    original = dependencies.clock
    dependencies.clock = FixedClock()

    try:
        b = make_booking(
            wb_now - timedelta(minutes=20)
        )

        assert booking.sweep_no_shows() == [b]
        assert b.status == NO_SHOW
    finally:
        dependencies.clock = original


def test_checked_in_booking(wb_now, make_booking):
    """TC-WB-28: Checked-in μετά την προθεσμία."""
    b = make_booking(
        wb_now - timedelta(minutes=20),
        status=CHECKED_IN,
    )

    assert booking.sweep_no_shows(now=wb_now) == []
    assert b.status == CHECKED_IN


def test_active_before_deadline(wb_now, make_booking):
    """TC-WB-29: Ενεργή πριν από την προθεσμία."""
    b = make_booking(
        wb_now - timedelta(minutes=10)
    )

    assert booking.sweep_no_shows(now=wb_now) == []
    assert b.status == ACTIVE


def test_active_after_deadline(wb_now, make_booking):
    """TC-WB-30: Ενεργή μετά την προθεσμία."""
    b = make_booking(
        wb_now - timedelta(minutes=20)
    )

    assert booking.sweep_no_shows(now=wb_now) == [b]
    assert b.status == NO_SHOW


def test_exact_deadline(wb_now, make_booking):
    """TC-WB-31: Ακριβώς 15 λεπτά."""
    b = make_booking(
        wb_now - timedelta(minutes=15)
    )

    assert booking.sweep_no_shows(now=wb_now) == []
    assert b.status == ACTIVE


def test_one_second_after_deadline(wb_now, make_booking):
    """TC-WB-32: 15 λεπτά και 1 δευτερόλεπτο."""
    b = make_booking(
        wb_now - timedelta(minutes=15, seconds=1)
    )

    assert booking.sweep_no_shows(now=wb_now) == [b]
    assert b.status == NO_SHOW


def test_one_second_before_deadline(wb_now, make_booking):
    """TC-WB-33: 14 λεπτά και 59 δευτερόλεπτα."""
    b = make_booking(
        wb_now - timedelta(minutes=14, seconds=59)
    )

    assert booking.sweep_no_shows(now=wb_now) == []
    assert b.status == ACTIVE


def test_same_student_twice(
    wb_now, make_booking, monkeypatch
):
    """TC-WB-34: Δύο χαμένες, ένα μοναδικό ID."""
    calls = []

    monkeypatch.setattr(
        booking,
        "apply_penalties",
        lambda sid, now: calls.append((sid, now)),
    )

    bookings = [
        make_booking(wb_now - timedelta(hours=h))
        for h in (1, 2)
    ]

    assert booking.sweep_no_shows(now=wb_now) == bookings
    assert all(b.status == NO_SHOW for b in bookings)
    assert calls == [("1001", wb_now)]


def test_two_different_students(
    wb_now, make_booking, monkeypatch
):
    """TC-WB-35: Δύο διαφορετικά IDs."""
    calls = []

    monkeypatch.setattr(
        booking,
        "apply_penalties",
        lambda sid, now: calls.append((sid, now)),
    )

    bookings = [
        make_booking(
            wb_now - timedelta(hours=1),
            student_id=sid,
        )
        for sid in ("1001", "1002")
    ]

    assert booking.sweep_no_shows(now=wb_now) == bookings

    assert len(calls) == 2
    assert set(calls) == {
        ("1001", wb_now),
        ("1002", wb_now),
    }


def test_five_mixed_bookings(wb_now, make_booking):
    """TC-WB-36: Πέντε μικτές κρατήσεις."""
    overdue = make_booking(
        wb_now - timedelta(hours=2)
    )

    recent = make_booking(
        wb_now - timedelta(minutes=5)
    )

    checked = make_booking(
        wb_now - timedelta(hours=3),
        status=CHECKED_IN,
    )

    cancelled = make_booking(
        wb_now - timedelta(hours=4),
        status=CANCELLED,
    )

    future = make_booking(
        wb_now + timedelta(hours=1)
    )

    assert booking.sweep_no_shows(now=wb_now) == [overdue]

    assert overdue.status == NO_SHOW
    assert recent.status == ACTIVE
    assert checked.status == CHECKED_IN
    assert cancelled.status == CANCELLED
    assert future.status == ACTIVE


def test_repeated_sweep(wb_now, make_booking):
    """TC-WB-37: Επαναληπτική εκτέλεση χωρίς νέα λήξη."""
    b = make_booking(
        wb_now - timedelta(hours=1)
    )

    assert booking.sweep_no_shows(now=wb_now) == [b]
    assert booking.sweep_no_shows(now=wb_now) == []
    assert b.status == NO_SHOW


def test_five_unique_students(
    wb_now, make_booking, monkeypatch
):
    """TC-WB-81: Πέντε επαναλήψεις και μοναδικά IDs."""
    calls = []

    # Πρόσθετος συνθετικός φοιτητής.
    store.add_student(
        Student("1005", "Test Student", "1005@example.test")
    )

    monkeypatch.setattr(
        booking,
        "apply_penalties",
        lambda sid, now: calls.append((sid, now)),
    )

    ids = ("1001", "1002", "1003", "1004", "1005")

    for sid in ids:
        make_booking(
            wb_now - timedelta(hours=1),
            student_id=sid,
        )

    result = booking.sweep_no_shows(now=wb_now)

    assert len(result) == 5
    assert all(b.status == NO_SHOW for b in result)
    assert len(calls) == 5
    assert set(calls) == {(sid, wb_now) for sid in ids}
