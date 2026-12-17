"""Ειδοποιήσεις με email (Σ12, Δ3)."""

from __future__ import annotations

import os
from datetime import datetime, timedelta
from email.message import EmailMessage
from . import dependencies
from . import store

SMTP_HOST = os.environ.get("STUDYROOM_SMTP", "")
SENDER = "studyroom@library.example.edu"

SENT: list[EmailMessage] = []   # αντίγραφα όσων στάλθηκαν, για έλεγχο


def _send(to, subject, body):
    msg = EmailMessage()
    msg["From"] = SENDER
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    SENT.append(msg)
    sender = dependencies.email_sender
    if sender is None:
        sender = dependencies.SMTPEmailSender(SMTP_HOST)
    sender.send(msg)


def send_confirmation(student, booking, *, from_waitlist=False):
    if student.lang == "en":
        subject = "StudyRoom: booking confirmed"
        body = f"Room {booking.room_code}, {booking.start:%d/%m %H:%M}, {booking.hours} h."

        if from_waitlist:
            body += "\nBooking created automatically from the waitlist."

    else:
        subject = "StudyRoom: επιβεβαίωση κράτησης"
        body = f"Αίθουσα {booking.room_code}, {booking.start:%d/%m %H:%M}, {booking.hours} ώρες."

        if from_waitlist:
            body += "\nΗ κράτηση δημιουργήθηκε αυτόματα από τη λίστα αναμονής."

    _send(student.email, subject, body)

def send_waitlist_rejection(student, entry, reason):
    if student.lang == "en":
        subject = "StudyRoom: waitlist entry expired"
        body = (
            f"Room {entry.room_code}, "
            f"{entry.start:%d/%m %H:%M}.\n"
            f"Reason: {reason}"
        )
    else:
        subject = "StudyRoom: λήξη εγγραφής αναμονής"
        body = (
            f"Αίθουσα {entry.room_code}, "
            f"{entry.start:%d/%m %H:%M}.\n"
            f"Αιτία: {reason}"
        )

    _send(student.email, subject, body)
def send_block_notice(student, cancelled):
    if student.lang == "en":
        subject = "StudyRoom: account blocked"
        body = f"Blocked until {student.blocked_until:%d/%m %H:%M}. Cancelled: {len(cancelled)}."
    else:
        subject = "StudyRoom: αποκλεισμός λογαριασμού"
        body = f"Αποκλεισμός έως {student.blocked_until:%d/%m %H:%M}. Ακυρώθηκαν: {len(cancelled)}."
    _send(student.email, subject, body)


def send_reminders(now=None):
    """Υπενθύμιση μία ώρα πριν την έναρξη. Καλείται από cron κάθε 10 λεπτά."""
    now = now or dependencies.clock.now()
    count = 0
    for b in store.all_bookings():
        if b.status == "active" and now + timedelta(minutes=50) <= b.start < now + timedelta(minutes=60):
            student = store.get_student(b.student_id)
            if student.lang == "en":
                _send(student.email, "StudyRoom: reminder", f"Room {b.room_code} at {b.start:%H:%M}.")
            else:
                _send(student.email, "StudyRoom: υπενθύμιση", f"Αίθουσα {b.room_code} στις {b.start:%H:%M}.")
            count += 1
    return count
