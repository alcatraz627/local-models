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
                    case .pipeline: PipelinePage(d: d, s: s)
                    case .bench: BenchPage(d: d)
                    case .history: HistoryPage(d: d, s: s)
                    case .presets: PresetsPage(d: d)
                    }
                }.overlay(alignment: .bottom) { TakeBack(d: d) }.id(d.page).transition(.opacity).frame(maxWidth: .infinity, maxHeight: .infinity)
            }.background(Color(nsColor: .windowBackgroundColor).ignoresSafeArea()).animation(Look.move(Look.fast), value: d.page)
        }
        .font(Look.body).environment(\.settingsKitScale, Look.scale).controlSize(Look.size == 0 ? .small : Look.size == 1 ? .regular : .large)
        .ignoresSafeArea()
        .onChange(of: s.m.phase.capturing) { _, on in if on { d.chosen = nil } }        // what is being said now is what to look at
    }

    private var sidebar: some View {
        VStack(alignment: .leading, spacing: 2.pt) {
            SettingsKit.Header(PreferencesView.facts, under: "\(s.rows.count) said", icon: { LiveIcon(p: p) }, back: { Waves(p: p) }).padding(.top, 34.pt).padding(.bottom, 10.pt)
            ForEach(Studio.Page.allCases) { page in
                SettingsKit.PageRow(page.title, page.symbol, page.tint, on: d.page == page) { d.page = page }.focusEffectDisabled()
            }
            SettingsKit.PageRow("Settings", "gearshape.fill", .secondary, on: false) { s.press(.settings) }.focusEffectDisabled().help("Settings  ⌘,")
            Spacer(minLength: 0)
            SettingsKit.PageRow("Keys", "keyboard", .secondary, on: false) { d.keysShown.toggle() }.focusEffectDisabled().help("Keys  ⌘/")
                .popover(isPresented: $d.keysShown, arrowEdge: .trailing) { KeyList(page: d.page) }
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
            Button { if !s.m.phase.capturing { (d.chosen, d.page) = (nil, .pipeline) }; s.press(s.m.phase.capturing ? .stop : .start) } label: {
                Label(s.m.phase.capturing ? "Stop" : "Say Something", systemImage: s.m.phase.capturing ? "stop.fill" : "mic.fill")
            }.buttonStyle(.borderedProminent).tint(s.m.phase.capturing ? .red : .accentColor).disabled(s.m.phase == .writing).focusEffectDisabled().help(s.m.phase.capturing ? "Stop and write it" : "Talk, and see every step")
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
        }.fixedSize().help(d.entry.map { Date(timeIntervalSince1970: $0.at).formatted(date: .complete, time: .standard) } ?? "Nothing yet")
    }
}

/// The keys of the main window, by page.
struct KeyList: View {
    let page: Studio.Page
    private var keys: [(String, String)] {
        let here: [(String, String)]
        switch page {
        case .pipeline: here = [("← →", "Go through the changes"), ("U", "Undo a change"), ("Space", "Play"), ("E", "Fix the words"), ("⌃⇥", "Next view"), ("Esc", "Let go of the change")]
        case .bench: here = [("↑ ↓", "Choose a test"), ("⌘R", "Run all"), ("⌘F", "Search"), ("⌘Z", "Put a removed one back")]
        case .history: here = [("↑ ↓", "Choose"), ("⏎", "Open in Pipeline"), ("⌘⏎", "Type it"), ("⌘C", "Copy"), ("Space", "Play"), ("E", "Fix the words"), ("M", "Mark as wrong"), ("⌫", "Remove"), ("⌘Z", "Undo"), ("⌘F", "Search")]
        case .presets: here = [("↑ ↓", "Choose a preset"), ("⌘Z", "Undo a change")]
        }
        return here + [("⌘1 – ⌘4", "Pages"), ("⌘+ ⌘− ⌘0", "Text size"), ("⌘,", "Settings"), ("⌘W", "Close")]
    }
    var body: some View {
        Grid(alignment: .leading, horizontalSpacing: 14.pt, verticalSpacing: 6.pt) {
            ForEach(keys, id: \.0) { k in GridRow { Text(k.0).font(Look.strong).gridColumnAlignment(.trailing); Text(k.1).foregroundStyle(.secondary) } }
        }.font(Look.body).padding(16.pt)
    }
}

/// Something just changed or taken away here, for as long as it can be put back.
struct TakeBack: View {
    @ObservedObject var d: Studio
    var body: some View {
        ZStack {
            if let u = d.undo {
                HStack(spacing: 10.pt) {
                    Text(u.what)
                    Button { d.takeBack() } label: { Label("Undo", systemImage: "arrow.uturn.backward") }.buttonStyle(Quiet(filled: true)).help("Undo  ⌘Z")
                }
                .font(Look.small).padding(.leading, 12.pt).padding(.trailing, 4.pt).frame(height: 32.pt)
                .background(.regularMaterial, in: Capsule()).overlay(Capsule().strokeBorder(Look.line)).shadow(color: .black.opacity(0.18), radius: 8, y: 2).transition(.opacity)
            }
        }.padding(.bottom, 14.pt).animation(Look.move(Look.fast), value: d.undo?.id)
    }
}

extension Studio {
    struct Undo {
        let id = UUID()
        let what: String
        let act: () -> Void
    }
    func offer(_ what: String, _ act: @escaping () -> Void) {
        let u = Undo(what: what, act: act)
        undo = u
        DispatchQueue.main.asyncAfter(deadline: .now() + 10) { [weak self] in if self?.undo?.id == u.id { self?.undo = nil } }
    }
    func takeBack() { let u = undo; undo = nil; u?.act() }

    /// The next or the last test or preset. False on a page with no list of its own.
    func move(_ by: Int) -> Bool {
        func next(_ ids: [String], _ now: String?) -> String? { ids.isEmpty ? nil : ids[min(max((now.flatMap(ids.firstIndex) ?? (by > 0 ? -1 : ids.count)) + by, 0), ids.count - 1)] }
        switch page {
        case .bench: bench.picked = next(bench.shown.map(\.id), bench.picked) ?? bench.picked
        case .presets: presets.picked = next(presets.all.map(\.id), presets.picked) ?? presets.picked
        default: return false
        }
        return true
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
            Rows(s: s).frame(maxWidth: .infinity, maxHeight: .infinity).padding(.horizontal, 8.pt).overlay(alignment: .bottom) { Removed(s: s) }
        }
    }
}

@MainActor
final class StudioWindow: NSObject, NSWindowDelegate {
    let d: Studio
    private let p: Preferences, windows: Windows, left: () -> Void, closed: () -> Void
    private var window: NSWindow?, watch: Any?
    var isOpen: Bool { window?.isVisible == true || window?.isMiniaturized == true }
    var keyed: NSWindow? { window?.isKeyWindow == true ? window : nil }
    var follows: Bool { window?.isKeyWindow == true && d.page == .pipeline }       // it shows a dictation as it is said
    init(_ d: Studio, _ p: Preferences, _ windows: Windows, left: @escaping () -> Void = {}, closed: @escaping () -> Void) { (self.d, self.p, self.windows, self.left, self.closed) = (d, p, windows, left, closed) }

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
        if window?.isMiniaturized == true { window?.deminiaturize(nil) }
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
        if e.modifierFlags.contains([.command, .option]) { return false }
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
            case "/", "?": d.keysShown.toggle()
            case "f" where d.page == .bench: d.searching += 1
            case "f" where d.page != .history: d.page = .history; windows.s.searching += 1
            case "z" where !typing && d.undo != nil: d.takeBack()
            case "\r" where d.page == .history: if let e = windows.s.found.first(where: { $0.id == windows.s.picked }), !e.unwritten { windows.s.press(.send(.cursor, e)) }
            default: return d.page == .history && windows.key(e, typing)
            }
            return true
        }
        if e.keyCode == 53 && d.keysShown { d.keysShown = false; return true }
        if windows.s.writing { if e.keyCode == 53 { windows.s.press(.leave); return true }; return false }
        if typing {
            if e.keyCode == 53 {
                if d.page == .history && !windows.s.search.isEmpty { windows.s.search = "" } else if d.page == .bench && !d.bench.search.isEmpty { d.bench.search = "" } else { window?.makeFirstResponder(nil) }
                return true
            }
            if d.page == .history && e.keyCode == 36 { window?.makeFirstResponder(nil); return true }       // to the row found
            return d.page == .history && [125, 126].contains(e.keyCode) && windows.key(e, typing)
        }
        if d.page == .history {
            let picked = windows.s.found.first { $0.id == windows.s.picked }
            if e.keyCode == 53 { if windows.s.m.phase.capturing || windows.s.search.isEmpty { return false }; windows.s.search = ""; return true }
            if e.keyCode == 36 { if let e = picked { e.unwritten ? windows.s.press(.rescue(e)) : d.show(e) }; return true }        // this window is for looking; ⌘⏎ types it
            return windows.key(e, typing)
        }
        if [125, 126].contains(e.keyCode) { return d.move(e.keyCode == 125 ? 1 : -1) }
        guard d.page == .pipeline else { return false }
        switch e.keyCode {
        case 123: d.step(-1); return true
        case 124: d.step(1); return true
        case 53 where windows.s.m.phase.capturing: return false         // drops the recording, as everywhere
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

    func windowDidResignKey(_ n: Notification) { left() }

    func windowWillClose(_ n: Notification) { windows.s.player.close(); p.follow(nil); closed() }
}
