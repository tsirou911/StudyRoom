import pytest

from studyroom import admin, store


@pytest.mark.parametrize(
    "request_data",
    [
        {"action": "disable_room", "code": "Β-1"},
        {"action": "unblock", "student": "1001"},
        {"action": "report", "week": "2026-11-02"},
        {"action": "load_calendar", "path": "unused.csv"},
    ],
)
def test_student_staff_action_characterization(
    request_data,
):
    """TC-CH-04: Existing staff authorization."""
    student = store.get_student("1001")
    student.lang = "en"

    result = admin.handle(
        {"user": "1001", **request_data}
    )

    assert result == {
        "ok": False,
        "message": "Forbidden",
    }


def test_staff_disable_room_characterization():
    """TC-CH-05: Existing room disabling."""
    result = admin.handle(
        {
            "user": "9001",
            "action": "disable_room",
            "code": "Β-1",
        }
    )

    assert result["ok"] is True
    assert store.get_room("Β-1").active is False


def test_staff_report_characterization():
    """TC-CH-06: Existing occupancy report."""
    result = admin.handle(
        {
            "user": "9001",
            "action": "report",
            "week": "2026-11-02",
        }
    )

    assert result["ok"] is True
    assert result["data"]["Β-1"] == 0.0


def test_staff_unblock_characterization():
    """TC-CH-07: Existing unblock action."""
    result = admin.handle(
        {
            "user": "9001",
            "action": "unblock",
            "student": "1001",
        }
    )

    assert result["ok"] is True
    assert store.get_student("1001").blocked_until is None


def test_staff_load_calendar_characterization(tmp_path):
    """TC-CH-08: Existing calendar import."""
    from studyroom import rules

    path = tmp_path / "calendar.csv"
    path.write_text(
        "start,end\n2026-11-02,2026-11-07\n",
        encoding="utf-8",
    )

    try:
        result = admin.handle(
            {
                "user": "9001",
                "action": "load_calendar",
                "path": str(path),
            }
        )

        assert result["ok"] is True
        assert len(rules.EXAM_PERIODS) == 1
    finally:
        rules.EXAM_PERIODS.clear()