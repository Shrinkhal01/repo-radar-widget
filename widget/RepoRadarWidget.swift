// RepoRadarWidget.swift
// The real macOS widget. It ONLY reads radar.json (widgets are sandboxed:
// they cannot run git). Sizes: small, medium, large.

import WidgetKit
import SwiftUI

let radarRed = Color(red: 0.894, green: 0.0, blue: 0.169)   // #E4002B

// ---------- 1. Timeline: when and with what data to draw ----------

struct RadarEntry: TimelineEntry {
    let date: Date
    let report: RadarReport?
}

struct Provider: TimelineProvider {
    func placeholder(in context: Context) -> RadarEntry {
        RadarEntry(date: Date(), report: .sample)
    }

    func getSnapshot(in context: Context, completion: @escaping (RadarEntry) -> Void) {
        // the widget gallery shows sample data if nothing is saved yet
        completion(RadarEntry(date: Date(), report: RadarStore.load() ?? .sample))
    }

    func getTimeline(in context: Context, completion: @escaping (Timeline<RadarEntry>) -> Void) {
        let entry = RadarEntry(date: Date(), report: RadarStore.load())
        // The helper app asks for a redraw after every scan.
        // This is only a backup in case the app is not running.
        let next = Calendar.current.date(byAdding: .minute, value: 30, to: Date()) ?? Date()
        completion(Timeline(entries: [entry], policy: .after(next)))
    }
}

// ---------- 2. The widget itself ----------

@main
struct RepoRadarWidget: Widget {
    var body: some WidgetConfiguration {
        StaticConfiguration(kind: "RepoRadar", provider: Provider()) { entry in
            RadarView(entry: entry)
                .containerBackground(.background, for: .widget)
        }
        .configurationDisplayName("Repo Radar")
        .description("Repos that need a commit, push or pull, plus your GitHub streak.")
        .supportedFamilies([.systemSmall, .systemMedium, .systemLarge])
    }
}

// ---------- 3. Views ----------

struct RadarView: View {
    @Environment(\.widgetFamily) var family
    let entry: RadarEntry

    var body: some View {
        if let report = entry.report {
            switch family {
            case .systemSmall:
                SmallView(report: report)
            case .systemMedium:
                MediumView(report: report)
            default:
                LargeView(report: report)
            }
        } else {
            VStack(alignment: .leading, spacing: 6) {
                Text("Repo Radar").font(.headline)
                Text("Open the Repo Radar app once to start scanning.")
                    .font(.caption)
                    .foregroundStyle(.secondary)
            }
        }
    }
}

// Small: the big number + streak
struct SmallView: View {
    let report: RadarReport

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            Text("Repo Radar").font(.caption).bold().foregroundStyle(.secondary)
            Spacer(minLength: 0)
            BigCount(report: report)
            Spacer(minLength: 0)
            StreakLine(github: report.github)
            UpdatedLine(report: report)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .widgetURL(openURL(for: report.repos.first))
    }
}

// Medium: number on the left, top 4 repos on the right
struct MediumView: View {
    let report: RadarReport

    var body: some View {
        HStack(alignment: .top, spacing: 14) {
            VStack(alignment: .leading, spacing: 4) {
                Text("Repo Radar").font(.caption).bold().foregroundStyle(.secondary)
                BigCount(report: report)
                Spacer(minLength: 0)
                StreakLine(github: report.github)
                UpdatedLine(report: report)
            }
            .frame(width: 104, alignment: .leading)

            VStack(alignment: .leading, spacing: 5) {
                ForEach(urgentRepos(report, limit: 4)) { repo in
                    RepoRow(repo: repo, showStars: false)
                }
                if urgentRepos(report, limit: 4).isEmpty {
                    Text("All repos clean and pushed").font(.caption).foregroundStyle(.secondary)
                }
                Spacer(minLength: 0)
            }
        }
    }
}

// Large: GitHub stats on top, up to 8 repos below
struct LargeView: View {
    let report: RadarReport

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack(alignment: .firstTextBaseline) {
                Text("Repo Radar").font(.headline)
                Spacer()
                UpdatedLine(report: report)
            }
            HStack(spacing: 0) {
                StatBox(value: "\(report.summary.attention)", label: "need care", red: report.summary.attention > 0)
                StatBox(value: number(report.github.streakDays, suffix: "d"), label: "streak", red: false)
                StatBox(value: number(report.github.contributions7d), label: "this week", red: false)
                StatBox(value: number(report.github.totalStars), label: "stars", red: false)
                StatBox(value: number(report.github.followers), label: "followers", red: false)
            }
            Divider()
            ForEach(urgentRepos(report, limit: 8)) { repo in
                RepoRow(repo: repo, showStars: true)
            }
            if urgentRepos(report, limit: 8).isEmpty {
                Text("All \(report.summary.repos) repos clean and pushed")
                    .font(.callout).foregroundStyle(.secondary)
            }
            Spacer(minLength: 0)
            if !report.github.ok {
                Text("GitHub: \(report.github.error ?? "off")")
                    .font(.caption2).foregroundStyle(.secondary).lineLimit(1)
            }
        }
    }
}

// ---------- small building blocks ----------

struct BigCount: View {
    let report: RadarReport

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            Text("\(report.summary.attention)")
                .font(.system(size: 44, weight: .black, design: .rounded))
                .foregroundStyle(report.summary.attention > 0 ? radarRed : Color.primary)
            Text(report.summary.attention == 1 ? "repo needs care" : "repos need care")
                .font(.caption2).foregroundStyle(.secondary)
        }
    }
}

struct StreakLine: View {
    let github: GitHubStats

    var body: some View {
        if github.ok, let streak = github.streakDays {
            Label("\(streak)d streak", systemImage: "flame.fill")
                .font(.caption2).bold()
                .foregroundStyle(streak > 0 ? Color.orange : Color.secondary)
        }
    }
}

struct UpdatedLine: View {
    let report: RadarReport

    var body: some View {
        if let date = RadarStore.date(from: report.generatedAt) {
            Text(date, style: .time).font(.caption2).foregroundStyle(.tertiary)
        }
    }
}

struct StatBox: View {
    let value: String
    let label: String
    let red: Bool

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            Text(value).font(.system(size: 20, weight: .heavy, design: .rounded))
                .foregroundStyle(red ? radarRed : Color.primary)
            Text(label).font(.caption2).foregroundStyle(.secondary)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }
}

// One repo: name, chip, (stars + CI dot). Clicking opens Terminal there.
struct RepoRow: View {
    let repo: Repo
    let showStars: Bool

    var body: some View {
        Link(destination: openURL(for: repo)) {
            HStack(spacing: 6) {
                Text(repo.name).font(.caption).bold().lineLimit(1)
                Spacer(minLength: 4)
                if showStars, let stars = repo.stars, stars > 0 {
                    Label("\(stars)", systemImage: "star.fill")
                        .font(.caption2).foregroundStyle(.secondary).labelStyle(.titleAndIcon)
                }
                if showStars, let ci = repo.ci {
                    Circle().fill(ciColor(ci)).frame(width: 7, height: 7)
                }
                Chip(repo: repo)
            }
        }
    }
}

struct Chip: View {
    let repo: Repo

    var body: some View {
        Text(chipText(repo))
            .font(.system(size: 10, weight: .bold))
            .padding(.horizontal, 5)
            .padding(.vertical, 1)
            .foregroundStyle(chipFilled(repo) ? Color.white : chipColor(repo))
            .background(chipFilled(repo) ? chipColor(repo) : Color.clear)
            .overlay(RoundedRectangle(cornerRadius: 3).stroke(chipColor(repo), lineWidth: 1))
            .clipShape(RoundedRectangle(cornerRadius: 3))
    }
}

// ---------- helpers (plain functions, easy to read) ----------

func urgentRepos(_ report: RadarReport, limit: Int) -> [Repo] {
    let notClean = report.repos.filter { $0.state != "clean" }
    return Array(notClean.prefix(limit))
}

func chipText(_ repo: Repo) -> String {
    switch repo.state {
    case "unpushed": return "↑\(repo.ahead)"
    case "changed":  return "●\(repo.changed + repo.untracked)"
    case "behind":   return "↓\(repo.behind)"
    case "local":    return "local"
    case "error":    return "error"
    default:         return "✓"
    }
}

func chipColor(_ repo: Repo) -> Color {
    switch repo.state {
    case "unpushed", "changed", "error": return radarRed
    case "behind": return .blue
    default: return .secondary
    }
}

func chipFilled(_ repo: Repo) -> Bool {
    repo.state == "unpushed" || repo.state == "error"
}

func ciColor(_ ci: String) -> Color {
    switch ci {
    case "pass": return .green
    case "fail": return radarRed
    default: return .yellow
    }
}

func number(_ value: Int?, suffix: String = "") -> String {
    guard let value = value else { return "–" }
    return "\(value)\(suffix)"
}

func openURL(for repo: Repo?) -> URL? {
    guard let repo = repo else { return nil }
    return openURL(for: repo)
}

func openURL(for repo: Repo) -> URL {
    var parts = URLComponents()
    parts.scheme = "reporadar"
    parts.host = "open"
    parts.queryItems = [URLQueryItem(name: "path", value: repo.path)]
    return parts.url ?? URL(string: "reporadar://open")!
}

// ---------- Xcode previews ----------

#Preview(as: .systemMedium) {
    RepoRadarWidget()
} timeline: {
    RadarEntry(date: Date(), report: .sample)
}
