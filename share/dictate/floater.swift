// The panel that shows what was heard: the words, where they went, and everything said before.
//
// It floats over every app and never takes the keyboard from the one being typed in; only the search
// box in the history does, when it is clicked. A result stays until it is closed or the next one
// replaces it. dictate.swift decides what happens; this file only shows it and reports presses.

import AppKit
import SwiftUI

// MARK: - What was said before

/// One dictation: the words, and where they ended up ("Typed in Ghostty", "On the clipboard", "Draft FD-70 · csync").
struct Entry: Codable, Identifiable, Equatable {
    var id = UUID().uuidString
    var at = Date().timeIntervalSince1970
    var text: String
    var to: String
    var seconds: Double = 0
    var audio: String?
    var language: String?
    var app: String?                        // the app they were typed in, for its icon
    var drafted: Bool { to.hasPrefix("Draft") || to.contains(" drafts") }
}

/// The owner's past dictations, newest first, in one private file on this Mac.
final class History {
    static let most = 500
    let file: URL
    private(set) var rows: [Entry] = []

    init(_ file: URL) {
        self.file = file
        let text = (try? String(contentsOf: file, encoding: .utf8)) ?? ""
        rows = text.split(separator: "\n").compactMap { try? JSONDecoder().decode(Entry.self, from: Data($0.utf8)) }
        rows = Array(rows.sorted { $0.at > $1.at }.prefix(Self.most))
    }

    func put(_ e: Entry) {
        if let i = rows.firstIndex(where: { $0.id == e.id }) { rows[i] = e } else { rows.insert(e, at: 0) }
        rows = Array(rows.prefix(Self.most))
        save()
    }

    func remove(_ e: Entry) { rows.removeAll { $0.id == e.id }; save() }

    private func save() {
        let lines = rows.reversed().compactMap { try? String(data: JSONEncoder().encode($0), encoding: .utf8) }
        try? (lines.joined(separator: "\n") + "\n").write(to: file, atomically: true, encoding: .utf8)
        try? FileManager.default.setAttributes([.posixPermissions: 0o600], ofItemAtPath: file.path)
    }
}

// MARK: - What the panel is showing

enum Stage: Equatable {
    case idle, listening, writing
    case done(Entry)
    case doubt(Entry)                       // heard in a language the owner does not use, so not typed
    case problem(String, String)            // what went wrong, and what clears it
    case refused                            // macOS does not let it use the microphone
}

enum Press { case copy, insert, desk, play, delete, settings }

final class Showing: ObservableObject {
    @Published var stage: Stage = .idle
    @Published var level: Float = 0
    @Published var seconds = 0
    @Published var open = false
    @Published var search = ""
    @Published var rows: [Entry] = []
    @Published var busy: String?            // the entry being sorted into Frontdesk drafts
    @Published var copied: String?
    @Published var removing: String?        // pressed delete once; the second press removes it
    @Published var hint = ""
    var keys = "fn"
    var press: (Press, Entry) -> Void = { _, _ in }
    var close: () -> Void = {}
    var toggle: () -> Void = {}

    var found: [Entry] {
        let words = search.lowercased().split(separator: " ")
        return words.isEmpty ? rows : rows.filter { e in words.allSatisfy { "\(e.text) \(e.to)".lowercased().contains($0) } }
    }
}

// MARK: - Look

enum Look {
    static let width: CGFloat = 380, tall: CGFloat = 460, radius: CGFloat = 14
    static let body = Font.system(size: 13), small = Font.system(size: 11), strong = Font.system(size: 12, weight: .semibold)
    static let line = Color.primary.opacity(0.10), fill = Color.primary.opacity(0.07), pressed = Color.primary.opacity(0.14)
}

/// The blurred backdrop system panels use. Offscreen it draws nothing, so pictures get a plain colour.
struct Backdrop: NSViewRepresentable {
    func makeNSView(context: Context) -> NSVisualEffectView {
        let v = NSVisualEffectView()
        (v.material, v.blendingMode, v.state) = (.popover, .behindWindow, .active)
        return v
    }
    func updateNSView(_ v: NSVisualEffectView, context: Context) {}
}

struct Quiet: ButtonStyle {
    func makeBody(configuration c: Configuration) -> some View { Shade(on: c.isPressed) { c.label } }
    struct Shade<L: View>: View {
        let on: Bool
        @ViewBuilder let label: () -> L
        @State private var over = false
        var body: some View {
            label().padding(.horizontal, 7).frame(minWidth: 24, minHeight: 24)
                .background(on ? Look.pressed : over ? Look.fill : .clear, in: RoundedRectangle(cornerRadius: 6))
                .contentShape(Rectangle()).onHover { over = $0 }
        }
    }
}

/// macOS shows no tooltips on a panel like this, so the phrase goes to the line at its foot.
struct Hinted: ViewModifier {
    @ObservedObject var s: Showing
    let words: String
    func body(content: Content) -> some View {
        content.accessibilityLabel(words).onHover { s.hint = $0 ? words : (s.hint == words ? "" : s.hint) }
    }
}
extension View { func hint(_ w: String, _ s: Showing) -> some View { modifier(Hinted(s: s, words: w)) } }

/// Bars that follow the voice, so silence from a wrong microphone shows at once.
struct Bars: View {
    let level: Float
    var body: some View {
        HStack(spacing: 2.5) {
            ForEach(Array([0.55, 0.85, 1.0, 0.75, 0.5].enumerated()), id: \.offset) { _, share in
                Capsule().fill(.red).frame(width: 3, height: 4 + CGFloat(level) * 16 * share)
            }
        }.frame(width: 26, height: 20).animation(.easeOut(duration: 0.08), value: level)
    }
}

func ago(_ t: Double) -> String {
    let s = Int(Date().timeIntervalSince1970 - t)
    if s < 60 { return "now" }
    if s < 3600 { return "\(s / 60)m" }
    if s < 86400 { return "\(s / 3600)h" }
    let f = DateFormatter()
    f.dateFormat = "d MMM"
    return f.string(from: Date(timeIntervalSince1970: t))
}

/// The app's own icon for words typed there, a tray for drafts, a clipboard for the rest.
struct Where: View {
    let e: Entry
    var body: some View {
        if let id = e.app, let url = NSWorkspace.shared.urlForApplication(withBundleIdentifier: id) {
            Image(nsImage: NSWorkspace.shared.icon(forFile: url.path)).resizable().frame(width: 16, height: 16)
        } else {
            Image(systemName: e.drafted ? "tray.fill" : e.to == "Not typed" ? "questionmark.circle" : "doc.on.clipboard").frame(width: 16, height: 16)
        }
    }
}

// MARK: - Parts

/// The line that says what is happening now. It heads the small panel and the history alike.
struct Now: View {
    @ObservedObject var s: Showing
    var body: some View {
        HStack(spacing: 8) {
            switch s.stage {
            case .listening:
                Bars(level: s.level)
                Text("Listening").font(Look.strong)
                Text(String(format: "%d:%02d", s.seconds / 60, s.seconds % 60)).font(Look.small.monospacedDigit()).foregroundStyle(.secondary)
            case .writing:
                ProgressView().controlSize(.small).frame(width: 26)
                Text("Writing").font(Look.strong)
            case .done(let e):
                Where(e: e).foregroundStyle(.green)
                Text(e.to).font(Look.strong).lineLimit(1)
            case .doubt(let e):
                Image(systemName: "questionmark.circle.fill").foregroundStyle(.orange)
                Text("Heard as \(e.language ?? "another language")").font(Look.strong)
            case .problem(let what, _):
                Image(systemName: "exclamationmark.circle.fill").foregroundStyle(.orange)
                Text(what).font(Look.strong)
            case .refused:
                Image(systemName: "mic.slash.fill").foregroundStyle(.orange)
                Text("Microphone not allowed").font(Look.strong)
            case .idle:
                Image(systemName: "mic.fill").foregroundStyle(.secondary)
                Text("Dictation").font(Look.strong)
            }
            Spacer(minLength: 12)
            if s.stage == .listening {
                Text("esc to drop").font(Look.small).foregroundStyle(.secondary)
            } else if s.stage != .writing {
                Button { s.toggle() } label: { Image(systemName: s.open ? "chevron.down" : "clock.arrow.circlepath") }
                    .buttonStyle(Quiet()).hint(s.open ? "Close the history" : "Open the history", s)
                Button { s.close() } label: { Image(systemName: "xmark") }.buttonStyle(Quiet()).hint("Close", s)
            }
        }.font(Look.body).frame(height: 24)
    }
}

struct Actions: View {
    @ObservedObject var s: Showing
    let e: Entry
    var row = false
    var body: some View {
        HStack(spacing: 2) {
            Button { s.press(.copy, e) } label: { Label(s.copied == e.id ? "Copied" : "Copy", systemImage: s.copied == e.id ? "checkmark" : "doc.on.doc") }
            if row || s.stage == .doubt(e) {
                Button { s.press(.insert, e) } label: { Label("Type", systemImage: "text.cursor") }.hint("Type it at the cursor", s)
            }
            if !e.drafted {
                Button { s.press(.desk, e) } label: {
                    if s.busy == e.id { HStack(spacing: 5) { ProgressView().controlSize(.mini); Text("Sorting") } }
                    else { Label("To Frontdesk", systemImage: "tray.and.arrow.down") }
                }.disabled(s.busy != nil).hint("Save as Frontdesk drafts", s)
            }
            Spacer(minLength: 0)
            if e.audio != nil {
                Button { s.press(.play, e) } label: { Image(systemName: "play.fill") }.hint("Play the recording", s)
            }
            if row {
                Button { s.press(.delete, e) } label: {
                    if s.removing == e.id { Text("Confirm removal").foregroundStyle(.red) } else { Image(systemName: "trash") }
                }.hint("Remove from the history", s)
            }
        }.font(Look.small).buttonStyle(Quiet()).labelStyle(.titleAndIcon).padding(.horizontal, -7)
    }
}

struct Row: View {
    @ObservedObject var s: Showing
    let e: Entry
    let picked: Bool
    @State private var over = false
    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            Text(e.text).font(Look.body).lineLimit(picked ? nil : 2).frame(maxWidth: .infinity, alignment: .leading)
            HStack(spacing: 6) {
                Where(e: e)
                Text(e.to).lineLimit(1)
                Spacer(minLength: 8)
                Text(ago(e.at)).monospacedDigit()
            }.font(Look.small).foregroundStyle(.secondary)
            if picked { Actions(s: s, e: e, row: true) }
        }
        .padding(.horizontal, 10).padding(.vertical, 8)
        .background(picked ? Look.fill : over ? Look.fill.opacity(0.6) : .clear, in: RoundedRectangle(cornerRadius: 8))
        .contentShape(Rectangle()).onHover { over = $0 }
    }
}

struct Past: View {
    @ObservedObject var s: Showing
    @State var picked: String?
    var body: some View {
        VStack(spacing: 8) {
            HStack(spacing: 6) {
                Image(systemName: "magnifyingglass").foregroundStyle(.secondary)
                TextField("Search what you said", text: $s.search).textFieldStyle(.plain)
                if !s.search.isEmpty {
                    Button { s.search = "" } label: { Image(systemName: "xmark.circle.fill").foregroundStyle(.secondary) }.buttonStyle(.plain).hint("Clear the search", s)
                }
            }.font(Look.body).padding(.horizontal, 9).frame(height: 28).background(Look.fill, in: RoundedRectangle(cornerRadius: 7))
            if s.found.isEmpty {
                VStack(spacing: 4) {
                    Text(s.rows.isEmpty ? "Nothing said yet" : "No match").font(Look.strong)
                    if s.rows.isEmpty { Text("Hold \(s.keys) and talk").font(Look.small).foregroundStyle(.secondary) }
                }.frame(maxWidth: .infinity, maxHeight: .infinity)
            } else {
                ScrollView {
                    LazyVStack(spacing: 2) {
                        ForEach(s.found) { e in
                            Row(s: s, e: e, picked: picked == e.id).onTapGesture { withAnimation(.easeOut(duration: 0.15)) { picked = picked == e.id ? nil : e.id } }
                        }
                    }
                }
            }
        }
    }
}

struct FloaterView: View {
    @ObservedObject var s: Showing
    var plain = false                       // for pictures, where the blur cannot be drawn
    var picked: String?
    private var small: Bool { !s.open && (s.stage == .listening || s.stage == .writing) }
    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            Now(s: s)
            switch s.stage {
            case .done(let e), .doubt(let e):
                Text(e.text).font(Look.body).lineLimit(s.open ? 3 : 6).textSelection(.enabled).fixedSize(horizontal: false, vertical: true)
                Actions(s: s, e: e)
            case .problem(_, let fix) where !fix.isEmpty:
                Text(fix).font(Look.small).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            case .refused:
                Button { s.press(.settings, Entry(text: "", to: "")) } label: { Label("Open microphone settings", systemImage: "gear") }
                    .buttonStyle(Quiet()).font(Look.small).padding(.horizontal, -7)
            default: EmptyView()
            }
            if s.open {
                Divider()
                Past(s: s, picked: picked)
                Text(s.hint.isEmpty ? (s.rows.isEmpty ? " " : "Hold \(s.keys) and talk") : s.hint).font(Look.small).foregroundStyle(.secondary).lineLimit(1)
            }
        }
        .padding(.horizontal, 14).padding(.vertical, small ? 8 : 12)
        .frame(width: small ? 270 : Look.width, height: s.open ? Look.tall : nil, alignment: .top)
        .background { if plain { Color(nsColor: .windowBackgroundColor) } else { Backdrop() } }
        .clipShape(RoundedRectangle(cornerRadius: Look.radius, style: .continuous))
        .overlay(RoundedRectangle(cornerRadius: Look.radius, style: .continuous).strokeBorder(Look.line))
    }
}

// MARK: - The window

private final class FloaterPanel: NSPanel {
    var escape: () -> Void = {}
    override var canBecomeKey: Bool { true }
    override func cancelOperation(_ sender: Any?) { escape() }
}

/// Near the bottom of the screen with the pointer, or wherever it was last dragged to.
final class Floater: NSObject, NSWindowDelegate {
    let s = Showing()
    private let panel = FloaterPanel(contentRect: .zero, styleMask: [.borderless, .nonactivatingPanel], backing: .buffered, defer: false)
    private let host: NSHostingView<FloaterView>
    private var placing = false
    private static let place = "floaterPlace"

    override init() {
        host = NSHostingView(rootView: FloaterView(s: s))
        super.init()
        panel.contentView = host
        (panel.isOpaque, panel.backgroundColor, panel.hasShadow) = (false, .clear, true)
        (panel.level, panel.hidesOnDeactivate, panel.isMovableByWindowBackground) = (.statusBar, false, true)
        panel.becomesKeyOnlyIfNeeded = true
        panel.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary]
        panel.delegate = self
        panel.escape = { [weak self] in self?.dismiss() }
        s.close = { [weak self] in self?.dismiss() }
        s.toggle = { [weak self] in self?.show { $0.open.toggle(); $0.hint = "" } }
    }

    var showing: Bool { panel.isVisible }

    /// Change what is shown, then fit the panel to it with its lower edge where it was.
    func show(_ change: (Showing) -> Void) {
        change(s)
        DispatchQueue.main.async { self.fit() }
    }

    private func fit() {
        host.layoutSubtreeIfNeeded()
        let size = host.fittingSize
        let foot = panel.isVisible ? NSPoint(x: panel.frame.midX, y: panel.frame.minY) : home()
        let here = NSScreen.screens.first { $0.frame.contains(foot) } ?? NSScreen.main
        var at = NSRect(x: foot.x - size.width / 2, y: foot.y, width: size.width, height: size.height)
        if let v = here?.visibleFrame {
            at.origin.x = min(max(at.minX, v.minX + 8), v.maxX - size.width - 8)
            at.origin.y = min(max(at.minY, v.minY + 8), v.maxY - size.height - 8)
        }
        placing = true
        panel.setFrame(at, display: true)
        placing = false
        panel.invalidateShadow()
        panel.orderFrontRegardless()
    }

    private func home() -> NSPoint {
        let screen = NSScreen.screens.first { NSMouseInRect(NSEvent.mouseLocation, $0.frame, false) } ?? NSScreen.main
        let v = screen?.visibleFrame ?? .zero
        if let kept = UserDefaults.standard.array(forKey: Self.place) as? [Double], kept.count == 2 {
            return NSPoint(x: v.minX + v.width * kept[0], y: v.minY + v.height * kept[1])
        }
        return NSPoint(x: v.midX, y: v.minY + 72)
    }

    func windowDidMove(_ n: Notification) {
        guard !placing, NSEvent.pressedMouseButtons != 0, let v = panel.screen?.visibleFrame, v.width > 0 else { return }
        UserDefaults.standard.set([(panel.frame.midX - v.minX) / v.width, (panel.frame.minY - v.minY) / v.height], forKey: Self.place)
    }

    func dismiss() {
        panel.orderOut(nil)
        (s.stage, s.open, s.search, s.hint) = (.idle, false, "", "")
    }

    /// Give the keyboard back to the app behind, so typed words land there.
    func yield() { if panel.isKeyWindow { panel.orderOut(nil); panel.orderFrontRegardless() } }
}

/// One state drawn to a PNG without showing it, so every state can be looked at.
func picture(_ file: String, _ state: String, light: Bool) {
    _ = NSApplication.shared
    let now = Date().timeIntervalSince1970
    let said = [Entry(at: now - 20, text: "Can you add a snooze to the timers, and make the photo backup pause when the battery is low?", to: "Typed in Ghostty", seconds: 6, audio: "x", app: "com.mitchellh.ghostty"),
                Entry(at: now - 300, text: "Remind me to clean up the trial models.", to: "Draft FD-70 · local-models", seconds: 4, audio: "x"),
                Entry(at: now - 7200, text: "अब मैं हिंदी में बात कर रहा हूं", to: "Typed in Google Chrome", seconds: 3, audio: "x", app: "com.google.Chrome"),
                Entry(at: now - 90000, text: "The demo went well. They want the pricing page by Friday, and somebody has to check the numbers on the second slide before it goes out again.", to: "On the clipboard", seconds: 11)]
    let s = Showing()
    (s.rows, s.level, s.seconds, s.keys) = (said, 0.7, 5, "fn or right ⌥")
    switch state {
    case "listening": s.stage = .listening
    case "writing": s.stage = .writing
    case "done": s.stage = .done(said[0])
    case "saved": s.stage = .done(said[1])
    case "sorting": (s.stage, s.busy) = (.done(said[0]), said[0].id)
    case "doubt": s.stage = .doubt(Entry(text: "Wan diok diok negal ginsen", to: "", language: "Malay"))
    case "problem": s.stage = .problem("Frontdesk did not answer", "The words are on the clipboard")
    case "refused": s.stage = .refused
    case "history": s.open = true
    case "removing": (s.open, s.removing) = (true, said[1].id)
    case "history-live": (s.open, s.stage) = (true, .listening)
    case "nothing": (s.open, s.rows) = (true, [])
    case "nomatch": (s.open, s.search) = (true, "giraffe")
    default: FileHandle.standardError.write(Data("no such state: \(state)\n".utf8)); exit(2)
    }
    let view = NSHostingView(rootView: FloaterView(s: s, plain: true, picked: ["history", "removing"].contains(state) ? said[1].id : nil))
    view.appearance = NSAppearance(named: light ? .aqua : .darkAqua)
    let window = NSWindow(contentRect: NSRect(origin: .zero, size: view.fittingSize), styleMask: .borderless, backing: .buffered, defer: false)
    window.appearance = view.appearance
    window.contentView = view
    view.frame = NSRect(origin: .zero, size: view.fittingSize)
    view.layoutSubtreeIfNeeded()
    RunLoop.main.run(until: Date().addingTimeInterval(0.3))
    guard let rep = view.bitmapImageRepForCachingDisplay(in: view.bounds) else { exit(1) }
    view.cacheDisplay(in: view.bounds, to: rep)
    try? rep.representation(using: .png, properties: [:])?.write(to: URL(fileURLWithPath: file))
}
