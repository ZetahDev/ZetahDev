"""Generate profile SVGs from GitHub's publicly visible contribution calendar.
Private activity is included only as GitHub-published anonymous daily totals.
"""
import collections
import datetime as dt
import html
import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
GOLD, BG, TEXT, MUTED = "#D4AF37", "#1a1a1a", "#e0e0e0", "#aaa"


def api(path, **params):
    command = ["gh", "api", "--method", "GET", path]
    for key, value in params.items():
        command += ["-f", f"{key}={value}"]
    return json.loads(subprocess.check_output(command, text=True))


def contribution_calendar(user, start, end):
    query = """query($login:String!, $from:DateTime!, $to:DateTime!) {
      user(login:$login) {
        contributionsCollection(from:$from, to:$to) {
          contributionCalendar {
            totalContributions
            weeks { contributionDays { date contributionCount } }
          }
        }
      }
    }"""
    response = json.loads(subprocess.check_output([
        "gh", "api", "graphql", "-f", f"query={query}",
        "-f", f"login={user}", "-f", f"from={start}T00:00:00Z",
        "-f", f"to={end}T23:59:59Z",
    ], text=True))
    if response.get("errors"):
        raise RuntimeError("GitHub contribution calendar request failed")
    calendar = response["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    days = {}
    for week in calendar["weeks"]:
        for cell in week["contributionDays"]:
            day = dt.date.fromisoformat(cell["date"])
            count = cell["contributionCount"]
            if start <= day <= end:
                if day in days or not isinstance(count, int) or count < 0:
                    raise RuntimeError("Invalid contribution calendar")
                days[day] = count
    expected = (end - start).days + 1
    if len(days) != expected or sum(days.values()) != calendar["totalContributions"]:
        raise RuntimeError("Incomplete contribution calendar; retaining last verified cards")
    return days


def public_repositories(user):
    repos = []
    page = 1
    while True:
        batch = api(f"users/{user}/repos", type="owner", per_page=100, page=page)
        repos.extend(r for r in batch if r["private"] is False and not r["fork"])
        if len(batch) < 100:
            return repos
        page += 1


def streaks(days, today):
    current = 0
    date = today if days.get(today, 0) else today - dt.timedelta(days=1)
    while days.get(date, 0):
        current += 1
        date -= dt.timedelta(days=1)
    longest = run = 0
    previous = None
    for day in sorted(d for d, count in days.items() if count > 0):
        run = run + 1 if previous is not None and day == previous + dt.timedelta(days=1) else 1
        longest = max(longest, run)
        previous = day
    return current, longest


def svg(width, height, title, body):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
            f'viewBox="0 0 {width} {height}" role="img" aria-label="{html.escape(title, quote=True)}">'
            f'<title>{html.escape(title)}</title><rect x="1" y="1" width="{width-2}" height="{height-2}" '
            f'rx="10" fill="{BG}" stroke="{GOLD}"/>'
            '<style>text{font-family:system-ui,-apple-system,BlinkMacSystemFont,Segoe UI,sans-serif}'
            '.pulse{animation:glow 3s ease-in-out infinite}@keyframes glow{0%,100%{opacity:1}50%{opacity:.65}}'
            '@media(prefers-reduced-motion:reduce){.pulse{animation:none}}</style>'
            f'{body}</svg>\n')


def label(x, y, value, size=14, color=TEXT, weight=400, anchor="start"):
    return (f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" '
            f'fill="{color}" text-anchor="{anchor}">{html.escape(str(value))}</text>')


def render(days, repos, followers, today):
    total = sum(days.values())
    current, longest = streaks(days, today)
    values = [("Contributions (365 days)", total), ("Public source repositories", len(repos)),
              ("Stars on public source repos", sum(r["stargazers_count"] for r in repos)),
              ("Active contribution days", sum(1 for count in days.values() if count)), ("GitHub followers", followers)]
    stats = label(24, 32, "GitHub Statistics", 21, GOLD, 700)
    for i, (name, value) in enumerate(values):
        y = 61 + i * 25
        stats += label(24, y, name) + label(471, y, f"{value:,}", 15, GOLD, 700, "end")
    stats += label(24, 195, f"GitHub calendar · refreshed {today.isoformat()} (UTC)", 11, MUTED)
    streak = label(247, 30, "Contribution Streak · 365 days", 19, GOLD, 700, "middle")
    for x, title, value in [(87, "Total contributions", total), (247, "Current streak", current),
                             (408, "Longest streak", longest)]:
        streak += label(x, 100, f"{value:,}", 36, GOLD, 700, "middle")
        streak += label(x, 125, title, 13, TEXT, 500, "middle")
        streak += label(x, 145, "contributions" if x == 87 else "days", 12, MUTED, 400, "middle")
    streak += label(247, 179, "GitHub calendar · public + anonymous private activity", 11, MUTED, 400, "middle")
    # The primary language of public non-fork repositories, not byte percentages.
    counts = collections.Counter(r["language"] for r in repos if r.get("language"))
    language = label(24, 32, "Top Repository Languages", 21, GOLD, 700)
    palette = ["#D4AF37", "#61DAFB", "#FA7343", "#3178C6", "#A78BFA", "#4ADE80"]
    rows = counts.most_common(6)
    denom = sum(counts.values())
    x = 24
    if denom:
        for index, (_, count) in enumerate(rows):
            width = 447 * count / denom
            language += f'<rect x="{x:.2f}" y="49" width="{width:.2f}" height="9" rx="2" fill="{palette[index]}"/>'
            x += width
        for index, (name, count) in enumerate(rows):
            x, y = 24 + (index % 2) * 234, 83 + (index // 2) * 28
            language += f'<circle cx="{x+4}" cy="{y-5}" r="4" fill="{palette[index]}"/>'
            language += label(x+14, y, f"{name} · {count/denom:.0%}", 13)
    else:
        language += label(24, 83, "No public repository language data", 13, MUTED)
    language += label(24, 178, "By primary language of public, non-fork repositories", 11, MUTED)
    # A line chart mirrors the original activity-graph style; the README
    # links the image to GitHub's native interactive calendar.
    graph = label(24, 33, "GitHub Contribution Activity", 21, GOLD, 700)
    graph += label(808, 33, f"{total:,} contributions · last 365 days", 13, TEXT, 500, "end")
    first = today - dt.timedelta(days=29)
    series = [(first + dt.timedelta(days=i), days.get(first + dt.timedelta(days=i), 0)) for i in range(30)]
    maximum = max(1, max(count for _, count in series))
    top = max(10, ((maximum + 9) // 10) * 10)
    for i in range(5):
        y = 57 + i * 42
        graph += f'<line x1="55" x2="808" y1="{y}" y2="{y}" stroke="#3b3b3b" stroke-dasharray="4 4"/>'
        graph += label(47, y + 4, round(top * (4-i)/4), 11, MUTED, 400, "end")
    points = [(55 + i * 753/29, 225 - count/top * 168) for i, (_, count) in enumerate(series)]
    path = " ".join(f"{x:.2f},{y:.2f}" for x, y in points)
    graph += f'<polygon points="55,225 {path} 808,225" fill="{GOLD}" opacity=".12"/>'
    graph += f'<polyline points="{path}" fill="none" stroke="{GOLD}" stroke-width="2.5" stroke-linejoin="round"/>'
    for i, ((day, count), (x, y)) in enumerate(zip(series, points)):
        graph += f'<circle cx="{x:.2f}" cy="{y:.2f}" r="3" fill="{GOLD}"><title>{day.isoformat()}: {count} contributions</title></circle>'
        if i in (0, 7, 14, 21, 29):
            graph += label(x, 246, day.strftime("%b %d"), 11, MUTED, 400, "middle")
    graph += label(24, 272, "Last 30 days · select this chart to explore the interactive GitHub calendar", 11, MUTED)
    return {
        "stats.svg": svg(495, 210, "GitHub statistics", stats),
        "top-langs.svg": svg(495, 195, "Top public repository languages", language),
        "streak.svg": svg(495, 195, "GitHub contribution streak", streak),
        "activity.svg": svg(832, 287, "GitHub contribution activity", graph),
    }


def main(user):
    today = dt.datetime.now(dt.timezone.utc).date()
    start = today - dt.timedelta(days=364)
    repos = public_repositories(user)
    days = contribution_calendar(user, start, today)
    followers = api(f"users/{user}")["followers"]
    # All requests must succeed before replacing the last valid cards.
    cards = render(days, repos, followers, today)
    output = ROOT / "assets/profile"
    output.mkdir(parents=True, exist_ok=True)
    for name, data in cards.items():
        temp = output / (name + ".tmp")
        temp.write_text(data, encoding="utf-8")
        temp.replace(output / name)
    print(f"{sum(days.values())} contributions; {streaks(days, today)[0]} current days; {len(repos)} public non-fork repos")


if __name__ == "__main__":
    main(sys.argv[1])
