"""Λίστα αναμονής αιθουσών (ΚΡ17–ΚΡ20)."""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from itertools import count

from . import booking, dependencies, store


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
