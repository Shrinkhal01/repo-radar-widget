// RepoRadarApp.swift
// The tiny helper app. It lives ONLY in the menu bar (no Dock icon, no window).
// Every 10 minutes it runs radar.py, saves radar.json into the App Group
// and tells the widget to redraw.

import SwiftUI
import AppKit
import WidgetKit
import ServiceManagement

@main
struct RepoRadarApp: App {
    @NSApplicationDelegateAdaptor(AppDelegate.self) var appDelegate
    @StateObject private var scanner = Scanner()

    var body: some Scene {
        MenuBarExtra {
            MenuContent(scanner: scanner)
        } label: {
            // radar icon + how many repos need attention (just the icon when 0)
            if scanner.attention > 0 {
                Label("\(scanner.attention)", systemImage: "dot.radiowaves.left.and.right")
                    .labelStyle(.titleAndIcon)
            } else {
                Image(systemName: "dot.radiowaves.left.and.right")
            }
        }
    }
}

// ---------- the menu you see when you click the menu bar icon ----------

struct MenuContent: View {
    @ObservedObject var scanner: Scanner

    var body: some View {
        Text(scanner.status)
        if let last = scanner.lastScan {
            Text("Last scan " + last.formatted(date: .omitted, time: .shortened))
        }
        Divider()
        Button("Scan now") { scanner.scan() }
            .keyboardShortcut("r")
        Button("Folder: \(scanner.root)…") { scanner.chooseFolder() }
        Toggle("Start at login", isOn: Binding(
            get: { SMAppService.mainApp.status == .enabled },
            set: { on in scanner.setStartAtLogin(on) }
        ))
        Divider()
        Button("Quit Repo Radar") { NSApp.terminate(nil) }
            .keyboardShortcut("q")
    }
}

// ---------- runs the Python backend ----------

@MainActor
final class Scanner: ObservableObject {
    @Published var attention = 0
    @Published var lastScan: Date?
    @Published var status = "Not scanned yet"
    @Published var root: String

    private var timer: Timer?
    private var running = false
    private let everySeconds: TimeInterval = 600   // 10 minutes

    init() {
        root = UserDefaults.standard.string(forKey: "root") ?? "~/Shrinkhal-Github"
        if let saved = RadarStore.load() {
            attention = saved.summary.attention
        }
        scan()
        timer = Timer.scheduledTimer(withTimeInterval: everySeconds, repeats: true) { [weak self] _ in
            Task { @MainActor in self?.scan() }
        }
    }

    func scan() {
        if running { return }
        guard let script = Bundle.main.path(forResource: "radar", ofType: "py") else {
            status = "radar.py is missing from the app"
            return
        }
        guard RadarStore.fileURL != nil else {
            status = "App Group not set up (check signing team)"
            return
        }

        running = true
        status = "Scanning…"

        // Python writes into our own temp folder first; we copy it into the App Group after.
        let tempOut = FileManager.default.temporaryDirectory.appendingPathComponent("radar.json")
        let rootPath = (root as NSString).expandingTildeInPath

        let task = Process()
        task.executableURL = URL(fileURLWithPath: "/usr/bin/python3")
        task.arguments = [script, "--root", rootPath, "--out", tempOut.path]
        task.qualityOfService = .utility            // low priority: never slows your work
        let errorPipe = Pipe()
        task.standardError = errorPipe
        task.standardOutput = FileHandle.nullDevice

        task.terminationHandler = { process in
            let errorData = errorPipe.fileHandleForReading.readDataToEndOfFile()
            let errorText = String(data: errorData, encoding: .utf8) ?? ""
            let code = process.terminationStatus
            Task { @MainActor in
                self.finish(code: code, errorText: errorText, tempOut: tempOut)
            }
        }

        do {
            try task.run()
        } catch {
            running = false
            status = "Could not start python3: \(error.localizedDescription)"
        }
    }

    private func finish(code: Int32, errorText: String, tempOut: URL) {
        running = false
        lastScan = Date()

        if code != 0 {
            // Python prints the real reason on its last error line
            let lastLine = errorText.split(separator: "\n").last.map(String.init) ?? "unknown error"
            status = "Scan failed: \(lastLine)"
            return
        }

        // copy temp file -> App Group, then tell the widget
        guard let data = try? Data(contentsOf: tempOut),
              let report = RadarStore.decode(data),
              let target = RadarStore.fileURL else {
            status = "Scan finished but radar.json could not be read"
            return
        }
        do {
            try data.write(to: target, options: .atomic)
        } catch {
            status = "Could not save for the widget: \(error.localizedDescription)"
            return
        }

        attention = report.summary.attention
        status = "\(report.summary.attention) of \(report.summary.repos) repos need attention"
        WidgetCenter.shared.reloadAllTimelines()
    }

    func chooseFolder() {
        let panel = NSOpenPanel()
        panel.canChooseDirectories = true
        panel.canChooseFiles = false
        panel.allowsMultipleSelection = false
        panel.prompt = "Scan this folder"
        NSApp.activate(ignoringOtherApps: true)
        if panel.runModal() == .OK, let url = panel.url {
            root = url.path
            UserDefaults.standard.set(root, forKey: "root")
            scan()
        }
    }

    func setStartAtLogin(_ on: Bool) {
        do {
            if on {
                try SMAppService.mainApp.register()
            } else {
                try SMAppService.mainApp.unregister()
            }
        } catch {
            status = "Start at login failed: \(error.localizedDescription)"
        }
        objectWillChange.send()
    }
}

// ---------- clicking a repo in the widget opens Terminal in that folder ----------
// The widget sends a link like  reporadar://open?path=/Users/.../ForgeLens

final class AppDelegate: NSObject, NSApplicationDelegate {
    func application(_ application: NSApplication, open urls: [URL]) {
        for url in urls {
            guard url.scheme == "reporadar" else { continue }
            let items = URLComponents(url: url, resolvingAgainstBaseURL: false)?.queryItems ?? []
            guard let path = items.first(where: { $0.name == "path" })?.value else { continue }

            let folder = URL(fileURLWithPath: path)
            let terminal = URL(fileURLWithPath: "/System/Applications/Utilities/Terminal.app")
            NSWorkspace.shared.open([folder], withApplicationAt: terminal,
                                    configuration: NSWorkspace.OpenConfiguration())
        }
    }
}
