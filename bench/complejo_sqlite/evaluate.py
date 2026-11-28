"""Evaluate a candidate scaffold with the trusted test files."""
import argparse
from pathlib import Path

from harness import frozen, package_files, run_suite, summarize, write_json


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--work", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    ids = []
    try:
        files, test_ids = frozen("public", "hidden")
        ids = test_ids["public"] + test_ids["hidden"]
        result = run_suite(package_files(args.work / "durableq"),
                           files["public"] | files["hidden"], ids)
    except (OSError, ValueError) as exc:
        result = summarize(ids, [], None, False, "")
        result["error"] = str(exc)
    write_json(args.output, result)
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
