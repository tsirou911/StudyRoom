from datetime import timedelta

import pytest

from studyroom import booking, waitlist, store


def test_join_rejects_free_room(fixed_now):
    """TC-WL-01: ΚΡ17 — Ελεύθερη αίθουσα."""

    start = fixed_now + timedelta(hours=2)

    assert store.bookings_for_room(
        "Β-1", start.date()
    ) == []

    with pytest.raises(booking.BookingError):
        waitlist.join(
            student_id="1001",
            room_code="Β-1",
            start=start,
            hours=1,
            now=fixed_now,
        )

    assert store.bookings_for_room(
        "Β-1", start.date()
    ) == []