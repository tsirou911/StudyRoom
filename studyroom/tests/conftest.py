from datetime import datetime, timedelta

import pytest

from studyroom import dependencies, notify, rules, seed, store, waitlist


class FakeClock:
    def __init__(self, current):
        self.current = current

    def now(self):
        return self.current

    def advance(self, **kwargs):
        self.current += timedelta(**kwargs)


class FakeEmailSender:
    def __init__(self):
        self.messages = []

    def send(self, message):
        self.messages.append(message)


class FakeIdentityProvider:
    def __init__(self):
        self.users = {}
        self.calls = []

    def current_user(self, token):
        self.calls.append(token)
        return self.users.get(token)


@pytest.fixture
def fixed_now():
    return datetime(2026, 11, 3, 10, 0)


@pytest.fixture
def now(fixed_now):
    return fixed_now


@pytest.fixture(autouse=True)
def fresh_store():
    store.reset()
    waitlist.reset()
    seed.load()

    try:
        yield
    finally:
        waitlist.reset()
        store.reset()

@pytest.fixture
def fake_clock(fixed_now):
    return FakeClock(fixed_now)


@pytest.fixture
def fake_sender():
    return FakeEmailSender()


@pytest.fixture
def fake_identity(fresh_store):
    fake = FakeIdentityProvider()
    fake.users["student-token"] = store.get_student("1001")
    fake.users["staff-token"] = store.get_student("9001")
    return fake


@pytest.fixture(autouse=True)
def isolated_state(
    fresh_store,
    fake_clock,
    fake_sender,
    fake_identity,
):
    dependencies.reset_dependencies()
    notify.SENT.clear()
    rules.EXAM_PERIODS.clear()

    dependencies.clock = fake_clock
    dependencies.email_sender = fake_sender
    dependencies.identity_provider = fake_identity

    try:
        yield
    finally:
        dependencies.reset_dependencies()
        notify.SENT.clear()
        rules.EXAM_PERIODS.clear()
