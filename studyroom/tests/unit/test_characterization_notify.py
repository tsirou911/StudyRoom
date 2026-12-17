from datetime import datetime, timedelta

import pytest

from studyroom import notify, store
from studyroom.models import Booking


NOW = datetime(2026, 11, 3, 10, 0)


@pytest.fixture(autouse=True)
def isolate_email(monkeypatch):
    monkeypatch.setattr(notify, "SMTP_HOST", "")
    notify.SENT.clear()
    yield
    notify.SENT.clear()


def make_booking(minutes=55):
    b = Booking(
        student_id="1001",
        room_code="Β-1",
        start=NOW + timedelta(minutes=minutes),
        hours=1,
        members=[],
        created_at=NOW - timedelta(days=1),
    )
    store.add_booking(b)
    return b


@pytest.mark.parametrize(
    "lang,subject",
    [
        ("el", "StudyRoom: επιβεβαίωση κράτησης"),
        ("en", "StudyRoom: booking confirmed"),
    ],
)
def test_confirmation_characterization(lang, subject):
    """TC-CH-01: Existing confirmation behaviour."""
    student = store.get_student("1001")
    student.lang = lang
    b = make_booking()

    notify.send_confirmation(student, b)

    assert len(notify.SENT) == 1
    msg = notify.SENT[0]
    assert msg["To"] == student.email
    assert msg["Subject"] == subject
    assert b.room_code in msg.get_content()


@pytest.mark.parametrize(
    "lang,subject",
    [
        ("el", "StudyRoom: αποκλεισμός λογαριασμού"),
        ("en", "StudyRoom: account blocked"),
    ],
)
def test_block_notice_characterization(lang, subject):
    """TC-CH-02: Existing block notification."""
    student = store.get_student("1001")
    student.lang = lang
    student.blocked_until = NOW + timedelta(days=7)
    b = make_booking()

    notify.send_block_notice(student, [b])

    assert len(notify.SENT) == 1
    msg = notify.SENT[0]
    assert msg["To"] == student.email
    assert msg["Subject"] == subject
    assert student.blocked_until.strftime(
        "%d/%m %H:%M"
    ) in msg.get_content()


@pytest.mark.parametrize(
    "minutes,expected",
    [
        (49, 0),
        (50, 1),
        (55, 1),
        (59, 1),
        (60, 0),
        (61, 0),
    ],
)
def test_reminder_characterization(
    minutes, expected, monkeypatch
):
    """TC-CH-03: Existing reminder time window."""

    class FixedDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return NOW

    monkeypatch.setattr(
        notify, "datetime", FixedDateTime
    )

    make_booking(minutes)

    assert notify.send_reminders() == expected
    assert len(notify.SENT) == expected