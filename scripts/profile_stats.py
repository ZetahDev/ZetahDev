"""Generate public-only profile SVGs from GitHub's REST API.

The contribution calendar can be stale. These commit metrics intentionally use
GitHub's default-branch public commit search, not its contributions calendar.
"""
import collections
import datetime as dt
import html
import json
import pathlib
import subprocess
import sys
import time
from zoneinfo import ZoneInfo

ROOT = pathlib.Path(__file__).resolve().parents[1]
GOLD, BG, TEXT, MUTED = "#D4AF37", "#1a1a1a", "#e0e0e0", "#aaa"
ZONE = ZoneInfo("America/Bogota")


def api(path, **params):
    command = ["gh", "api", "--method", "GET", path]
    for key, value in params.items():
        command += ["-f", f"{key}={value}"]
    return json.loads(subprocess.check_output(command, text=True))


def search(query, endpoint="search/commits", page=1, per_page=100, allow_incomplete=False):
    result = api(endpoint, q=query, page=page, per_page=per_page)
    if result["incomplete_results"] and not allow_incomplete:
        raise RuntimeError("GitHub returned an incomplete search; retaining previous cards")
    return result


def public_commits(user, start, end):
    query = f"author:{user} is:public author-date:{start}..{end}"
    first = search(query, allow_incomplete=True)
    total = first["total_count"]
    if first.get("incomplete_results") or total > 1000:
        if start == end:
            raise RuntimeError("Daily search incomplete or exceeds GitHub's 1,000-result limit")
        mid = start + (end - start) // 2
        return public_commits(user, start, mid) | public_commits(user, mid + dt.timedelta(days=1), end)
    items = list(first["items"])
    for page in range(2, (total + 99) // 100 + 1):
        time.sleep(0.3)
        result = search(query, page=page, allow_incomplete=True)
        if result.get("incomplete_results"):
            if start == end:
                raise RuntimeError("Incomplete daily search page; retaining previous cards")
            mid = start + (end - start) // 2
            return public_commits(user, start, mid) | public_commits(user, mid + dt.timedelta(days=1), end)
        if result["total_count"] != total:
            raise RuntimeError("Search changed during pagination; retry next refresh")
        items.extend(result["items"])
    if len(items) != total:
        raise RuntimeError("Search pagination did not return every result")
    commits = {}
    for item in items:
        # Never publish private repository details, even when using a user token.
        if item["repository"]["private"] is not False:
            raise RuntimeError("Unexpected non-public search result")
        if (item.get("author") or {}).get("login", "").casefold() != user.casefold():
            continue
        day = dt.date.fromisoformat(item["commit"]["author"]["date"][:10])
        if start <= day <= end:
            commits[item["sha"]] = day
    return commits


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


def render(days, repos, prs, issues, today):
    total = sum(days.values())
    current, longest = streaks(days, today)
    values = [("Public commits (365 days)", total), ("Public source repositories", len(repos)),
              ("Stars on public source repos", sum(r["stargazers_count"] for r in repos)),
              ("Public pull requests", prs), ("Public issues", issues)]
    stats = label(24, 32, "GitHub Statistics", 21, GOLD, 700)
    for i, (name, value) in enumerate(values):
        y = 61 + i * 25
        stats += label(24, y, name) + label(471, y, f"{value:,}", 15, GOLD, 700, "end")
    stats += label(24, 195, f"Public data · refreshed {today.isoformat()} · Colombia", 11, MUTED)
    streak = label(247, 30, "Public Commit Streak · 365 days", 19, GOLD, 700, "middle")
    for x, title, value in [(87, "Total commits", total), (247, "Current streak", current),
                             (408, "Longest streak", longest)]:
        streak += label(x, 100, f"{value:,}", 36, GOLD, 700, "middle")
        streak += label(x, 125, title, 13, TEXT, 500, "middle")
        streak += label(x, 145, "commits" if x == 87 else "days", 12, MUTED, 400, "middle")
    streak += label(247, 179, "Public commits on default branches · not all contributions", 11, MUTED, 400, "middle")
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
    # Animated calendar of verified public commit dates. Sundays start each column.
    first = today - dt.timedelta(days=364)
    week = first - dt.timedelta(days=(first.weekday()+1) % 7)
    graph = label(22, 31, "Public Commit Activity", 21, GOLD, 700)
    graph += label(810, 31, f"{total:,} commits · last 365 days", 13, TEXT, 500, "end")
    colors = ["#343434", "#685521", "#998031", "#D4AF37", "#F3D675"]
    for i in range(365):
        day = first + dt.timedelta(days=i)
        pos = (day - week).days
        count = days.get(day, 0)
        level = 0 if count == 0 else 1 if count <= 2 else 2 if count <= 5 else 3 if count <= 10 else 4
        cls = ' class="pulse"' if level else ""
        delay = (pos // 7) / 20
        graph += (f'<rect x="{22+(pos//7)*15}" y="{48+(pos%7)*15}" width="12" height="12" rx="2" '
                  f'fill="{colors[level]}"{cls} style="animation-delay:{delay:.2f}s">'
                  f'<title>{day.isoformat()}: {count} public commits</title></rect>')
    graph += label(22, 177, f"{first.isoformat()} — {today.isoformat()} · author dates", 11, MUTED)
    graph += label(716, 177, "Less", 11, MUTED, 400, "end")
    for i, color in enumerate(colors):
        graph += f'<rect x="{725+i*13}" y="166" width="10" height="10" rx="2" fill="{color}"/>'
    graph += label(810, 177, "More", 11, MUTED, 400, "end")
    return {
        "stats.svg": svg(495, 210, "GitHub public statistics", stats),
        "top-langs.svg": svg(495, 195, "Top public repository languages", language),
        "streak.svg": svg(495, 195, "Public commit streak", streak),
        "activity.svg": svg(832, 193, "Animated public commit activity", graph),
    }


def main(user):
    today = dt.datetime.now(ZONE).date()
    start = today - dt.timedelta(days=364)
    commits = public_commits(user, start, today)
    days = collections.Counter(commits.values())
    repos = public_repositories(user)
    prs = search(f"author:{user} is:public is:pr", "search/issues", per_page=1)["total_count"]
    issues = search(f"author:{user} is:public is:issue", "search/issues", per_page=1)["total_count"]
    # All requests must succeed before replacing the last valid cards.
    cards = render(days, repos, prs, issues, today)
    output = ROOT / "assets/profile"
    output.mkdir(parents=True, exist_ok=True)
    for name, data in cards.items():
        temp = output / (name + ".tmp")
        temp.write_text(data, encoding="utf-8")
        temp.replace(output / name)
    print(f"{len(commits)} public commits; {streaks(days, today)[0]} current days; {len(repos)} public non-fork repos")


if __name__ == "__main__":
    main(sys.argv[1])
