#!/usr/bin/env python3
"""Check that all .json and .py files in a directory can be parsed.

The Python files are only compiled, never executed.
"""

import argparse
import json
import sys
from pathlib import Path


def validate(path: Path):
    """Return a description of the problem, or None if the file is valid."""
    try:
        if path.suffix == ".json":
            json.loads(path.read_text(encoding="utf-8"))
        else:
            compile(path.read_bytes(), str(path), "exec")
    except json.JSONDecodeError as e:
        return f"line {e.lineno}, column {e.colno}: {e.msg}"
    except SyntaxError as e:
        location = f"line {e.lineno}: " if e.lineno else ""
        source = f"\n         {e.text.strip()}" if e.text and e.text.strip() else ""
        return f"{location}{e.msg}{source}"
    except (OSError, ValueError) as e:
        return str(e)
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="Directory containing the custom files")
    directory = parser.parse_args().directory

    if not directory.is_dir():
        print(f"ERROR: Directory {directory} does not exist.", file=sys.stderr)
        return 1

    valid = True
    for path in sorted(p for p in directory.rglob("*") if p.suffix in (".json", ".py") and p.is_file()):
        problem = validate(path)
        if problem:
            valid = False
            print(f"ERROR: {path.relative_to(directory)}: {problem}", file=sys.stderr)
    return 0 if valid else 1


if __name__ == "__main__":
    sys.exit(main())
