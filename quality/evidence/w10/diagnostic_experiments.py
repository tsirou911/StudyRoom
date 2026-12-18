"""Run controlled checks against the version selected by PYTHONPATH."""

import csv
import json
from datetime import datetime
from pathlib import Path

from studyroom import booking, notify, penalties, seed, store, waitlist
from studyroom.models import Booking

notify.SMTP_HOST = ""
HISTORY = Path(__file__).resolve().parents[3] / "studyroom" / "tests" / "incidents" / "data" / "student_1002_history.csv"


def reset():
    store.reset()
    waitlist.reset()
    notify.SENT.clear()
    seed.load()


def booking_checks():
    reset()
    start = datetime(2026, 11, 23, 10)
    before_open = datetime(2026, 11, 15, 19, 59, 59)
    open_time = datetime(2026, 11, 15, 20)

    def attempt(student, when):
        try:
            booking.create_booking(student, "Β-1", start, 2, now=when)
            return "accepted"
        except booking.BookingError as error:
            return str(error)

    return {"before_open": attempt("1001", before_open), "at_open": attempt("1001", open_time),
            "serial_second": attempt("1003", open_time)}


def missed_checks():
    now = datetime(2026, 11, 19, 12, 16)
    with HISTORY.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    counts = {}
    for variant in ("all", "without_import", "without_late_cancel"):
        reset()
        for row in rows:
            if variant == "without_import" and row["source"] == "import":
                continue
            if variant == "without_late_cancel" and row["status"] == "late_cancel":
                continue
            store.add_booking(Booking("1002", row["room"], datetime.fromisoformat(row["start"]), int(row["hours"]), [],
                                      datetime.fromisoformat(row["created_at"]), id=row["id"], status=row["status"]))
        counts[variant] = penalties.count_missed("1002", now)
    return counts


if __name__ == "__main__":
    print(json.dumps({"booking": booking_checks(), "missed": missed_checks()}, ensure_ascii=False, indent=2))
