from datetime import date, timedelta
from unittest.mock import Mock

import pytest

from studyroom import admin, booking, penalties, reports, rules, store
from studyroom.models import Room


STAFF_ACTIONS = [
    "staff_checkin",
    "add_room",
    "disable_room",
    "unblock",
    "report",
    "load_calendar",
]


@pytest.fixture
def admin_spies(monkeypatch):
    spies = {
        "staff_checkin": Mock(),
        "add_room": Mock(),
        "disable_room": Mock(
            return_value=Room("Β-1", 4)
        ),
        "unblock": Mock(),
        "report": Mock(return_value=[]),
        "load_calendar": Mock(return_value=2),
    }

    monkeypatch.setattr(
        booking, "check_in", spies["staff_checkin"]
    )
    monkeypatch.setattr(
        store, "add_room", spies["add_room"]
    )
    monkeypatch.setattr(
        store, "get_room", spies["disable_room"]
    )
    monkeypatch.setattr(
        penalties, "unblock", spies["unblock"]
    )
    monkeypatch.setattr(
        reports, "weekly_occupancy", spies["report"]
    )
    monkeypatch.setattr(
        rules, "load_exam_calendar", spies["load_calendar"]
    )

    return spies


@pytest.fixture
def make_request(tmp_path):
    def factory(action, token="staff-token"):
        requests = {
            "staff_checkin": {
                "booking": "BK-TEST",
            },
            "add_room": {
                "code": "TEST-1",
                "capacity": 4,
                "floor": 2,
                "accessible": True,
            },
            "disable_room": {
                "code": "Β-1",
            },
            "unblock": {
                "student": "1001",
            },
            "report": {
                "week": "2026-11-04",
            },
            "load_calendar": {
                "path": str(tmp_path / "calendar.csv"),
            },
        }

        return {
            "action": action,
            "token": token,
            **requests[action],
        }

    return factory


@pytest.mark.parametrize("action", STAFF_ACTIONS)
@pytest.mark.parametrize(
    "token,lang,expected_ok,expected_message",
    [
        (
            "student-token",
            "el",
            False,
            "Δεν επιτρέπεται",
        ),
        (
            "student-token",
            "en",
            False,
            "Forbidden",
        ),
        (
            "staff-token",
            "en",
            True,
            None,
        ),
        (
            "uid:999999",
            "el",
            False,
            "Άγνωστος χρήστης",
        ),
        (
            "",
            "el",
            False,
            "Άγνωστος χρήστης",
        ),
        (
            "invalid-token",
            "el",
            False,
            "Άγνωστος χρήστης",
        ),
    ],
    ids=[
        "student-el",
        "student-en",
        "staff",
        "unknown",
        "empty",
        "malformed",
    ],
)
def test_staff_permissions(
    action,
    token,
    lang,
    expected_ok,
    expected_message,
    fake_identity,
    admin_spies,
    make_request,
    fixed_now,
):
    """TC-AD-01: Authentication και authorization."""

    store.get_student("1001").lang = lang
    store.get_student("9001").lang = lang

    request = make_request(action, token)

    result = admin.handle(request, now=fixed_now)

    assert result["ok"] is expected_ok
    assert fake_identity.calls == [token]

    if expected_message is not None:
        assert result["message"] == expected_message

    for name, spy in admin_spies.items():
        expected_calls = int(
            expected_ok and name == action
        )
        assert spy.call_count == expected_calls


def test_staff_checkin_delegation(
    admin_spies,
    make_request,
    fake_clock,
    fixed_now,
):
    """TC-AD-02: Προώθηση χρόνου και staff flag."""

    fake_clock.advance(minutes=5)
    request = make_request("staff_checkin")

    result = admin.handle(request)

    assert result["ok"] is True

    admin_spies["staff_checkin"].assert_called_once_with(
        "BK-TEST",
        "9001",
        by_staff=True,
        now=fixed_now + timedelta(minutes=5),
    )


def test_add_room_delegation(
    admin_spies,
    make_request,
    fixed_now,
):
    """TC-AD-03: Προώθηση στοιχείων αίθουσας."""

    result = admin.handle(
        make_request("add_room"),
        now=fixed_now,
    )

    assert result["ok"] is True

    spy = admin_spies["add_room"]
    spy.assert_called_once()

    room = spy.call_args.args[0]

    assert room.code == "TEST-1"
    assert room.capacity == 4
    assert room.floor == 2
    assert room.accessible is True
    assert room.active is True


def test_disable_room_delegation(
    admin_spies,
    make_request,
    fixed_now,
):
    """TC-AD-04: Απενεργοποίηση σωστής αίθουσας."""

    result = admin.handle(
        make_request("disable_room"),
        now=fixed_now,
    )

    assert result["ok"] is True

    spy = admin_spies["disable_room"]
    spy.assert_called_once_with("Β-1")

    assert spy.return_value.active is False


def test_unblock_delegation(
    admin_spies,
    make_request,
    fixed_now,
):
    """TC-AD-05: Προώθηση σωστού φοιτητή."""

    result = admin.handle(
        make_request("unblock"),
        now=fixed_now,
    )

    assert result["ok"] is True

    admin_spies["unblock"].assert_called_once_with(
        "1001"
    )


def test_report_delegation(
    admin_spies,
    make_request,
    fixed_now,
):
    """TC-AD-06: Κανονικοποίηση εβδομάδας."""

    expected_data = [
        {"room": "Β-1", "occupancy": 25.0}
    ]

    admin_spies["report"].return_value = expected_data

    result = admin.handle(
        make_request("report"),
        now=fixed_now,
    )

    assert result["ok"] is True
    assert result["data"] == expected_data

    admin_spies["report"].assert_called_once_with(
        date(2026, 11, 2)
    )


def test_load_calendar_delegation(
    admin_spies,
    make_request,
    fixed_now,
):
    """TC-AD-07: Προώθηση διαδρομής ημερολογίου."""

    store.get_student("9001").lang = "en"

    request = make_request("load_calendar")

    result = admin.handle(
        request,
        now=fixed_now,
    )

    assert result["ok"] is True
    assert result["message"] == "2 periods"

    admin_spies["load_calendar"].assert_called_once_with(
        request["path"]
    )