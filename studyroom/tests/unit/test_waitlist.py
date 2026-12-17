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


@pytest.mark.parametrize(
    "case",
    [
        "blocked",
        "daily_limit",
        "overlap",
        "capacity",
        "unknown_student",
    ],
)
def test_join_rejects_ineligible_student(
    fixed_now, fake_sender, case
):
    """TC-WL-03: KR17 - Other booking rules."""

    room_code = "\u0392-1"
    other_room = "\u0392-2"
    start = fixed_now + timedelta(hours=4)

    original = booking.create_booking(
        "1002",
        room_code,
        start,
        now=fixed_now,
    )

    student_id = "1001"
    members = []

    if case == "blocked":
        store.get_student(student_id).blocked_until = (
            fixed_now + timedelta(days=7)
        )

    elif case == "daily_limit":
        booking.create_booking(
            student_id,
            other_room,
            fixed_now + timedelta(hours=1),
            hours=2,
            now=fixed_now,
        )

    elif case == "overlap":
        booking.create_booking(
            student_id,
            other_room,
            start,
            now=fixed_now,
        )

    elif case == "capacity":
        members = ["1002", "1003", "1004", "9001"]

    elif case == "unknown_student":
        student_id = "999999"

    messages_before = len(fake_sender.messages)

    with pytest.raises(booking.BookingError):
        waitlist.join(
            student_id,
            room_code,
            start,
            members=members,
            now=fixed_now,
        )

    assert waitlist.entries(
        room_code, start.date()
    ) == []

    assert store.bookings_for_room(
        room_code, start.date()
    ) == [original]

    assert len(fake_sender.messages) == messages_before


def test_join_rejects_duplicate_entry(fixed_now, fake_sender):
    """TC-WL-04: KR17 - Duplicate waiting entry."""

    room_code = "\u0392-1"
    start = fixed_now + timedelta(hours=2)

    booking.create_booking(
        "1002", room_code, start, now=fixed_now
    )

    first = waitlist.join(
        "1001", room_code, start, now=fixed_now
    )

    messages_before = len(fake_sender.messages)

    with pytest.raises(booking.BookingError):
        waitlist.join(
            "1001", room_code, start, now=fixed_now
        )

    assert waitlist.entries(
        room_code, start.date()
    ) == [first]

    assert first.status == "waiting"
    assert len(fake_sender.messages) == messages_before


def test_join_accepts_different_students(fixed_now):
    """TC-WL-05: KR17 - Different waiting students."""

    room_code = "\u0392-1"
    start = fixed_now + timedelta(hours=2)

    booking.create_booking(
        "1002", room_code, start, now=fixed_now
    )

    first = waitlist.join(
        "1001", room_code, start, now=fixed_now
    )

    second = waitlist.join(
        "1003", room_code, start, now=fixed_now
    )

    assert first.id != second.id
    assert first.status == "waiting"
    assert second.status == "waiting"

    assert waitlist.entries(
        room_code, start.date()
    ) == [first, second]


@pytest.mark.parametrize("existing", [0, 1, 2, 3])
def test_join_waiting_limit(fixed_now, fake_sender, existing):
    """TC-WL-06: KR17 - Maximum three waiting entries."""

    slots = [
        ("1002", "\u0392-1", fixed_now + timedelta(hours=2)),
        ("1002", "\u0392-1", fixed_now + timedelta(hours=3)),
        ("1003", "\u0392-2", fixed_now + timedelta(hours=4)),
        ("1003", "\u0392-2", fixed_now + timedelta(hours=5)),
    ]

    for owner, room_code, start in slots:
        booking.create_booking(
            owner, room_code, start, now=fixed_now
        )

    previous = []

    for _, room_code, start in slots[:existing]:
        entry = waitlist.join(
            "1001", room_code, start, now=fixed_now
        )
        previous.append(entry)

    _, room_code, start = slots[existing]

    messages_before = len(fake_sender.messages)

    if existing == 3:
        with pytest.raises(booking.BookingError):
            waitlist.join(
                "1001", room_code, start, now=fixed_now
            )
    else:
        entry = waitlist.join(
            "1001", room_code, start, now=fixed_now
        )
        assert entry.status == "waiting"
        previous.append(entry)

    all_entries = (
        waitlist.entries("\u0392-1", start.date())
        + waitlist.entries("\u0392-2", start.date())
    )

    waiting = [
        entry for entry in all_entries
        if entry.student_id == "1001"
        and entry.status == "waiting"
    ]

    assert waiting == previous
    assert len(fake_sender.messages) == messages_before
    assert store.bookings_for_student("1001") == []


def test_entries_fifo_order(fixed_now):
    """TC-WL-07: KR18 - FIFO regardless of requested slot."""

    room_code = "\u0392-1"

    early = fixed_now + timedelta(hours=2)
    middle = fixed_now + timedelta(hours=4)
    late = fixed_now + timedelta(hours=6)

    booking.create_booking(
        "1002", room_code, early, now=fixed_now
    )
    booking.create_booking(
        "1002", room_code, middle, now=fixed_now
    )
    booking.create_booking(
        "1003", room_code, late, now=fixed_now
    )

    first = waitlist.join(
        "1001", room_code, late, now=fixed_now
    )

    second = waitlist.join(
        "1003", room_code, early,
        now=fixed_now + timedelta(minutes=1)
    )

    third = waitlist.join(
        "1004", room_code, middle,
        now=fixed_now + timedelta(minutes=2)
    )

    assert waitlist.entries(
        room_code, early.date()
    ) == [first, second, third]

    assert first.created_at < second.created_at
    assert second.created_at < third.created_at


def test_entries_isolate_rooms(fixed_now):
    """TC-WL-08: KR18 - Independent room queues."""

    room_a = "\u0392-1"
    room_b = "\u0392-2"
    start = fixed_now + timedelta(hours=2)

    booking.create_booking(
        "1002", room_a, start, now=fixed_now
    )
    booking.create_booking(
        "1003", room_b, start, now=fixed_now
    )

    first = waitlist.join(
        "1001", room_a, start, now=fixed_now
    )

    second = waitlist.join(
        "1001", room_b, start, now=fixed_now
    )

    third = waitlist.join(
        "1004", room_a, start, now=fixed_now
    )

    assert waitlist.entries(
        room_a, start.date()
    ) == [first, third]

    assert waitlist.entries(
        room_b, start.date()
    ) == [second]


def test_entries_fifo_same_timestamp(fixed_now):
    """TC-WL-09: KR18 - FIFO with equal timestamps."""

    room_code = "\u0392-1"
    start = fixed_now + timedelta(hours=2)

    booking.create_booking(
        "1002", room_code, start, now=fixed_now
    )

    first = waitlist.join(
        "1004", room_code, start, now=fixed_now
    )

    second = waitlist.join(
        "1001", room_code, start, now=fixed_now
    )

    third = waitlist.join(
        "1003", room_code, start, now=fixed_now
    )

    assert first.created_at == second.created_at
    assert second.created_at == third.created_at

    assert waitlist.entries(
        room_code, start.date()
    ) == [first, second, third]
