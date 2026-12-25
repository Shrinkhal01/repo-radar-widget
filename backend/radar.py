#!/usr/bin/env python3
"""
Repo Radar - backend (Phase 1)

What it does:
  1. Finds every git repo inside one folder (2 levels deep).
  2. Runs `git status` in each one: changed files, unpushed, behind, no upstream.
  3. Asks GitHub (through the `gh` CLI) for your stats:
     stars, forks, open issues/PRs, CI status, followers, contribution streak.
  4. Writes everything into ONE json file. The macOS widget only reads that file.

Run it:
  python3 radar.py --print
  python3 radar.py --root ~/Projects --out radar.json --print
  python3 radar.py --no-github          # skip GitHub, only local git

Needs: git. For GitHub stats: gh installed and logged in (`gh auth login`).
Uses only the Python standard library.
"""

import argparse
import datetime
import json
import os
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

# The folder where you cloned this repo, next to your other repos
THIS_FILE = os.path.abspath(__file__)
THIS_REPO = os.path.dirname(os.path.dirname(THIS_FILE))
DEFAULT_ROOT = os.path.dirname(THIS_REPO)
DEFAULT_OUT = "radar.json"
GITHUB_EVERY_MIN = 30      # ask GitHub at most this often; reuse saved stats in between
WORKERS = 6                # how many repos to read at the same time
SKIP_DIRS = {"node_modules", "venv", ".venv", "__pycache__"}

# Lower number = more urgent. Used to sort the repo list.
STATE_RANK = {"error": 0, "unpushed": 1, "changed": 2, "behind": 3, "local": 4, "clean": 5}


# ------------------------------------------------------------------
# Running commands
# ------------------------------------------------------------------

def find_program(name):
    """Find a program even when PATH is short (launchd gives a tiny PATH)."""
    found = shutil.which(name)
    if found:
        return found
    for folder in ["/opt/homebrew/bin", "/usr/local/bin", "/usr/bin"]:
        path = os.path.join(folder, name)
        if os.path.exists(path):
            return path
    return None


def run(cmd, cwd=None, timeout=20):
    """Run a command given as a list of words.
    Returns (exit_code, stdout, stderr). Never raises."""
    try:
        result = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)
        return result.returncode, result.stdout, result.stderr
    except FileNotFoundError:
        return 127, "", cmd[0] + " is not installed"
    except subprocess.TimeoutExpired:
        return 124, "", "timed out after " + str(timeout) + "s"


# ------------------------------------------------------------------
# Part 1: local git repos
# ------------------------------------------------------------------

def is_repo(path):
    return os.path.exists(os.path.join(path, ".git"))


def find_repos(root, depth=2):
    """Return the paths of git repos inside root, looking `depth` levels down."""
    if is_repo(root):
        return [root]
    repos = []
    try:
        entries = sorted(os.scandir(root), key=lambda e: e.name.lower())
    except OSError:
        return repos
    for entry in entries:
        if not entry.is_dir(follow_symlinks=False):
            continue
        if entry.name.startswith(".") or entry.name in SKIP_DIRS:
            continue
        if is_repo(entry.path):
            repos.append(entry.path)
        elif depth > 1:
            repos.extend(find_repos(entry.path, depth - 1))
    return repos


def parse_status(text):
    """Read the output of `git status --porcelain=v2 --branch`.

    Example input:
        # branch.head main
        # branch.upstream origin/main
        # branch.ab +2 -0
        1 .M N... 100644 100644 100644 abc abc src/app.py
        ? notes.txt
    """
    info = {"branch": "?", "upstream": None, "ahead": 0, "behind": 0, "changed": 0, "untracked": 0}
    for line in text.splitlines():
        if line.startswith("# branch.head "):
            info["branch"] = line[len("# branch.head "):]
        elif line.startswith("# branch.upstream "):
            info["upstream"] = line[len("# branch.upstream "):]
        elif line.startswith("# branch.ab "):
            ahead, behind = line[len("# branch.ab "):].split()
            info["ahead"] = abs(int(ahead))
            info["behind"] = abs(int(behind))
        elif line.startswith("? "):
            info["untracked"] += 1
        elif line[:2] in ("1 ", "2 ", "u "):
            info["changed"] += 1
    return info


def github_slug(remote_url):
    """'git@github.com:Shrinkhal01/ForgeLens.git' -> 'Shrinkhal01/ForgeLens'.
    Returns None for remotes that are not on GitHub."""
    url = remote_url.strip()
    for prefix in ["git@github.com:", "https://github.com/", "ssh://git@github.com/"]:
        if url.startswith(prefix):
            slug = url[len(prefix):]
            if slug.endswith(".git"):
                slug = slug[:-4]
            return slug.strip("/") or None
    return None


def repo_state(info):
    """One word that says how urgent this repo is."""
    if info.get("error"):
        return "error"
    if info["ahead"] > 0:
        return "unpushed"
    if info["changed"] + info["untracked"] > 0:
        return "changed"
    if info["behind"] > 0:
        return "behind"
    if not info["upstream"]:
        return "local"
    return "clean"


def read_repo(path, git="git"):
    """Collect everything about one local repo."""
    repo = {"name": os.path.basename(path), "path": path}

    code, out, err = run([git, "status", "--porcelain=v2", "--branch"], cwd=path)
    if code != 0:
        repo.update({"branch": "?", "upstream": None, "ahead": 0, "behind": 0,
                     "changed": 0, "untracked": 0, "error": (err.strip() or "git status failed")[:200]})
        repo["has_remote"] = False
        repo["github"] = None
        repo["last_commit"] = None
        repo["state"] = "error"
        return repo
    repo.update(parse_status(out))

    code, out, err = run([git, "log", "-1", "--format=%ct"], cwd=path)
    repo["last_commit"] = int(out.strip()) if code == 0 and out.strip().isdigit() else None

    code, out, err = run([git, "remote"], cwd=path)
    repo["has_remote"] = code == 0 and out.strip() != ""

    code, out, err = run([git, "remote", "get-url", "origin"], cwd=path)
    repo["github"] = github_slug(out) if code == 0 else None

    repo["state"] = repo_state(repo)
    return repo


# ------------------------------------------------------------------
# Part 2: GitHub stats (one GraphQL call through the gh CLI)
# ------------------------------------------------------------------

# Two small queries instead of one big one.
# (One query for 100 repos with CI status timed out on GitHub: HTTP 502.)

PROFILE_QUERY = """
query {
  viewer {
    login
    followers { totalCount }
    publicRepos: repositories(ownerAffiliations: OWNER, privacy: PUBLIC) { totalCount }
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
    }
  }
}
"""

# $after is the bookmark: "give me the next 20 repos after this one"
REPOS_QUERY = """
query($after: String) {
  viewer {
    repositories(ownerAffiliations: OWNER, first: 20, after: $after,
                 orderBy: {field: PUSHED_AT, direction: DESC}) {
      pageInfo { hasNextPage endCursor }
      nodes {
        nameWithOwner
        stargazerCount
        forkCount
        issues(states: OPEN) { totalCount }
        pullRequests(states: OPEN) { totalCount }
        defaultBranchRef { target { ... on Commit { statusCheckRollup { state } } } }
      }
    }
  }
}
"""

MAX_PAGES = 10   # 10 pages x 20 = up to 200 repos

# GitHub's CI words -> our short words
CI_WORDS = {"SUCCESS": "pass", "FAILURE": "fail", "ERROR": "fail", "PENDING": "running", "EXPECTED": "running"}


def ask_github(gh, query, after=None):
    """Send one GraphQL query through gh. Tries twice (GitHub sometimes gives 502).
    Returns (data, error_text)."""
    cmd = [gh, "api", "graphql", "-f", "query=" + query]
    if after:
        cmd += ["-f", "after=" + after]
    error = "gh api failed"
    for attempt in range(2):
        code, out, err = run(cmd, timeout=40)
        if code == 0:
            try:
                return json.loads(out), None
            except json.JSONDecodeError:
                return None, "GitHub answer was not JSON"
        error = (err.strip() or "gh api failed")[:200]
        time.sleep(2)
    return None, error


def fetch_github(gh):
    """Ask GitHub for the profile, then the repos page by page.
    Returns (data shaped like one big answer, error_text)."""
    if gh is None:
        return None, "gh CLI not installed (brew install gh)"

    data, error = ask_github(gh, PROFILE_QUERY)
    if error:
        return None, error

    nodes = []
    after = None
    for page in range(MAX_PAGES):
        answer, error = ask_github(gh, REPOS_QUERY, after)
        if error:
            return None, error
        repos = answer["data"]["viewer"]["repositories"]
        nodes.extend(repos["nodes"])
        if not repos["pageInfo"]["hasNextPage"]:
            break
        after = repos["pageInfo"]["endCursor"]

    data["data"]["viewer"]["repositories"] = {"nodes": nodes}
    return data, None


def streak_days(counts, today):
    """Days in a row with at least 1 contribution, ending today.
    If today has 0 so far, the streak can still end yesterday."""
    day = today
    if counts.get(day.isoformat(), 0) == 0:
        day = day - datetime.timedelta(days=1)
    streak = 0
    while counts.get(day.isoformat(), 0) > 0:
        streak += 1
        day = day - datetime.timedelta(days=1)
    return streak


def parse_github(data, today):
    """Turn GitHub's raw answer into the small numbers the widget shows."""
    user = data["data"]["viewer"]
    calendar = user["contributionsCollection"]["contributionCalendar"]

    # date string -> contributions that day
    counts = {}
    for week in calendar["weeks"]:
        for day in week["contributionDays"]:
            counts[day["date"]] = day["contributionCount"]

    last_7 = 0
    for i in range(7):
        last_7 += counts.get((today - datetime.timedelta(days=i)).isoformat(), 0)

    repos = {}
    total_stars = 0
    for node in user["repositories"]["nodes"]:
        ci = None
        branch = node.get("defaultBranchRef")
        if branch and branch.get("target") and branch["target"].get("statusCheckRollup"):
            ci = CI_WORDS.get(branch["target"]["statusCheckRollup"]["state"])
        repos[node["nameWithOwner"].lower()] = {
            "stars": node["stargazerCount"],
            "forks": node["forkCount"],
            "open_issues": node["issues"]["totalCount"],
            "open_prs": node["pullRequests"]["totalCount"],
            "ci": ci,
        }
        total_stars += node["stargazerCount"]

    return {
        "ok": True,
        "error": None,
        "login": user["login"],
        "followers": user["followers"]["totalCount"],
        "public_repos": user["publicRepos"]["totalCount"],
        "total_stars": total_stars,
        "streak_days": streak_days(counts, today),
        "contributions_7d": last_7,
        "contributions_year": calendar["totalContributions"],
        "repos": repos,
    }


# ------------------------------------------------------------------
# Putting it together
# ------------------------------------------------------------------

def read_all_repos(paths, git, root):
    """Read many repos at the same time (6 at once).
    Each `git status` mostly waits for the disk, so threads make it faster."""
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        jobs = [pool.submit(read_repo, path, git) for path in paths]
        repos = [job.result() for job in jobs]
    for repo in repos:
        # "Projects/personal-api" vs "personal-api": tells same-named repos apart
        repo["rel"] = os.path.relpath(repo["path"], root)
    return repos


def load_previous(out_path):
    """The last radar.json we wrote, or None."""
    try:
        with open(os.path.abspath(os.path.expanduser(out_path))) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def github_is_fresh(previous, minutes, now):
    """True if the last GitHub stats are younger than `minutes`."""
    if not previous:
        return False
    github = previous.get("github") or {}
    if not github.get("ok") or not github.get("fetched_at"):
        return False
    try:
        fetched = datetime.datetime.fromisoformat(github["fetched_at"])
    except ValueError:
        return False
    return now - fetched < datetime.timedelta(minutes=minutes)


def get_github(use_github, previous, github_every, today, now):
    """GitHub stats: skipped, reused from last time, or fetched fresh."""
    if not use_github:
        return {"ok": False, "error": "skipped (--no-github)"}
    if github_is_fresh(previous, github_every, now):
        github = previous["github"]
        github["cached"] = True
        return github
    data, error = fetch_github(find_program("gh"))
    if error:
        return {"ok": False, "error": error}
    try:
        github = parse_github(data, today)
    except (KeyError, TypeError) as problem:
        return {"ok": False, "error": "unexpected GitHub answer: " + str(problem)}
    github["fetched_at"] = now.isoformat(timespec="seconds")
    github["cached"] = False
    return github


def build_report(root, use_github=True, today=None, previous=None, github_every=GITHUB_EVERY_MIN):
    today = today or datetime.date.today()
    now = datetime.datetime.now().astimezone()
    root = os.path.abspath(os.path.expanduser(root))
    git = find_program("git") or "git"

    repos = read_all_repos(find_repos(root), git, root)
    github = get_github(use_github, previous, github_every, today, now)

    # Add GitHub numbers to the local repos that live on GitHub
    stats = github.get("repos", {}) if github["ok"] else {}
    empty = {"stars": None, "forks": None, "open_issues": None, "open_prs": None, "ci": None}
    for repo in repos:
        slug = (repo["github"] or "").lower()
        repo.update(stats.get(slug, empty))

    repos.sort(key=lambda r: (STATE_RANK[r["state"]], r["name"].lower()))

    attention = 0
    for repo in repos:
        if repo["state"] != "clean":
            attention += 1

    return {
        "version": 1,
        "generated_at": now.isoformat(timespec="seconds"),
        "root": root,
        "summary": {"repos": len(repos), "attention": attention},
        "github": github,
        "repos": repos,
    }


def write_json(report, out_path):
    """Write to a temp file first, then swap it in.
    So the widget never reads a half-written file."""
    out_path = os.path.abspath(os.path.expanduser(out_path))
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    temp_path = out_path + ".tmp"
    with open(temp_path, "w") as f:
        json.dump(report, f, indent=2)
    os.replace(temp_path, out_path)
    return out_path


def print_summary(report):
    s = report["summary"]
    print("Repo Radar  |  " + str(s["attention"]) + " of " + str(s["repos"]) + " repos need attention")
    print("-" * 70)
    for r in report["repos"]:
        bits = []
        if r["ahead"]:
            bits.append(str(r["ahead"]) + " unpushed")
        if r["changed"] + r["untracked"]:
            bits.append(str(r["changed"] + r["untracked"]) + " changed")
        if r["behind"]:
            bits.append(str(r["behind"]) + " behind")
        if r["state"] == "local":
            bits.append("not on GitHub" if not r["has_remote"] else "no upstream")
        if r["state"] == "error":
            bits.append("error: " + r["error"])
        if r.get("stars") is not None:
            bits.append("*" + str(r["stars"]))
        if r.get("ci"):
            bits.append("CI " + r["ci"])
        print("  " + r["state"].ljust(9) + r["rel"][:34].ljust(35) + ", ".join(bits))
    g = report["github"]
    print("-" * 70)
    if g["ok"]:
        note = "  (saved, refreshes every " + str(GITHUB_EVERY_MIN) + " min)" if g.get("cached") else ""
        print("GitHub @" + g["login"] + ":  streak " + str(g["streak_days"]) + "d  |  "
              + str(g["contributions_7d"]) + " this week  |  " + str(g["followers"]) + " followers  |  "
              + str(g["public_repos"]) + " public repos  |  *" + str(g["total_stars"]) + note)
    else:
        print("GitHub: off (" + g["error"] + ")")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Repo Radar backend: git + GitHub stats -> one JSON file")
    parser.add_argument("--root", default=DEFAULT_ROOT, help="folder that holds your repos")
    parser.add_argument("--out", default=DEFAULT_OUT, help="where to write the JSON")
    parser.add_argument("--no-github", action="store_true", help="skip GitHub stats")
    parser.add_argument("--print", action="store_true", help="also print a summary table")
    parser.add_argument("--github-every", type=int, default=GITHUB_EVERY_MIN,
                        help="minutes to reuse saved GitHub stats (0 = always fetch)")
    args = parser.parse_args(argv)

    previous = load_previous(args.out)
    report = build_report(args.root, use_github=not args.no_github,
                          previous=previous, github_every=args.github_every)
    path = write_json(report, args.out)
    if args.print:
        print_summary(report)
        print("wrote " + path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
