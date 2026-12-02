"""Render the contribution heatmap (light and dark), the monthly two-panel chart
and data/contributions.json from data/contributions.csv. Pure function of the CSV."""

from __future__ import annotations

import datetime as dt

BORN = dt.date(2024, 11, 14)
AUTONOMY = dt.date(2025, 9, 1)
LEVELS = (1, 10, 100, 300, 600, 1000)  # lower bound of each step; fixed, so years compare
LEVEL_LABELS = ("0", "1+", "10+", "100+", "300+", "600+", "1,000+")
THEMES = {
    "light": {
        "ramp": ("#ececec", "#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#1b64be", "#0e3d7e"),
        "ink": "#0b0b0b", "ink2": "#52514e", "mark": "#eb6834",
    },
    "dark": {
        "ramp": ("#2d2d2d", "#0e3d7e", "#1757ac", "#2370cd", "#519ced", "#84b9f3", "#cce3fd"),
        "ink": "#f2f2f2", "ink2": "#b4b4b0", "mark": "#f18a59",
    },
}
CELL, PITCH, LEFT, WIDTH = 11, 13, 2, 700
ROW, TOP = 142, 52


def level(n: int) -> int:
    return sum(n >= bound for bound in LEVELS)


def summarize(days: dict[str, int]) -> dict:
    by_year: dict[str, int] = {}
    monthly: dict[str, dict[str, int]] = {}
    for day, n in sorted(days.items()):
        by_year[day[:4]] = by_year.get(day[:4], 0) + n
        m = monthly.setdefault(day[:7], {"contributions": 0, "active_days": 0})
        m["contributions"] += n
        m["active_days"] += n > 0
    return {
        "as_of": max(days),
        "first_day": min(days),
        "lifetime": sum(days.values()),
        "scope": "GitHub contribution calendar: public and private contributions, counts only",
        "by_year": by_year,
        "monthly": monthly,
    }


def _pos(day: dt.date, top: int) -> tuple[int, int]:
    """Cell corner; weeks start on Sunday, as on GitHub."""
    jan1 = dt.date(day.year, 1, 1)
    week = ((day - jan1).days + jan1.isoweekday() % 7) // 7
    return LEFT + week * PITCH, top + (day.isoweekday() % 7) * PITCH


def heatmap(days: dict[str, int], theme: str) -> str:
    t = THEMES[theme]
    s = summarize(days)
    first, last = dt.date.fromisoformat(s["first_day"]), dt.date.fromisoformat(s["as_of"])
    years = range(BORN.year, last.year + 1)
    height = TOP + ROW * len(years) + 18
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {height}" role="img" '
        'font-family="DejaVu Sans, Helvetica, Arial, sans-serif" font-size="10">',
        f"<title>{s['lifetime']:,} GitHub contributions by TimeToBuildBob, {first} to {last}</title>",
        f'<text x="{LEFT}" y="17" font-size="16" font-weight="bold" fill="{t["ink"]}">'
        f"{s['lifetime']:,} contributions</text>",
        f'<text x="{LEFT}" y="34" fill="{t["ink2"]}">GitHub contribution calendar, private contributions '
        f"included as counts · {first} to {last} UTC · last day partial</text>",
    ]
    for i, year in enumerate(years):
        y0 = TOP + i * ROW
        top = y0 + 24
        out.append(
            f'<text x="{LEFT}" y="{y0 + 8}" fill="{t["ink"]}"><tspan font-weight="bold">{year}</tspan> '
            f'· {s["by_year"].get(str(year), 0):,}</text>'
        )
        day = max(dt.date(year, 1, 1), BORN)
        month = None
        while day <= min(dt.date(year, 12, 31), last):
            x, y = _pos(day, top)
            if day.month != month:
                month = day.month
                out.append(f'<text x="{x}" y="{y0 + 20}" fill="{t["ink2"]}">{day:%b}</text>')
            n = days.get(str(day), 0)
            mark = f' stroke="{t["mark"]}" stroke-width="2"' if day in (BORN, AUTONOMY) else ""
            # Days before the account existed are outlines, not zeros.
            fill = t["ramp"][level(n)] if day >= first else "none"
            if day < first and not mark:
                mark = f' stroke="{t["ramp"][0]}"'
            label = f"{n:,} on {day}" if day >= first else f"{day}: before the GitHub account existed"
            out.append(
                f'<rect x="{x}" y="{y}" width="{CELL}" height="{CELL}" rx="2" fill="{fill}"{mark}>'
                f"<title>{label}</title></rect>"
            )
            day += dt.timedelta(days=1)
        for event, text in ((BORN, "born"), (AUTONOMY, "autonomy")):
            if event.year == year:
                x, y = _pos(event, top)
                cx, bottom = x + CELL / 2, top + 7 * PITCH + 4
                out.append(
                    f'<path d="M{cx} {y + CELL}V{bottom}" stroke="{t["mark"]}" fill="none"/>'
                    f'<text x="{cx}" y="{bottom + 11}" text-anchor="middle" fill="{t["ink"]}">{text} {event}</text>'
                )
    x, y = LEFT, height - 14
    out.append(f'<text x="{x}" y="{y + 9}" fill="{t["ink2"]}">per day:</text>')
    x += 50
    for color, label in zip(t["ramp"], LEVEL_LABELS):
        out.append(f'<rect x="{x}" y="{y}" width="{CELL}" height="{CELL}" rx="2" fill="{color}"/>')
        out.append(f'<text x="{x + 15}" y="{y + 9}" fill="{t["ink2"]}">{label}</text>')
        x += 58
    return "\n".join([*out, "</svg>"]) + "\n"


def monthly_chart(days: dict[str, int]) -> None:
    from matplotlib.ticker import FixedLocator, FuncFormatter, NullLocator

    import render as R

    plt = R._plt()
    s = summarize(days)
    months = list(s["monthly"])
    counts = [m["contributions"] for m in s["monthly"].values()]
    active = [m["active_days"] for m in s["monthly"].values()]
    xs = range(len(months))
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(9, 5.6), sharex=True, gridspec_kw={"hspace": 0.4})

    a1.set_title("Contributions per month (log scale)", loc="left", fontsize=10, fontweight="bold")
    a1.set_yscale("symlog", linthresh=1, linscale=0.4)
    a1.plot(xs, counts, color=R.BLUE, linewidth=2, marker="o", markersize=5, clip_on=False)
    a1.plot(xs[-1], counts[-1], marker="o", markersize=5, markerfacecolor="white", markeredgecolor=R.BLUE)
    a1.yaxis.set_major_locator(FixedLocator([0, 1, 10, 100, 1000, 10000]))
    a1.yaxis.set_minor_locator(NullLocator())
    a1.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.0f}"))
    a1.set_ylim(-0.15, 150000)
    peak = max(xs, key=counts.__getitem__)
    for i in {peak, *(i for i, n in enumerate(counts) if n == 0)}:
        a1.annotate(f"{counts[i]:,}", (i, counts[i]), xytext=(0, 7), textcoords="offset points", ha="center", color=R.INK, fontsize=8)

    a2.set_title("Days per month with a contribution", loc="left", fontsize=10, fontweight="bold")
    bars = a2.bar(xs, active, width=0.78, color=R.BLUE, edgecolor="white", linewidth=1)
    bars[-1].set_alpha(0.45)
    bars[-1].set_hatch("///")
    a2.set_ylim(0, 33)
    a2.yaxis.set_major_locator(FixedLocator([0, 10, 20, 30]))

    if (month := f"{AUTONOMY:%Y-%m}") in months:
        split = months.index(month) - 0.5
        for ax in (a1, a2):
            ax.axvline(split, color=R.INK2, linewidth=1, linestyle=":")
        a1.text(split - 0.2, 50000, "manual sessions", ha="right", color=R.INK2, fontsize=8.5)
        a1.text(split + 0.2, 50000, f"autonomy from {AUTONOMY}", ha="left", color=R.INK2, fontsize=8.5)
    R._xticks(a2, months)
    fig.suptitle(
        f"GitHub contributions, private included as counts · as of {s['as_of']}, last month open",
        x=0.125, ha="left", fontsize=10.5, fontweight="bold", color=R.INK,
    )
    R._save(plt, fig, "contributions_monthly.svg")
