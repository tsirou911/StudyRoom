"""Αντικαταστάσιμη υπηρεσία ταυτοποίησης."""

from __future__ import annotations

from . import dependencies
from .models import Student


def current_user(token: str) -> Student | None:
    return dependencies.identity_provider.current_user(token)