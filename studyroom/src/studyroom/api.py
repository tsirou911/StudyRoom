"""HTTP API for the StudyRoom mobile client (API1–API6)."""

from datetime import datetime
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field

from . import auth, booking, dependencies, waitlist
from .models import Booking, Student

app = FastAPI(title="StudyRoom API", version="0.2.0")
bearer = HTTPBearer(auto_error=False)


def get_now() -> datetime:
    """Clock dependency intentionally overridable by API tests."""
    return dependencies.clock.now()


class BookingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    room: str = Field(min_length=1)
    start: datetime
    hours: int = Field(default=1, ge=1, le=2)
    members: list[str] = Field(default_factory=list)


def _student(credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]) -> Student:
    if credentials is None:
        raise HTTPException(status_code=401, detail="Missing bearer token")
    try:
        student = auth.current_user(credentials.credentials)
    except TimeoutError as exc:
        raise HTTPException(status_code=504, detail="Identity service timeout") from exc
    except ConnectionError as exc:
        raise HTTPException(status_code=503, detail="Identity service unavailable") from exc
    if student is None:
        raise HTTPException(status_code=401, detail="Invalid bearer token")
    return student


CurrentStudent = Annotated[Student, Depends(_student)]
Now = Annotated[datetime, Depends(get_now)]


def _booking_payload(item: Booking) -> dict:
    return {
        "id": item.id,
        "room": item.room_code,
        "start": item.start.isoformat(),
        "hours": item.hours,
        "status": item.status,
    }


def _domain_error(exc: booking.BookingError) -> HTTPException:
    message = str(exc)
    if message == "Δεν βρέθηκε η κράτηση":
        return HTTPException(status_code=404, detail=message)
    return HTTPException(status_code=409, detail=message)


@app.post("/bookings", status_code=status.HTTP_201_CREATED)
def create_booking_api(body: BookingRequest, student: CurrentStudent, now: Now):
    try:
        item = booking.create_booking(student.id, body.room, body.start, body.hours, body.members, now=now)
    except booking.BookingError as exc:
        raise _domain_error(exc) from exc
    return _booking_payload(item)


@app.get("/bookings")
def list_bookings(student: CurrentStudent, now: Now):
    return [_booking_payload(item) for item in booking.my_bookings(student.id, now=now)]


@app.delete("/bookings/{booking_id}")
def cancel_booking_api(booking_id: str, student: CurrentStudent, now: Now):
    try:
        item = booking.cancel_booking(booking_id, student.id, now=now)
    except booking.BookingError as exc:
        raise _domain_error(exc) from exc
    return {"id": item.id, "status": item.status}


@app.post("/bookings/{booking_id}/checkin")
def checkin_api(booking_id: str, student: CurrentStudent, now: Now):
    try:
        item = booking.check_in(booking_id, student.id, now=now)
    except booking.BookingError as exc:
        raise _domain_error(exc) from exc
    return {"id": item.id, "status": item.status}


@app.post("/waitlist", status_code=status.HTTP_201_CREATED)
def join_waitlist(body: BookingRequest, student: CurrentStudent, now: Now):
    try:
        entry = waitlist.join(student.id, body.room, body.start, body.hours, body.members, now=now)
    except booking.BookingError as exc:
        raise _domain_error(exc) from exc
    return {"id": entry.id, "status": entry.status}


@app.delete("/waitlist/{entry_id}")
def leave_waitlist(entry_id: str, student: CurrentStudent):
    try:
        entry = waitlist.leave(entry_id, student.id)
    except booking.BookingError as exc:
        if "not found" in str(exc).lower():
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        raise _domain_error(exc) from exc
    return {"id": entry.id, "status": entry.status}
