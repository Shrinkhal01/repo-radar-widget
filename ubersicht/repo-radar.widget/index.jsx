// Repo Radar - Übersicht desktop widget
// Übersicht runs `command` every 10 minutes, then draws `render` with its output.
// Backend = our Python radar.py (same one the tests cover). No Claude, no Xcode.

import { run } from "uebersicht";

// ---------- settings you may change ----------
// The folder that holds your repos. "$REPO/.." = the folder where you cloned this one.
const ROOT = '"$REPO/.."';
const MAX_ROWS = 40; // the card height decides how many are visible
// -------------------------------------------------

const OUT = "~/.repo-radar/radar.json";

// Finds this repo wherever you cloned it: Übersicht reaches the widget through a
// symlink (install.sh makes it), and `cd -P` follows that link back to the real folder.
const FIND_REPO =
  `W=repo-radar.widget; [ -d "$W" ] || W=.; ` +
  `REPO="$(cd -P "$W/../.." 2>/dev/null && pwd)"`;

// 1. Backend: scan, write JSON, then print it so render() can read it
export const command =
  `${FIND_REPO}; mkdir -p ~/.repo-radar; ` +
  `/usr/bin/python3 "$REPO/backend/radar.py" --root ${ROOT} --out ${OUT} >/dev/null 2>~/.repo-radar/error.log; ` +
  `cat ${OUT}`;

export const refreshFrequency = 10 * 60 * 1000; // 10 minutes

// 2. Where and how it sits on the desktop
// Left column, just under the macOS widgets (vw/vh = % of the screen,
// so it stays in place on any display size).
// Colours = GitHub's dark theme (Primer): canvas #0d1117, border #30363d,
// text #e6edf3, muted #7d8590, link blue #4493f8,
// button green #238636 (like GitHub's "New" button), success green #3fb950.
export const className = `
  /* Same grid as the macOS widgets (measured on a 1512 pt screen):
     card width = 20.3vw (one "medium" widget), gap = 1.02vw, left margin = 0.9vw.
     box-sizing: border-box -> width INCLUDES padding + border, like a native widget.
     All three cards share one height, so their tops and bottoms line up. */
  top: calc(36vh - 8px);
  left: 0.9vw;
  box-sizing: border-box;
  width: max(20.3vw, 300px);
  height: 400px;
  padding: 14px 16px 12px;
  border-radius: 22px;
  background: rgba(13, 17, 23, 0.94);
  border: 1px solid #30363d;
  color: #e6edf3;
  font: 12px -apple-system, BlinkMacSystemFont, "Segoe UI", "Noto Sans", Helvetica, Arial, sans-serif;
  box-shadow: 0 8px 24px rgba(1, 4, 9, 0.6);

  .top { display: flex; align-items: center; gap: 10px; cursor: grab; }
  .top:active { cursor: grabbing; }
  .count { font-size: 40px; font-weight: 700; line-height: 1; color: #3fb950; }
  .count.ok { color: #7d8590; }
  .title { font-weight: 600; font-size: 14px; color: #e6edf3; }
  .label { color: #7d8590; line-height: 1.35; }
  .user { color: #4493f8; }

  .stats { display: flex; gap: 6px; margin: 12px 0 10px; }
  .stat { flex: 1; padding: 6px 8px; border: 1px solid #30363d; border-radius: 6px; background: #161b22; }
  .stat b { display: block; font-size: 15px; font-weight: 600; color: #e6edf3; }
  .stat span { color: #7d8590; font-size: 10px; }
  .stat.green b { color: #3fb950; }

  .row { display: flex; align-items: center; gap: 6px; padding: 6px 0;
         border-top: 1px solid #21262d; cursor: pointer; }
  .row:hover .name { text-decoration: underline; }
  .name { flex: 1; font-weight: 600; color: #4493f8;
          white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .stars { color: #7d8590; font-size: 11px; }
  .stars i { color: #e3b341; font-style: normal; }
  .ci { width: 8px; height: 8px; border-radius: 50%; }

  /* chips look like GitHub labels: rounded pill, tinted background */
  .chip { font-size: 11px; font-weight: 500; padding: 0 7px; line-height: 18px;
          border-radius: 2em; border: 1px solid; white-space: nowrap; }
  /* green = needs your action (like GitHub's "New" button), grey = just info */
  .unpushed { color: #ffffff; background: #238636; border-color: rgba(240,246,252,0.1); font-weight: 600; }
  .changed  { color: #3fb950; background: rgba(46,160,67,0.15); border-color: rgba(46,160,67,0.4); }
  .behind, .error { color: #e6edf3; background: #21262d; border-color: #30363d; }
  .local    { color: #7d8590; background: transparent; border-color: #30363d; }

  .foot { margin-top: 8px; padding-top: 8px; border-top: 1px solid #21262d; color: #7d8590; font-size: 10px; }
  .clean { padding: 8px 0; color: #3fb950; }
  [data-radar-root] { height: 100%; display: flex; flex-direction: column; }
  /* The list scrolls (trackpad / mouse wheel). The bottom fades only while
     there is more below, so the last row is clear once you reach it. */
  .list { flex: 1; min-height: 0; overflow-y: auto; overflow-x: hidden;
          overscroll-behavior: contain; scrollbar-width: thin; }
  .list::-webkit-scrollbar { width: 6px; }
  .list::-webkit-scrollbar-track { background: transparent; }
  .list::-webkit-scrollbar-thumb { background: #30363d; border-radius: 3px; }
  .list::-webkit-scrollbar-thumb:hover { background: #484f58; }
  .list.more { -webkit-mask-image: linear-gradient(to bottom, #000 calc(100% - 18px), transparent); }
  .foot { margin-top: auto; }
  .grip { position: absolute; right: 7px; bottom: 7px; width: 12px; height: 12px;
          cursor: nwse-resize; opacity: 0.4;
          border-right: 2px solid #7d8590; border-bottom: 2px solid #7d8590; border-radius: 0 0 4px 0; }
  .grip:hover { opacity: 1; }
  .logo { width: 18px; height: 18px; border-radius: 5px; vertical-align: -3px; margin-right: 6px; }
`;

// ---------- small helpers ----------

function chipText(repo) {
  if (repo.state === "unpushed") return "↑" + repo.ahead;
  if (repo.state === "changed") return "●" + (repo.changed + repo.untracked);
  if (repo.state === "behind") return "↓" + repo.behind;
  if (repo.state === "local") return "local";
  if (repo.state === "error") return "error";
  return "✓";
}

const CI_COLORS = { pass: "#3fb950", fail: "#f85149", running: "#d29922" };

function show(value, suffix = "") {
  return value === null || value === undefined ? "–" : value + suffix;
}

function timeOf(iso) {
  const d = new Date(iso);
  return isNaN(d) ? "" : d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

// Click a repo -> Terminal opens in that folder
function openInTerminal(path) {
  run(`open -a Terminal "${path.replace(/"/g, '\\"')}"`);
}

// ---------- dragging (like moving a macOS widget) ----------
// Grab the header and drop the card anywhere. The spot is saved in
// localStorage, so it stays there after refreshes and restarts.
// Double-click the header to send it back to the default spot.

const POSITION_KEY = "repo-radar-position";
const SIZE_KEY = POSITION_KEY + "-size";

// Übersicht puts our className on the box AROUND what render() returns,
// so the box we move is the parent of our root <div>.
function widgetBox(element) {
  const root = element.closest("[data-radar-root]");
  return root ? root.parentElement : null;
}

function loadPosition() {
  try {
    return JSON.parse(localStorage.getItem(POSITION_KEY));
  } catch (e) {
    return null;
  }
}

function savePosition(left, top) {
  try {
    localStorage.setItem(POSITION_KEY, JSON.stringify({ left: left, top: top }));
  } catch (e) {}
}

// Runs every time the widget is drawn: put it back at the saved spot
function loadSize() {
  try {
    return JSON.parse(localStorage.getItem(SIZE_KEY));
  } catch (e) {
    return null;
  }
}

// Runs every time the card is drawn: put it back at its saved spot and size
function placeAtSavedSpot(rootElement) {
  if (!rootElement) return;
  const box = rootElement.parentElement;
  if (!box) return;
  const saved = loadPosition();
  if (saved) {
    box.style.left = saved.left + "px";
    box.style.top = saved.top + "px";
  }
  const size = loadSize();
  if (size) {
    box.style.width = size.width + "px";
    box.style.height = size.height + "px";
  }
}

// The card you move or resize comes to the front (newer touch = higher layer)
function bringToFront(box) {
  box.style.zIndex = String(Math.floor(Date.now() / 1000) % 1000000);
}

function startDrag(event) {
  const box = widgetBox(event.currentTarget);
  if (!box) return;
  event.preventDefault();
  bringToFront(box);

  const start = box.getBoundingClientRect();
  const mouseX = event.clientX;
  const mouseY = event.clientY;

  function move(e) {
    box.style.left = start.left + (e.clientX - mouseX) + "px";
    box.style.top = start.top + (e.clientY - mouseY) + "px";
  }

  function drop() {
    window.removeEventListener("mousemove", move);
    window.removeEventListener("mouseup", drop);
    const end = box.getBoundingClientRect();
    savePosition(Math.round(end.left), Math.round(end.top));
  }

  window.addEventListener("mousemove", move);
  window.addEventListener("mouseup", drop);
}

function resetPosition(event) {
  try {
    localStorage.removeItem(POSITION_KEY);
    localStorage.removeItem(SIZE_KEY);
  } catch (e) {}
  const box = widgetBox(event.currentTarget);
  if (box) {
    box.style.left = "";
    box.style.top = "";
    box.style.width = "";
    box.style.height = "";
  }
}

// ---------- scrolling ----------
// Adds the bottom fade only when there are more rows below what you can see.
function updateFade(list) {
  if (!list) return;
  const more = list.scrollTop + list.clientHeight < list.scrollHeight - 2;
  list.classList.toggle("more", more);
}

// ---------- resizing: drag the grip in the bottom-right corner ----------
// A bigger card just shows more rows (the list fills whatever height it gets).

const MIN_WIDTH = 240;
const MIN_HEIGHT = 180;

function startResize(event) {
  const box = widgetBox(event.currentTarget);
  if (!box) return;
  event.preventDefault();
  event.stopPropagation();          // don't also start a drag-to-move
  bringToFront(box);

  const start = box.getBoundingClientRect();
  const mouseX = event.clientX;
  const mouseY = event.clientY;

  function move(e) {
    const width = Math.max(MIN_WIDTH, start.width + (e.clientX - mouseX));
    const height = Math.max(MIN_HEIGHT, start.height + (e.clientY - mouseY));
    box.style.width = width + "px";
    box.style.height = height + "px";
    updateFade(box.querySelector(".list"));
  }

  function drop() {
    window.removeEventListener("mousemove", move);
    window.removeEventListener("mouseup", drop);
    const end = box.getBoundingClientRect();
    try {
      localStorage.setItem(SIZE_KEY, JSON.stringify({ width: Math.round(end.width), height: Math.round(end.height) }));
    } catch (e) {}
  }

  window.addEventListener("mousemove", move);
  window.addEventListener("mouseup", drop);
}

// ---------- 3. What gets drawn ----------

export const render = ({ output, error }) => {
  let report = null;
  try {
    report = JSON.parse(output);
  } catch (e) {
    return (
      <div data-radar-root ref={placeAtSavedSpot}>
        <div className="top" onMouseDown={startDrag} onDoubleClick={resetPosition}>
          <div className="title"><img className="logo" src="repo-radar.widget/icon.png" alt="" onError={(e) => (e.currentTarget.style.display = "none")} />Repo Radar</div>
        </div>
        <div className="foot">Waiting for the first scan… (errors go to ~/.repo-radar/error.log)</div>
      </div>
    );
  }

  const github = report.github || {};
  const urgent = report.repos.filter((r) => r.state !== "clean").slice(0, MAX_ROWS);
  const count = report.summary.attention;

  return (
    <div data-radar-root ref={placeAtSavedSpot}>
      <div className="grip" onMouseDown={startResize} title="Drag to resize" />
      <div className="top" onMouseDown={startDrag} onDoubleClick={resetPosition}
           title="Drag to move · double-click to reset">
        <div className={count > 0 ? "count" : "count ok"}>{count}</div>
        <div className="label">
          <div className="title"><img className="logo" src="repo-radar.widget/icon.png" alt="" onError={(e) => (e.currentTarget.style.display = "none")} />Repo Radar</div>
          {github.login ? <span className="user">@{github.login}</span> : null}
          {github.login ? " · " : ""}
          of {report.summary.repos} repos need care
        </div>
      </div>

      {github.ok && (
        <div className="stats">
          <div className="stat green"><b>{show(github.streak_days, "d")}</b><span>streak</span></div>
          <div className="stat"><b>{show(github.contributions_7d)}</b><span>this week</span></div>
          <div className="stat"><b>{show(github.total_stars)}</b><span>stars</span></div>
          <div className="stat"><b>{show(github.followers)}</b><span>followers</span></div>
        </div>
      )}

      <div className="list" ref={updateFade} onScroll={(e) => updateFade(e.currentTarget)}>
      {urgent.length === 0 && <div className="clean">✓ All repos clean and pushed</div>}

      {urgent.map((repo) => (
        <div className="row" key={repo.path} onClick={() => openInTerminal(repo.path)} title={repo.rel}>
          <span className="name">{repo.name}</span>
          {repo.stars > 0 && <span className="stars"><i>★</i> {repo.stars}</span>}
          {repo.ci && <span className="ci" style={{ background: CI_COLORS[repo.ci] || "#888" }} />}
          <span className={"chip " + repo.state}>{chipText(repo)}</span>
        </div>
      ))}

      </div>

      <div className="foot">
        updated {timeOf(report.generated_at)}
        {!github.ok && github.error ? "  ·  GitHub: " + github.error : ""}
      </div>
    </div>
  );
};
