from datetime import timedelta

import pytest

pytestmark = pytest.mark.req("AL1", "FR-14", "FR-15", "FR-22", "ΚΡ11")

from studyroom import notify, penalties, store
from studyroom.models import (
    ACTIVE,
    AUTO_CANCELLED,
    CANCELLED,
    NO_SHOW,
)


def add_missed(make_booking, now, count=3):
    for days in range(1, count + 1):
        make_booking(
            now - timedelta(days=days),
            status=NO_SHOW,
        )


def assert_blocked(now, cancelled_count):
    student = store.get_student("1001")

    assert student.blocked_until == now + timedelta(days=14)
    assert len(notify.SENT) == 1
    assert notify.SENT[0]["To"] == student.email

    cancelled = [
        b for b in store.bookings_for_student("1001")
        if b.status == AUTO_CANCELLED
    ]

    assert len(cancelled) == cancelled_count

    for booking in cancelled:
        assert booking.cancelled_at == now


def test_unknown_student(wb_now):
    """TC-WB-11: Ανύπαρκτος φοιτητής."""
    assert penalties.apply_penalties("9999", wb_now) is False
    assert not notify.SENT


def test_existing_block(wb_now, make_booking):
    """TC-WB-12: Ήδη ενεργός αποκλεισμός."""
    student = store.get_student("1001")
    original = wb_now + timedelta(days=2)
    student.blocked_until = original

    add_missed(make_booking, wb_now)

    assert penalties.apply_penalties("1001", wb_now) is False
    assert student.blocked_until == original
    assert not notify.SENT


def test_expired_block(wb_now, make_booking):
    """TC-WB-13: Ληγμένος αποκλεισμός, δύο χαμένες."""
    student = store.get_student("1001")
    student.blocked_until = wb_now - timedelta(days=1)

    add_missed(make_booking, wb_now, 2)

    assert penalties.apply_penalties("1001", wb_now) is False
    assert not notify.SENT


def test_below_threshold(wb_now, make_booking):
    """TC-WB-14: Δύο χαμένες χωρίς αποκλεισμό."""
    add_missed(make_booking, wb_now, 2)

    assert penalties.apply_penalties("1001", wb_now) is False
    assert store.get_student("1001").blocked_until is None
    assert not notify.SENT


def test_empty_cancellation_loop(wb_now, monkeypatch):
    """TC-WB-15: Συνθετικό μονοπάτι μηδέν επαναλήψεων."""
    monkeypatch.setattr(
        penalties, "count_missed", lambda *_: 3
    )

    assert penalties.apply_penalties("1001", wb_now) is True
    assert_blocked(wb_now, 0)


def test_three_missed(wb_now, make_booking):
    """TC-WB-16: Ακριβώς τρεις χαμένες."""
    add_missed(make_booking, wb_now)

    assert penalties.apply_penalties("1001", wb_now) is True
    assert_blocked(wb_now, 0)


def test_past_active_booking(
    wb_now, make_booking, monkeypatch
):
    """TC-WB-17: Ενεργή κράτηση πριν από το now."""
    monkeypatch.setattr(
        penalties, "count_missed", lambda *_: 3
    )

    booking = make_booking(
        wb_now - timedelta(seconds=1)
    )

    assert penalties.apply_penalties("1001", wb_now) is True
    assert booking.status == ACTIVE
    assert_blocked(wb_now, 0)


def test_booking_at_block_end(
    wb_now, make_booking, monkeypatch
):
    """TC-WB-18: Κράτηση ακριβώς στη λήξη αποκλεισμού."""
    monkeypatch.setattr(
        penalties, "count_missed", lambda *_: 3
    )

    booking = make_booking(
        wb_now + timedelta(days=14)
    )

    assert penalties.apply_penalties("1001", wb_now) is True
    assert booking.status == ACTIVE
    assert_blocked(wb_now, 0)


def test_booking_inside_block(
    wb_now, make_booking, monkeypatch
):
    """TC-WB-19: Αυτόματη ακύρωση εντός αποκλεισμού."""
    monkeypatch.setattr(
        penalties, "count_missed", lambda *_: 3
    )

    booking = make_booking(
        wb_now + timedelta(days=1)
    )

    assert penalties.apply_penalties("1001", wb_now) is True
    assert booking.status == AUTO_CANCELLED
    assert_blocked(wb_now, 1)


def test_block_expires_now(wb_now, make_booking):
    """TC-WB-20: Αποκλεισμός λήγει ακριβώς στο now."""
    student = store.get_student("1001")
    student.blocked_until = wb_now

    add_missed(make_booking, wb_now, 2)

    assert penalties.apply_penalties("1001", wb_now) is False
    assert student.blocked_until == wb_now
    assert not notify.SENT


def test_booking_at_block_start(wb_now, make_booking):
    """TC-WB-21: Κράτηση ακριβώς στην έναρξη αποκλεισμού."""
    add_missed(make_booking, wb_now)
    booking = make_booking(wb_now)

    assert penalties.apply_penalties("1001", wb_now) is True
    assert booking.status == AUTO_CANCELLED
    assert_blocked(wb_now, 1)


def test_booking_before_block_end(wb_now, make_booking):
    """TC-WB-22: Ένα δευτερόλεπτο πριν από τη λήξη."""
    add_missed(make_booking, wb_now)

    booking = make_booking(
        wb_now + timedelta(days=14) - timedelta(seconds=1)
    )

    assert penalties.apply_penalties("1001", wb_now) is True
    assert booking.status == AUTO_CANCELLED
    assert_blocked(wb_now, 1)


def test_booking_after_block_end(wb_now, make_booking):
    """TC-WB-23: Ένα δευτερόλεπτο μετά τη λήξη."""
    add_missed(make_booking, wb_now)

    booking = make_booking(
        wb_now + timedelta(days=14, seconds=1)
    )

    assert penalties.apply_penalties("1001", wb_now) is True
    assert booking.status == ACTIVE
    assert_blocked(wb_now, 0)


def test_two_future_bookings(wb_now, make_booking):
    """TC-WB-24: Δύο αυτόματες ακυρώσεις."""
    add_missed(make_booking, wb_now)

    bookings = [
        make_booking(wb_now + timedelta(days=days))
        for days in (1, 2)
    ]

    assert penalties.apply_penalties("1001", wb_now) is True
    assert all(
        b.status == AUTO_CANCELLED for b in bookings
    )
    assert_blocked(wb_now, 2)


def test_mixed_future_bookings(wb_now, make_booking):
    """TC-WB-25: Πέντε χαμένες και μικτές κρατήσεις."""
    add_missed(make_booking, wb_now, 5)

    inside = make_booking(wb_now + timedelta(days=1))
    outside = make_booking(wb_now + timedelta(days=15))

    cancelled = make_booking(
        wb_now + timedelta(days=2),
        status=CANCELLED,
    )

    other = make_booking(
        wb_now + timedelta(days=3),
        student_id="1002",
    )

    assert penalties.apply_penalties("1001", wb_now) is True

    assert inside.status == AUTO_CANCELLED
    assert outside.status == ACTIVE
    assert cancelled.status == CANCELLED
    assert other.status == ACTIVE

    assert_blocked(wb_now, 1)


def test_inactive_booking_inside_block(
    wb_now, make_booking, monkeypatch
):
    """TC-WB-79: MC/DC της κατάστασης κράτησης."""
    monkeypatch.setattr(
        penalties, "count_missed", lambda *_: 3
    )

    booking = make_booking(
        wb_now + timedelta(days=1),
        status=CANCELLED,
    )

    assert penalties.apply_penalties("1001", wb_now) is True
    assert booking.status == CANCELLED
    assert_blocked(wb_now, 0)


def test_two_loop_iterations(
    wb_now, make_booking, monkeypatch
):
    """TC-WB-80: Ακριβώς δύο επαναλήψεις βρόχου."""
    monkeypatch.setattr(
        penalties, "count_missed", lambda *_: 3
    )

    bookings = [
        make_booking(wb_now + timedelta(days=days))
        for days in (1, 2)
    ]

    assert penalties.apply_penalties("1001", wb_now) is True
    assert all(
        b.status == AUTO_CANCELLED for b in bookings
    )
    assert_blocked(wb_now, 2)


def test_four_missed(wb_now, make_booking):
    """TC-WB-85: Πάνω από το κατώφλι τριών χαμένων."""
    add_missed(make_booking, wb_now, 4)

    assert penalties.apply_penalties("1001", wb_now) is True
    assert_blocked(wb_now, 0)


def test_block_expired_one_second(wb_now, make_booking):
    """TC-WB-86: Λήξη αποκλεισμού πριν από 1s."""
    student = store.get_student("1001")
    student.blocked_until = wb_now - timedelta(seconds=1)

    add_missed(make_booking, wb_now, 2)

    assert penalties.apply_penalties("1001", wb_now) is False
    assert not notify.SENT


def test_block_remaining_one_second(wb_now, make_booking):
    """TC-WB-87: Ενεργός αποκλεισμός για ακόμη 1s."""
    student = store.get_student("1001")
    original = wb_now + timedelta(seconds=1)
    student.blocked_until = original

    add_missed(make_booking, wb_now)

    assert penalties.apply_penalties("1001", wb_now) is False
    assert student.blocked_until == original
    assert not notify.SENT


def test_booking_after_block_start(wb_now, make_booking):
    """TC-WB-88: Κράτηση 1s μετά την έναρξη."""
    add_missed(make_booking, wb_now)

    booking = make_booking(
        wb_now + timedelta(seconds=1)
    )

    assert penalties.apply_penalties("1001", wb_now) is True
    assert booking.status == AUTO_CANCELLED
    assert_blocked(wb_now, 1)
