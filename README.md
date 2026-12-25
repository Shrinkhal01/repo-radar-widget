<img src="assets/icon.png" width="96" alt="Repo Radar icon">

# Repo Radar widget

[![Tests](https://github.com/Shrinkhal01/repo-radar-widget/actions/workflows/tests.yml/badge.svg)](https://github.com/Shrinkhal01/repo-radar-widget/actions/workflows/tests.yml)

A **macOS desktop widget** that shows which of your git repos need a push, a commit or a pull, plus your GitHub stats.
It runs on [Übersicht](https://tracesof.net/uebersicht/). A native version in Swift is started but parked.
**No Claude needed** at runtime.

## Install the desktop widget

**No Xcode, no Claude.** Übersicht runs `radar.py` every 10 min and draws the result on your desktop.

You need macOS and [Übersicht](https://tracesof.net/uebersicht/), which is free. For the GitHub numbers you also need the [GitHub CLI](https://cli.github.com), signed in with `gh auth login`.

```bash
brew install --cask ubersicht
git clone https://github.com/Shrinkhal01/repo-radar-widget.git
cd repo-radar-widget
bash install.sh
```

- **Which repos?** It looks at the folder where you cloned this repo, so clone it next to your other projects. To use another folder, change `ROOT` at the top of `index.jsx`.

- File: `ubersicht/repo-radar.widget/index.jsx` (edit = live reload)
- Shows: **count**, **streak / this week / stars / followers**, top **8 repos** with chips + CI dot
- **Click a repo** → Terminal opens in that folder
- Data: `~/.repo-radar/radar.json` · errors: `~/.repo-radar/error.log`
- Refresh now: Übersicht menu bar icon → **Refresh All Widgets**
- **Move it: drag the header** (big number + title) · **double-click** the header → back to the default spot
- **Resize it: drag the grip ⌟ in the bottom-right corner** → taller card = more rows · double-click the header also resets the size
- **Scroll the list** with the trackpad / mouse wheel to see the rest · the bottom fades while there is more below
- If dragging does nothing: Übersicht menu → **Preferences** → let widgets be **in front of desktop items / clickable**

## How it works (the newspaper picture)

- **Reporter** = `backend/radar.py`: walks your repos, asks GitHub → writes **`radar.json`**
- **Delivery boy** = Übersicht: runs the reporter **every 10 min**
- **Reader** = the card on your desktop: only **reads** `radar.json` and draws it

Why split? → a **native** macOS widget is **sandboxed** → it **can't run `git`** or read your folders. With this split, both versions use the same reporter.

## Phases

| Phase | What | Status |
|---|---|---|
| 1 | Python backend → `radar.json` | ✅ |
| 2 | Faster backend: **6 repos at once**, GitHub **every 30 min** (cached) | ✅ |
| 3 | **Desktop widget (Übersicht)**: runs the backend every 10 min, draws on the wallpaper | ✅ in use |
| 4 | Native WidgetKit version (`app/`, `widget/`, `build.command`) | ⏸ parked: needs Xcode + ~30 GB free |
| 5 | Polish + review loop | next |

## Folder map

```
backend/radar.py        the reporter (Python)          → bundled inside the app
backend/test_radar.py   16 tests
shared/RadarData.swift  shape of radar.json + where it lives (app AND widget use it)
app/RepoRadarApp.swift  menu bar helper: runs python every 10 min, saves, pokes widget
widget/RepoRadarWidget.swift   the widget: only READS and draws
project.yml             XcodeGen recipe → makes RepoRadar.xcodeproj
config/                 made by xcodegen (Info.plists, entitlements)
```

**Data flow:** helper app → `python3 radar.py` → temp `radar.json` → copied into the **App Group** folder → `WidgetCenter.reloadAllTimelines()` → widget redraws.

- **App Group** = a shared drawer → **because** the sandboxed widget can't open any other folder.

## Native widget (parked) — build it on your Mac (one time)

1. **Tools**
   ```bash
   brew install xcodegen
   ```
   Install **Xcode** (App Store), open it once, and sign in: **Xcode → Settings → Accounts → +** (free Apple ID is fine).

2. **Find your Team ID** (10 characters, the `OU=` part):
   ```bash
   security find-certificate -c "Apple Development" -p | openssl x509 -noout -subject
   ```
   No certificate yet? In Xcode, Settings → Accounts → your ID → **Manage Certificates → + Apple Development**.
   Put the ID into `project.yml` → `DEVELOPMENT_TEAM: "ABCDE12345"`.

3. **Make the project and run it**
   ```bash
   cd repo-radar-widget
   xcodegen generate
   open RepoRadar.xcodeproj
   ```
   In Xcode: scheme **RepoRadar** → **⌘R**. A radar icon appears in the **menu bar**.

4. **Add the widget**: right-click the desktop → **Edit Widgets** → search **Repo Radar** → pick a size.

5. **Make it permanent** (so it runs without Xcode):
   ```bash
   xcodebuild -scheme RepoRadar -configuration Release -derivedDataPath build
   cp -R build/Build/Products/Release/RepoRadar.app /Applications/
   open /Applications/RepoRadar.app
   ```
   Menu bar icon → **Start at login** ✓.

### If something is off
- Widget says **"Open the app once"** → Team ID missing/wrong → fix step 2, `xcodegen generate`, run again.
- Widget **not in the gallery** → run the app from `/Applications` once, wait a minute.
- Menu shows **"Scan failed: …"** → that line is Python's error; run `python3 backend/radar.py --print` in Terminal to see it fully.

## Speed + battery choices

- **Threads (6)** → `git status` mostly waits on the disk → reading 6 at once is faster.
- **GitHub every 30 min** → stars/streak change slowly → fewer API calls (`--github-every 0` forces fresh).
- **`.utility` priority** → macOS runs the scan when the Mac is not busy.
- **Widget never runs code** → it only reads a small file → almost no battery.

## Phase 1: run the backend alone

```bash
cd repo-radar-widget/backend
python3 radar.py --print                 # git + GitHub
python3 radar.py --no-github --print     # git only
python3 -m unittest -v test_radar.py     # tests
```

## Repo states (**U-C-B-L-C**, most urgent first)

| State | Means | Fix |
|---|---|---|
| **u**npushed | commits only on this Mac | `git push` |
| **c**hanged | edited / new files not committed | `git add -A` → `git commit -m "..."` |
| **b**ehind | GitHub has commits you don't | `git pull` |
| **l**ocal | no upstream / no GitHub remote | `git push -u origin <branch>` |
| **c**lean | nothing to do | — |

## GitHub stats (via `gh`: 1 profile query + repo pages of 20)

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

## Credits

- **Shrinkhal** ([@Shrinkhal01](https://github.com/Shrinkhal01)): idea, design choices, testing on a real Mac, every git command
- **Claude** (Anthropic): pair programmer; wrote the Python backend, tests, Übersicht widget and the parked Swift code with Shrinkhal

## Licence

MIT. See [LICENSE](LICENSE).
