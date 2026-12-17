"""Αντικαταστάσιμη υπηρεσία ταυτοποίησης."""

from __future__ import annotations

import os
from datetime import datetime, timezone

import httpx

from . import dependencies
from . import store
from .models import Student


def current_user(token: str) -> Student | None:
    return dependencies.identity_provider.current_user(token)


class InstitutionIdentityProvider:
    """HTTP adapter for the documented institutional /userinfo contract."""

    def __init__(self, base_url: str | None = None, *, transport=None, timeout: float = 5.0):
        self.base_url = (base_url or os.environ.get("STUDYROOM_IDENTITY_URL", "")).rstrip("/")
        self.client = httpx.Client(base_url=self.base_url, transport=transport, timeout=timeout)

    def userinfo(self, token: str) -> dict | None:
        try:
            response = self.client.get("/userinfo", headers={"Authorization": f"Bearer {token}"})
        except httpx.TimeoutException as exc:
            raise TimeoutError("Identity service timed out") from exc
        except httpx.HTTPError as exc:
            raise ConnectionError("Identity service unavailable") from exc
        if response.status_code == 401:
            return None
        if response.status_code == 503:
            raise ConnectionError("Identity service unavailable")
        response.raise_for_status()
        payload = response.json()
        required = {"sub", "student_id", "email", "affiliation", "exp"}
        if not isinstance(payload, dict) or not required.issubset(payload):
            raise ValueError("Invalid identity contract fields")
        if not all(isinstance(payload[key], str) for key in required):
            raise ValueError("Invalid identity contract types")
        if payload["affiliation"] not in {"student", "staff"}:
            raise ValueError("Invalid affiliation")
        expiry = datetime.fromisoformat(payload["exp"].replace("Z", "+00:00"))
        if expiry.tzinfo != timezone.utc:
            raise ValueError("exp must be UTC")
        if expiry <= datetime.now(timezone.utc):
            return None
        return payload

    def current_user(self, token: str) -> Student | None:
        profile = self.userinfo(token)
        if profile is None:
            return None
        student_id = profile["student_id"]
        existing = store.get_student(student_id)
        if existing is not None:
            existing.email = profile["email"]
            existing.role = "staff" if profile["affiliation"] == "staff" else "student"
            return existing
        return Student(student_id, profile["sub"], profile["email"], role="staff" if profile["affiliation"] == "staff" else "student")
