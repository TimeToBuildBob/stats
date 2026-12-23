#!/usr/bin/env python3
"""Count Erik's commits per UTC day in Bob's brain repo into data/human_commits.csv.

Bob's first commits were made from Erik's account, so the contribution calendar
misses them. This file is the human-authored series the heatmap draws in a second
colour. It is never added to Bob's totals.

Runs ON Bob's host (the brain repo is private). Only per-day integer counts leave
the host: no messages, hashes or paths. The window ends when Bob had taken over
(his own first commit is 2025-08-30), and that history is never rewritten, so a
rerun reproduces the file byte for byte.

Columns: date,commits,with_bob. ``with_bob`` is the subset of ``commits`` that
carries a ``Co-authored-by`` trailer with Bob's commit address (made together).
The match is on the address, not the name, so another co-author called Bob
is never counted.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import os
import subprocess
import sys
from pathlib import Path

PATH = Path(__file__).parent / "data" / "human_commits.csv"
ERIK_AUTHOR_REGEX = "^Erik Bj"
FIRST_DAY = dt.date(2024, 11, 14)  # Bob's first commit
LAST_DAY = dt.date(2025, 9, 30)  # Bob had taken over; later commits are not "early"
BRAIN_REF = "master"
BOB_EMAIL = "<bob@superuserlabs.org>"  # every Bob trailer in the window uses it


def count(brain: Path) -> dict[str, tuple[int, int]]:
    """{day: (commits, with_bob)} for every day in the window with a commit."""
    sep = "\x1f"
    out = subprocess.run(
        [
            "git", "-C", str(brain), "log", BRAIN_REF, "--perl-regexp", f"--author={ERIK_AUTHOR_REGEX}",
            "--date=format-local:%Y-%m-%d",
            f"--format=%ad{sep}%(trailers:key=Co-authored-by,valueonly,separator=%x1e)",
        ],
        check=True, capture_output=True, text=True, env={**os.environ, "TZ": "UTC"},
    ).stdout
    days: dict[str, list[int]] = {}
    for line in out.split("\n"):  # not splitlines(): it also splits on \x1e
        if sep not in line:
            continue
        day, trailers = line.split(sep, 1)
        if not FIRST_DAY <= dt.date.fromisoformat(day) <= LAST_DAY:
            continue
        d = days.setdefault(day, [0, 0])
        d[0] += 1
        d[1] += any(t.strip().lower().endswith(BOB_EMAIL) for t in trailers.split("\x1e"))
    return {day: (c, b) for day, (c, b) in sorted(days.items())}


def save(days: dict[str, tuple[int, int]], path: Path = PATH) -> None:
    with path.open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["date", "commits", "with_bob"])
        for day, (c, b) in sorted(days.items()):
            w.writerow([day, c, b])


def load(path: Path = PATH) -> dict[str, tuple[int, int]]:
    if not path.exists():
        return {}
    with path.open() as f:
        return {r["date"]: (int(r["commits"]), int(r["with_bob"])) for r in csv.DictReader(f)}


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--brain", type=Path, required=True, help="path to Bob's brain repo")
    days = count(p.parse_args().brain)
    save(days)
    print(f"{sum(c for c, _ in days.values())} commits ({sum(b for _, b in days.values())} with Bob) on {len(days)} days")
    return 0


if __name__ == "__main__":
    sys.exit(main())
