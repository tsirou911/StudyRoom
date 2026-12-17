"""Λίστα αναμονής αιθουσών (ΚΡ17–ΚΡ20)."""

from datetime import timedelta

from . import booking, store


def join(
    student_id,
    room_code,
    start,
    hours=1,
    members=None,
    now=None,
):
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

    raise NotImplementedError