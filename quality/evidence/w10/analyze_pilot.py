"""Summarize the supplied W10 pilot logs and the student history."""

import csv
import json
import re
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

HERE = Path(__file__).parent
EVENT = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d,\d{3}) (\w{8}) (?:INFO|DEBUG)\s+studyroom\.(\w+) (.*)$")
REQUEST = re.compile(r"student=(\S+) room=(\S+) start=(\S+) hours=(\d+)")


def main():
    requests, validations, results, writes = {}, {}, {}, {}
    for line in (HERE / "INC-01_pilot_2026-11-15_2000.log").read_text(encoding="utf-8-sig").splitlines():
        event = EVENT.match(line)
        if not event:
            continue
        stamp, correlation, component, message = event.groups()
        if component == "api" and message.startswith("POST /bookings"):
            requests[correlation] = REQUEST.search(message).groups()
        elif component == "booking" and message.startswith("validate "):
            validations[correlation] = {"time": stamp, "result": message.split("result=")[-1]}
        elif component == "store" and message.startswith("add_booking "):
            writes[correlation] = {"time": stamp, "id": re.search(r"id=(\S+)", message).group(1)}
        elif component == "api" and re.match(r"\d{3} POST", message):
            results[correlation] = message[:3]

    accepted = [key for key, code in results.items() if code == "201"]
    overlaps = []
    for index, left in enumerate(accepted):
        student, room, start, hours = requests[left]
        start = datetime.fromisoformat(start)
        for right in accepted[index + 1:]:
            other, other_room, other_start, other_hours = requests[right]
            other_start = datetime.fromisoformat(other_start)
            if room == other_room and start < other_start + timedelta(hours=int(other_hours)) and other_start < start + timedelta(hours=int(hours)):
                overlaps.append({
                    "room": room,
                    "requests": [
                        {"correlation": left, "student": student, "start": start.isoformat(), "hours": int(hours),
                         "validation": validations[left], "write": writes[left]},
                        {"correlation": right, "student": other, "start": other_start.isoformat(), "hours": int(other_hours),
                         "validation": validations[right], "write": writes[right]},
                    ],
                })

    now = datetime(2026, 11, 19, 12, 16)
    since = now - timedelta(days=30)
    # History fixture lives with the regression test.
    history = HERE.parents[2] / "studyroom" / "tests" / "incidents" / "data" / "student_1002_history.csv"
    with history.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    missed = [row for row in rows if row["status"] in {"no_show", "late_cancel"}]
    current = [row["id"] for row in missed if since <= datetime.fromisoformat(row["start"]) <= now]
    old = [row["id"] for row in missed if datetime.fromisoformat(row["start"]) < since]
    result = {
        "incident_01": {"requests": len(requests), "responses": dict(Counter(results.values())), "overlaps": overlaps},
        "incident_02": {"time": now.isoformat(), "window_start": since.isoformat(), "in_window": current,
                        "outside_window": old, "count_30_days": len(current)},
    }
    (HERE / "pilot_analysis.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
