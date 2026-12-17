from datetime import timedelta

from studyroom import admin, auth, booking, dependencies, notify, store

def test_fake_clock(fake_clock, fixed_now):
    """TC-UT-01: Ελεγχόμενο ρολόι."""
    assert fake_clock.now() == fixed_now

    fake_clock.advance(minutes=15)

    assert fake_clock.now() == (
        fixed_now + timedelta(minutes=15)
    )


def test_booking_uses_clock(fake_clock, fake_sender):
    """TC-UT-02: Έγχυση χρόνου σε κράτηση."""
    b = booking.create_booking(
        "1001",
        "Β-1",
        fake_clock.now() + timedelta(hours=2),
    )

    assert b.created_at == fake_clock.now()
    assert len(fake_sender.messages) == 1


def test_explicit_now_priority(
    fake_clock, fake_sender, fixed_now
):
    """TC-UT-03: Η ρητή στιγμή υπερισχύει."""
    fake_clock.advance(hours=1)

    b = booking.create_booking(
        "1001",
        "Β-1",
        fixed_now + timedelta(hours=2),
        now=fixed_now,
    )

    assert b.created_at == fixed_now


def test_fake_sender(fake_sender, fixed_now):
    """TC-UT-04: Καταγραφή email χωρίς SMTP."""
    student = store.get_student("1001")

    b = booking.create_booking(
        student.id,
        "Β-1",
        fixed_now + timedelta(hours=2),
        now=fixed_now,
    )

    assert len(fake_sender.messages) == 1

    msg = fake_sender.messages[0]

    assert msg["To"] == student.email
    assert b.room_code in msg.get_content()
    assert notify.SENT == fake_sender.messages


def test_default_identity():
    """TC-UT-05: Συμβατότητα uid token."""
    dependencies.identity_provider = (
        dependencies.StoreIdentityProvider()
    )

    assert auth.current_user("uid:1001") == (
        store.get_student("1001")
    )


def test_invalid_default_identity():
    """TC-UT-06: Άκυρα tokens."""
    dependencies.identity_provider = (
        dependencies.StoreIdentityProvider()
    )

    assert auth.current_user("") is None
    assert auth.current_user("invalid") is None
    assert auth.current_user("uid:unknown") is None


def test_fake_identity(fake_identity):
    """TC-UT-07: Αντικαταστάσιμη ταυτοποίηση."""
    user = auth.current_user("student-token")

    assert user.id == "1001"
    assert fake_identity.calls == ["student-token"]


def test_admin_token(fake_identity, fixed_now):
    """TC-UT-08: Ταυτοποίηση μέσω admin."""
    result = admin.handle(
        {
            "token": "student-token",
            "action": "my_bookings",
        },
        now=fixed_now,
    )

    assert result["ok"] is True
    assert result["data"] == []
    assert fake_identity.calls == ["student-token"]


def test_admin_invalid_token(fake_identity, fixed_now):
    """TC-UT-09: Απόρριψη άκυρου token."""
    result = admin.handle(
        {
            "token": "invalid",
            "user": "9001",
            "action": "report",
            "week": "2026-11-02",
        },
        now=fixed_now,
    )

    assert result["ok"] is False
    assert fake_identity.calls == ["invalid"]