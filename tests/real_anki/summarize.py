"""Prints a run's results.json as a short report.

    python summarize.py RESULTS.json
"""
from __future__ import annotations

import json
import sys


def main() -> None:
    results = json.load(open(sys.argv[1]))
    print(json.dumps(results["environment"]))
    for record in results["scenarios"]:
        print(f"{record['status']:>10}  {record['name']}  ({record['seconds']} s)")
        for name, value in record["metrics"].items():
            print(f"{'':12}{name}: {value}")
        for note in record["notes"]:
            print(f"{'':12}note: {note}")
        for failure in record["failures"]:
            print(f"{'':12}FAILED: " + failure.replace("\n", f"\n{'':14}"))


if __name__ == "__main__":
    main()
