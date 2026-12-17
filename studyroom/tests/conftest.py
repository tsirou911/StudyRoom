from datetime import datetime, timedelta

import pytest


def pytest_addoption(parser):
    parser.addoption("--req", action="store", default=None, help="Run only tests linked to requirement IDs (comma-separated)")


def pytest_collection_modifyitems(config, items):
    selected = config.getoption("--req")
    if not selected:
        return
    requested = {part.strip() for part in selected.split(",") if part.strip()}
    keep, deselect = [], []
    for item in items:
        marker = item.get_closest_marker("req")
        linked = {str(value) for value in marker.args} if marker else set()
        (keep if linked & requested else deselect).append(item)
    items[:] = keep
    config.hook.pytest_deselected(items=deselect)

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
