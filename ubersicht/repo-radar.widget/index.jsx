// Repo Radar - Übersicht desktop widget
// Übersicht runs `command` every 10 minutes, then draws `render` with its output.
// Backend = our Python radar.py (same one the tests cover). No Claude, no Xcode.

import { run } from "uebersicht";

// ---------- settings you may change ----------
const PROJECT = "~/Shrinkhal-Github/repo-radar-widget";
const ROOT = "~/Shrinkhal-Github";
const MAX_ROWS = 8;
// -------------------------------------------------

const OUT = "~/.repo-radar/radar.json";

// 1. Backend: scan, write JSON, then print it so render() can read it
export const command =
  `mkdir -p ~/.repo-radar; ` +
  `/usr/bin/python3 ${PROJECT}/backend/radar.py --root ${ROOT} --out ${OUT} >/dev/null 2>~/.repo-radar/error.log; ` +
  `cat ${OUT}`;

export const refreshFrequency = 10 * 60 * 1000; // 10 minutes

// 2. Where and how it sits on the desktop
// Left column, just under the macOS widgets (vw/vh = % of the screen,
// so it stays in place on any display size).
// Colours = GitHub's dark theme (Primer): canvas #0d1117, border #30363d,
// text #e6edf3, muted #7d8590, link blue #4493f8,
// button green #238636 (like GitHub's "New" button), success green #3fb950.
export const className = `
  top: calc(36vh + 14px);
  left: 0.95vw;
  width: 20.1vw;
  min-width: 290px;
  padding: 14px 16px 12px;
  border-radius: 22px;
  background: rgba(13, 17, 23, 0.94);
  border: 1px solid #30363d;
  color: #e6edf3;
  font: 12px -apple-system, BlinkMacSystemFont, "Segoe UI", "Noto Sans", Helvetica, Arial, sans-serif;
  box-shadow: 0 8px 24px rgba(1, 4, 9, 0.6);

  .top { display: flex; align-items: center; gap: 10px; }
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

// ---------- 3. What gets drawn ----------

export const render = ({ output, error }) => {
  let report = null;
  try {
    report = JSON.parse(output);
  } catch (e) {
    return (
      <div>
        <div className="title">Repo Radar</div>
        <div className="foot">Waiting for the first scan… (errors go to ~/.repo-radar/error.log)</div>
      </div>
    );
  }

  const github = report.github || {};
  const urgent = report.repos.filter((r) => r.state !== "clean").slice(0, MAX_ROWS);
  const count = report.summary.attention;

  return (
    <div>
      <div className="top">
        <div className={count > 0 ? "count" : "count ok"}>{count}</div>
        <div className="label">
          <div className="title">Repo Radar</div>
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

      {urgent.length === 0 && <div className="clean">✓ All repos clean and pushed</div>}

      {urgent.map((repo) => (
        <div className="row" key={repo.path} onClick={() => openInTerminal(repo.path)} title={repo.rel}>
          <span className="name">{repo.name}</span>
          {repo.stars > 0 && <span className="stars"><i>★</i> {repo.stars}</span>}
          {repo.ci && <span className="ci" style={{ background: CI_COLORS[repo.ci] || "#888" }} />}
          <span className={"chip " + repo.state}>{chipText(repo)}</span>
        </div>
      ))}

      <div className="foot">
        updated {timeOf(report.generated_at)}
        {!github.ok && github.error ? "  ·  GitHub: " + github.error : ""}
        {report.summary.attention > MAX_ROWS ? "  ·  +" + (report.summary.attention - MAX_ROWS) + " more" : ""}
      </div>
    </div>
  );
};
