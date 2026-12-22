// The main window: a sidebar of pages, and the page. Its keys are the shared ones; the History page answers the same keys as the
// floating history, through the same code.

import AppKit
import SwiftUI

struct StudioView: View {
    @ObservedObject var d: Studio
    @ObservedObject var s: Showing
    @ObservedObject var p: Preferences
    var plain = false                       // for pictures, where the blur cannot be drawn
    static var size: NSSize { NSSize(width: 1080.pt, height: 720.pt) }
    static var least: NSSize { NSSize(width: 900.pt, height: 640.pt) }

    var body: some View {
        HStack(spacing: 0) {
            sidebar.frame(width: 208.pt).background { if plain { Color(nsColor: .underPageBackgroundColor).opacity(0.5) } else { VisualEffect(material: .sidebar).ignoresSafeArea() } }
            Divider().ignoresSafeArea()
            VStack(spacing: 0) {
                top.padding(.horizontal, 18.pt).frame(height: 54.pt)
                Divider()
                Group {
                    switch d.page {
                    case .pipeline: PipelinePage(d: d)
                    case .bench: BenchPage(d: d)
                    case .history: HistoryPage(d: d, s: s)
                    case .presets: PresetsPage(d: d)
                    }
                }.id(d.page).transition(.opacity).frame(maxWidth: .infinity, maxHeight: .infinity)
            }.background(Color(nsColor: .windowBackgroundColor).ignoresSafeArea()).animation(Look.move(Look.fast), value: d.page)
        }
        .font(Look.body).environment(\.settingsKitScale, Look.scale).controlSize(Look.size == 0 ? .small : Look.size == 1 ? .regular : .large)
        .ignoresSafeArea()
    }

    private var sidebar: some View {
        VStack(alignment: .leading, spacing: 2.pt) {
            SettingsKit.Header(PreferencesView.facts, under: "\(s.rows.count) said", icon: { LiveIcon(p: p) }, back: { Waves(p: p) }).padding(.top, 34.pt).padding(.bottom, 10.pt)
            ForEach(Studio.Page.allCases) { page in
                SettingsKit.PageRow(page.title, page.symbol, page.tint, on: d.page == page) { d.page = page }.focusEffectDisabled()
            }
            SettingsKit.PageRow("Settings", "gearshape.fill", .secondary, on: false) { s.press(.settings) }.focusEffectDisabled().help("Settings  ⌘,")
            Spacer(minLength: 0)
            HStack(spacing: 7.pt) {
                Circle().fill(s.m.phase == .refused ? .orange : s.m.phase.capturing ? .red : .green).frame(width: 8.pt, height: 8.pt)
                Text(s.m.phase == .refused ? "Microphone not allowed" : s.m.phase.capturing ? "Listening" : s.m.phase == .writing ? "Writing" : "Hold \(s.keys) and talk")
            }.font(Look.small).foregroundStyle(.secondary).padding(8.pt)
        }.padding(10.pt)
    }

    private var top: some View {
        HStack(spacing: 12.pt) {
            Text(d.page.title).font(.system(size: 16.pt, weight: .semibold))
            if d.page == .pipeline { Ways(d: d) }
            Spacer(minLength: 8)
            if d.page == .pipeline { said }
            Button { s.press(s.m.phase.capturing ? .stop : .start) } label: {
                Label(s.m.phase.capturing ? "Stop" : "Say Something", systemImage: s.m.phase.capturing ? "stop.fill" : "mic.fill")
            }.buttonStyle(.borderedProminent).tint(s.m.phase.capturing ? .red : .accentColor).disabled(s.m.phase == .writing).help(s.m.phase.capturing ? "Stop and write it" : "Talk, and see every step")
        }
    }

    /// Which dictation is open, and the newest ones to go to instead.
    private var said: some View {
        Menu {
            Button("The Newest") { d.chosen = nil }
            Divider()
            ForEach(s.rows.filter { !$0.unwritten }.prefix(15)) { e in Button("\(clock(e.at))  \(e.text.prefix(48).replacingOccurrences(of: "\n", with: " "))") { d.chosen = e.id } }
        } label: {
            if let e = d.entry { Text("\(day(e.at)) \(clock(e.at))").monospacedDigit() } else { Text("Nothing yet") }
        }.fixedSize().help("Which dictation to look at")
    }
}

/// Everything said, with the same rows as the floating history, and the picked one opened beside it.
struct HistoryPage: View {
    @ObservedObject var d: Studio
    @ObservedObject var s: Showing
    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            HStack(spacing: 10.pt) {
                SearchBox(s: s)
                if let e = s.found.first(where: { $0.id == s.picked }), !e.unwritten {
                    Button { d.show(e) } label: { Label("Open in Pipeline", systemImage: Studio.Page.pipeline.symbol) }.help("See every step")
                    Button { d.keepTest(e.said ?? e.before ?? e.text, e.text, app: e.app); d.page = .bench } label: { Label("Keep as a Test", systemImage: Studio.Page.bench.symbol) }.help("These words should always come out like this")
                }
            }.padding(.horizontal, 18.pt).padding(.vertical, 12.pt)
            Rows(s: s).padding(.horizontal, 8.pt).overlay(alignment: .bottom) { Removed(s: s) }
        }
    }
}

@MainActor
final class StudioWindow: NSObject, NSWindowDelegate {
    let d: Studio
    private let p: Preferences, windows: Windows, closed: () -> Void
    private var window: NSWindow?, watch: Any?
    var isOpen: Bool { window?.isVisible == true }
    init(_ d: Studio, _ p: Preferences, _ windows: Windows, closed: @escaping () -> Void) { (self.d, self.p, self.windows, self.closed) = (d, p, windows, closed) }

    func show(_ page: Studio.Page? = nil) {
        if let page { d.page = page }
        p.load()
        p.follow(windows.s)
        if window == nil {
            let w = NSWindow(contentRect: NSRect(origin: .zero, size: StudioView.size), styleMask: [.titled, .closable, .miniaturizable, .resizable, .fullSizeContentView], backing: .buffered, defer: false)
            (w.title, w.titleVisibility, w.titlebarAppearsTransparent, w.isReleasedWhenClosed, w.delegate, w.minSize) = ("zdictator", .hidden, true, false, self, StudioView.least)
            w.collectionBehavior = [.fullScreenPrimary]
            window = w
            fill()
            if !w.setFrameUsingName("studio") {
                let v = (NSScreen.screens.first { NSMouseInRect(NSEvent.mouseLocation, $0.frame, false) } ?? NSScreen.main)?.visibleFrame ?? .zero
                w.setFrameOrigin(NSPoint(x: v.midX - w.frame.width / 2, y: v.midY - w.frame.height / 2))
            }
            w.setFrameAutosaveName("studio")
        }
        d.fetch()
        front()
        if watch == nil { watch = NSEvent.addLocalMonitorForEvents(matching: .keyDown) { [weak self] e in self?.key(e) == true ? nil : e } }
    }

    private func front(_ tries: Int = 8) {
        NSApp.activate(ignoringOtherApps: true)
        window?.makeKeyAndOrderFront(nil)
        guard tries > 0, window?.isVisible == true else { return }
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.15) { if !NSApp.isActive { self.front(tries - 1) } }
    }

    /// Everything again at the text size the owner just picked.
    func fill() { window?.contentView = NSHostingView(rootView: StudioView(d: d, s: windows.s, p: p)); window?.minSize = StudioView.least }

    private func key(_ e: NSEvent) -> Bool {
        guard let w = window, e.window === w else { return false }
        return press(e, typing: (w.firstResponder as? NSTextView)?.isEditable == true)
    }

    /// What a key does here. True when it was one of ours.
    func press(_ e: NSEvent, typing: Bool) -> Bool {
        let c = e.charactersIgnoringModifiers?.lowercased() ?? "", shift = e.modifierFlags.contains(.shift)
        if e.modifierFlags.contains(.control) && e.keyCode == 48 {
            let all = Studio.Way.allCases, at = all.firstIndex(of: d.way) ?? 0
            if d.page != .pipeline { d.page = .pipeline } else { d.way = all[(at + (shift ? all.count - 1 : 1)) % all.count] }
            return true
        }
        if e.modifierFlags.contains(.command) {
            let pages = Studio.Page.allCases
            if let n = Int(c), n > 0, n <= pages.count { d.page = pages[n - 1]; return true }
            switch c {
            case ",": windows.s.press(.settings)
            case "r" where d.page == .bench: if !d.bench.running { d.bench.results = [:]; d.test(d.bench.cases.map(\.id)) }
            case "w": window?.performClose(nil)
            case "=", "+": windows.s.press(.size(1))
            case "-": windows.s.press(.size(-1))
            case "0": windows.s.press(.size(0))
            default: return d.page == .history && windows.key(e, typing)
            }
            return true
        }
        if typing { if e.keyCode == 53 { window?.makeFirstResponder(nil); return true }; return false }
        if d.page == .history { return e.keyCode == 53 ? false : windows.key(e, typing) }
        guard d.page == .pipeline else { return false }
        switch e.keyCode {
        case 123: d.step(-1); return true
        case 124: d.step(1); return true
        case 53: d.mark = nil; return true
        default: break
        }
        switch c {
        case " ": if let e = d.entry, e.audio != nil { windows.s.press(.play(e)) }
        case "u": if let m = d.open, m.edit != nil { d.turn(m) }
        case "e": if let e = d.entry { d.page = .history; windows.s.picked = e.id; windows.s.press(.fix(e)) }
        default: return false
        }
        return true
    }

    func windowWillClose(_ n: Notification) { windows.s.player.close(); p.follow(nil); closed() }
}
