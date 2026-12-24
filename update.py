#!/usr/bin/env python3
"""Redraw the activity report and the header of the profile README. Standard library only.

GITHUB_TOKEN  reads the contribution calendar. GitHub Actions provides it, and the name of the owner.
STATS_TOKEN   reads which repositories are active and their languages. It is a fine-grained token
              for all repositories with one permission, "Metadata: read-only".

A project belongs to the field of its GitHub topic: "osint", "forensics" or "protocols". Without any of them it
counts as software development. The topic "copy" keeps a second copy of a project out of the count.

Only totals are written: the names of private repositories never reach the output.
With --offline, everything is redrawn from data/stats.json.
"""

import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.request
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from html import escape
from pathlib import Path

import shadow

DAYS = 90
LANGUAGES = 6
FIELDS = {"osint": "OSINT", "forensics": "Digital forensics", "protocols": "Devices and protocols"}
OTHER_FIELD = "Software development"

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "stats.json"
README = ROOT / "README.md"
NO_CODE, NO_PROJECTS = f"No code pushed in the last {DAYS} days.", "No projects in the last 12 months."
START, END = "<!-- report -->\n", "<!-- /report -->"

SANS = "-apple-system,BlinkMacSystemFont,'Segoe UI','Noto Sans',Helvetica,Arial,sans-serif"
MONO = "ui-monospace,SFMono-Regular,'SF Mono',Menlo,Consolas,'Liberation Mono',monospace"
THEMES = {
    "dark": {"ink": "#f0f6fc", "muted": "#9198a1", "line": "#3d444d", "grid": "#262c36", "accent": "#4493f8"},
    "light": {"ink": "#1f2328", "muted": "#59636e", "line": "#d1d9e0", "grid": "#e6eaef", "accent": "#0969da"},
}


# Data


def call(path, token, body=None):
    request = urllib.request.Request(
        "https://api.github.com" + path,
        data=json.dumps(body).encode() if body else None,
        headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json", "User-Agent": "profile-readme"},
    )
    for attempt in range(4):
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            if error.code == 401:
                raise SystemExit("GitHub rejected a token. Is STATS_TOKEN missing or expired?") from None
            if error.code < 500:
                raise
        except (urllib.error.URLError, TimeoutError):
            pass
        time.sleep(2**attempt)
    raise SystemExit(f"GitHub did not answer: {path}")


def contributions(login, token):
    query = """query($login: String!) { user(login: $login) { contributionsCollection { contributionCalendar {
        totalContributions weeks { contributionDays { date contributionCount } } } } } }"""
    answer = call("/graphql", token, {"query": query, "variables": {"login": login}})
    calendar = answer["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    days = {day["date"]: day["contributionCount"] for week in calendar["weeks"] for day in week["contributionDays"]}
    return calendar["totalContributions"], dict(sorted(days.items())[-DAYS:])


def own_repositories(login, token):
    """Every repository of the user, except forks and this one."""
    repos, page = [], 1
    while batch := call(f"/user/repos?affiliation=owner&per_page=100&page={page}", token):
        repos += batch
        page += 1
    if not any(repo["private"] for repo in repos):
        raise SystemExit("STATS_TOKEN cannot see private repositories. It needs access to all of them.")
    return [repo for repo in repos if not repo["fork"] and repo["name"] != login]


def pushed(repos, now, days):
    since = (now - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    return [repo for repo in repos if (repo["pushed_at"] or "") >= since]


def fields(repos):
    count = Counter()
    for repo in repos:
        if repo["size"] and "copy" not in repo["topics"]:
            count[next((name for topic, name in FIELDS.items() if topic in repo["topics"]), OTHER_FIELD)] += 1
    return dict(count.most_common())


def collect(now):
    login, token = os.environ["GITHUB_REPOSITORY_OWNER"], os.environ["STATS_TOKEN"]
    year, per_day = contributions(login, os.environ["GITHUB_TOKEN"])
    repos = own_repositories(login, token)
    active, size = pushed(repos, now, DAYS), Counter()
    for repo in active:
        size.update(call(f"/repos/{repo['full_name']}/languages", token))
    total = sum(size.values())
    return {
        "acquired": now.strftime("%Y-%m-%dT%H:%MZ"),
        "contributions_last_12_months": year,
        "active_repositories_last_90_days": len(active),
        "projects_by_field_last_12_months": fields(pushed(repos, now, 365)),
        "languages_percent": {name: round(100 * n / total, 1) for name, n in size.most_common(LANGUAGES)},
        "contributions_per_day": per_day,
    }


class Report:
    """The figures in the form that the drawings need."""

    def __init__(self, raw):
        data = json.loads(raw)
        self.digest = hashlib.sha256(raw).hexdigest()
        self.year = data["contributions_last_12_months"]
        self.repos = data["active_repositories_last_90_days"]
        self.fields = list(data["projects_by_field_last_12_months"].items())
        self.languages = list(data["languages_percent"].items())
        self.days = [(date.fromisoformat(day), n) for day, n in data["contributions_per_day"].items()]
        self.active_days = sum(n > 0 for _, n in self.days)
        when = datetime.strptime(data["acquired"], "%Y-%m-%dT%H:%MZ")
        self.day = when.date()
        self.stamp = f"{when.day} {when:%b %Y, %H:%M} UTC"
        self.weeks = [sum(n for _, n in self.days[i - 7 : i]) for i in range(len(self.days), 6, -7)][::-1]

    def __str__(self):
        fields = ", ".join(f"{name} {count}" for name, count in self.fields) or "none"
        languages = ", ".join(f"{name} {share:.0f}%" for name, share in self.languages) or "none"
        return (f"{self.year:,} contributions in the last 12 months. In the last {DAYS} days, {self.active_days} active days and "
                f"{self.repos} active repositories. Projects by field: {fields}. Languages: {languages}. Data as of {self.stamp}.")


# Drawing


def text(x, y, content, kind="", end=False):
    anchor = ' text-anchor="end"' if end else ""
    return f'<text x="{x:g}" y="{y:g}" class="{kind}"{anchor}>{escape(str(content), quote=False)}</text>'


def rule(y, x, right, kind="line"):
    return f'<path class="{kind}" d="M{x:g} {y:g}H{right:g}"/>'


def ticks(highest):
    """At most four round steps, from zero to the highest value or just above it."""
    size = 1
    while True:
        for step in (size, 2 * size, 5 * size):
            if 4 * step >= highest:
                return [step * i for i in range(max(1, -(-highest // step)) + 1)]
        size *= 10


def gutter(values):
    """Room at the left for the longest axis label."""
    return 12 + 7 * len(f"{ticks(max(values))[-1]:,}")


def columns(x, right, base, height, values):
    marks = ticks(max(values))
    out = ""
    for mark in marks:
        y = base - height * mark / marks[-1]
        out += rule(y, x, right, "grid" if mark else "line") + text(x - 8, y + 4, f"{mark:,}", "small", end=True)
    pitch = (right - x) / len(values)
    width = min(24, pitch - 2)
    for i, value in enumerate(values):
        if value:
            tall = height * value / marks[-1]
            r = min(4, width / 2, tall)
            out += (f'<path class="up" style="animation-delay:{0.5 * i / len(values):.2f}s" d="M{x + i * pitch + (pitch - width) / 2:.2f} {base:g}v{r - tall:.2f}'
                    f'q0 {-r:g} {r:g} {-r:g}h{width - 2 * r:.2f}q{r:g} 0 {r:g} {r:g}v{tall - r:.2f}z"/>')
    return out


def ranking(x, y, right, title, rows, unit, nothing):
    """A title and one bar for each row, longest first, with its value at the tip."""
    out = text(x, y, title, "title")
    if not rows:
        return out + text(x, y + 29, nothing)
    label = max(84, *(7 * len(name) + 14 for name, _ in rows))
    highest = max(value for _, value in rows)
    for i, (name, value) in enumerate(rows):
        middle, width = y + 25 + i * 21, max(3, (right - x - label - 38) * value / highest)
        r = min(4, width / 2)
        out += (text(x, middle + 4.5, name, "ink") + text(x + label + width + 8, middle + 4.5, f"{value:.0f}{unit}", "small")
                + f'<path class="across" style="animation-delay:{0.06 * i:.2f}s" d="M{x + label:g} {middle - 5:g}h{width - r:.1f}q{r:g} 0 {r:g} {r:g}'
                f'v{10 - 2 * r:g}q0 {r:g} {-r:g} {r:g}h{r - width:.1f}z"/>')
    return out


def svg(width, height, theme, title, body):
    c = THEMES[theme]
    style = (
        f"text{{font:13px {SANS};fill:{c['muted']}}}.ink,.title,.hero,.figure{{fill:{c['ink']}}}.title,.hero,.figure{{font-weight:600}}"
        f".hero{{font-size:64px;letter-spacing:-1.5px}}.figure{{font-size:28px}}.small{{font-size:12px;font-variant-numeric:tabular-nums}}.mono{{font:11px {MONO}}}"
        f"path{{fill:{c['accent']}}}.line,.grid,.top{{fill:none;stroke:{c['line']}}}.grid{{stroke:{c['grid']}}}.top{{stroke:{c['ink']};stroke-width:2}}"
        ".up,.across{transform-box:fill-box;animation:up .6s cubic-bezier(.2,.7,.2,1) backwards}.up{transform-origin:bottom}"
        ".across{transform-origin:left;animation-name:across}@keyframes up{from{transform:scaleY(0)}}@keyframes across{from{transform:scaleX(0)}}"
        "@media(prefers-reduced-motion:reduce){.up,.across{animation:none}}"
    )
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title">'
            f'<title id="title">{escape(title, quote=False)}</title><style>{style}</style>{body}</svg>\n')


def wide(report, theme):
    w, base = 830, 318
    values = [n for _, n in report.days]
    plot = gutter(values)
    top_day, top = max(report.days, key=lambda day: day[1])
    pitch = (w - plot) / len(values)
    body = rule(1, 0, w, "top") + text(0, 27, "GitHub activity", "title") + text(w, 27, f"Data as of {report.stamp}", end=True) + rule(42.5, 0, w)
    body += text(-1, 108, f"{report.year:,}", "hero") + text(0, 132, "contributions in the last 12 months")
    body += text(318, 108, report.active_days, "figure") + text(318, 132, f"active days in the last {DAYS}")
    body += text(566, 108, report.repos, "figure") + text(566, 132, f"repositories active in the last {DAYS} days")
    body += text(0, 174, f"Contributions per day, last {DAYS} days", "title")
    if top:
        body += text(w, 174, f"Highest: {top:,} on {top_day.day} {top_day:%b}", end=True)
    body += columns(plot, w, base, 124, values)
    for i, (day, _) in enumerate(report.days):
        if day.day == 1 and i < len(values) - 4:
            body += text(plot + i * pitch, base + 18, f"{day:%b}", "small")
    body += ranking(0, 370, 392, "Projects by field, last 12 months", report.fields, "", NO_PROJECTS)
    body += ranking(430, 370, w, "Languages, by share of the code", report.languages, "%", NO_CODE)
    body += rule(518.5, 0, w) + text(0, 540, "Source: GitHub API. Private work, only as totals.", "small") + text(w, 540, f"SHA-256 {report.digest}", "mono", end=True)
    return svg(w, 547, theme, str(report), body)


def narrow(report, theme):
    w, base, plot = 320, 386, gutter(report.weeks)
    last = report.days[-1][0]
    first = last - timedelta(days=7 * len(report.weeks) - 1)
    body = rule(1, 0, w, "top") + text(0, 26, "GitHub activity", "title") + text(0, 46, f"Data as of {report.stamp}") + rule(60.5, 0, w)
    body += text(-1, 122, f"{report.year:,}", "hero") + text(0, 146, "contributions in the last 12 months")
    body += text(0, 190, report.active_days, "figure") + text(0, 211, "active days") + text(0, 228, f"in the last {DAYS}")
    body += text(150, 190, report.repos, "figure") + text(150, 211, "repositories active") + text(150, 228, f"in the last {DAYS} days")
    body += text(0, 262, "Contributions per week", "title") + columns(plot, w, base, 104, report.weeks)
    body += text(plot, base + 18, f"{first.day} {first:%b}", "small") + text(w, base + 18, f"{last.day} {last:%b}", "small", end=True)
    body += ranking(0, 438, w, "Projects by field, last 12 months", report.fields, "", NO_PROJECTS)
    body += ranking(0, 566, w, "Languages, by share of the code", report.languages, "%", NO_CODE)
    body += rule(714.5, 0, w) + text(0, 734, "Source: GitHub API. Private work, only as totals.", "small") + text(0, 751, f"SHA-256 {report.digest[:32]}…", "mono")
    return svg(w, 756, theme, str(report), body)


def markdown(report):
    """GitHub shows the wide drawing beside the sidebar and the narrow one on phones, each in the theme of the reader."""
    dark, desktop = "(prefers-color-scheme: dark)", "(min-width: 1012px)"
    return (f'<picture><source media="{dark} and {desktop}" srcset="img/wide-dark.svg"><source media="{dark}" srcset="img/narrow-dark.svg">'
            f'<source media="{desktop}" srcset="img/wide-light.svg"><img src="img/narrow-light.svg" alt="{escape(str(report))}"></picture>\n')


def main():
    if "--offline" not in sys.argv:
        data = collect(datetime.now(timezone.utc))
        if DATA.exists() and json.loads(DATA.read_bytes()) | {"acquired": ""} == data | {"acquired": ""}:
            print("Nothing has changed.")
            return
        DATA.parent.mkdir(exist_ok=True)
        DATA.write_bytes((json.dumps(data, indent=2) + "\n").encode())
    report = Report(DATA.read_bytes())
    (ROOT / "img").mkdir(exist_ok=True)
    for theme in THEMES:
        drawings = {"wide": wide(report, theme), "narrow": narrow(report, theme)}
        drawings |= {name: shadow.draw(report.day, theme, *size) for name, size in shadow.SIZES.items()}
        for name, drawing in drawings.items():
            (ROOT / "img" / f"{name}-{theme}.svg").write_bytes(drawing.encode())
    before, rest = README.read_bytes().decode().split(START)
    after = rest.split(END)[1]
    README.write_bytes((before + START + markdown(report) + END + after).encode())
    print(report)


if __name__ == "__main__":
    main()
