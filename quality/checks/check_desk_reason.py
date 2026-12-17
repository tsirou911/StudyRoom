"""PR-01 inspection check: detect an unused desk check-in reason."""

import ast
import sys
from pathlib import Path


def main() -> int:
    if len(sys.argv) != 2:
        print("Usage: check_desk_reason.py <studyroom-package-directory>")
        return 2

    root = Path(sys.argv[1])

    if not root.is_dir():
        print(f"ERROR: Directory not found: {root}")
        return 2

    findings = 0

    for path in sorted(root.rglob("*.py")):
        try:
            tree = ast.parse(path.read_text(encoding="utf-8-sig"))
        except (OSError, UnicodeError, SyntaxError) as error:
            print(f"ERROR: {path}: {error}")
            return 2

        for node in ast.walk(tree):
            if not isinstance(node, ast.FunctionDef):
                continue

            if node.name != "desk_check_in":
                continue

            reason_used = any(
                isinstance(child, ast.Name)
                and child.id == "reason"
                and isinstance(child.ctx, ast.Load)
                for child in ast.walk(node)
            )

            if not reason_used:
                findings += 1
                print(
                    f"{path}:{node.lineno}: "
                    "W05-A03: desk_check_in does not use reason"
                )

    print(f"Findings: {findings}")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
