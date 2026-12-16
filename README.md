# Repo Radar widget

A **native macOS widget** that shows your git repos' status and GitHub stats.
**No Claude needed** at runtime.

## How it works (the newspaper picture)

- **Reporter** = `backend/radar.py`: walks your repos, asks GitHub → writes **`radar.json`**
- **Delivery boy** = `launchd`: runs the reporter **every 10 min** *(Phase 2)*
- **Reader** = the Swift widget: only **reads** `radar.json` and draws it *(Phase 3)*

Why split? → macOS widgets are **sandboxed** → they **can't run `git`** or read your folders.

## Phases

| Phase | What | Status |
|---|---|---|
| 1 | Python backend → `radar.json` | ✅ done |
| 2 | `launchd` job, every 10 min | next |
| 3 | Xcode app + WidgetKit widget | later |
| 4 | Polish + review loop | later |

## Phase 1: run the backend

```bash
cd ~/Shrinkhal-Github/repo-radar-widget/backend
python3 radar.py --print                 # git + GitHub
python3 radar.py --no-github --print     # git only
python3 -m unittest -v test_radar.py     # tests (10)
```

For GitHub stats, once:
```bash
brew install gh
gh auth login
```

## Repo states (**U-C-B-L-C**, most urgent first)

| State | Means | Fix |
|---|---|---|
| **u**npushed | commits only on this Mac | `git push` |
| **c**hanged | edited / new files not committed | `git add -A` → `git commit -m "..."` |
| **b**ehind | GitHub has commits you don't | `git pull` |
| **l**ocal | no upstream / no GitHub remote | `git push -u origin <branch>` |
| **c**lean | nothing to do | — |

## GitHub stats (one GraphQL call via `gh`)

- per repo: **stars, forks, open issues, open PRs, CI** (pass / fail / running)
- profile: **followers, public repos, total stars**
- activity: **streak** (days in a row), **last 7 days**, **this year**

## radar.json (what the widget reads)

```json
{
  "generated_at": "2026-12-16T16:05:00+05:30",
  "summary": { "repos": 24, "attention": 7 },
  "github": { "ok": true, "streak_days": 5, "contributions_7d": 18, "followers": 12, "...": "..." },
  "repos": [ { "name": "ForgeLens", "state": "unpushed", "ahead": 2, "stars": 3, "ci": "pass", "...": "..." } ]
}
```

## Notes

- **Read-only**: never commits, pushes or fetches. You run git yourself.
- "behind" uses your **last fetch** → run `git fetch` to refresh it.
- Writes JSON via a **temp file + swap** → the widget never sees a half file.
- Python **standard library only**.
