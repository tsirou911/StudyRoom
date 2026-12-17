from datetime import timedelta

import pytest

from studyroom import booking, waitlist, store


def test_join_rejects_free_room(fixed_now):
    """TC-WL-01: 17 — λεύθερη αίθουσα."""

    start = fixed_now + timedelta(hours=2)

    assert store.bookings_for_room(
        "\u0392-1", start.date()
    ) == []

    with pytest.raises(booking.BookingError):
        waitlist.join(
            student_id="1001",
            room_code="\u0392-1",
            start=start,
            hours=1,
            now=fixed_now,
        )

    assert store.bookings_for_room(
        "\u0392-1", start.date()
    ) == []


def test_join_occupied_room(fixed_now, fake_sender):
    """TC-WL-02: 17 — πιτυχής εγγραφή."""

    start = fixed_now + timedelta(hours=2)

    original = booking.create_booking(
        student_id="1002",
        room_code="\u0392-1",
        start=start,
        hours=1,
        now=fixed_now,
    )

    messages_before = len(fake_sender.messages)

    entry = waitlist.join(
        student_id="1001",
        room_code="\u0392-1",
        start=start,
        hours=1,
        members=[],
        now=fixed_now,
    )

    assert entry.id
    assert entry.student_id == "1001"
    assert entry.room_code == "\u0392-1"
    assert entry.start == start
    assert entry.hours == 1
    assert entry.members == []
    assert entry.created_at == fixed_now
    assert entry.status == "waiting"
    assert entry.booking_id is None

    assert waitlist.entries(
        "\u0392-1", start.date()
    ) == [entry]

    assert store.bookings_for_room(
        "\u0392-1", start.date()
    ) == [original]

    assert len(fake_sender.messages) == messages_before
