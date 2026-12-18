from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from threading import Barrier, BrokenBarrierError

import pytest

from studyroom import booking, store


@pytest.mark.req("FR-06", "ΚΡ7", "INC-01")
def test_simultaneous_requests_cannot_confirm_overlapping_bookings(monkeypatch):
    # The pilot's 0f649cfc and 2fffb566 both validated before either write.
    # Hold the first write briefly so the second request can reach it too.
    # A serialized implementation reaches only one write, so the barrier times out.
    writes = Barrier(2, timeout=0.3)
    start_requests = Barrier(2, timeout=5)
    add_booking = store.add_booking

    def overlapping_write(item):
        try:
            writes.wait()
        except BrokenBarrierError:
            pass
        add_booking(item)

    monkeypatch.setattr(store, "add_booking", overlapping_write)
    now = datetime(2026, 11, 15, 20)
    start = datetime(2026, 11, 23, 10)

    def request(student, members):
        start_requests.wait()
        try:
            return booking.create_booking(student, "Β-1", start, 2, members, now=now).id
        except booking.BookingError:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(request, "1001", ["2001", "2002"]),
                   pool.submit(request, "1003", ["2003", "2004", "2005"])]
        results = [future.result(timeout=5) for future in futures]

    assert sum(result is not None for result in results) == 1
    assert len(store.bookings_for_room("Β-1", start.date())) == 1
