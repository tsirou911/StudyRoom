from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from threading import Barrier, BrokenBarrierError

import pytest

from studyroom import booking, store, waitlist
from studyroom.models import CANCELLED


@pytest.mark.req("FR-06", "ΚΡ7", "INC-01")
def test_simultaneous_requests_cannot_confirm_overlapping_bookings(monkeypatch):
    """TC-INC01-01: simultaneous requests for the pilot's Β-1 slot."""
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


@pytest.mark.req("FR-06", "ΚΡ7", "INC-01")
def test_partial_overlap_is_rejected_but_adjacent_slot_is_allowed():
    """TC-INC01-02: partial overlap is rejected and adjacency is allowed."""
    now = datetime(2026, 11, 15, 20)
    start = datetime(2026, 11, 26, 10)
    booking.create_booking("1001", "Β-2", start, 2, now=now)
    with pytest.raises(booking.BookingError, match="ήδη κρατημένη"):
        booking.create_booking("1003", "Β-2", start + timedelta(hours=1), 1, now=now)
    adjacent = booking.create_booking("1003", "Β-2", start + timedelta(hours=2), 1, now=now)
    assert adjacent.start == start + timedelta(hours=2)


@pytest.mark.req("FR-06", "FR-40", "FR-41", "FR-42", "ΚΡ17", "ΚΡ18", "ΚΡ19", "ΚΡ20")
def test_concurrent_queue_processing_promotes_only_first_entry():
    """TC-INC01-03: concurrent queue processing preserves FIFO."""
    now = datetime(2026, 11, 3, 10)
    start = now + timedelta(hours=2)
    original = booking.create_booking("1002", "Β-1", start, now=now)
    first = waitlist.join("1001", "Β-1", start, now=now)
    second = waitlist.join("1003", "Β-1", start, now=now)
    original.status = CANCELLED
    gate = Barrier(2, timeout=5)

    def process():
        gate.wait()
        return waitlist.process("Β-1", start.date(), now=now)

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(process), pool.submit(process)]
        promoted = [entry for future in futures for entry in future.result(timeout=5)]
    assert promoted == [first]
    assert first.status == "booked"
    assert second.status == "waiting"
    assert store.get_booking(first.booking_id).student_id == "1001"
    booking.cancel_booking(first.booking_id, "1001", now=now)
    assert second.status == "booked"


@pytest.mark.req("API1", "FR-06", "ΚΡ7", "INC-01")
def test_api_and_desk_share_the_booking_guard(monkeypatch):
    """TC-INC01-04: an API request and a desk request compete for one slot."""
    from fastapi.testclient import TestClient

    from studyroom import admin, api

    now = datetime(2026, 11, 3, 10)
    start = datetime(2026, 11, 3, 12)
    monkeypatch.setitem(api.app.dependency_overrides, api.get_now, lambda: now)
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
    body = {"room": "Β-1", "start": start.isoformat()}

    with TestClient(api.app) as client, ThreadPoolExecutor(max_workers=2) as pool:
        def mobile():
            start_requests.wait()
            return client.post("/bookings", json=body, headers={"Authorization": "Bearer student-token"}).status_code

        def desk():
            start_requests.wait()
            return admin.handle({"action": "book", "user": "1002", **body}, now=now)["ok"]

        api_result, desk_result = pool.submit(mobile), pool.submit(desk)
        status, confirmed = api_result.result(timeout=5), desk_result.result(timeout=5)

    assert (status == 201) != confirmed
    assert status in (201, 409)
    assert len(store.bookings_for_room("Β-1", start.date())) == 1
