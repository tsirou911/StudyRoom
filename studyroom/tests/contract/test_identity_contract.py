from datetime import datetime, timedelta, timezone
import os

import httpx
import pytest

from studyroom.auth import InstitutionIdentityProvider


def profile(affiliation="student", exp=None):
    return {"sub": "Test User", "student_id": "1001", "email": "1001@uni.example.edu",
            "affiliation": affiliation,
            "exp": (exp if isinstance(exp, str) else (exp or datetime.now(timezone.utc) + timedelta(hours=1)).isoformat())}


class FakeIdentityService:
    def __init__(self, status=200, body=None):
        self.status, self.body = status, body or profile()
        self.requests = []

    def __call__(self, request):
        self.requests.append(request)
        return httpx.Response(self.status, json=self.body)


@pytest.fixture(params=["fake", "real"], ids=["fake-contract", "institution-service"])
def provider(request):
    if request.param == "fake":
        service = FakeIdentityService()
        return InstitutionIdentityProvider("https://identity.test", transport=httpx.MockTransport(service)), service
    base_url = os.getenv("STUDYROOM_IDENTITY_URL")
    if not base_url:
        pytest.skip("STUDYROOM_IDENTITY_URL is not configured; institution test access was not provided")
    return InstitutionIdentityProvider(base_url), None


@pytest.mark.contract
def test_CT_01_userinfo_fields_types_exp_and_bearer(provider):
    client, service = provider
    data = client.userinfo("contract-token")
    assert set(data) >= {"sub", "student_id", "email", "affiliation", "exp"}
    assert all(isinstance(data[key], str) for key in ("sub", "student_id", "email", "affiliation", "exp"))
    assert data["affiliation"] in {"student", "staff"}
    assert datetime.fromisoformat(data["exp"]).utcoffset() == timedelta(0)
    if service:
        assert service.requests[0].headers["authorization"] == "Bearer contract-token"


@pytest.mark.contract
@pytest.mark.parametrize("status", [401, 503])
def test_CT_02_documented_identity_error_codes(status):
    service = FakeIdentityService(status=status)
    client = InstitutionIdentityProvider("https://identity.test", transport=httpx.MockTransport(service))
    if status == 401:
        assert client.userinfo("expired-token") is None
    else:
        with pytest.raises(ConnectionError):
            client.userinfo("token")


@pytest.mark.contract
def test_CT_03_expired_token_resolves_to_unauthenticated():
    service = FakeIdentityService(body=profile(exp=datetime.now(timezone.utc) - timedelta(seconds=1)))
    client = InstitutionIdentityProvider("https://identity.test", transport=httpx.MockTransport(service))
    assert client.userinfo("expired-token") is None


@pytest.mark.contract
def test_CT_04_rejects_non_utc_exp():
    local = datetime.now().astimezone().replace(tzinfo=None).isoformat()
    service = FakeIdentityService(body=profile(exp=local))
    client = InstitutionIdentityProvider("https://identity.test", transport=httpx.MockTransport(service))
    with pytest.raises(ValueError, match="UTC"):
        client.userinfo("token")


@pytest.mark.contract
def test_CT_05_rejects_missing_field():
    service = FakeIdentityService(body={"sub": "User"})
    client = InstitutionIdentityProvider("https://identity.test", transport=httpx.MockTransport(service))
    with pytest.raises(ValueError, match="fields"):
        client.userinfo("token")
