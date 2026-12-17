from datetime import timedelta

import pytest

from studyroom import booking, notify, store
from studyroom.models import Booking


@pytest.fixture
def make_notification_booking(fixed_now):
    def factory(minutes=60, student_id="1001"):
        b = Booking(
            student_id=student_id,
            room_code="Β-1",
            start=fixed_now + timedelta(minutes=minutes),
            hours=1,
            members=[],
            created_at=fixed_now - timedelta(hours=2),
        )
        store.add_booking(b)
        return b

    return factory


@pytest.mark.parametrize(
    "lang,subject",
    [
        ("el", "StudyRoom: επιβεβαίωση κράτησης"),
        ("en", "StudyRoom: booking confirmed"),
    ],
)
def test_confirmation(
    lang, subject, fake_sender, fixed_now
):
    """TC-NT-01: ΚΡ12 και Υ9."""
    student = store.get_student("1001")
    student.lang = lang

    b = booking.create_booking(
        student.id,
        "Β-1",
        fixed_now + timedelta(hours=2),
        now=fixed_now,
    )

    assert len(fake_sender.messages) == 1

    msg = fake_sender.messages[0]

    assert msg["To"] == student.email
    assert msg["Subject"] == subject
    assert b.room_code in msg.get_content()
    assert b.start.strftime("%d/%m %H:%M") in msg.get_content()


@pytest.mark.parametrize(
    "lang,subject",
    [
        ("el", "StudyRoom: αποκλεισμός λογαριασμού"),
        ("en", "StudyRoom: account blocked"),
    ],
)
def test_block_notice(
    lang,
    subject,
    fake_sender,
    fixed_now,
    make_notification_booking,
):
    """TC-NT-02: ΚΡ11 και Υ9."""
    student = store.get_student("1001")
    student.lang = lang

    blocked_until = fixed_now + timedelta(days=7)
    student.blocked_until = blocked_until
    b = make_notification_booking()

    notify.send_block_notice(student, [b])

    assert len(fake_sender.messages) == 1

    msg = fake_sender.messages[0]

    assert msg["To"] == student.email
    assert msg["Subject"] == subject
    assert blocked_until.strftime(
        "%d/%m %H:%M"
    ) in msg.get_content()


@pytest.mark.parametrize(
    "minutes,expected",
    [
        (49, 0),
        (50, 1),
        (51, 1),
        (55, 1),
        (59, 1),
        (60, 0),
        (61, 0),
    ],
)
def test_reminder_boundaries(
    minutes,
    expected,
    fake_clock,
    fake_sender,
    make_notification_booking,
):
    """TC-NT-03: Οριακές στιγμές υπενθύμισης."""
    make_notification_booking(minutes=minutes)

    count = notify.send_reminders()

    assert count == expected
    assert len(fake_sender.messages) == expected


@pytest.mark.parametrize(
    "lang,subject",
    [
        ("el", "StudyRoom: υπενθύμιση"),
        ("en", "StudyRoom: reminder"),
    ],
)
def test_reminder_language(
    lang,
    subject,
    fake_sender,
    make_notification_booking,
):
    """TC-NT-04: Παραλήπτης και γλώσσα."""
    student = store.get_student("1001")
    student.lang = lang

    b = make_notification_booking(minutes=55)

    assert notify.send_reminders() == 1

    msg = fake_sender.messages[0]

    assert msg["To"] == student.email
    assert msg["Subject"] == subject
    assert b.room_code in msg.get_content()
    assert b.start.strftime("%H:%M") in msg.get_content()


@pytest.mark.parametrize(
    "status",
    [
        "cancelled",
        "late_cancel",
        "no_show",
        "auto_cancelled",
        "checked_in",
    ],
)
def test_no_reminder_for_inactive_booking(
    status,
    fake_sender,
    make_notification_booking,
):
    """TC-NT-05: Μη αποστολή υπενθύμισης."""
    b = make_notification_booking(minutes=55)
    b.status = status

    assert notify.send_reminders() == 0
    assert fake_sender.messages == []


def test_no_bookings_no_reminders(fake_sender):
    """TC-NT-06: Κενό σύνολο κρατήσεων."""
    assert notify.send_reminders() == 0
    assert fake_sender.messages == []


@pytest.mark.parametrize(
    "offsets,expected",
    [
        ([0, 10, 20], 1),
        ([0, 12, 20], 0),
        ([0, 10, 22], 1),
        ([0, 20], 0),
        ([0, 5, 10, 20], 2),
    ],
    ids=[
        "on-time",
        "delayed-missed-window",
        "delayed-next-run",
        "missed-run",
        "duplicate-run",
    ],
)
def test_reminder_cron(
    offsets,
    expected,
    fake_clock,
    fake_sender,
    fixed_now,
    make_notification_booking,
):
    """TC-NT-07: Συμπεριφορά περιοδικού cron."""
    make_notification_booking(minutes=60)

    total = 0

    for offset in offsets:
        fake_clock.current = (
            fixed_now + timedelta(minutes=offset)
        )
        total += notify.send_reminders()

    assert total == expected
    assert len(fake_sender.messages) == expected