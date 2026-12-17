from datetime import datetime
from email.message import EmailMessage
from typing import Protocol
import smtplib

from . import store
from .models import Student


class Clock(Protocol):
    def now(self) -> datetime: ...


class EmailSender(Protocol):
    def send(self, message: EmailMessage) -> None: ...


class IdentityProvider(Protocol):
    def current_user(self, token: str) -> Student | None: ...


class SystemClock:
    def now(self) -> datetime:
        # Preserve naive datetimes for compatibility with v0.1.
        return datetime.now()


class SMTPEmailSender:
    def __init__(self, host: str):
        self.host = host

    def send(self, message: EmailMessage) -> None:
        if self.host:
            with smtplib.SMTP(self.host) as smtp:
                smtp.send_message(message)


class StoreIdentityProvider:
    def current_user(self, token: str) -> Student | None:
        if not token or not token.startswith("uid:"):
            return None
        return store.get_student(token[4:])


clock: Clock = SystemClock()
identity_provider: IdentityProvider = StoreIdentityProvider()
email_sender: EmailSender | None = None


def reset_dependencies() -> None:
    global clock, identity_provider, email_sender

    clock = SystemClock()
    identity_provider = StoreIdentityProvider()
    email_sender = None