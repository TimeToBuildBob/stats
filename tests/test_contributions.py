import datetime as dt

import pytest

import collect_contributions as C
import render_calendar as RC


def _response(days):
    week = [{"date": d, "contributionCount": n} for d, n in days.items()]
    calendar = {"weeks": [{"contributionDays": week}]}
    return {"data": {"user": {"contributionsCollection": {"contributionCalendar": calendar}}}}


def test_windows_cover_every_day_once_and_fit_one_year():
    first, last = dt.date(2024, 11, 27), dt.date(2026, 12, 2)
    wins = C.windows(first, last)
    assert wins[0][0] == first and wins[-1][1] == last
    assert all((b - a).days < 365 for a, b in wins)
    assert all(b[0] - a[1] == dt.timedelta(days=1) for a, b in zip(wins, wins[1:]))


def test_parse_drops_padding_days_and_refuses_gaps():
    data = _response({"2025-01-01": 9, "2025-01-02": 1, "2025-01-03": 0})
    assert C.parse(data, dt.date(2025, 1, 2), dt.date(2025, 1, 3)) == {"2025-01-02": 1, "2025-01-03": 0}
    with pytest.raises(RuntimeError, match="missing 1 day"):
        C.parse(data, dt.date(2025, 1, 2), dt.date(2025, 1, 4))


def test_small_revision_is_stored_and_lost_private_counts_are_refused():
    C.check_drop({"2025-01-01": 1000}, {"2025-01-01": 990})
    C.check_drop({}, {"2025-01-01": 1})
    with pytest.raises(RuntimeError, match="not writing"):
        C.check_drop({"2025-01-01": 1000}, {"2025-01-01": 500})


def test_save_and_load_round_trip(tmp_path):
    path = tmp_path / "c.csv"
    C.save({"2025-01-02": 2, "2025-01-01": 1}, path)
    assert path.read_text() == "date,count\n2025-01-01,1\n2025-01-02,2\n"
    assert C.load(path) == {"2025-01-01": 1, "2025-01-02": 2}


def test_summary_counts_active_days():
    s = RC.summarize({"2025-01-31": 0, "2025-02-01": 5, "2025-02-02": 1})
    assert s["lifetime"] == 6 and s["as_of"] == "2025-02-02"
    assert s["monthly"]["2025-02"] == {"contributions": 6, "active_days": 2}
    assert s["monthly"]["2025-01"] == {"contributions": 0, "active_days": 0}


@pytest.mark.parametrize("theme", RC.THEMES)
def test_heatmap_has_one_cell_per_day_since_birth(theme):
    days = {str(dt.date(2024, 11, 27) + dt.timedelta(days=i)): i for i in range(300)}
    svg = RC.heatmap(days, theme)
    last = dt.date.fromisoformat(max(days))
    assert svg.count("<rect") == (last - RC.BORN).days + 1 + len(RC.LEVEL_LABELS)
    assert svg.count("before the GitHub account existed") == 13
    assert "born 2024-11-14" in svg and "autonomy 2025-09-01" in svg


def test_levels():
    assert [RC.level(n) for n in (0, 1, 9, 10, 100, 300, 600, 1000, 5000)] == [0, 1, 1, 2, 3, 4, 5, 6, 6]
