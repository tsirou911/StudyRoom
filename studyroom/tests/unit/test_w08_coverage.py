"""Targeted tests for the remaining W08 coverage goals."""

from datetime import datetime, timedelta
from email.message import EmailMessage
from unittest.mock import patch

import pytest

from studyroom import admin, booking, dependencies, notify, penalties, store, waitlist
from studyroom.models import CANCELLED

ROOM = "\u0392-1"
OTHER_ROOM = "\u0392-2"


def test_system_clock_contract():
    """TC-COV-01: Default adapter retains naive datetime compatibility."""
    value = dependencies.SystemClock().now()
    assert isinstance(value, datetime)
    assert value.tzinfo is None


@pytest.mark.parametrize("host", ["", "smtp.invalid"])
def test_smtp_adapter(host):
    """TC-COV-02: Only the adapter's network boundary is mocked."""
    message = EmailMessage()
    message["To"] = "student@example.invalid"
    message.set_content("Test message")
    with patch.object(dependencies.smtplib, "SMTP") as smtp:
        dependencies.SMTPEmailSender(host).send(message)
        if host:
            smtp.assert_called_once_with(host)
            smtp.return_value.__enter__.return_value.send_message.assert_called_once_with(message)
        else:
            smtp.assert_not_called()


def test_default_notification_sender(monkeypatch, fixed_now, fake_sender):
    """TC-COV-03: No configured sender falls back to the SMTP adapter."""
    dependencies.email_sender = None
    monkeypatch.setattr(notify, "SMTP_HOST", "")
    with patch.object(dependencies.smtplib, "SMTP") as smtp:
        b = booking.create_booking("1001", ROOM, fixed_now + timedelta(hours=2))
        smtp.assert_not_called()
    assert fake_sender.messages == []
    assert len(notify.SENT) == 1
    assert b.room_code in notify.SENT[0].get_content()
    assert notify.SENT[0]["To"] == store.get_student("1001").email


def test_validate_booking_uses_clock(fake_clock, fixed_now):
    """TC-COV-04: Direct validation respects the injected clock."""
    start = fixed_now + timedelta(hours=1)
    assert booking.validate_booking("1001", ROOM, start, 1, []) is None
    fake_clock.advance(hours=2)
    assert booking.validate_booking("1001", ROOM, start, 1, []) == "\u0397 \u03ce\u03c1\u03b1 \u03ad\u03c7\u03b5\u03b9 \u03c0\u03b5\u03c1\u03ac\u03c3\u03b5\u03b9"


def test_unblock_unknown_student():
    """TC-COV-05: Missing student has no effect on existing blocks."""
    student = store.get_student("1001")
    student.blocked_until = datetime(2026, 11, 5, 10)
    penalties.unblock("missing")
    assert student.blocked_until == datetime(2026, 11, 5, 10)


def test_leave_skips_other_entry(fixed_now):
    """TC-WL-42: Find entry beyond the queue head."""
    start = fixed_now + timedelta(hours=2)
    booking.create_booking("1002", ROOM, start)
    first = waitlist.join("1001", ROOM, start)
    second = waitlist.join("1003", ROOM, start)
    assert waitlist.leave(second.id, "1003") == second
    assert first.status == "waiting"
    assert second.status == "left"


def test_process_uses_clock_and_skips_left(fixed_now, fake_clock, fake_sender):
    """TC-WL-43: Process skips terminal entries and uses the injected time."""
    start = fixed_now + timedelta(hours=2)
    original = booking.create_booking("1002", ROOM, start)
    first = waitlist.join("1001", ROOM, start)
    second = waitlist.join("1003", ROOM, start)
    waitlist.leave(first.id, "1001")
    original.status = CANCELLED
    fake_clock.advance(minutes=15)
    before = len(fake_sender.messages)
    assert waitlist.process(ROOM, start.date()) == [second]
    assert first.status == "left"
    assert second.status == "booked"
    assert store.get_booking(second.booking_id).created_at == fake_clock.now()
    assert len(fake_sender.messages) == before + 1


def test_process_missing_student(fixed_now, fake_sender):
    """TC-WL-44: Orphaned queue entry expires without sending mail."""
    start = fixed_now + timedelta(hours=2)
    booking.create_booking("1002", ROOM, start)
    entry = waitlist.join("1001", ROOM, start)
    room = store.get_room(ROOM)
    # Model a stale queue whose student and booking no longer exist.
    store.reset()
    store.add_room(room)
    before = len(fake_sender.messages)
    assert waitlist.process(ROOM, start.date()) == []
    assert entry.status == "expired"
    assert entry.booking_id is None
    assert len(fake_sender.messages) == before


def test_english_rejection_notification(fixed_now, fake_sender):
    """TC-WL-45: English notification envelope on failed revalidation."""
    start = fixed_now + timedelta(hours=2)
    original = booking.create_booking("1002", ROOM, start)
    student = store.get_student("1003")
    entry = waitlist.join(student.id, ROOM, start)
    student.blocked_until = fixed_now + timedelta(days=1)
    before = len(fake_sender.messages)
    booking.cancel_booking(original.id, "1002")
    assert entry.status == "expired"
    assert entry.booking_id is None
    assert len(fake_sender.messages) == before + 1
    message = fake_sender.messages[-1]
    assert message["To"] == student.email
    assert message["Subject"] == "StudyRoom: waitlist entry expired"
    assert "Reason:" in message.get_content()
    assert ROOM in message.get_content()


@pytest.mark.parametrize("members", [[], " 1002, ,1003 "])
def test_admin_book_and_checkin(members, fixed_now, fake_clock):
    """TC-AD-08: Booking request parsing and ordinary check-in."""
    start = fixed_now + timedelta(hours=2)
    result = admin.handle({
        "action": "book", "token": "student-token",
        "room": ROOM, "start": start.isoformat(), "members": members,
    })
    assert result["ok"] is True
    b = store.get_booking(result["data"]["id"])
    assert b.student_id == "1001"
    assert b.start == start
    assert b.members == ([] if isinstance(members, list) else ["1002", "1003"])
    fake_clock.advance(hours=2)
    result = admin.handle({
        "action": "checkin", "token": "student-token", "booking": b.id,
    })
    assert result["ok"] is True
    assert b.status == "checked_in"
    assert b.checked_in_at == start


@pytest.mark.parametrize("minutes,expected", [(0, "cancelled"), (90, "late_cancel")])
def test_admin_cancel(minutes, expected, fixed_now, fake_clock):
    """TC-AD-09: Cancellation response and real booking state."""
    student = store.get_student("1001")
    student.lang = "en"
    b = booking.create_booking(student.id, ROOM, fixed_now + timedelta(hours=2))
    fake_clock.advance(minutes=minutes)
    result = admin.handle({"action": "cancel", "token": "student-token", "booking": b.id})
    assert result["ok"] is True
    assert b.status == expected
    assert result["message"] == ("Cancelled" if expected == "cancelled" else "Cancelled (counts as missed)")


@pytest.mark.parametrize("offset,first,last", [(0, 8, 22), (4, 10, 18), (5, None, None)])
def test_admin_free_slots(offset, first, last, fixed_now):
    """TC-AD-10: Weekday, Saturday and Sunday availability."""
    day = fixed_now.date() + timedelta(days=offset)
    store.get_room(OTHER_ROOM).active = False
    if offset == 0:
        booked = booking.create_booking("1002", ROOM, fixed_now + timedelta(hours=2))
        checked = booking.create_booking("1003", ROOM, fixed_now + timedelta(hours=3))
        checked.status = "checked_in"
        cancelled = booking.create_booking("1004", ROOM, fixed_now + timedelta(hours=4))
        cancelled.status = CANCELLED
    result = admin.handle({"action": "free_slots", "token": "student-token", "day": day.isoformat()})
    assert result["ok"] is True
    if offset == 5:
        assert result["data"] == {}
    else:
        expected = list(range(first, last))
        if offset == 0:
            expected = [h for h in expected if h not in (booked.start.hour, checked.start.hour)]
        assert result["data"][ROOM] == expected
        assert OTHER_ROOM not in result["data"]


@pytest.mark.parametrize("data,message", [
    ({"action": "add_room", "code": "NEW", "capacity": 3}, "Capacity must be 2, 4 or 6"),
    ({"action": "disable_room", "code": "MISSING"}, "No such room"),
    ({"action": "invalid"}, "Unknown action"),
    ({"action": "free_slots", "day": "invalid"}, "Bad request"),
    ({"action": "book"}, "Bad request"),
])
def test_admin_error_responses(data, message):
    """TC-AD-11: Invalid actions and parameters are rejected."""
    store.get_student("9001").lang = "en"
    assert admin.handle({"token": "staff-token", **data}) == {"ok": False, "message": message}
    assert store.get_room("NEW") is None


def test_admin_booking_error(fixed_now):
    """TC-AD-12: Domain errors become unsuccessful responses."""
    result = admin.handle({
        "action": "book", "token": "student-token", "room": "MISSING",
        "start": (fixed_now + timedelta(hours=2)).isoformat(),
    })
    assert result["ok"] is False
    assert result["message"] == "\u0397 \u03b1\u03af\u03b8\u03bf\u03c5\u03c3\u03b1 \u03b4\u03b5\u03bd \u03b5\u03af\u03bd\u03b1\u03b9 \u03b4\u03b9\u03b1\u03b8\u03ad\u03c3\u03b9\u03bc\u03b7"
    assert store.all_bookings() == []
