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


@pytest.fixture
def waiting_entry(fixed_now):
    room_code = "\u0392-1"
    start = fixed_now + timedelta(hours=2)

    booking.create_booking(
        "1002", room_code, start, now=fixed_now
    )

    return waitlist.join(
        "1001", room_code, start, now=fixed_now
    )


def test_leave_owner(waiting_entry, fixed_now, fake_sender):
    """TC-WL-10: KR20 - Owner leaves."""

    before = len(fake_sender.messages)

    result = waitlist.leave(
        waiting_entry.id, "1001", now=fixed_now
    )

    assert result is waiting_entry
    assert result.status == "left"
    assert result.booking_id is None

    assert waitlist.entries(
        result.room_code, result.start.date()
    ) == [result]

    assert len(fake_sender.messages) == before
    assert store.bookings_for_student("1001") == []


def test_leave_wrong_student(waiting_entry, fixed_now):
    """TC-WL-11: KR20 - Reject non-owner."""

    with pytest.raises(booking.BookingError):
        waitlist.leave(
            waiting_entry.id, "1003", now=fixed_now
        )

    assert waiting_entry.status == "waiting"


def test_leave_unknown_entry(fixed_now):
    """TC-WL-12: KR20 - Unknown entry."""

    with pytest.raises(booking.BookingError):
        waitlist.leave(
            "WL-UNKNOWN", "1001", now=fixed_now
        )


def test_leave_twice(waiting_entry, fixed_now):
    """TC-WL-13: KR20 - Cannot leave twice."""

    waitlist.leave(
        waiting_entry.id, "1001", now=fixed_now
    )

    with pytest.raises(booking.BookingError):
        waitlist.leave(
            waiting_entry.id, "1001", now=fixed_now
        )

    assert waiting_entry.status == "left"


def test_join_after_leave(waiting_entry, fixed_now):
    """TC-WL-14: KR17/KR20 - Rejoin after leaving."""

    waitlist.leave(
        waiting_entry.id, "1001", now=fixed_now
    )

    new_entry = waitlist.join(
        "1001",
        waiting_entry.room_code,
        waiting_entry.start,
        now=fixed_now,
    )

    assert new_entry.id != waiting_entry.id
    assert waiting_entry.status == "left"
    assert new_entry.status == "waiting"


def test_leave_releases_waiting_limit(fixed_now):
    """TC-WL-15: KR17/KR20 - Release waiting quota."""

    room_code = "\u0392-1"
    entries = []

    for i, owner in enumerate(["1002", "1002", "1003", "1003"]):
        start = fixed_now + timedelta(hours=2 + i)
        booking.create_booking(
            owner, room_code, start, now=fixed_now
        )

        if i < 3:
            entries.append(waitlist.join(
                "1001", room_code, start, now=fixed_now
            ))

    waitlist.leave(
        entries[0].id, "1001", now=fixed_now
    )

    new_entry = waitlist.join(
        "1001", room_code,
        fixed_now + timedelta(hours=5),
        now=fixed_now,
    )

    assert new_entry.status == "waiting"
    assert entries[0].status == "left"

    waiting = [
        e for e in waitlist.entries(
            room_code, fixed_now.date()
        )
        if e.status == "waiting"
    ]

    assert len(waiting) == 3

@pytest.mark.parametrize(
    "seconds_remaining, allowed",
    [(1801, True), (1800, False), (1799, False)],
)
def test_join_expiry_boundary(
    fixed_now, seconds_remaining, allowed
):
    """TC-WL-16: KR20 - Join cutoff boundary."""

    room_code = "\u0392-1"
    start = fixed_now + timedelta(hours=2)

    booking.create_booking(
        "1002", room_code, start, now=fixed_now
    )

    now = start - timedelta(seconds=seconds_remaining)

    if allowed:
        entry = waitlist.join(
            "1001", room_code, start, now=now
        )
        assert entry.status == "waiting"
    else:
        with pytest.raises(booking.BookingError):
            waitlist.join(
                "1001", room_code, start, now=now
            )

        assert waitlist.entries(
            room_code, start.date()
        ) == []

@pytest.mark.parametrize(
    "seconds_remaining, expected_status",
    [
        (1801, "waiting"),
        (1800, "expired"),
        (1799, "expired"),
    ],
)
def test_expire_boundary(
    waiting_entry,
    fake_sender,
    seconds_remaining,
    expected_status,
):
    """TC-WL-17: KR20 - Expiration boundary."""

    now = waiting_entry.start - timedelta(
        seconds=seconds_remaining
    )

    before = len(fake_sender.messages)

    result = waitlist.expire(now=now)

    assert waiting_entry.status == expected_status

    if expected_status == "expired":
        assert result == [waiting_entry]
    else:
        assert result == []

    assert waiting_entry.booking_id is None
    assert len(fake_sender.messages) == before
    assert store.bookings_for_student("1001") == []

    assert waitlist.entries(
        waiting_entry.room_code,
        waiting_entry.start.date(),
    ) == [waiting_entry]


def test_expire_is_idempotent(waiting_entry, fake_sender):
    """TC-WL-18: KR20 - Expire only once."""

    now = waiting_entry.start - timedelta(minutes=30)
    before = len(fake_sender.messages)

    assert waitlist.expire(now=now) == [waiting_entry]
    assert waitlist.expire(now=now) == []

    assert waiting_entry.status == "expired"
    assert len(fake_sender.messages) == before


@pytest.mark.parametrize(
    "status", ["left", "cancelled", "booked", "expired"]
)
def test_expire_ignores_inactive_entries(
    waiting_entry, status
):
    """TC-WL-19: KR20 - Ignore inactive entries."""

    waiting_entry.status = status

    assert waitlist.expire(
        now=waiting_entry.start
    ) == []

    assert waiting_entry.status == status


def test_expire_uses_injected_clock(
    waiting_entry, fake_clock
):
    """TC-WL-20: KR20/AA1 - Injected clock."""

    fake_clock.advance(minutes=90)

    assert waitlist.expire() == [waiting_entry]
    assert waiting_entry.status == "expired"


def test_cancel_promotes_waiting_entry(
    waiting_entry, fixed_now, fake_sender
):
    """TC-WL-21: KR19 - Automatic booking."""

    original = store.bookings_for_student("1002")[0]
    before = len(fake_sender.messages)

    booking.cancel_booking(
        original.id, "1002", now=fixed_now
    )

    assert waiting_entry.status == "booked"
    assert waiting_entry.booking_id is not None

    promoted = store.get_booking(waiting_entry.booking_id)

    assert promoted.student_id == "1001"
    assert promoted.room_code == waiting_entry.room_code
    assert promoted.start == waiting_entry.start
    assert promoted.hours == waiting_entry.hours
    assert promoted.created_at == fixed_now
    assert promoted.is_live()

    assert len(fake_sender.messages) == before + 1


def test_cancel_promotes_fifo(waiting_entry, fixed_now):
    """TC-WL-22: KR18/KR19 - FIFO promotion."""

    second = waitlist.join(
        "1003",
        waiting_entry.room_code,
        waiting_entry.start,
        now=fixed_now + timedelta(minutes=1),
    )

    original = store.bookings_for_student("1002")[0]

    booking.cancel_booking(
        original.id,
        "1002",
        now=fixed_now + timedelta(minutes=2),
    )

    assert waiting_entry.status == "booked"
    assert second.status == "waiting"
    assert second.booking_id is None

    assert len(store.bookings_for_student("1001")) == 1
    assert store.bookings_for_student("1003") == []


def test_cancel_partial_interval(fixed_now):
    """TC-WL-23: KR19 - Entire interval must be free."""

    room_code = "\u0392-1"
    start = fixed_now + timedelta(hours=2)

    first = booking.create_booking(
        "1002", room_code, start, now=fixed_now
    )

    second = booking.create_booking(
        "1003",
        room_code,
        start + timedelta(hours=1),
        now=fixed_now,
    )

    entry = waitlist.join(
        "1001",
        room_code,
        start,
        hours=2,
        now=fixed_now,
    )

    booking.cancel_booking(
        first.id, "1002", now=fixed_now
    )

    assert entry.status == "waiting"
    assert entry.booking_id is None

    booking.cancel_booking(
        second.id, "1003", now=fixed_now
    )

    assert entry.status == "booked"

    promoted = store.get_booking(entry.booking_id)

    assert promoted.hours == 2
    assert promoted.start == start


def test_cancel_promotes_multiple_entries(fixed_now):
    """TC-WL-24: KR19 - Multiple available slots."""

    room_code = "\u0392-1"
    start = fixed_now + timedelta(hours=2)

    original = booking.create_booking(
        "1002",
        room_code,
        start,
        hours=2,
        now=fixed_now,
    )

    first = waitlist.join(
        "1001", room_code, start, now=fixed_now
    )

    second = waitlist.join(
        "1003",
        room_code,
        start + timedelta(hours=1),
        now=fixed_now,
    )

    booking.cancel_booking(
        original.id, "1002", now=fixed_now
    )

    assert first.status == "booked"
    assert second.status == "booked"
    assert first.booking_id != second.booking_id

def test_cancel_other_room(waiting_entry, fixed_now):
    """TC-WL-25: KR19 - Other room is unaffected."""

    other = booking.create_booking(
        "1003",
        "\u0392-2",
        waiting_entry.start,
        now=fixed_now,
    )

    booking.cancel_booking(
        other.id, "1003", now=fixed_now
    )

    assert waiting_entry.status == "waiting"
    assert waiting_entry.booking_id is None


def test_cancel_at_expiry_cutoff(
    waiting_entry, fake_sender
):
    """TC-WL-26: KR19/KR20 - Expired entry."""

    original = store.bookings_for_student("1002")[0]

    now = waiting_entry.start - timedelta(minutes=30)
    before = len(fake_sender.messages)

    booking.cancel_booking(
        original.id, "1002", now=now
    )

    assert waiting_entry.status == "expired"
    assert waiting_entry.booking_id is None
    assert store.bookings_for_student("1001") == []
    assert len(fake_sender.messages) == before


@pytest.mark.parametrize(
    "lang, expected",
    [
        ("el", "\u03bb\u03af\u03c3\u03c4\u03b1 \u03b1\u03bd\u03b1\u03bc\u03bf\u03bd\u03ae\u03c2"),
        ("en", "waitlist"),
    ],
)
def test_promotion_confirmation_language(
    waiting_entry, fixed_now, fake_sender,
    lang, expected,
):
    """TC-WL-27: KR19 - Waitlist confirmation."""

    student = store.get_student("1001")
    student.lang = lang

    original = store.bookings_for_student("1002")[0]
    before = len(fake_sender.messages)

    booking.cancel_booking(
        original.id, "1002", now=fixed_now
    )

    assert waiting_entry.status == "booked"
    assert len(fake_sender.messages) == before + 1

    message = fake_sender.messages[-1]

    assert str(message["To"]) == student.email

    text = (
        str(message["Subject"])
        + " "
        + message.get_content()
    ).casefold()

    assert expected.casefold() in text


@pytest.mark.parametrize(
    "case", ["blocked", "daily_limit", "overlap"]
)
def test_promotion_revalidates_eligibility(
    waiting_entry, fixed_now, fake_sender, case
):
    """TC-WL-28: KR19 - Revalidation failure."""

    student = store.get_student("1001")
    student.lang = "el"

    original = store.bookings_for_student("1002")[0]

    if case == "blocked":
        student.blocked_until = (
            fixed_now + timedelta(days=7)
        )

    elif case == "daily_limit":
        booking.create_booking(
            "1001",
            "\u0392-2",
            fixed_now + timedelta(hours=4),
            hours=2,
            now=fixed_now,
        )

    elif case == "overlap":
        booking.create_booking(
            "1001",
            "\u0392-2",
            waiting_entry.start,
            now=fixed_now,
        )

    reason = booking.validate_booking(
        waiting_entry.student_id,
        waiting_entry.room_code,
        waiting_entry.start,
        waiting_entry.hours,
        waiting_entry.members,
        now=fixed_now,
        allow_occupied=True,
    )

    assert reason

    before_messages = len(fake_sender.messages)
    before_bookings = len(
        store.bookings_for_student("1001")
    )

    booking.cancel_booking(
        original.id, "1002", now=fixed_now
    )

    assert waiting_entry.status == "expired"
    assert waiting_entry.booking_id is None

    assert len(
        store.bookings_for_student("1001")
    ) == before_bookings

    assert len(fake_sender.messages) == before_messages + 1

    message = fake_sender.messages[-1]

    assert str(message["To"]) == student.email
    assert reason in message.get_content()


def test_promotion_skips_ineligible_student(
    waiting_entry, fixed_now, fake_sender
):
    """TC-WL-29: KR19 - Continue after rejection."""

    second = waitlist.join(
        "1003",
        waiting_entry.room_code,
        waiting_entry.start,
        now=fixed_now,
    )

    first_student = store.get_student("1001")
    second_student = store.get_student("1003")

    first_student.blocked_until = (
        fixed_now + timedelta(days=7)
    )

    original = store.bookings_for_student("1002")[0]
    before = len(fake_sender.messages)

    booking.cancel_booking(
        original.id, "1002", now=fixed_now
    )

    assert waiting_entry.status == "expired"
    assert waiting_entry.booking_id is None

    assert second.status == "booked"
    assert second.booking_id is not None

    assert store.bookings_for_student("1001") == []

    promoted = store.get_booking(second.booking_id)

    assert promoted.student_id == "1003"

    messages = fake_sender.messages[before:]

    assert len(messages) == 2

    assert [
        str(message["To"]) for message in messages
    ] == [
        first_student.email,
        second_student.email,
    ]


def test_promotion_preserves_members(fixed_now):
    """TC-WL-30: KR19 - Preserve requested members."""

    room_code = "\u0392-1"
    start = fixed_now + timedelta(hours=2)

    original = booking.create_booking(
        "1002", room_code, start, now=fixed_now
    )

    entry = waitlist.join(
        "1001",
        room_code,
        start,
        members=["1003", "1004"],
        now=fixed_now,
    )

    booking.cancel_booking(
        original.id, "1002", now=fixed_now
    )

    assert entry.status == "booked"

    promoted = store.get_booking(entry.booking_id)

    assert promoted.members == ["1003", "1004"]
    assert promoted.members == entry.members


def add_three_missed_bookings(student_id, fixed_now):
    from studyroom.models import Booking, NO_SHOW

    for days in [3, 2, 1]:
        start = fixed_now - timedelta(days=days)

        missed = Booking(
            student_id,
            "\u0392-1",
            start,
            1,
            [],
            created_at=start - timedelta(hours=2),
        )

        missed.status = NO_SHOW
        store.add_booking(missed)



def test_block_cancels_all_waiting_entries(fixed_now):
    """TC-WL-31: KR20 - Cancel blocked student's entries."""

    from studyroom import penalties

    start = fixed_now + timedelta(hours=2)

    booking.create_booking(
        "1002", "\u0392-1", start, now=fixed_now
    )

    booking.create_booking(
        "1003", "\u0392-2", start, now=fixed_now
    )

    first = waitlist.join(
        "1001", "\u0392-1", start, now=fixed_now
    )

    second = waitlist.join(
        "1001", "\u0392-2", start, now=fixed_now
    )

    add_three_missed_bookings("1001", fixed_now)

    assert penalties.apply_penalties(
        "1001", fixed_now
    ) is True

    assert first.status == "cancelled"
    assert second.status == "cancelled"

    assert first.booking_id is None
    assert second.booking_id is None

    assert first in waitlist.entries(
        "\u0392-1", start.date()
    )

    assert second in waitlist.entries(
        "\u0392-2", start.date()
    )




def test_block_preserves_other_students(
    waiting_entry, fixed_now
):
    """TC-WL-32: KR20 - Preserve other students."""

    from studyroom import penalties

    other = waitlist.join(
        "1003",
        waiting_entry.room_code,
        waiting_entry.start,
        now=fixed_now,
    )

    add_three_missed_bookings("1001", fixed_now)

    assert penalties.apply_penalties(
        "1001", fixed_now
    ) is True

    assert waiting_entry.status == "cancelled"
    assert other.status == "waiting"
    assert other.booking_id is None



@pytest.mark.parametrize(
    "status", ["left", "expired", "booked", "cancelled"]
)
def test_block_preserves_inactive_entries(
    waiting_entry, fixed_now, status
):
    """TC-WL-33: KR20 - Preserve terminal statuses."""

    from studyroom import penalties

    waiting_entry.status = status

    add_three_missed_bookings("1001", fixed_now)

    assert penalties.apply_penalties(
        "1001", fixed_now
    ) is True

    assert waiting_entry.status == status



def test_block_promotes_waiting_student(
    waiting_entry, fixed_now, fake_sender
):
    """TC-WL-34: KR19 - Promotion after auto-cancel."""

    from studyroom import penalties
    from studyroom.models import AUTO_CANCELLED

    original = store.bookings_for_student("1002")[0]

    add_three_missed_bookings("1002", fixed_now)

    before = len(fake_sender.messages)

    assert penalties.apply_penalties(
        "1002", fixed_now
    ) is True

    assert original.status == AUTO_CANCELLED

    assert waiting_entry.status == "booked"
    assert waiting_entry.booking_id is not None

    promoted = store.get_booking(
        waiting_entry.booking_id
    )

    assert promoted.student_id == "1001"
    assert promoted.room_code == original.room_code
    assert promoted.start == original.start
    assert promoted.hours == original.hours
    assert promoted.is_live()

    messages = fake_sender.messages[before:]

    assert len(messages) == 2

    recipients = [
        str(message["To"])
        for message in messages
    ]

    assert store.get_student("1001").email in recipients
    assert store.get_student("1002").email in recipients



def test_no_block_preserves_waiting_entry(
    waiting_entry, fixed_now, fake_sender
):
    """TC-WL-35: KR20 - No block, no cancellation."""

    from studyroom import penalties

    before = len(fake_sender.messages)

    assert penalties.apply_penalties(
        "1001", fixed_now
    ) is False

    assert waiting_entry.status == "waiting"
    assert waiting_entry.booking_id is None

    assert len(fake_sender.messages) == before



def test_block_cancels_own_queue_before_promotion(
    fixed_now
):
    """TC-WL-36: KR19/KR20 - Blocked student excluded."""

    from studyroom import penalties
    from studyroom.models import AUTO_CANCELLED

    start = fixed_now + timedelta(hours=2)

    original = booking.create_booking(
        "1001", "\u0392-1", start, now=fixed_now
    )

    booking.create_booking(
        "1002",
        "\u0392-2",
        start + timedelta(hours=1),
        now=fixed_now,
    )

    own_entry = waitlist.join(
        "1001",
        "\u0392-2",
        start + timedelta(hours=1),
        now=fixed_now,
    )

    other_entry = waitlist.join(
        "1003",
        "\u0392-1",
        start,
        now=fixed_now,
    )

    add_three_missed_bookings("1001", fixed_now)

    assert penalties.apply_penalties(
        "1001", fixed_now
    ) is True

    assert original.status == AUTO_CANCELLED

    assert own_entry.status == "cancelled"
    assert own_entry.booking_id is None

    assert other_entry.status == "booked"
    assert other_entry.booking_id is not None

    promoted = store.get_booking(
        other_entry.booking_id
    )

    assert promoted.student_id == "1003"

    assert not any(
        b.is_live()
        for b in store.bookings_for_student("1001")
    )



@pytest.mark.parametrize(
    "seconds_before, expected_status",
    [
        (1801, "waiting"),
        (1800, "expired"),
        (1799, "expired"),
    ],
)
def test_sweep_expires_waitlist_entries(
    waiting_entry,
    fake_sender,
    seconds_before,
    expected_status,
):
    """TC-WL-37: KR20 - Sweep expiration boundaries."""

    sweep_time = waiting_entry.start - timedelta(
        seconds=seconds_before
    )

    before_messages = len(fake_sender.messages)
    before_bookings = len(store.all_bookings())

    booking.sweep_no_shows(now=sweep_time)

    assert waiting_entry.status == expected_status
    assert waiting_entry.booking_id is None

    assert len(fake_sender.messages) == before_messages
    assert len(store.all_bookings()) == before_bookings



def test_sweep_waitlist_expiration_is_idempotent(
    waiting_entry, fake_sender
):
    """TC-WL-38: KR20 - Repeated sweep is harmless."""

    sweep_time = waiting_entry.start - timedelta(
        minutes=30
    )

    before = len(fake_sender.messages)

    booking.sweep_no_shows(now=sweep_time)

    assert waiting_entry.status == "expired"

    booking.sweep_no_shows(
        now=sweep_time + timedelta(minutes=1)
    )

    assert waiting_entry.status == "expired"
    assert waiting_entry.booking_id is None

    assert len(fake_sender.messages) == before

    assert waitlist.entries(
        waiting_entry.room_code,
        waiting_entry.start.date(),
    ) == [waiting_entry]



def test_sweep_waitlist_uses_injected_clock(
    waiting_entry, fake_clock, fake_sender
):
    """TC-WL-39: AA1/KR20 - Sweep uses injected clock."""

    before = len(fake_sender.messages)

    fake_clock.advance(minutes=89)

    booking.sweep_no_shows()

    assert waiting_entry.status == "waiting"

    fake_clock.advance(minutes=1)

    booking.sweep_no_shows()

    assert waiting_entry.status == "expired"
    assert waiting_entry.booking_id is None

    assert len(fake_sender.messages) == before



@pytest.mark.parametrize(
    "status",
    [
        "waiting",
        "left",
        "expired",
        "booked",
        "cancelled",
    ],
)
def test_reset_clears_all_waitlist_statuses(
    waiting_entry, status
):
    """TC-WL-40: Reset removes every entry status."""

    waiting_entry.status = status

    room_code = waiting_entry.room_code
    day = waiting_entry.start.date()

    assert waiting_entry in waitlist.entries(
        room_code, day
    )

    waitlist.reset()

    assert waitlist.entries(room_code, day) == []

    waitlist.reset()

    assert waitlist.entries(room_code, day) == []



def test_waitlist_reset_preserves_bookings_and_emails(
    waiting_entry, fake_sender
):
    """TC-WL-41: Reset affects only waitlist state."""

    before_bookings = list(store.all_bookings())
    before_messages = list(fake_sender.messages)

    waitlist.reset()

    assert waitlist.entries(
        waiting_entry.room_code,
        waiting_entry.start.date(),
    ) == []

    assert list(store.all_bookings()) == before_bookings
    assert fake_sender.messages == before_messages