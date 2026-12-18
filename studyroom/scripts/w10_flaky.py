"""Run W10's randomized, repeated and timezone suites and compare JUnit results."""

import json
import os
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
OUTPUT = PROJECT.parent / "quality" / "evidence" / "w10" / "flaky_summary.json"
SEEDS = (1009, 2017, 3037, 4051, 5059)


def read_results(path, repeated=False):
    results = {}
    for case in ET.parse(path).iter("testcase"):
        name = case.attrib["name"]
        iteration = None
        if repeated:
            match = re.search(r"\[(?:(.*)-)?([123])-3\]$", name)
            if not match:
                raise ValueError(f"Unexpected repeated test name: {name}")
            iteration = int(match.group(2))
            name = name[:match.start()] + (f"[{match.group(1)}]" if match.group(1) else "")
        if case.find("failure") is not None:
            outcome = "failed"
        elif case.find("error") is not None:
            outcome = "error"
        elif case.find("skipped") is not None:
            outcome = "xfailed" if case.find("skipped").get("type") == "pytest.xfail" else "skipped"
        else:
            outcome = "passed"
        key = (case.attrib.get("classname", ""), name, iteration)
        if key in results:
            raise ValueError(f"Duplicate test: {key}")
        results[key] = outcome
    return results


def main():
    runs = [(f"seed-{seed}", [f"--randomly-seed={seed}"], None, False) for seed in SEEDS]
    runs += [("repeat-3", ["--randomly-seed=6067", "--count=3"], None, True)]
    runs += [(f"tz-{zone.replace('/', '-')}", ["--randomly-seed=1009"], zone, False)
             for zone in ("UTC", "Pacific/Auckland")]
    records, baseline, differences = [], None, []
    with tempfile.TemporaryDirectory() as tmp:
        for label, options, zone, repeated in runs:
            report = Path(tmp) / f"{label}.xml"
            env = os.environ.copy()
            env["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
            env.pop("TZ", None)
            if zone:
                env["TZ"] = zone
            command = [sys.executable, "-m", "pytest", "-o", "addopts=", "-q", "-p", "pytest_randomly",
                       "-p", "pytest_repeat", *options, f"--junitxml={report}"]
            run = subprocess.run(command, cwd=PROJECT, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
            if not report.exists():
                raise RuntimeError(f"{label} produced no report: {run.stderr[-2000:]}")
            outcomes = read_results(report, repeated)
            if baseline is None:
                baseline = {(cls, name): value for (cls, name, _), value in outcomes.items()}
            seen = set()
            for (cls, name, iteration), outcome in outcomes.items():
                # Pytest represents an empty parameter ID as [] without repetition.
                if repeated and (cls, name) not in baseline and (cls, name + "[]") in baseline:
                    name += "[]"
                seen.add((cls, name))
                expected = baseline.get((cls, name))
                if outcome != expected:
                    differences.append({"run": label, "test": f"{cls}::{name}", "iteration": iteration,
                                        "baseline": expected, "observed": outcome})
            for cls, name in sorted(set(baseline) - seen):
                differences.append({"run": label, "test": f"{cls}::{name}", "observed": "missing"})
            records.append({"run": label, "options": options, "TZ": zone, "exit_code": run.returncode,
                            "outcomes": dict(Counter(outcomes.values()))})
    result = {"platform": sys.platform, "tzset_available": hasattr(__import__("time"), "tzset"),
              "runs": records, "changed_tests": differences}
    OUTPUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return int(bool(differences) or any(row["exit_code"] for row in records))


if __name__ == "__main__":
    raise SystemExit(main())
