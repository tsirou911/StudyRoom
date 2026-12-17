
"""Expected failures for known black-box incidents."""

import pytest


KNOWN_FAILURES = {
    "TC-BB-18": "INC-01",
    "TC-BB-15": "INC-03",
    "TC-BB-38": "INC-04",
    "TC-BB-39": "INC-04",
    "TC-BB-40": "INC-04",
    "TC-BB-45": "INC-05",
    "TC-BB-58": "INC-06",
    "TC-BB-59": "INC-07",
    "TC-BB-86": "INC-08",
    "TC-BB-94": "INC-09",
}


def pytest_collection_modifyitems(items):
    """Mark only the ten known W6 failures as strict xfail."""
    for item in items:
        if item.path.name != "test_w06_rules.py":
            continue

        nodeid = item.nodeid.replace("_", "-")

        for test_id, incident_id in KNOWN_FAILURES.items():
            if test_id in nodeid:
                item.add_marker(
                    pytest.mark.xfail(
                        strict=True,
                        reason=incident_id,
                    )
                )
                break
