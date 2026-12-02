#!/usr/bin/env python3
"""Snapshot TimeToBuildBob's GitHub contribution calendar into data/contributions.csv.

One row per UTC day: date,count. These are the counts GitHub shows anyone on the
public profile, which include private contributions as bare counts. They are a
different unit from the ledger's metrics and are never summed with them.

GitHub can revise past days (a repo is deleted, a commit is re-attributed), so
the calendar is not month-frozen: each run stores the newest calendar, and git
history keeps every earlier version. A run that would lose more than MAX_DROP of
the lifetime total is refused: that means the token lost sight of the private
counts, not that the work went away.
"""

from __future__ import annotations

import csv
import datetime as dt
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

USER = "TimeToBuildBob"
FIRST_DAY = dt.date(2024, 11, 27)  # account created
API = "https://api.github.com/graphql"
PATH = Path(__file__).parent / "data" / "contributions.csv"
MAX_DROP = 0.02
QUERY = """query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) { contributionsCollection(from: $from, to: $to) {
    contributionCalendar { weeks { contributionDays { date contributionCount } } }
  } }
}"""


def windows(first: dt.date, last: dt.date) -> list[tuple[dt.date, dt.date]]:
    """Inclusive windows of at most 365 days (GitHub allows one year per query)."""
    out = []
    while first <= last:
        end = min(first + dt.timedelta(days=364), last)
        out.append((first, end))
        first = end + dt.timedelta(days=1)
    return out


def fetch(first: dt.date, last: dt.date, token: str, attempts: int = 4) -> dict[str, int]:
    body = {
        "query": QUERY,
        "variables": {"login": USER, "from": f"{first}T00:00:00Z", "to": f"{last}T23:59:59Z"},
    }
    req = urllib.request.Request(
        API,
        data=json.dumps(body).encode(),
        headers={"Authorization": f"Bearer {token}", "User-Agent": "TimeToBuildBob-stats"},
    )
    for attempt in range(1, attempts + 1):
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                data = json.load(resp)
        except (urllib.error.URLError, TimeoutError) as e:
            error = str(e)
        else:
            if not data.get("errors"):
                return parse(data, first, last)
            error = str(data["errors"])
        if attempt < attempts:
            time.sleep(5 * attempt)
    raise RuntimeError(f"calendar query {first}..{last} failed: {error}")


def parse(data: dict, first: dt.date, last: dt.date) -> dict[str, int]:
    """Days in [first, last]; every day must be present."""
    weeks = data["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
    days = {d["date"]: int(d["contributionCount"]) for w in weeks for d in w["contributionDays"]}
    want = [str(first + dt.timedelta(days=i)) for i in range((last - first).days + 1)]
    missing = [d for d in want if d not in days]
    if missing:
        raise RuntimeError(f"calendar is missing {len(missing)} day(s), first {missing[0]}")
    return {d: days[d] for d in want}


def load(path: Path = PATH) -> dict[str, int]:
    if not path.exists():
        return {}
    with path.open(newline="") as f:
        return {r["date"]: int(r["count"]) for r in csv.DictReader(f)}


def check_drop(old: dict[str, int], new: dict[str, int]) -> None:
    before, after = sum(old.values()), sum(new.values())
    if after < before * (1 - MAX_DROP):
        raise RuntimeError(f"lifetime total fell from {before} to {after}; not writing")


def save(days: dict[str, int], path: Path = PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["date", "count"])
        w.writerows(sorted(days.items()))


def main() -> int:
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        print("GITHUB_TOKEN is required", file=sys.stderr)
        return 2
    new: dict[str, int] = {}
    for first, last in windows(FIRST_DAY, dt.datetime.now(dt.timezone.utc).date()):
        new.update(fetch(first, last, token))
    old = load()
    check_drop(old, new)
    save(new)
    print(f"contributions: {len(new)} days, lifetime {sum(new.values())} (was {sum(old.values())})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
