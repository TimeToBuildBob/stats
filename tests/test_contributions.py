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
    assert "born 2024-11-14" in svg and "always on 2025-09-01" in svg
    assert "human-authored" not in svg  # no human series given, no legend for it


@pytest.mark.parametrize("theme", RC.THEMES)
def test_human_commits_are_a_separate_series(theme):
    days = {str(dt.date(2024, 11, 27) + dt.timedelta(days=i)): 2 for i in range(400)}
    human = {"2024-11-14": (2, 0), "2024-12-05": (40, 12)}
    svg = RC.heatmap(days, theme, human)
    assert svg == RC.heatmap(days, theme, human)  # pure
    # Bob's total is unchanged; the human counts only appear in tooltips.
    assert "800 contributions" in svg.split("</text>")[0]
    assert "2024-11-14: before the GitHub account existed; 2 commits by Erik" in svg
    assert "2 on 2024-12-05; 40 commits by Erik in Bob's brain repo, 12 made with Bob" in svg
    t = RC.THEMES[theme]["human"]
    assert svg.count(f'fill="{t[0]}">') == 1 and svg.count(f'fill="{t[3]}">') == 1
    assert "human-authored:" in svg and "not in the total" in svg
    assert "own schedule 2025-10-03" in svg
    # The marker outline is drawn again over the half-cell; an unmarked cell is not.
    born, plain = (svg.index(f'fill="{t[n]}">') for n in (0, 3))
    outline = f'fill="none" stroke="{RC.THEMES[theme]["mark"]}" stroke-width="2" pointer-events="none"/>'
    assert svg.count('pointer-events="none"') == 1
    assert born < svg.index(outline) < plain


def test_human_levels():
    assert [RC.human_level(n) for n in (1, 2, 3, 9, 10, 30, 99)] == [1, 1, 2, 2, 3, 4, 4]


def test_collect_human_counts_erik_commits_and_bob_trailers(tmp_path, monkeypatch):
    import os
    import subprocess

    import collect_human as H

    # Isolate every git call (including H.count) from the machine's config, hooks and repo env.
    for var in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_CONFIG", "GIT_CONFIG_PARAMETERS"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null")
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")

    def commit(author, date, msg):
        subprocess.run(["git", "-C", str(tmp_path), "-c", "user.name=x", "-c", "user.email=x@x",
                        "-c", "commit.gpgsign=false", "commit", "-q", "--no-verify", "--allow-empty",
                        f"--author={author}", "-m", msg],
                       check=True, env={**os.environ, "GIT_AUTHOR_DATE": date, "GIT_COMMITTER_DATE": date})

    subprocess.run(["git", "init", "-q", "--template=", "-b", "master", str(tmp_path)], check=True)
    erik = "Erik Bjäreholt <erik@example.org>"
    commit(erik, "2024-11-13T12:00:00Z", "before the window")
    commit(erik, "2024-11-14T23:30:00-02:00", "UTC day is the 15th")
    # Two trailers: the joined value holds \x1e, which str.splitlines() would split on.
    commit(erik, "2025-05-28T10:00:00Z", "x\n\nCo-authored-by: filip <f@x>\nCo-authored-by: Bob <bob@superuserlabs.org>")
    # Another co-author named Bob is not the agent.
    commit(erik, "2025-05-28T10:30:00Z", "y\n\nCo-authored-by: Bob Smith <bob@corp.example>")
    commit("Bob <bob@superuserlabs.org>", "2025-05-28T11:00:00Z", "Bob's own")
    commit(erik, "2025-10-01T00:00:00Z", "after the window")
    assert H.count(tmp_path) == {"2024-11-15": (1, 0), "2025-05-28": (2, 1)}
    H.save(H.count(tmp_path), tmp_path / "h.csv")
    assert H.load(tmp_path / "h.csv") == {"2024-11-15": (1, 0), "2025-05-28": (2, 1)}


def test_levels():
    assert [RC.level(n) for n in (0, 1, 9, 10, 100, 300, 600, 1000, 5000)] == [0, 1, 1, 2, 3, 4, 5, 6, 6]
