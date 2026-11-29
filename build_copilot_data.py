#!/usr/bin/env python3
"""Build data.json for the Copilot Repo Dashboard.

Usage:
  export GITHUB_TOKEN=...            # needs Copilot metrics read + repo read
  python3 build_copilot_data.py --org my-org --month 2026-11
  python3 build_copilot_data.py --org my-org --month 2026-11 --history 3 --repos api,web

Then open the dashboard and use "Load data.json".

Only the Python standard library is used.
"""
import argparse, calendar, datetime as dt, json, os, re, sys, time
import urllib.error, urllib.parse, urllib.request

API = "https://api.github.com"
API_VERSION = "2026-03-10"   # Copilot usage metrics report endpoints
REST_VERSION = "2022-11-28"  # normal REST endpoints (repos, commits)
TOKEN = os.environ.get("GITHUB_TOKEN", "")

AI_AUTHORS = {"copilot", "copilot-swe-agent[bot]", "copilot-swe-agent"}
COAUTHOR_RE = re.compile(r"^co-authored-by:\s*(.+?)\s*<([^>]*)>", re.I | re.M)


def request(url, version=REST_VERSION, raw=False, retries=3):
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": version,
               "User-Agent": "copilot-dashboard-builder"}
    if TOKEN and not raw:
        headers["Authorization"] = "Bearer " + TOKEN
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=60) as r:
                body = r.read()
                return body if raw else (json.loads(body) if body else None), r.headers
        except urllib.error.HTTPError as e:
            if e.code in (403, 429) and e.headers.get("Retry-After"):
                time.sleep(int(e.headers["Retry-After"]) + 1); continue
            if e.code == 204:
                return None, e.headers
            if e.code >= 500 and attempt < retries - 1:
                time.sleep(2 ** attempt); continue
            raise


def paged(url):
    while url:
        data, headers = request(url)
        for item in data or []:
            yield item
        url = None
        for part in (headers.get("Link") or "").split(","):
            if 'rel="next"' in part:
                url = part[part.index("<") + 1:part.index(">")]


def month_days(month):
    y, m = map(int, month.split("-"))
    for d in range(1, calendar.monthrange(y, m)[1] + 1):
        yield dt.date(y, m, d)


def prior_months(month, n):
    y, m = map(int, month.split("-"))
    out = []
    for i in range(n - 1, -1, -1):
        mm = m - i
        yy = y
        while mm < 1:
            mm += 12; yy -= 1
        out.append("%04d-%02d" % (yy, mm))
    return out


def copilot_month(org, month):
    """Sum per-user Copilot usage for one month from the daily user reports."""
    totals = {}
    today = dt.date.today()
    for day in month_days(month):
        if day >= today:  # reports only cover complete, processed days
            break
        try:
            meta, _ = request("%s/orgs/%s/copilot/metrics/reports/users-1-day?day=%s" % (API, org, day), API_VERSION)
        except urllib.error.HTTPError as e:
            print("  %s: users report unavailable (HTTP %s)" % (day, e.code), file=sys.stderr)
            continue
        for link in (meta or {}).get("download_links", []):
            body, _ = request(link, raw=True)
            for line in body.decode("utf-8").splitlines():
                if not line.strip():
                    continue
                rec = json.loads(line)
                login = rec.get("user_login") or rec.get("login") or rec.get("user")
                if not login:
                    continue
                t = totals.setdefault(login, dict(generations=0, accepted=0, loc_suggested=0, loc_added=0))
                t["generations"] += rec.get("code_generation_activity_count", 0) or 0
                t["accepted"] += rec.get("code_acceptance_activity_count", 0) or 0
                t["loc_suggested"] += rec.get("loc_suggested_to_add_sum", 0) or 0
                t["loc_added"] += rec.get("loc_added_sum", 0) or 0
    return totals


def classify(commit):
    """Return (user, is_ai) for a commit."""
    msg = commit["commit"]["message"]
    author = (commit.get("author") or {}).get("login") or commit["commit"]["author"]["name"]
    co = COAUTHOR_RE.findall(msg)
    copilot_co = any("copilot" in (n + e).lower() for n, e in co)
    if author.lower() in AI_AUTHORS or author.lower().startswith("copilot"):
        humans = [n for n, e in co if "copilot" not in (n + e).lower()]
        return (humans[0] if humans else "copilot-agent"), True
    return author, copilot_co


def git_month(org, repo, month):
    y, m = map(int, month.split("-"))
    since = dt.datetime(y, m, 1, tzinfo=dt.timezone.utc)
    until = (since + dt.timedelta(days=32)).replace(day=1)
    rows = {}
    url = "%s/repos/%s/%s/commits?since=%s&until=%s&per_page=100" % (
        API, org, repo, since.strftime("%Y-%m-%dT%H:%M:%SZ"), until.strftime("%Y-%m-%dT%H:%M:%SZ"))
    for c in paged(url):
        if len(c.get("parents", [])) > 1:  # skip merge commits
            continue
        detail, _ = request("%s/repos/%s/%s/commits/%s" % (API, org, repo, c["sha"]))
        added = (detail.get("stats") or {}).get("additions", 0)
        user, is_ai = classify(detail)
        r = rows.setdefault(user, dict(lines_total=0, lines_ai=0))
        r["lines_total"] += added
        if is_ai:
            r["lines_ai"] += added
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--org", required=True)
    ap.add_argument("--month", required=True, help="YYYY-MM, the month to report")
    ap.add_argument("--history", type=int, default=3, help="months to include, ending at --month")
    ap.add_argument("--repos", help="comma-separated repo names; default is all non-archived org repos")
    ap.add_argument("--out", default="data.json")
    ap.add_argument("--personal", action="store_true",
                    help="--org is your own username: list your repos, skip Copilot org reports (git data only)")
    a = ap.parse_args()
    if not TOKEN:
        sys.exit("Set GITHUB_TOKEN first.")

    months = prior_months(a.month, a.history)
    list_url = ("%s/user/repos?per_page=100&affiliation=owner&visibility=all" % API if a.personal
                else "%s/orgs/%s/repos?per_page=100&type=all" % (API, a.org))
    repos = a.repos.split(",") if a.repos else [
        r["name"] for r in paged(list_url) if not r.get("archived") and not r.get("fork")]
    print("Repos: %d, months: %s" % (len(repos), ", ".join(months)))

    git, copilot, users = [], [], set()
    for month in months:
        if not a.personal:
            print("Copilot usage for %s ..." % month)
            for login, t in copilot_month(a.org, month).items():
                copilot.append(dict(month=month, user=login, **t)); users.add(login)
        for repo in repos:
            print("  commits %s %s" % (repo, month))
            try:
                for user, r in git_month(a.org, repo, month).items():
                    git.append(dict(month=month, repo=repo, user=user, **r)); users.add(user)
            except urllib.error.HTTPError as e:
                print("    skipped (HTTP %s)" % e.code, file=sys.stderr)

    out = dict(months=months, repos=repos, users=[dict(login=u, name=u) for u in sorted(users)],
               git=git, copilot=copilot)
    with open(a.out, "w") as f:
        json.dump(out, f)
    print("Wrote %s (%d git rows, %d copilot rows)" % (a.out, len(git), len(copilot)))


if __name__ == "__main__":
    main()
