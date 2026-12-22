// The floater, and the parts it shares with the history in list.swift: the line that says what is happening, the buttons and the note.

import AppKit
import SwiftUI

// MARK: - Look

enum Look {
    static let width: CGFloat = 380, radius: CGFloat = 14
    static let body = Font.system(size: 13), small = Font.system(size: 11), strong = Font.system(size: 12, weight: .semibold)
    static let line = Color.primary.opacity(0.10), fill = Color.primary.opacity(0.07), pressed = Color.primary.opacity(0.14)
    static let fast = 0.13, slow = 0.26
    /// The house curve, or no movement when macOS is set to reduce it.
    static func move(_ seconds: Double) -> Animation? {
        NSWorkspace.shared.accessibilityDisplayShouldReduceMotion ? nil : .timingCurve(0.2, 0, 0, 1, duration: seconds)
    }
}

struct Quiet: ButtonStyle {
    var filled = false
    func makeBody(configuration c: Configuration) -> some View { Shade(on: c.isPressed, filled: filled) { c.label } }
    struct Shade<L: View>: View {
        let on: Bool, filled: Bool
        @ViewBuilder let label: () -> L
        @State private var over = false
        var body: some View {
            label().padding(.horizontal, 7).frame(minWidth: 24, minHeight: 24)
                .background(on ? Look.pressed : over ? Look.fill.opacity(filled ? 1.6 : 1) : filled ? Look.fill : .clear, in: RoundedRectangle(cornerRadius: 6))
                .contentShape(Rectangle()).onHover { over = $0 }
        }
    }
}

/// macOS shows no tooltips on a panel like this, so the phrase goes to the line at the foot of the list.
struct Hinted: ViewModifier {
    let s: Showing
    let words: String
    func body(content: Content) -> some View {
        content.accessibilityLabel(words).onHover { over in
            if over { s.hint.words = words } else if s.hint.words == words { s.hint.words = "" }
        }
    }
}
extension View { func hint(_ w: String, _ s: Showing) -> some View { modifier(Hinted(s: s, words: w)) } }

/// Bars that follow the voice, so silence from a wrong microphone shows at once.
struct Bars: View {
    @ObservedObject var voice: Voice
    let heard: Bool
    var body: some View {
        HStack(spacing: 2.5) {
            ForEach(Array([0.55, 0.85, 1.0, 0.75, 0.5].enumerated()), id: \.offset) { _, share in
                Capsule().fill(heard ? Color.primary : Color.secondary).frame(width: 3, height: 4 + CGFloat(voice.level) * 16 * share)
            }
        }.frame(width: 26, height: 20).animation(.easeOut(duration: 0.08), value: voice.level)
    }
}

/// The app's own icon for words typed there, a tray for drafts, a clipboard for the rest.
struct Where: View {
    let e: Entry
    var body: some View {
        if let id = e.app, let icon = Self.icon(id) {
            Image(nsImage: icon).resizable().frame(width: 16, height: 16)
        } else {
            Image(systemName: symbol).frame(width: 16, height: 16)
        }
    }

    private var symbol: String {
        if e.drafted { return "tray.fill" }
        if e.unwritten { return "waveform" }
        if e.to.isEmpty { return "circle.dashed" }
        return e.to == "Not typed" ? "questionmark.circle" : "doc.on.clipboard"
    }

    /// Looked up on disk once for each app.
    private static var icons: [String: NSImage] = [:]
    private static func icon(_ id: String) -> NSImage? {
        if let known = icons[id] { return known }
        guard let url = NSWorkspace.shared.urlForApplication(withBundleIdentifier: id) else { return nil }
        icons[id] = NSWorkspace.shared.icon(forFile: url.path)
        return icons[id]
    }
}

// MARK: - Parts

/// How long the recording is so far.
private struct Elapsed: View {
    @ObservedObject var voice: Voice
    var body: some View { Text(length(voice.seconds)).font(Look.small.monospacedDigit()).foregroundStyle(.secondary) }
}

/// The line that says what is happening now. It heads the floater and the list alike.
struct Now: View {
    @ObservedObject var s: Showing
    private var list: Bool { s.m.shape == .list }
    var body: some View {
        HStack(spacing: 8) {
            switch s.m.phase {
            case .armed:
                Bars(voice: s.voice, heard: false)
                Text(s.m.silent ? "No sound" : "Mic on").font(Look.strong)
                if s.m.silent { Text(s.mic).font(Look.small).foregroundStyle(.secondary).lineLimit(1) } else { Elapsed(voice: s.voice) }
            case .listening:
                Bars(voice: s.voice, heard: true)
                Text("Listening").font(Look.strong)
                Elapsed(voice: s.voice)
            case .writing:
                ProgressView().controlSize(.small).frame(width: 26)
                Text("Writing").font(Look.strong)
            case .ready(let e) where e.to.isEmpty:
                Image(systemName: "checkmark.circle.fill").foregroundStyle(.green)
                Text("Ready").font(Look.strong)
            case .ready(let e):
                Where(e: e).foregroundStyle(.green)
                Text(e.to).font(Look.strong).lineLimit(1)
            case .doubt(let e):
                Image(systemName: "questionmark.circle.fill").foregroundStyle(.orange)
                Text("Heard as \(e.language ?? "another language")").font(Look.strong)
            case .kept(let e, _):
                Image(systemName: "waveform").foregroundStyle(.orange)
                Text(e.to).font(Look.strong).lineLimit(1)
                Text(length(Int(e.seconds))).font(Look.small.monospacedDigit()).foregroundStyle(.secondary)
            case .problem(let what, _):
                Image(systemName: "exclamationmark.circle.fill").foregroundStyle(.orange)
                Text(what).font(Look.strong).lineLimit(1)
            case .refused:
                Image(systemName: "mic.slash.fill").foregroundStyle(.orange)
                Text("Microphone not allowed").font(Look.strong)
            case .idle:
                Image(systemName: "mic.fill").foregroundStyle(.secondary)
                Text("Hold \(s.keys) and talk").foregroundStyle(.secondary).lineLimit(1)
            }
            Spacer(minLength: 8)
            if s.m.phase.capturing {
                Text("esc to drop").font(Look.small).foregroundStyle(.secondary).fixedSize()
                if s.m.latched {
                    Button { s.press(.stop) } label: { Image(systemName: "stop.fill").foregroundStyle(.red) }.hint("Stop and write it", s)
                }
            } else if s.m.phase != .writing {
                if list {
                    Image(systemName: "keyboard").foregroundStyle(.secondary).frame(minWidth: 24, minHeight: 24).contentShape(Rectangle())
                        .hint("↑↓ choose   ⏎ type   ⌘C copy   space play   m mark   ⌘F search", s)
                }
                Button { s.press(.start) } label: { Image(systemName: "mic.badge.plus") }.hint("Start listening", s)
                if !list {
                    Button { s.press(.list) } label: { Image(systemName: "list.bullet") }.hint("Show the history", s)
                    Button { s.press(.close) } label: { Image(systemName: "xmark") }.hint("Close", s)
                }
            }
        }.buttonStyle(Quiet()).font(Look.body).frame(height: 24)
    }
}

/// Where these words can go next, then what can be done with the recording.
struct Actions: View {
    @ObservedObject var s: Showing
    let e: Entry
    var row = false
    var body: some View {
        HStack(spacing: 2) {
            if e.unwritten {
                Button { s.press(.rescue(e)) } label: { Label("Write it", systemImage: "text.append") }.buttonStyle(Quiet(filled: true))
            }
            ForEach(Place.allCases.filter { $0.takes(e) }) { p in
                Button { s.press(.send(p, e)) } label: {
                    if p == .desk && s.busy == e.id {
                        HStack(spacing: 5) { ProgressView().controlSize(.mini); Text("Sorting") }
                    } else {
                        Label(s.title(p, e), systemImage: p == .clipboard && s.copied == e.id ? "checkmark" : p.symbol)
                            .lineLimit(1)
                            .contentTransition(.symbolEffect(.replace))
                    }
                }
                .buttonStyle(Quiet(filled: p == .cursor && e.waiting)).disabled(p == .desk && s.busy != nil)
            }
            Spacer(minLength: 0)
            Button { s.press(.flag(e)) } label: { Image(systemName: e.flag == nil ? "flag" : "flag.fill").foregroundStyle(e.flag == nil ? Color.primary : .orange) }
                .hint(e.flag == nil ? "Mark as wrong" : "Edit the note", s)
            Replay(s: s, player: s.player, e: e)
            if row {
                Button { s.press(.delete(e)) } label: {
                    if s.removing == e.id { Label("Confirm removal", systemImage: "trash").foregroundStyle(.red).fixedSize() } else { Image(systemName: "trash") }
                }.hint("Remove from the history", s)
            }
        }.font(Look.small).buttonStyle(Quiet()).labelStyle(.titleAndIcon).padding(.horizontal, e.waiting || e.unwritten ? 0 : -7)
    }
}

/// What is wrong with a marked dictation: the note, or the box to write it in.
struct Note: View {
    @ObservedObject var s: Showing
    let e: Entry
    @State private var words = ""
    @FocusState private var typing: Bool
    var body: some View {
        if s.noting == e.id {
            HStack(spacing: 6) {
                Image(systemName: "flag.fill").foregroundStyle(.orange)
                TextField("Note", text: $words, prompt: Text("What went wrong? (optional)").foregroundStyle(.secondary))
                    .textFieldStyle(.plain).focused($typing).onSubmit { s.press(.note(e, words)) }
                Button { s.press(.note(e, words)) } label: { Label("Save", systemImage: "checkmark") }.buttonStyle(Quiet(filled: true))
                Button { s.press(.unflag(e)) } label: { Label("Unmark", systemImage: "flag.slash") }.buttonStyle(Quiet())
            }
            .font(Look.small).padding(.leading, 8).padding(.trailing, 3).frame(height: 30).background(Look.fill, in: RoundedRectangle(cornerRadius: 7))
            .onAppear { (words, typing) = (e.flag ?? "", true) }
        } else if let note = e.flag, !note.isEmpty {
            Label { Text(note).foregroundStyle(.secondary) } icon: { Image(systemName: "flag.fill").foregroundStyle(.orange) }
                .font(Look.small).lineLimit(2)
        }
    }
}

/// The play button, which gives way to the track once that is open.
struct Replay: View {
    @ObservedObject var s: Showing
    @ObservedObject var player: Player
    let e: Entry
    var body: some View {
        if e.audio != nil && player.id != e.id {
            Button { s.press(.play(e)) } label: { Image(systemName: "play.fill") }.hint("Play the recording", s).onHover { if $0 { player.times(e) } }
        }
    }
}

/// What the current phase shows under its heading: the words, or what clears the problem.
/// In the list the words are the picked row, so they are not said twice.
struct Said: View {
    @ObservedObject var s: Showing
    var body: some View {
        switch s.m.phase {
        case .ready(let e) where s.m.shape != .list, .doubt(let e) where s.m.shape != .list:
            Spoken(player: s.player, e: e).font(Look.body).lineLimit(8).fixedSize(horizontal: false, vertical: true)
            Deck(s: s, player: s.player, e: e)
            Actions(s: s, e: e)
            Note(s: s, e: e)
        case .kept(let e, let help) where s.m.shape != .list:
            if !help.isEmpty { Text(help).font(Look.small).foregroundStyle(.secondary) }
            Deck(s: s, player: s.player, e: e)
            Actions(s: s, e: e)
            Note(s: s, e: e)
        case .problem(_, let fix) where !fix.isEmpty:
            Text(fix).font(Look.small).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
        case .refused:
            Button { s.press(.microphone) } label: { Label("Open microphone settings", systemImage: "gear") }
                .buttonStyle(Quiet(filled: true)).font(Look.small)
        default: EmptyView()
        }
    }
}

// MARK: - The two views

/// Takes whatever size the window has, and asks for the size of what is inside. So the panel's edge and corners follow the
/// window while it changes size, and the words are already laid out where they will stay.
private struct Fill: Layout {
    func sizeThatFits(proposal p: ProposedViewSize, subviews: Subviews, cache: inout ()) -> CGSize {
        let wanted = subviews[0].sizeThatFits(.unspecified)
        return CGSize(width: p.width ?? wanted.width, height: p.height ?? wanted.height)
    }
    func placeSubviews(in b: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) {
        subviews[0].place(at: CGPoint(x: b.midX, y: b.minY), anchor: .top, proposal: .unspecified)
    }
}

/// Fades in what is new. What it replaces goes at once, because both together read as a double image.
private struct Arriving: ViewModifier {
    @State private var there: Bool
    init(at once: Bool) { _there = State(initialValue: once) }
    func body(content: Content) -> some View {
        content.opacity(there ? 1 : 0).onAppear { withAnimation(Look.move(Look.slow)) { there = true } }
    }
}

struct FloaterView: View {
    @ObservedObject var s: Showing
    var plain = false                       // for pictures, where the blur cannot be drawn
    private var narrow: Bool { s.m.phase.busy && !s.m.silent }
    var body: some View {
        Fill {
            VStack(alignment: .leading, spacing: 8) { Now(s: s); Said(s: s) }
                .padding(.horizontal, 14)
                .padding(.vertical, narrow ? 8 : 12)
                .frame(width: narrow ? 280 : Look.width, alignment: .top)
                .modifier(Arriving(at: plain))
                .id(s.m.phase.name)
        }
        .background { Aura(s: s, voice: s.voice) }
        .background { if plain { Color(nsColor: .windowBackgroundColor) } else { VisualEffect(material: .popover, cornerRadius: Look.radius) } }
        .clipShape(RoundedRectangle(cornerRadius: Look.radius, style: .continuous))
        .overlay(RoundedRectangle(cornerRadius: Look.radius, style: .continuous).strokeBorder(Look.line))
    }
}
