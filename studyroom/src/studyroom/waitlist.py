"""Λίστα αναμονής αιθουσών (ΚΡ17–ΚΡ20)."""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from itertools import count

from . import booking, dependencies, notify, store


_entry_ids = count(1)


@dataclass
class WaitlistEntry:
    student_id: str
    room_code: str
    start: datetime
    hours: int
    members: list[str]
    created_at: datetime

    id: str = field(
        default_factory=lambda: f"WL-{next(_entry_ids):05d}"
    )

    booking_id: str | None = None
    status: str = "waiting"


_ENTRIES: list[WaitlistEntry] = []


def join(
    student_id,
    room_code,
    start,
    hours=1,
    members=None,
    now=None,
):
    now = now or dependencies.clock.now()
    members = list(members or [])

    end = start + timedelta(hours=hours)

    occupied = any(
        b.is_live()
        and b.student_id != student_id
        and b.overlaps(start, end)
        for b in store.bookings_for_room(
            room_code, start.date()
        )
    )

    if not occupied:
        raise booking.BookingError(
            "Η αίθουσα είναι ελεύθερη. "
            "Δημιουργήστε κανονική κράτηση."
        )

    error = booking.validate_booking(
        student_id,
        room_code,
        start,
        hours,
        members,
        now=now,
        allow_occupied=True,
    )

    if error:
        raise booking.BookingError(error)

    duplicate = any(
        entry.student_id == student_id
        and entry.room_code == room_code
        and entry.start == start
        and entry.status == "waiting"
        for entry in _ENTRIES
    )

    if duplicate:
        raise booking.BookingError(
            "\u03a5\u03c0\u03ac\u03c1\u03c7\u03b5\u03b9 \u03ae\u03b4\u03b7 \u03b5\u03b3\u03b3\u03c1\u03b1\u03c6\u03ae \u03c3\u03b5 \u03b1\u03bd\u03b1\u03bc\u03bf\u03bd\u03ae."
        )

    waiting_count = sum(
        1
        for entry in _ENTRIES
        if entry.student_id == student_id
        and entry.status == "waiting"
    )

    if waiting_count >= 3:
        raise booking.BookingError(
            "\u039c\u03ad\u03b3\u03b9\u03c3\u03c4\u03bf \u03cc\u03c1\u03b9\u03bf 3 \u03b5\u03b3\u03b3\u03c1\u03b1\u03c6\u03ce\u03bd \u03b1\u03bd\u03b1\u03bc\u03bf\u03bd\u03ae\u03c2."
        )

    if start - now <= timedelta(minutes=30):
        raise booking.BookingError(
            "Waiting entry cutoff has passed."
        )

    entry = WaitlistEntry(
        student_id=student_id,
        room_code=room_code,
        start=start,
        hours=hours,
        members=members,
        created_at=now,
    )

    _ENTRIES.append(entry)

    return entry


def entries(room_code, day):
    return [
        entry
        for entry in _ENTRIES
        if entry.room_code == room_code
        and entry.start.date() == day
    ]


def reset():
    global _entry_ids

    _ENTRIES.clear()
    _entry_ids = count(1)


def leave(entry_id, student_id, now=None):
    for entry in _ENTRIES:
        if entry.id == entry_id:
            if entry.student_id != student_id:
                raise booking.BookingError(
                    "Not the owner of the waiting entry."
                )

            if entry.status != "waiting":
                raise booking.BookingError(
                    "Entry is not waiting."
                )

            entry.status = "left"
            return entry

    raise booking.BookingError(
        "Waiting entry not found."
    )


def expire(now=None):
    if now is None:
        now = dependencies.clock.now()

    expired = []

    for entry in _ENTRIES:
        if (
            entry.status == "waiting"
            and entry.start - now <= timedelta(minutes=30)
        ):
            entry.status = "expired"
            expired.append(entry)

    return expired

def process(room_code, day, now=None):
    # Keep selection and promotion in the same critical section as booking creation.
    with store.booking_lock:
        return _process_locked(room_code, day, now)


def _process_locked(room_code, day, now):
    if now is None:
        now = dependencies.clock.now()

    promoted = []

    for entry in entries(room_code, day):
        if entry.status != "waiting":
            continue

        if entry.start - now <= timedelta(minutes=30):
            entry.status = "expired"
            continue

        end = entry.start + timedelta(hours=entry.hours)

        occupied = any(
            b.is_live()
            and b.overlaps(entry.start, end)
            for b in store.bookings_for_room(
                room_code, day
            )
        )

        if occupied:
            continue

        error = booking.validate_booking(
            entry.student_id,
            entry.room_code,
            entry.start,
            entry.hours,
            entry.members,
            now=now,
        )

        if error:
            entry.status = "expired"

            student = store.get_student(entry.student_id)

            if student is not None:
                notify.send_waitlist_rejection(
                    student, entry, error
                )

            continue

        new_booking = booking.create_booking(
            entry.student_id,
            entry.room_code,
            entry.start,
            hours=entry.hours,
            members=entry.members,
            now=now,
            from_waitlist=True,
        )

        entry.booking_id = new_booking.id
        entry.status = "booked"
        promoted.append(entry)

    return promoted

def cancel_for_student(student_id):
    """Cancel all active waiting entries of a blocked student."""

    cancelled = []

    for entry in _ENTRIES:
        if (
            entry.student_id == student_id
            and entry.status == "waiting"
        ):
            entry.status = "cancelled"
            cancelled.append(entry)

    return cancelled
