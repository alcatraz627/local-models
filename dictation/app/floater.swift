// The floater, and the parts it shares with the history in list.swift: the line that says what is happening, the buttons and the note.

import AppKit
import SwiftUI

// MARK: - Look

/// The keys that work in the history and in the small panel, for ⌘/ and the keyboard icon.
enum Keys {
    static let list = "↑ ↓\tChoose\n⏎\tType it\n⌘C\tCopy\nSpace\tPlay\nE\tFix the words\nM\tMark as wrong\n⌫\tRemove\n⌘Z\tUndo\n⌘F ⌘K\tSearch\n⌘+ ⌘− ⌘0\tText size\n⌘/\tThese keys\n⌘,\tSettings\nEsc\tClose"
    static let floater = "⌘C\tCopy\nE\tFix the words\nM\tMark as wrong\nSpace\tPlay\n← →\tMove while playing\n⌘+ ⌘− ⌘0\tText size\n⌘/\tThese keys\n⌘,\tSettings\nEsc\tClose"
}

/// Measurements are written `12.pt` and follow the text size the owner picked.
extension BinaryInteger { var pt: CGFloat { CGFloat(self) * Look.scale } }
extension BinaryFloatingPoint { var pt: CGFloat { CGFloat(self) * Look.scale } }

enum Look {
    static let sizes: [CGFloat] = [0.8, 0.9, 1, 1.2, 1.4], usual = 2
    private(set) static var size = saved
    /// Kept by name. There were three sizes once, kept as a number from 0, and the middle one is still the middle one.
    private static var saved: Int {
        let kept = UserDefaults.standard.object(forKey: "textSize")
        if let name = kept as? String, let named = SettingsKit.Size(rawValue: name) { return SettingsKit.Size.allCases.firstIndex(of: named) ?? usual }
        return (kept as? Int).map { min(max($0, 0), 2) + 1 } ?? usual
    }
    static var scale: CGFloat { sizes[size] }
    /// True when that changed something.
    static func set(_ to: Int) -> Bool {
        let new = min(max(to, 0), sizes.count - 1)
        guard new != size else { return false }
        size = new
        UserDefaults.standard.set(SettingsKit.Size.allCases[new].rawValue, forKey: "textSize")
        return true
    }
    static var controls: ControlSize { size < usual ? .small : size == usual ? .regular : .large }
    static var width: CGFloat { 380.pt }
    static let radius: CGFloat = 14
    static var body: Font { .system(size: 13.pt) }
    static var small: Font { .system(size: 11.pt) }
    static var strong: Font { .system(size: 12.pt, weight: .semibold) }
    static let line = Color.primary.opacity(0.10), fill = Color.primary.opacity(0.07), pressed = Color.primary.opacity(0.14)
    /// Behind lanes and cards in the main window: a shade off the page in dark and in light.
    static let ground = Color(nsColor: NSColor(name: nil) { $0.bestMatch(from: [.aqua, .darkAqua]) == .darkAqua ? NSColor(white: 1, alpha: 0.055) : NSColor(white: 0, alpha: 0.035) })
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
            label().padding(.horizontal, 7.pt).frame(minWidth: 24.pt, minHeight: 24.pt)
                .background(on ? Look.pressed : over ? Look.fill.opacity(filled ? 1.6 : 1) : filled ? Look.fill : .clear, in: RoundedRectangle(cornerRadius: 6))
                .contentShape(Rectangle()).onHover { over = $0 }
        }
    }
}

/// macOS shows no tooltips over an app that is not in front, which this one never is, so windows.swift shows the phrase in one of its own.
struct Hinted: ViewModifier {
    let s: Showing
    let words: String, name: String
    func body(content: Content) -> some View {
        content.accessibilityLabel(name).onHover { over in
            if over { (s.hint.rich, s.hint.words) = (nil, words) } else if s.hint.words == words { s.hint.words = "" }
        }.onDisappear { if s.hint.words == words { s.hint.words = "" } }
    }
}
extension View { func hint(_ w: String, _ s: Showing, _ name: String? = nil) -> some View { modifier(Hinted(s: s, words: w, name: name ?? w)) } }

/// Bars that follow the voice, so silence from a wrong microphone shows at once.
struct Bars: View {
    @ObservedObject var voice: Voice
    let heard: Bool
    var body: some View {
        HStack(spacing: 2.5.pt) {
            ForEach(Array([0.55, 0.85, 1.0, 0.75, 0.5].enumerated()), id: \.offset) { _, share in
                Capsule().fill(heard ? Color.primary : Color.secondary).frame(width: 3.pt, height: (4 + CGFloat(voice.level) * 16 * share).pt)
            }
        }.frame(width: 26.pt, height: 20.pt).animation(.easeOut(duration: 0.08), value: voice.level)
    }
}

/// The app's own icon for words typed there, a tray for drafts, a clipboard for the rest.
struct Where: View {
    let e: Entry
    var body: some View {
        if let id = e.app, let icon = Self.icon(id) {
            Image(nsImage: icon).resizable().frame(width: 16.pt, height: 16.pt)
        } else {
            Image(systemName: symbol).frame(width: 16.pt, height: 16.pt)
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

/// How long the words have been in the works, once that is longer than it should be.
private struct Waited: View {
    @State private var since = Date()
    @State private var long = false
    var body: some View {
        ZStack { if long { Text(since, style: .timer).font(Look.small.monospacedDigit()).foregroundStyle(.secondary).fixedSize() } }
            .task { try? await Task.sleep(for: .seconds(6)); if !Task.isCancelled { long = true } }
    }
}

/// The line that says what is happening now. It heads the floater and the list alike.
struct Now: View {
    @ObservedObject var s: Showing
    private var list: Bool { s.m.shape == .list }
    var body: some View {
        HStack(spacing: 8.pt) {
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
                ProgressView().controlSize(.small).frame(width: 26.pt)
                Text("Writing").font(Look.strong)
                Waited()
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
                    Button { s.press(.settings) } label: { Image(systemName: "gearshape") }.hint("Settings  ⌘,", s)
                    Image(systemName: "keyboard").foregroundStyle(.secondary).frame(minWidth: 24.pt, minHeight: 24.pt).contentShape(Rectangle())
                        .hint(Keys.list, s, "Keys")
                }
                Button { s.press(.start) } label: { Image(systemName: "mic.badge.plus") }.hint("Start listening", s)
                if !list { Button { s.press(.list) } label: { Image(systemName: "list.bullet") }.hint("History  ⌘2", s) }
                Button { s.press(.studio(nil)) } label: { Image(systemName: "macwindow") }.hint("Open zdictator  ⌘O", s)
                Button { s.press(.close) } label: { Image(systemName: "xmark") }.hint("Close  ⌘W", s)
            }
        }.buttonStyle(Quiet()).font(Look.body).frame(height: 24.pt)
    }
}

/// Where these words can go next, then what can be done with the recording.
struct Actions: View {
    @ObservedObject var s: Showing
    let e: Entry
    var row = false
    var body: some View {
        HStack(spacing: 2.pt) {
            if e.unwritten {
                Button { s.press(.rescue(e)) } label: { Label("Write it", systemImage: "text.append") }.buttonStyle(Quiet(filled: true))
            }
            ForEach(Place.allCases.filter { $0.takes(e) && $0 != .clipboard }) { p in
                Button { s.press(.send(p, e)) } label: {
                    if p == .desk && s.busy == e.id {
                        HStack(spacing: 5.pt) { ProgressView().controlSize(.mini); Text("Sorting") }
                    } else {
                        Label(s.title(p, e), systemImage: p.symbol).lineLimit(1)
                    }
                }
                .buttonStyle(Quiet(filled: p == .cursor && e.waiting)).disabled(p == .desk && s.busy != nil)
            }
            Spacer(minLength: 0)
            if !e.unwritten {
                Button { s.press(.send(.clipboard, e)) } label: {
                    Image(systemName: s.copied == e.id ? "checkmark" : Place.clipboard.symbol).contentTransition(.symbolEffect(.replace))
                }.hint("\(s.title(.clipboard, e))  ⌘C", s)
            }
            if !e.unwritten { Button { s.press(.fix(e)) } label: { Image(systemName: "pencil") }.hint("Fix the words  E", s) }
            Button { s.press(.flag(e)) } label: { Image(systemName: e.flag == nil ? "flag" : "flag.fill").foregroundStyle(e.flag == nil ? Color.primary : .orange) }
                .hint(e.flag == nil ? "Mark as wrong  M" : "Edit the note  M", s)
            Replay(s: s, player: s.player, e: e)
            if row {
                Button { s.press(.delete(e)) } label: { Image(systemName: "trash") }.hint("Remove  ⌫", s)
            }
        }.font(Look.small).buttonStyle(Quiet()).labelStyle(.titleAndIcon).padding(.horizontal, e.waiting || e.unwritten ? 0 : -7.pt)
    }
}

/// What is wrong with a marked dictation: the note, or the box to write it in.
struct Note: View {
    @ObservedObject var s: Showing
    let e: Entry
    @State private var words = ""
    @State private var box = UUID()
    @FocusState private var typing: Bool
    var body: some View {
        if s.noting == e.id {
            HStack(spacing: 6.pt) {
                Image(systemName: "flag.fill").foregroundStyle(.orange)
                TextField("Note", text: $words, prompt: Text("What went wrong? (optional)").foregroundStyle(.secondary))
                    .textFieldStyle(.plain).focused($typing).onSubmit { s.press(.note(e, words)) }
                Button { s.press(.note(e, words)) } label: { Label("Save", systemImage: "checkmark") }.buttonStyle(Quiet(filled: true))
                Button { s.press(.unflag(e)) } label: { Label("Unmark", systemImage: "flag.slash") }.buttonStyle(Quiet())
            }
            .font(Look.small).padding(.leading, 8.pt).padding(.trailing, 3.pt).frame(height: 30.pt).background(Look.fill, in: RoundedRectangle(cornerRadius: 7))
            .onAppear { (words, typing) = (e.flag ?? "", true) }
            .onChange(of: typing) { _, on in s.writes(box, on) }.onDisappear { s.writes(box, false) }
        } else if let note = e.flag, !note.isEmpty {
            Label { Text(note).foregroundStyle(.secondary) } icon: { Image(systemName: "flag.fill").foregroundStyle(.orange) }
                .font(Look.small).lineLimit(2)
        }
    }
}

/// The words in a box, to put a misheard one right. Return saves; shift with return starts a line.
struct Fix: View {
    @ObservedObject var s: Showing
    let e: Entry
    @State private var words: String
    @State private var box = UUID()
    @FocusState private var typing: Bool
    init(s: Showing, e: Entry) { (self.s, self.e, _words) = (s, e, State(initialValue: s.drafts[e.id] ?? e.text)) }
    var body: some View {
        VStack(alignment: .leading, spacing: 8.pt) {
            TextField("Words", text: $words, axis: .vertical)
                .textFieldStyle(.plain).font(Look.body).lineLimit(1...12).focused($typing)
                .onSubmit { s.press(.fixed(e, words)) }
                .padding(.horizontal, 8.pt).padding(.vertical, 7.pt)
                .background(Look.fill, in: RoundedRectangle(cornerRadius: 7))
                .overlay(RoundedRectangle(cornerRadius: 7).strokeBorder(typing ? Color.accentColor : Look.line))
            Deck(s: s, player: s.player, e: e)
            HStack(spacing: 4.pt) {
                Button { s.press(.fixed(e, words)) } label: { Label("Save", systemImage: "checkmark") }.buttonStyle(Quiet(filled: true))
                Button { s.press(.unfix(e)) } label: { Label("Cancel", systemImage: "arrow.uturn.backward") }
                Spacer(minLength: 0)
                Replay(s: s, player: s.player, e: e)
            }.font(Look.small).buttonStyle(Quiet())
        }
        .onAppear { typing = true }
        .onChange(of: words) { _, now in s.drafts[e.id] = now; s.resized() }
        .onChange(of: typing) { _, on in s.writes(box, on); if on { s.toEnd() } }
        .onDisappear { s.writes(box, false) }
    }
}

/// What was changed in the words the way the owner would have, one line for each, with its undo and its edit. The words around
/// it, before and after, show while the pointer is on a line.
struct Changes: View {
    @ObservedObject var s: Showing
    let e: Entry
    var body: some View {
        if let edits = e.edits, !edits.isEmpty {
            VStack(alignment: .leading, spacing: 1.pt) { ForEach(edits) { Change(s: s, e: e, edit: $0) } }
                .padding(.vertical, 3.pt).background(Look.fill, in: RoundedRectangle(cornerRadius: 7))
        }
    }
}

/// The box for wording a change differently. It opens with the words in it, since filling it later can wipe the first letter typed.
private struct Reword: View {
    let s: Showing, e: Entry, edit: Edit
    @State private var words: String
    @State private var box = UUID()
    @FocusState private var typing: Bool
    init(s: Showing, e: Entry, edit: Edit) { (self.s, self.e, self.edit, _words) = (s, e, edit, State(initialValue: edit.spans.first?.now ?? "")) }
    var body: some View {
        TextField("Words", text: $words).textFieldStyle(.plain).focused($typing).onSubmit { s.press(.changed(e, edit, words)) }
            .onAppear { typing = true }
            .onChange(of: typing) { _, on in s.writes(box, on); if on { s.toEnd() } }.onDisappear { s.writes(box, false) }
        Button { s.press(.changed(e, edit, words)) } label: { Image(systemName: "checkmark") }.hint("Save  ⏎", s)
        Button { s.press(.leave) } label: { Image(systemName: "xmark") }.hint("Cancel  Esc", s)
    }
}

struct Change: View {
    @ObservedObject var s: Showing
    let e: Entry
    let edit: Edit
    @State private var over = false
    private var now: String { edit.spans.first?.now ?? "" }
    private var isList: Bool { edit.kind == "list" }
    private var symbol: String { ["changed": "arrow.left.arrow.right", "filler": "scissors", "twice": "repeat", "misheard": "ear", "back": "eraser", "list": edit.listTitle == "Bullet list" ? "list.bullet" : "list.number"][edit.kind] ?? "pencil" }

    var body: some View {
        HStack(spacing: 6.pt) {
            Image(systemName: edit.isDoubt ? (edit.on ? "checkmark.circle" : "questionmark.circle") : symbol)
                .foregroundStyle(edit.on ? Color.green : edit.isDoubt ? .orange : .secondary).frame(width: 15.pt)
            if edit.isDoubt {
                Text(edit.on ? now : e.was(edit)).fontWeight(.semibold).lineLimit(1)
                Text("or").foregroundStyle(.tertiary)
                Button { s.press(.turn(e, edit)) } label: { Text(edit.on ? e.was(edit) : now).lineLimit(1) }.buttonStyle(Quiet(filled: true)).hint("Use this word instead", s)
                Spacer(minLength: 4.pt)
            } else if s.changing == edit.id && (s.m.phase.entry?.id == e.id || s.picked == e.id) {
                Reword(s: s, e: e, edit: edit)
            } else {
                HStack(spacing: 5.pt) {
                    if isList {
                        Text(edit.listTitle).strikethrough(!edit.on).foregroundStyle(edit.on ? Color.primary : .secondary)
                    } else {
                        Text(e.was(edit)).strikethrough(edit.on).foregroundStyle(.secondary).lineLimit(1).truncationMode(.middle)
                    }
                    if !isList && !now.isEmpty {
                        Image(systemName: "arrow.right").font(.system(size: 8.pt, weight: .semibold)).foregroundStyle(.tertiary)
                        Text(now).lineLimit(1).strikethrough(!edit.on).foregroundStyle(edit.on ? Color.primary : .secondary)
                    }
                    Spacer(minLength: 4.pt)
                }.contentShape(Rectangle())
                if edit.on && !isList { Button { s.press(.change(e, edit)) } label: { Image(systemName: "pencil") }.hint("Edit this change", s) }
                Button { s.press(.turn(e, edit)) } label: { Image(systemName: edit.on ? "arrow.uturn.backward" : "arrow.uturn.forward") }.hint(edit.on ? "Undo this change" : "Make it again", s)
            }
        }
        .font(Look.small).buttonStyle(Quiet()).padding(.leading, 8.pt).padding(.trailing, 2.pt).frame(height: 26.pt)
        .background(over ? Look.fill : .clear, in: RoundedRectangle(cornerRadius: 6))
        .onHover { on in
            over = on
            if on { s.hint.rich = Self.shown(e.diff(edit)) } else { s.hint.rich = nil }
            s.hint.words = on ? "change \(e.id) \(edit.id)" : ""
            s.pointed = on && (edit.on || edit.isDoubt) ? edit.id : nil
        }
        .accessibilityElement(children: .contain).accessibilityLabel(edit.isDoubt ? "\(e.was(edit)) or \(now)" : isList ? edit.listTitle : now.isEmpty ? "Removed \(e.was(edit))" : "\(e.was(edit)) became \(now)")
    }

    /// The words around a change, with what went struck through in red and what came in green.
    static func shown(_ parts: [(words: String, sign: Int)]) -> AttributedString {
        parts.reduce(into: AttributedString()) { out, p in
            var a = AttributedString(p.words)
            if p.sign < 0 { (a.foregroundColor, a.strikethroughStyle, a.backgroundColor) = (.red, .single, .red.opacity(0.14)) }
            if p.sign > 0 { (a.foregroundColor, a.backgroundColor) = (.green, .green.opacity(0.16)) }
            if p.sign > 0 && !out.characters.isEmpty && out.characters.last != " " { out += AttributedString(" ") }
            out += a
        }
    }
}

/// The names a correction taught, each with a way to take it back.
struct Learned: View {
    @ObservedObject var s: Showing
    let e: Entry
    var body: some View {
        if let new = s.learned, new.id == e.id {
            ForEach(new.names, id: \.self) { name in
                HStack(spacing: 6.pt) {
                    Image(systemName: "character.book.closed.fill").foregroundStyle(.green)
                    Text("New name").foregroundStyle(.secondary)
                    Text(name).fontWeight(.semibold).lineLimit(1)
                    Spacer(minLength: 0)
                    Button { s.press(.forget(name)) } label: { Label("Undo", systemImage: "arrow.uturn.backward") }.buttonStyle(Quiet())
                }.font(Look.small).padding(.leading, 8.pt).padding(.trailing, 3.pt).frame(height: 30.pt).background(Look.fill, in: RoundedRectangle(cornerRadius: 7))
            }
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
            Button { s.press(.play(e)) } label: { Image(systemName: "play.fill") }.hint("Play the recording  Space", s).onHover { if $0 { player.times(e) } }
        }
    }
}

/// As tall as what is inside, up to a limit, and then the lower end of it.
private struct Tail: Layout {
    let most: CGFloat
    func sizeThatFits(proposal p: ProposedViewSize, subviews: Subviews, cache: inout ()) -> CGSize {
        let whole = subviews[0].sizeThatFits(ProposedViewSize(width: p.width, height: nil))
        return CGSize(width: whole.width, height: min(whole.height, most))
    }
    func placeSubviews(in b: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) {
        subviews[0].place(at: CGPoint(x: b.minX, y: b.maxY), anchor: .bottomLeading, proposal: ProposedViewSize(width: b.width, height: nil))
    }
}

/// The words as they are being said. Only the last lines, since that is where talking has got to.
struct Live: View {
    @ObservedObject var voice: Voice
    let s: Showing
    var body: some View {
        if !voice.words.isEmpty {
            Tail(most: 64.pt) { Text(voice.words).font(Look.body).foregroundStyle(.secondary).frame(maxWidth: .infinity, alignment: .leading) }.clipped()
                .onChange(of: voice.words) { _, _ in s.resized() }.onAppear { s.resized() }
        }
    }
}

/// All the words. Past ten lines or so they scroll, and nothing is cut off.
struct Words: View {
    @ObservedObject var s: Showing
    let e: Entry
    private var tall: CGFloat {
        let font = NSFont.systemFont(ofSize: 13.pt)
        return (e.words as NSString).boundingRect(with: NSSize(width: Look.width - 28.pt, height: .greatestFiniteMagnitude), options: [.usesLineFragmentOrigin, .usesFontLeading], attributes: [.font: font]).height
    }
    var body: some View {
        let words = Spoken(player: s.player, e: e, pointed: s.pointed).font(Look.body).fixedSize(horizontal: false, vertical: true)
        Group {
            if tall > 176.pt { ScrollView { words.frame(maxWidth: .infinity, alignment: .leading).padding(.bottom, 14.pt) }.frame(height: 168.pt)
                .mask(LinearGradient(stops: [.init(color: .black, location: 0.86), .init(color: .clear, location: 1)], startPoint: .top, endPoint: .bottom)) } else { words }
        }.contextMenu { Choices(s: s, e: e) }
    }
}

/// Everything that can be done with one dictation, on a right click.
struct Choices: View {
    let s: Showing
    let e: Entry
    var body: some View {
        ForEach(Array(s.choices(e).enumerated()), id: \.offset) { i, group in
            if i > 0 { Divider() }
            ForEach(group, id: \.title) { c in Button(c.title) { s.press(c.press) } }
        }
    }
}

/// What the current phase shows under its heading: the words, or what clears the problem.
/// In the list the words are the picked row, so they are not said twice.
struct Said: View {
    @ObservedObject var s: Showing
    var body: some View {
        switch s.m.phase {
        case .armed, .listening, .writing: Live(voice: s.voice, s: s)
        case .ready(let e) where s.m.shape != .list && s.fixing == e.id, .doubt(let e) where s.m.shape != .list && s.fixing == e.id:
            Fix(s: s, e: e)
        case .ready(let e) where s.m.shape != .list, .doubt(let e) where s.m.shape != .list:
            Words(s: s, e: e)
            Changes(s: s, e: e)
            Deck(s: s, player: s.player, e: e)
            Actions(s: s, e: e)
            Learned(s: s, e: e)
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
    private var narrow: Bool { s.m.phase.busy && !s.m.silent && !s.worded }
    var body: some View { panel.focusEffectDisabled() }
    private var panel: some View {
        Fill {
            VStack(alignment: .leading, spacing: 8.pt) { Now(s: s); Said(s: s) }
                .padding(.horizontal, 14.pt)
                .padding(.vertical, narrow ? 8.pt : 12.pt)
                .frame(width: narrow ? 280.pt : Look.width, alignment: .top)
                .modifier(Arriving(at: plain))
                .id(s.m.phase.busy ? "busy" : s.m.phase.name)
        }
        .background { Aura(s: s, voice: s.voice) }
        .background { if plain { Color(nsColor: .windowBackgroundColor) } else { VisualEffect(material: .popover, cornerRadius: Look.radius) } }
        .clipShape(RoundedRectangle(cornerRadius: Look.radius, style: .continuous))
        .overlay(RoundedRectangle(cornerRadius: Look.radius, style: .continuous).strokeBorder(Look.line))
    }
}
