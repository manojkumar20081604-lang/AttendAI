"""Scan Python sources for hardcoded credential-like assignments."""

import re
from pathlib import Path

PATTERNS = [
    r"password\s*=\s*[\"\'](?!YOUR_|your_|<|{|$)[\w\-]{8,}",
    r"api_key\s*=\s*[\"\'](?!YOUR_|your_|<|{|$)[\w\-]{8,}",
    r"secret\s*=\s*[\"\'](?!YOUR_|your_|<|{|$)[\w\-]{8,}",
]


def main():
    issues = []
    for py_file in Path(".").rglob("*.py"):
        if ".venv" in str(py_file) or "tests" in str(py_file):
            continue
        if "node_modules" in str(py_file):
            continue
        try:
            with open(py_file, "r", encoding="utf-8") as handle:
                content = handle.read()
        except (OSError, UnicodeDecodeError):
            continue
        for lineno, line in enumerate(content.split("\n"), 1):
            for pattern in PATTERNS:
                if re.search(pattern, line, re.IGNORECASE):
                    issues.append(f"{py_file}:{lineno}")

    if issues:
        print("WARNING: Potential hardcoded credentials found:")
        for issue in issues[:10]:
            print(f"  - {issue}")
    else:
        print("No hardcoded credentials detected")


if __name__ == "__main__":
    main()
