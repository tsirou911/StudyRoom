
from datetime import datetime, timedelta

import pytest

from studyroom import rules, store
from studyroom.models import Student
from studyroom import (
    BookingError,
    cancel_booking,
    check_in,
    create_booking,
    sweep_no_shows,
)


TUE = (2026, 11, 3)


def at(day, h, m=0, s=0):
    return datetime(*day, h, m, s)


# ΚΡ1 — Ωράριο καθημερινής


@pytest.mark.parametrize(
    "hour,hours,ok",
    [
        pytest.param(7, 1, False, id="TC-BB-01"),
        pytest.param(8, 1, True, id="TC-BB-02"),
        pytest.param(21, 1, True, id="TC-BB-04"),
        pytest.param(22, 1, False, id="TC-BB-05"),
    ],
)
def test_kr01_weekday_hours(hour, hours, ok):
    request_time = at(TUE, 6)
    start = at(TUE, hour)

    if ok:
        booking = create_booking(
            "1001", "Α-1", start, hours, now=request_time
        )
        assert booking.status == "active"
        assert booking.start == start
        assert booking.hours == hours
    else:
        with pytest.raises(
            BookingError, match="Εκτός ωραρίου βιβλιοθήκης"
        ):
            create_booking(
                "1001", "Α-1", start, hours, now=request_time
            )


# ΚΡ9 — Άνω χρονικό όριο check-in

@pytest.mark.parametrize(
    "m,s,ok",
    [
        pytest.param(14, 59, True, id="TC-BB-17"),
        pytest.param(15, 0, True, id="TC-BB-18"),
        pytest.param(15, 1, False, id="TC-BB-19"),
    ],
)
def test_kr09_checkin_window(now, m, s, ok):
    booking = create_booking(
        "1001", "Α-1", at(TUE, 12), 1, now=now
    )
    checkin_time = at(TUE, 12, m, s)

    if ok:
        result = check_in(
            booking.id, "1001", now=checkin_time
        )
        assert result.status == "checked_in"
        assert result.checked_in_at == checkin_time
        assert result.checked_in_by == "1001"
    else:
        with pytest.raises(
            BookingError, match="Έληξε το περιθώριο check-in"
        ):
            check_in(
                booking.id, "1001", now=checkin_time
            )

        assert booking.status == "active"
        assert booking.checked_in_at is None


# ΚΡ3 — Ακριβώς δύο ώρες ημερησίως

def test_kr03_daily_limit_exact_TC_BB_36(now):
    first = create_booking(
        "1002", "Α-2", at(TUE, 12), 1, now=now
    )
    second = create_booking(
        "1002", "Β-1", at(TUE, 14), 1, now=now
    )

    assert first.status == "active"
    assert second.status == "active"
    assert first.hours + second.hours == 2


# ΚΡ3 — Υπέρβαση ημερήσιου ορίου

def test_kr03_daily_limit_exceeded_TC_BB_23(now):
    first = create_booking(
        "1002", "Α-2", at(TUE, 12), 2, now=now
    )

    with pytest.raises(
        BookingError, match="ημερήσιο όριο"
    ):
        create_booking(
            "1002", "Β-1", at(TUE, 15), 1, now=now
        )

    assert first.status == "active"


# ΚΡ7 — Επικάλυψη κρατήσεων ίδιας αίθουσας

def test_kr07_conflict_TC_BB_26(now):
    first = create_booking(
        "1003", "Β-2", at(TUE, 12), 2, now=now
    )

    with pytest.raises(
        BookingError, match="Η αίθουσα είναι ήδη κρατημένη"
    ):
        create_booking(
            "1004", "Β-2", at(TUE, 13), 1, now=now
        )

    assert first.status == "active"


# ΚΡ8 — Μη εξουσιοδοτημένη ακύρωση

def test_negative_authorization_TC_BB_30(now):
    booking = create_booking(
        "1001", "Α-1", at(TUE, 14), 1, now=now
    )

    with pytest.raises(
        BookingError, match="Δεν βρέθηκε η κράτηση"
    ):
        cancel_booking(
            booking.id, "1002", now=now
        )

    assert booking.status == "active"
    assert booking.cancelled_at is None


# ΚΡ4 — Άνοιγμα κρατήσεων επόμενης εβδομάδας

@pytest.mark.parametrize(
    "hour,minute,second,ok",
    [
        pytest.param(7, 59, 59, True, id="TC-BB-06"),
        pytest.param(8, 0, 0, True, id="TC-BB-07"),
        pytest.param(8, 0, 1, True, id="TC-BB-08"),
    ],
)
@pytest.mark.req("AL2", "FR-05", "ΚΡ4")
def test_kr04_next_week_opening(hour, minute, second, ok):
    request_time = datetime(
        2026, 11, 2, hour, minute, second
    )
    start = datetime(2026, 11, 9, 12, 0)

    if ok:
        booking = create_booking(
            "1001", "Α-1", start, 1, now=request_time
        )
        assert booking.status == "active"
        assert booking.start == start
    else:
        with pytest.raises(
            BookingError,
            match="Οι κρατήσεις για αυτή την ημέρα δεν έχουν ανοίξει",
        ):
            create_booking(
                "1001", "Α-1", start, 1, now=request_time
            )


@pytest.mark.parametrize(
    "hour,minute,second,ok",
    [
        pytest.param(19, 59, 59, False, id="TC-BB-108"),
        pytest.param(20, 0, 0, True, id="TC-BB-109"),
        pytest.param(20, 0, 1, True, id="TC-BB-110"),
    ],
)
@pytest.mark.smoke
@pytest.mark.req("AL2", "FR-05", "ΚΡ4")
def test_kr04_sunday_opening_boundary(hour, minute, second, ok):
    request_time = datetime(2026, 11, 8, hour, minute, second)
    start = datetime(2026, 11, 16, 12, 0)
    if ok:
        assert create_booking("1001", "Α-1", start, 1, now=request_time).status == "active"
    else:
        with pytest.raises(BookingError, match="δεν έχουν ανοίξει"):
            create_booking("1001", "Α-1", start, 1, now=request_time)


# ΚΡ8 — Οριακές τιμές ακύρωσης

@pytest.mark.parametrize(
    "hour,minute,expected_status",
    [
        pytest.param(11, 1, "late_cancel", id="TC-BB-14"),
        pytest.param(11, 0, "cancelled", id="TC-BB-15"),
        pytest.param(10, 59, "cancelled", id="TC-BB-16"),
    ],
)
def test_kr08_cancellation_boundary(
    now, hour, minute, expected_status
):
    booking = create_booking(
        "1001", "Α-1", at(TUE, 12), 1, now=now
    )

    cancellation_time = at(TUE, hour, minute)

    result = cancel_booking(
        booking.id, "1001", now=cancellation_time
    )

    assert result.status == expected_status
    assert result.cancelled_at == cancellation_time


# ΚΡ9 — Check-in από μη μέλος της κράτησης

def test_negative_checkin_authorization_TC_BB_31(now):
    booking = create_booking(
        "1001", "Α-1", at(TUE, 12), 1, now=now
    )

    with pytest.raises(
        BookingError, match="Δεν είστε μέλος της κράτησης"
    ):
        check_in(
            booking.id, "1002", now=at(TUE, 12, 5)
        )

    assert booking.status == "active"
    assert booking.checked_in_at is None
    assert booking.checked_in_by is None


# ΚΡ1 — Η βιβλιοθήκη είναι κλειστή την Κυριακή

def test_kr01_sunday_TC_BB_33(now):
    with pytest.raises(
        BookingError, match="Η βιβλιοθήκη είναι κλειστή"
    ):
        create_booking(
            "1001",
            "Α-1",
            datetime(2026, 11, 8, 12, 0),
            1,
            now=now,
        )


# ΚΡ4 — Απαγορεύεται η κράτηση στο παρελθόν

def test_kr04_past_booking_TC_BB_34(now):
    with pytest.raises(
        BookingError, match="Η ώρα έχει περάσει"
    ):
        create_booking(
            "1001", "Α-1", at(TUE, 9), 1, now=now
        )


# ΚΡ6 — Χωρητικότητα αίθουσας 4 ατόμων

@pytest.mark.parametrize(
    "size,ok",
    [
        pytest.param(3, True, id="TC-BB-09"),
        pytest.param(4, True, id="TC-BB-10"),
        pytest.param(5, False, id="TC-BB-11"),
    ],
)
def test_kr06_capacity_four(now, size, ok):
    store.add_student(
        Student("1005", "Test Student", "1005@uni.example.edu")
    )

    members = ["1002", "1003", "1004", "1005"][:size - 1]

    if ok:
        booking = create_booking(
            "1001", "Β-1", at(TUE, 12), 1,
            members=members, now=now
        )
        assert booking.status == "active"
        assert len(booking.members) + 1 == size
    else:
        with pytest.raises(
            BookingError, match="χωρητικότητα"
        ):
            create_booking(
                "1001", "Β-1", at(TUE, 12), 1,
                members=members, now=now
            )


# ΚΡ6 — Ελάχιστο μέγεθος ομάδας σε εξάρα αίθουσα

@pytest.mark.parametrize(
    "size,ok",
    [
        pytest.param(2, False, id="TC-BB-12"),
        pytest.param(3, True, id="TC-BB-13"),
        pytest.param(4, True, id="TC-BB-37"),
    ],
)
def test_kr06_minimum_group(now, size, ok):
    members = ["1002", "1003", "1004"][:size - 1]

    if ok:
        booking = create_booking(
            "1001", "Γ-1", at(TUE, 12), 1,
            members=members, now=now
        )
        assert booking.status == "active"
        assert len(booking.members) + 1 == size
    else:
        with pytest.raises(
            BookingError, match="τουλάχιστον 3 ατόμων"
        ):
            create_booking(
                "1001", "Γ-1", at(TUE, 12), 1,
                members=members, now=now
            )


# ΚΡ6 / Φ4 — Εγκυρότητα αναγνωριστικών μελών

@pytest.mark.parametrize(
    "members",
    [
        pytest.param(
            ["1002", "1002"], id="TC-BB-38"
        ),
        pytest.param(
            ["1001", "1002"], id="TC-BB-39"
        ),
        pytest.param(
            ["9999", "1002"], id="TC-BB-40"
        ),
    ],
)
def test_kr06_invalid_member_ids(now, members):
    before = len(store.all_bookings())

    with pytest.raises(BookingError):
        create_booking(
            "1001", "Β-1", at(TUE, 12), 1,
            members=members, now=now
        )

    assert len(store.all_bookings()) == before


# ΚΡ2 — Επιτρεπόμενη διάρκεια κράτησης

@pytest.mark.parametrize(
    "hours,ok",
    [
        pytest.param(0, False, id="TC-BB-41"),
        pytest.param(1, True, id="TC-BB-42"),
        pytest.param(2, True, id="TC-BB-43"),
        pytest.param(3, False, id="TC-BB-44"),
        pytest.param(1.5, False, id="TC-BB-45"),
    ],
)
def test_kr02_duration(now, hours, ok):
    if ok:
        booking = create_booking(
            "1001", "Α-1", at(TUE, 12),
            hours, now=now
        )
        assert booking.status == "active"
        assert booking.hours == hours
    else:
        with pytest.raises(BookingError):
            create_booking(
                "1001", "Α-1", at(TUE, 12),
                hours, now=now
            )


# ΚΡ2 — Έναρξη ακριβώς στην αρχή της ώρας

@pytest.mark.parametrize(
    "start",
    [
        pytest.param(
            at(TUE, 11, 59, 59), id="TC-BB-46"
        ),
        pytest.param(
            at(TUE, 12, 0, 1), id="TC-BB-47"
        ),
        pytest.param(
            at(TUE, 12, 30), id="TC-BB-48"
        ),
    ],
)
def test_kr02_invalid_start(now, start):
    with pytest.raises(
        BookingError, match="αρχή της ώρας"
    ):
        create_booking(
            "1001", "Α-1", start, 1, now=now
        )


# ΚΡ1 — Ωράριο Σαββάτου 10:00–18:00

@pytest.mark.parametrize(
    "hour,ok",
    [
        pytest.param(9, False, id="TC-BB-49"),
        pytest.param(10, True, id="TC-BB-50"),
        pytest.param(11, True, id="TC-BB-51"),
        pytest.param(16, True, id="TC-BB-52"),
        pytest.param(17, True, id="TC-BB-53"),
        pytest.param(18, False, id="TC-BB-54"),
    ],
)
def test_kr01_saturday_hours(now, hour, ok):
    start = datetime(2026, 11, 7, hour)

    if ok:
        booking = create_booking(
            "1001", "Α-1", start, 1, now=now
        )
        assert booking.status == "active"
        assert booking.start == start
    else:
        with pytest.raises(
            BookingError, match="Εκτός ωραρίου"
        ):
            create_booking(
                "1001", "Α-1", start, 1, now=now
            )


# ΚΡ3 — Όριο 3 ωρών κατά την εξεταστική

@pytest.mark.parametrize(
    "extra_hours,ok",
    [
        pytest.param(1, True, id="TC-BB-55"),
        pytest.param(2, False, id="TC-BB-21"),
    ],
)
def test_kr03_exam_limit(
    now, monkeypatch, extra_hours, ok
):
    day = at(TUE, 12).date()

    monkeypatch.setattr(
        rules, "EXAM_PERIODS", [(day, day)]
    )

    first = create_booking(
        "1001", "Α-1", at(TUE, 12), 2, now=now
    )

    if ok:
        second = create_booking(
            "1001", "Α-2", at(TUE, 15),
            extra_hours, now=now
        )
        assert first.hours + second.hours == 3
        assert second.status == "active"
    else:
        with pytest.raises(
            BookingError, match="ημερήσιο όριο"
        ):
            create_booking(
                "1001", "Α-2", at(TUE, 15),
                extra_hours, now=now
            )


# ΚΡ3 / Υ3 — Δικαιούχος προσβασιμότητας

@pytest.mark.parametrize(
    "extra_hours,ok",
    [
        pytest.param(1, True, id="TC-BB-56"),
        pytest.param(2, False, id="TC-BB-57"),
    ],
)
def test_kr03_accessibility_limit(
    now, extra_hours, ok
):
    first = create_booking(
        "1004", "Α-1", at(TUE, 12), 2, now=now
    )

    if ok:
        second = create_booking(
            "1004", "Α-2", at(TUE, 15),
            extra_hours, now=now
        )
        assert first.hours + second.hours == 3
        assert second.status == "active"
    else:
        with pytest.raises(
            BookingError, match="ημερήσιο όριο"
        ):
            create_booking(
                "1004", "Α-2", at(TUE, 15),
                extra_hours, now=now
            )


# ΚΡ3 — Όριο βάσει ημερομηνίας κράτησης

def test_kr03_future_day_limit_TC_BB_58(now):
    tomorrow = datetime(2026, 11, 4, 12)

    first = create_booking(
        "1001", "Α-1", tomorrow, 2, now=now
    )

    assert first.status == "active"

    with pytest.raises(
        BookingError, match="ημερήσιο όριο"
    ):
        create_booking(
            "1001",
            "Α-2",
            tomorrow + timedelta(hours=3),
            1,
            now=now,
        )


# ΚΡ5 — Πρόωρο άνοιγμα αίθουσας Α-ΙΣ

@pytest.mark.parametrize(
    "request_time,ok",
    [
        pytest.param(
            datetime(2026, 11, 5, 23, 59, 59),
            False, id="TC-BB-59"
        ),
        pytest.param(
            datetime(2026, 11, 6, 0, 0, 0),
            True, id="TC-BB-60"
        ),
        pytest.param(
            datetime(2026, 11, 6, 0, 0, 1),
            True, id="TC-BB-61"
        ),
    ],
)
def test_kr05_accessible_early_opening(request_time, ok):
    start = datetime(2026, 11, 9, 12)

    if ok:
        booking = create_booking(
            "1004", "Α-ΙΣ", start, 1,
            now=request_time
        )
        assert booking.status == "active"
        assert booking.start == start
    else:
        with pytest.raises(
            BookingError, match="δεν έχουν ανοίξει"
        ):
            create_booking(
                "1004", "Α-ΙΣ", start, 1,
                now=request_time
            )


# ΚΡ5 — Όριο 5 ημερών για μη δικαιούχους

@pytest.mark.parametrize(
    "days,ok",
    [
        pytest.param(4, True, id="TC-BB-62"),
        pytest.param(5, True, id="TC-BB-63"),
        pytest.param(6, False, id="TC-BB-64"),
    ],
)
def test_kr05_non_accessible_window(days, ok):
    request_time = datetime(2026, 11, 4, 10)

    if days == 4:
        request_time = datetime(2026, 11, 2, 10)

    start = (
        request_time.replace(hour=12)
        + timedelta(days=days)
    )

    if ok:
        booking = create_booking(
            "1001", "Α-ΙΣ", start, 1,
            now=request_time
        )
        assert booking.status == "active"
    else:
        with pytest.raises(
            BookingError, match="πρώτα στους δικαιούχους"
        ):
            create_booking(
                "1001", "Α-ΙΣ", start, 1,
                now=request_time
            )


# ΚΡ9 — Κατώτερο χρονικό όριο check-in

@pytest.mark.parametrize(
    "offset,ok",
    [
        pytest.param(-601, False, id="TC-BB-65"),
        pytest.param(-600, True, id="TC-BB-66"),
        pytest.param(-599, True, id="TC-BB-67"),
    ],
)
def test_kr09_lower_checkin_boundary(now, offset, ok):
    booking = create_booking(
        "1001", "Α-1", at(TUE, 12), 1, now=now
    )

    checkin_time = (
        booking.start + timedelta(seconds=offset)
    )

    if ok:
        result = check_in(
            booking.id, "1001", now=checkin_time
        )
        assert result.status == "checked_in"
        assert result.checked_in_at == checkin_time
    else:
        with pytest.raises(
            BookingError, match="Πολύ νωρίς"
        ):
            check_in(
                booking.id, "1001", now=checkin_time
            )

        assert booking.status == "active"
        assert booking.checked_in_at is None


# ΚΡ9 — Check-in από δηλωμένο μέλος ομάδας

def test_kr09_member_checkin_TC_BB_68(now):
    booking = create_booking(
        "1001", "Α-1", at(TUE, 12), 1,
        members=["1002"], now=now
    )

    result = check_in(
        booking.id, "1002", now=at(TUE, 12, 5)
    )

    assert result.status == "checked_in"
    assert result.checked_in_by == "1002"
    assert result.student_id == "1001"


# ΚΡ8–ΚΡ10 — Μη έγκυρες μεταβάσεις καταστάσεων

@pytest.mark.parametrize(
    "state,action",
    [
        pytest.param(
            "checked_in", "cancel", id="TC-BB-69"
        ),
        pytest.param(
            "checked_in", "checkin", id="TC-BB-70"
        ),
        pytest.param(
            "cancelled", "cancel", id="TC-BB-71"
        ),
        pytest.param(
            "cancelled", "checkin", id="TC-BB-72"
        ),
        pytest.param(
            "no_show", "cancel", id="TC-BB-73"
        ),
        pytest.param(
            "no_show", "checkin", id="TC-BB-74"
        ),
        pytest.param(
            "late_cancel", "cancel", id="TC-BB-75"
        ),
        pytest.param(
            "late_cancel", "checkin", id="TC-BB-76"
        ),
    ],
)
def test_invalid_state_transitions(now, state, action):
    booking = create_booking(
        "1001", "Α-1", at(TUE, 12), 1, now=now
    )

    if state == "checked_in":
        check_in(
            booking.id, "1001", now=at(TUE, 12)
        )
        action_time = at(TUE, 12, 1)

    elif state == "cancelled":
        cancel_booking(
            booking.id, "1001", now=at(TUE, 10, 30)
        )
        action_time = at(TUE, 12)

    elif state == "late_cancel":
        cancel_booking(
            booking.id, "1001", now=at(TUE, 11, 30)
        )
        action_time = at(TUE, 12)

    else:
        sweep_no_shows(now=at(TUE, 12, 16))
        action_time = at(TUE, 12, 17)

    assert booking.status == state

    before = (
        booking.status,
        booking.cancelled_at,
        booking.checked_in_at,
        booking.checked_in_by,
    )

    with pytest.raises(
        BookingError, match="ενεργή|ακυρωθεί"
    ):
        if action == "cancel":
            cancel_booking(
                booking.id, "1001", now=action_time
            )
        else:
            check_in(
                booking.id, "1001", now=action_time
            )

    after = (
        booking.status,
        booking.cancelled_at,
        booking.checked_in_at,
        booking.checked_in_by,
    )

    assert after == before


# ΚΡ10 — Αυτόματη καταγραφή χαμένης κράτησης

def test_kr10_no_show_boundary_TC_BB_77(now):
    booking = create_booking(
        "1001", "Α-1", at(TUE, 12), 1, now=now
    )

    sweep_no_shows(now=at(TUE, 12, 15))

    assert booking.status == "active"

    missed = sweep_no_shows(
        now=at(TUE, 12, 16)
    )

    assert booking.status == "no_show"
    assert booking in missed


# ΚΡ10 — Κράτηση με check-in δεν γίνεται χαμένη

def test_kr10_checked_in_not_missed_TC_BB_78(now):
    booking = create_booking(
        "1001", "Α-1", at(TUE, 12), 1, now=now
    )

    check_in(
        booking.id, "1001", now=at(TUE, 12, 5)
    )

    missed = sweep_no_shows(
        now=at(TUE, 12, 16)
    )

    assert booking.status == "checked_in"
    assert booking not in missed


# ΚΡ10 — Η χαμένη κράτηση δεν καταγράφεται δεύτερη φορά

def test_kr10_no_show_idempotence_TC_BB_79(now):
    booking = create_booking(
        "1001", "Α-1", at(TUE, 12), 1, now=now
    )

    first = sweep_no_shows(
        now=at(TUE, 12, 16)
    )
    second = sweep_no_shows(
        now=at(TUE, 12, 17)
    )

    assert booking in first
    assert booking not in second
    assert booking.status == "no_show"


# ΚΡ11 — Βοηθητική προετοιμασία χαμένων κρατήσεων

def prepare_missed_bookings(count):
    for i in range(count):
        start = datetime(2026, 11, 2 + i, 12)

        create_booking(
            "1001", "Α-1", start, 1,
            now=start - timedelta(hours=2)
        )

        sweep_no_shows(
            now=start + timedelta(minutes=16)
        )


# ΚΡ11 — Όριο αποκλεισμού

@pytest.mark.parametrize(
    "count,blocked",
    [
        pytest.param(2, False, id="TC-BB-80"),
        pytest.param(3, True, id="TC-BB-81"),
    ],
)
@pytest.mark.req("AL1", "FR-14", "ΚΡ11")
def test_kr11_block_threshold(count, blocked):
    prepare_missed_bookings(count)

    student = store.get_student("1001")

    if blocked:
        recorded_at = datetime(2026, 11, 4, 12, 16)

        assert student.blocked_until == (
            recorded_at + timedelta(days=14)
        )
    else:
        assert student.blocked_until is None


# ΚΡ11 — Ακριβής στιγμή λήξης αποκλεισμού

@pytest.mark.parametrize(
    "offset,ok",
    [
        pytest.param(-1, False, id="TC-BB-82"),
        pytest.param(0, True, id="TC-BB-83"),
        pytest.param(1, True, id="TC-BB-84"),
    ],
)
@pytest.mark.smoke
@pytest.mark.req("AL1", "FR-14", "FR-15", "ΚΡ11")
def test_kr11_block_expiry(offset, ok):
    prepare_missed_bookings(3)

    expiry = datetime(2026, 11, 18, 12, 16)
    request_time = expiry + timedelta(seconds=offset)
    start = datetime(2026, 11, 18, 15)

    if ok:
        booking = create_booking(
            "1001", "Α-1", start, 1,
            now=request_time
        )
        assert booking.status == "active"
    else:
        with pytest.raises(
            BookingError, match="αποκλεισμό"
        ):
            create_booking(
                "1001", "Α-1", start, 1,
                now=request_time
            )


# ΚΡ11 — Αυτόματη ακύρωση λόγω αποκλεισμού

@pytest.mark.req("AL1", "FR-14", "FR-22", "ΚΡ11")
def test_kr11_auto_cancellation_TC_BB_85():
    future = create_booking(
        "1001",
        "Α-2",
        datetime(2026, 11, 6, 14),
        1,
        now=datetime(2026, 11, 2, 9)
    )

    prepare_missed_bookings(3)

    assert future.status == "auto_cancelled"

    assert future.cancelled_at == datetime(
        2026, 11, 4, 12, 16
    )

    assert store.get_student(
        "1001"
    ).blocked_until == datetime(
        2026, 11, 18, 12, 16
    )


# ΚΡ11 — Κυλιόμενο παράθυρο 30 ημερών

@pytest.mark.parametrize(
    "offset,blocked",
    [
        pytest.param(-1, False, id="TC-BB-86"),
        pytest.param(0, True, id="TC-BB-87"),
        pytest.param(1, True, id="TC-BB-88"),
    ],
)
def test_kr11_rolling_window(offset, blocked):
    recorded_at = (
        datetime(2026, 12, 2, 12)
        - timedelta(seconds=offset)
    )

    starts = [
        datetime(2026, 11, 2, 12),
        datetime(2026, 12, 1, 12),
        datetime(2026, 12, 2, 11),
    ]

    for start in starts[:2]:
        booking = create_booking(
            "1001", "Α-1", start, 1,
            now=start - timedelta(hours=2)
        )

        sweep_no_shows(
            now=start + timedelta(minutes=16)
        )

        assert booking.status == "no_show"

    third = create_booking(
        "1001", "Α-1", starts[2], 1,
        now=starts[2] - timedelta(hours=2)
    )

    sweep_no_shows(now=recorded_at)

    assert third.status == "no_show"

    student = store.get_student("1001")

    if blocked:
        assert student.blocked_until == (
            recorded_at + timedelta(days=14)
        )
    else:
        assert student.blocked_until is None


# ΚΡ8 / ΚΡ11 — Εκπρόθεσμες ακυρώσεις

@pytest.mark.req("AL1", "FR-14", "ΚΡ11")
def test_late_cancellations_count_TC_BB_89():
    for day in (2, 3, 4):
        start = datetime(2026, 11, day, 12)

        booking = create_booking(
            "1001", "Α-1", start, 1,
            now=start - timedelta(hours=2)
        )

        result = cancel_booking(
            booking.id,
            "1001",
            now=start - timedelta(minutes=30)
        )

        assert result.status == "late_cancel"

    assert store.get_student(
        "1001"
    ).blocked_until == datetime(
        2026, 11, 18, 11, 30
    )


# ΚΡ8 / ΚΡ11 — Έγκαιρες ακυρώσεις

def test_timely_cancellations_not_missed_TC_BB_90():
    for day in (2, 3, 4):
        start = datetime(2026, 11, day, 12)

        booking = create_booking(
            "1001", "Α-1", start, 1,
            now=start - timedelta(hours=3)
        )

        result = cancel_booking(
            booking.id,
            "1001",
            now=start - timedelta(hours=2)
        )

        assert result.status == "cancelled"

    assert store.get_student(
        "1001"
    ).blocked_until is None


# ΚΡ7 — Επικάλυψη κρατήσεων ίδιου φοιτητή

def test_kr07_student_overlap_TC_BB_91(now):
    first = create_booking(
        "1001", "Α-1", at(TUE, 12), 1,
        now=now
    )

    before = len(store.all_bookings())

    with pytest.raises(
        BookingError,
        match="Έχετε ήδη κράτηση αυτή την ώρα"
    ):
        create_booking(
            "1001", "Α-2", at(TUE, 12), 1,
            now=now
        )

    assert first.status == "active"
    assert len(store.all_bookings()) == before


# ΚΡ7 — Διαδοχικές κρατήσεις χωρίς επικάλυψη

def test_kr07_adjacent_bookings_TC_BB_92(now):
    first = create_booking(
        "1001", "Α-1", at(TUE, 12), 1,
        now=now
    )

    second = create_booking(
        "1001", "Α-1", at(TUE, 13), 1,
        now=now
    )

    assert first.end == second.start
    assert first.status == "active"
    assert second.status == "active"


# ΚΡ7 — Απελευθέρωση αίθουσας μετά από ακύρωση


def test_cancelled_room_reusable_TC_BB_93(now):
    first = create_booking(
        "1001", "Α-1", at(TUE, 14), 1,
        now=now
    )

    cancel_booking(
        first.id, "1001", now=at(TUE, 11)
    )

    second = create_booking(
        "1002", "Α-1", at(TUE, 14), 1,
        now=at(TUE, 11, 5)
    )

    assert first.status == "cancelled"
    assert second.status == "active"
    assert first.room_code == second.room_code
    assert first.start == second.start



# ΚΡ9 / Φ6 — Μη εξουσιοδοτημένο staff check-in


def test_staff_authorization_TC_BB_94(now):
    booking = create_booking(
        "1001", "Α-1", at(TUE, 12), 1,
        now=now
    )

    with pytest.raises(BookingError):
        check_in(
            booking.id,
            "1002",
            now=at(TUE, 12, 5),
            by_staff=True
        )

    assert booking.status == "active"
    assert booking.checked_in_at is None
    assert booking.checked_in_by is None



# Ε6.5 — Άγνωστος φοιτητής και άγνωστη αίθουσα


@pytest.mark.parametrize(
    "student_id,room_code,message",
    [
        pytest.param(
            "9999",
            "Α-1",
            "Άγνωστος φοιτητής",
            id="TC-BB-95"
        ),
        pytest.param(
            "1001",
            "UNKNOWN",
            "Η αίθουσα δεν είναι διαθέσιμη",
            id="TC-BB-96"
        ),
    ],
)
def test_unknown_entities(
    now, student_id, room_code, message
):
    before = len(store.all_bookings())

    with pytest.raises(
        BookingError, match=message
    ):
        create_booking(
            student_id,
            room_code,
            at(TUE, 12),
            1,
            now=now
        )

    assert len(store.all_bookings()) == before



# Ε6.5 — Άγνωστο αναγνωριστικό κράτησης


@pytest.mark.parametrize(
    "action",
    [
        pytest.param("cancel", id="TC-BB-97"),
        pytest.param("checkin", id="TC-BB-98"),
    ],
)
def test_unknown_booking(now, action):
    before = len(store.all_bookings())

    with pytest.raises(
        BookingError, match="Δεν βρέθηκε η κράτηση"
    ):
        if action == "cancel":
            cancel_booking(
                "UNKNOWN", "1001", now=now
            )
        else:
            check_in(
                "UNKNOWN", "1001", now=now
            )

    assert len(store.all_bookings()) == before
