// RadarData.swift
// Shared by the helper app AND the widget.
// It describes radar.json and knows where that file lives.

import Foundation

// ---------- the shape of radar.json ----------
// JSON uses snake_case (open_issues); the decoder turns it into camelCase (openIssues).

struct RadarReport: Codable {
    let generatedAt: String
    let summary: Summary
    let github: GitHubStats
    let repos: [Repo]
}

struct Summary: Codable {
    let repos: Int
    let attention: Int
}

struct GitHubStats: Codable {
    let ok: Bool
    let error: String?
    let login: String?
    let followers: Int?
    let publicRepos: Int?
    let totalStars: Int?
    let streakDays: Int?
    let contributions7d: Int?
    let contributionsYear: Int?
}

struct Repo: Codable, Identifiable {
    var id: String { path }
    let name: String
    let rel: String
    let path: String
    let branch: String
    let state: String        // unpushed / changed / behind / local / clean / error
    let ahead: Int
    let behind: Int
    let changed: Int
    let untracked: Int
    let stars: Int?
    let openIssues: Int?
    let openPrs: Int?
    let ci: String?          // pass / fail / running / nil
}

// ---------- where the file lives ----------
// An "App Group" is a shared folder that both the app and the sandboxed widget may open.

enum RadarStore {
    static var groupID: String {
        Bundle.main.object(forInfoDictionaryKey: "AppGroupID") as? String ?? ""
    }

    static var fileURL: URL? {
        let folder = FileManager.default.containerURL(forSecurityApplicationGroupIdentifier: groupID)
        return folder?.appendingPathComponent("radar.json")
    }

    static func decode(_ data: Data) -> RadarReport? {
        let decoder = JSONDecoder()
        decoder.keyDecodingStrategy = .convertFromSnakeCase
        return try? decoder.decode(RadarReport.self, from: data)
    }

    static func load() -> RadarReport? {
        guard let url = fileURL, let data = try? Data(contentsOf: url) else { return nil }
        return decode(data)
    }

    /// "2026-12-16T16:05:00+05:30" -> a Date
    static func date(from text: String) -> Date? {
        ISO8601DateFormatter().date(from: text)
    }
}

// ---------- sample data for the widget gallery preview ----------

extension RadarReport {
    static let sample: RadarReport = {
        let json = """
        {"generated_at": "2026-12-16T16:05:00+05:30",
         "summary": {"repos": 33, "attention": 4},
         "github": {"ok": true, "login": "Shrinkhal01", "followers": 72, "public_repos": 57,
                    "total_stars": 176, "streak_days": 14, "contributions_7d": 162, "contributions_year": 1400},
         "repos": [
          {"name": "ForgeLens", "rel": "Projects/ForgeLens", "path": "/tmp/a", "branch": "main", "state": "unpushed",
           "ahead": 2, "behind": 0, "changed": 3, "untracked": 0, "stars": 12, "ci": "pass"},
          {"name": "2026-hybrid-nodule-v2", "rel": "Projects/2026-hybrid-nodule-v2", "path": "/tmp/b", "branch": "main",
           "state": "changed", "ahead": 0, "behind": 0, "changed": 15, "untracked": 0, "stars": 4, "ci": null},
          {"name": "job-tracker", "rel": "job-tracker", "path": "/tmp/c", "branch": "main", "state": "behind",
           "ahead": 0, "behind": 165, "changed": 0, "untracked": 0, "stars": 1, "ci": "fail"},
          {"name": "2027-gate-subjects", "rel": "Projects/2027-gate-subjects", "path": "/tmp/d", "branch": "main",
           "state": "local", "ahead": 0, "behind": 0, "changed": 0, "untracked": 0, "stars": null, "ci": null}
         ]}
        """
        return RadarStore.decode(Data(json.utf8))!
    }()
}
