// What dictation looks like: the small floater, the list of everything said before, and the icon.
//
// Both views draw the machine in machine.swift and report presses; neither decides anything.
// windows.swift puts them on the screen.

import AppKit
import SwiftUI

// MARK: - What was said before

/// One dictation: the words, and where they ended up ("Typed in Ghostty", "On the clipboard",
/// "Draft FD-70 · csync"). An empty `to` means they have not gone anywhere yet.
struct Entry: Codable, Identifiable, Equatable {
    var id = UUID().uuidString
    var at = Date().timeIntervalSince1970
    var text: String
    var to: String
    var seconds: Double = 0
    var audio: String?
    var language: String?
    var app: String?                        // the app they were typed in, for its icon
    var said: String?                       // the words as they were heard, when some were rewritten the way they are typed
    var flag: String?                       // marked as wrong, with the owner's note, which may be empty
    var drafted: Bool { to.hasPrefix("Draft") || to.contains(" drafts") }
    var waiting: Bool { to.isEmpty || to == "Not typed" }
    var unwritten: Bool { text.isEmpty }     // a recording whose words are still to come; `to` says why
    var words: String { unwritten ? "Recording \(length(Int(seconds)))" : text }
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

    func sort() { rows.sort { $0.at > $1.at } }
    func remove(_ e: Entry) { rows.removeAll { $0.id == e.id }; save() }

    private func save() {
        let lines = rows.reversed().compactMap { try? String(data: JSONEncoder().encode($0), encoding: .utf8) }
        try? (lines.joined(separator: "\n") + "\n").write(to: file, atomically: true, encoding: .utf8)
        try? FileManager.default.setAttributes([.posixPermissions: 0o600], ofItemAtPath: file.path)
    }
}

/// Somewhere the words can go. A new place is one more case here and one more branch in `Dictation.send`.
enum Place: CaseIterable, Identifiable {
    case cursor, desk, clipboard
    var id: Self { self }
    var symbol: String {
        switch self {
        case .cursor: return "text.cursor"
        case .desk: return "tray.and.arrow.down"
        case .clipboard: return "doc.on.doc"
        }
    }
    func takes(_ e: Entry) -> Bool { !e.unwritten && (self != .desk || !e.drafted) }
}

// MARK: - What both views read

enum Press { case start, stop, close, list, floater, microphone, rescue(Entry), send(Place, Entry), play(Entry), delete(Entry), flag(Entry), note(Entry, String), unflag(Entry) }

final class Showing: ObservableObject {
    @Published var m = Machine()
    @Published var level: Float = 0
    @Published var seconds = 0
    @Published var search = ""
    @Published var searching = 0            // goes up to put the cursor in the search box
    @Published var picked: String?
    @Published var rows: [Entry] = []
    @Published var busy: String?            // the entry being sorted into Frontdesk drafts
    @Published var copied: String?
    @Published var removing: String?        // pressed delete once; the second press removes it
    @Published var noting: String?          // the entry whose note is being written
    @Published var hint = ""
    @Published var target: String?          // the app that was in front, where "Type" would put the words
    let player = Player()
    var mic = "Microphone"
    var keys = "fn"
    var press: (Press) -> Void = { _ in }

    var found: [Entry] {
        let words = search.lowercased().split(separator: " ")
        return words.isEmpty ? rows : rows.filter { e in words.allSatisfy { "\(e.text) \(e.to)".lowercased().contains($0) } }
    }

    /// The rows under the day they were said on, newest day first.
    var days: [(name: String, rows: [Entry])] {
        var out: [(name: String, rows: [Entry])] = []
        for e in found {
            let name = day(e.at)
            if out.last?.name == name { out[out.count - 1].rows.append(e) } else { out.append((name, [e])) }
        }
        return out
    }

    func title(_ p: Place, _ e: Entry) -> String {
        switch p {
        case .cursor: return target.map { "Type in \($0)" } ?? "Type"
        case .desk: return "To Frontdesk"
        case .clipboard: return copied == e.id ? "Copied" : "Copy"
        }
    }

    func move(_ by: Int) {
        let all = found
        guard !all.isEmpty else { return }
        let at = all.firstIndex { $0.id == picked }
        picked = all[min(max((at ?? (by > 0 ? -1 : all.count)) + by, 0), all.count - 1)].id
    }
}

func day(_ t: Double) -> String {
    let d = Date(timeIntervalSince1970: t), c = Calendar.current
    if c.isDateInToday(d) { return "Today" }
    if c.isDateInYesterday(d) { return "Yesterday" }
    let f = DateFormatter()
    f.dateFormat = c.isDate(d, equalTo: Date(), toGranularity: .year) ? "EEEE d MMMM" : "d MMMM yyyy"
    return f.string(from: d)
}

func clock(_ t: Double) -> String {
    let f = DateFormatter()
    f.timeStyle = .short
    return f.string(from: Date(timeIntervalSince1970: t))
}

func length(_ s: Int) -> String { String(format: "%d:%02d", s / 60, s % 60) }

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
    let heard: Bool
    var body: some View {
        HStack(spacing: 2.5) {
            ForEach(Array([0.55, 0.85, 1.0, 0.75, 0.5].enumerated()), id: \.offset) { _, share in
                Capsule().fill(heard ? Color.primary : Color.secondary).frame(width: 3, height: 4 + CGFloat(level) * 16 * share)
            }
        }.frame(width: 26, height: 20).animation(.easeOut(duration: 0.08), value: level)
    }
}

/// The app's own icon for words typed there, a tray for drafts, a clipboard for the rest.
struct Where: View {
    let e: Entry
    var body: some View {
        if let id = e.app, let url = NSWorkspace.shared.urlForApplication(withBundleIdentifier: id) {
            Image(nsImage: NSWorkspace.shared.icon(forFile: url.path)).resizable().frame(width: 16, height: 16)
        } else {
            Image(systemName: e.drafted ? "tray.fill" : e.unwritten ? "waveform" : e.to == "Not typed" ? "questionmark.circle" : e.to.isEmpty ? "circle.dashed" : "doc.on.clipboard")
                .frame(width: 16, height: 16)
        }
    }
}

// MARK: - Parts

/// The line that says what is happening now. It heads the floater and the list alike.
struct Now: View {
    @ObservedObject var s: Showing
    private var list: Bool { s.m.shape == .list }
    var body: some View {
        HStack(spacing: 8) {
            switch s.m.phase {
            case .armed:
                Bars(level: s.level, heard: false)
                Text(s.m.silent ? "No sound" : "Mic on").font(Look.strong)
                Text(s.m.silent ? s.mic : length(s.seconds)).font(Look.small.monospacedDigit()).foregroundStyle(.secondary).lineLimit(1)
            case .listening:
                Bars(level: s.level, heard: true)
                Text("Listening").font(Look.strong)
                Text(length(s.seconds)).font(Look.small.monospacedDigit()).foregroundStyle(.secondary)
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
                        Label(s.title(p, e), systemImage: p == .clipboard && s.copied == e.id ? "checkmark" : p.symbol).lineLimit(1)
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
                    if s.removing == e.id { Text("Confirm removal").foregroundStyle(.red).fixedSize() } else { Image(systemName: "trash") }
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
                Button { s.press(.note(e, words)) } label: { Text("Save") }.buttonStyle(Quiet(filled: true))
                Button { s.press(.unflag(e)) } label: { Text("Unmark") }.buttonStyle(Quiet())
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

struct FloaterView: View {
    @ObservedObject var s: Showing
    var plain = false                       // for pictures, where the blur cannot be drawn
    private var narrow: Bool { s.m.phase.busy && !s.m.silent }
    var body: some View {
        VStack(alignment: .leading, spacing: 8) { Now(s: s); Said(s: s) }
            .padding(.horizontal, 14).padding(.vertical, narrow ? 8 : 12)
            .frame(width: narrow ? 280 : Look.width, alignment: .top)
            .background { Aura(s: s) }
            .background { if plain { Color(nsColor: .windowBackgroundColor) } else { VisualEffect(material: .popover, cornerRadius: Look.radius) } }
            .clipShape(RoundedRectangle(cornerRadius: Look.radius, style: .continuous))
            .overlay(RoundedRectangle(cornerRadius: Look.radius, style: .continuous).strokeBorder(Look.line))
    }
}

struct Row: View {
    @ObservedObject var s: Showing
    let e: Entry
    @State private var over = false
    private var picked: Bool { s.picked == e.id }
    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            Spoken(player: s.player, e: e).font(Look.body).foregroundStyle(e.unwritten ? .secondary : .primary).lineLimit(picked ? nil : 2).frame(maxWidth: .infinity, alignment: .leading)
            HStack(spacing: 6) {
                Where(e: e)
                Text(e.to.isEmpty ? "Not sent" : e.to).lineLimit(1)
                Spacer(minLength: 8)
                Text(clock(e.at)).monospacedDigit()
            }.font(Look.small).foregroundStyle(.secondary)
            if picked {
                Deck(s: s, player: s.player, e: e)
                Actions(s: s, e: e, row: true).transition(.opacity)
                Note(s: s, e: e)
            } else if e.flag != nil { Note(s: s, e: e) }
        }
        .padding(.horizontal, 10).padding(.vertical, 8)
        .background(picked ? Look.fill : over ? Look.fill.opacity(0.5) : .clear, in: RoundedRectangle(cornerRadius: 8))
        .contentShape(Rectangle()).onHover { over = $0 }
        .onTapGesture { s.picked = picked ? nil : e.id }
    }
}

struct ListView: View {
    @ObservedObject var s: Showing
    var plain = false
    @FocusState private var typing: Bool
    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            VStack(alignment: .leading, spacing: 8) {
                Now(s: s)
                Said(s: s)
                HStack(spacing: 6) {
                    Image(systemName: "magnifyingglass").foregroundStyle(.secondary)
                    TextField("Search", text: $s.search, prompt: Text("Search").foregroundStyle(.secondary)).textFieldStyle(.plain).focused($typing)
                    if !s.search.isEmpty {
                        Text("\(s.found.count)").font(Look.small.monospacedDigit()).foregroundStyle(.secondary)
                        Button { s.search = "" } label: { Image(systemName: "xmark.circle.fill").foregroundStyle(.secondary) }.buttonStyle(.plain).hint("Clear the search", s)
                    }
                }.font(Look.body).padding(.horizontal, 9).frame(height: 28).background(Look.fill, in: RoundedRectangle(cornerRadius: 7))
            }.padding(.horizontal, 14).padding(.top, plain ? 12 : 2).padding(.bottom, 10)
                .background { Aura(s: s).ignoresSafeArea() }
            Divider()
            pane.frame(maxWidth: .infinity, maxHeight: .infinity).background(Color(nsColor: .textBackgroundColor))
            Divider()
            Text(!s.hint.isEmpty ? s.hint : s.found.isEmpty ? " " : "↑↓ choose   ⏎ type   ⌘C copy   space play   ←→ move   ⌘F search")
                .font(Look.small).foregroundStyle(.secondary).lineLimit(1).padding(.horizontal, 14).frame(height: 26)
        }
        .background { if plain { Color(nsColor: .windowBackgroundColor) } else { VisualEffect(material: .popover).ignoresSafeArea() } }
        .onChange(of: s.searching) { _, _ in typing = true }
    }

    @ViewBuilder private var pane: some View {
        if s.found.isEmpty {
            Text(s.rows.isEmpty ? "Nothing said yet" : "No match").foregroundStyle(.secondary)
        } else {
            ScrollViewReader { scroll in
                ScrollView {
                    LazyVStack(alignment: .leading, spacing: 2) {
                        ForEach(s.days, id: \.name) { d in
                            Text(d.name).font(Look.small.weight(.semibold)).foregroundStyle(.secondary).padding(.horizontal, 10).padding(.top, 10).padding(.bottom, 2)
                            ForEach(d.rows) { e in Row(s: s, e: e).id(e.id) }
                        }
                    }.padding(.horizontal, 6).padding(.bottom, 8)
                        .animation(Look.move(Look.fast), value: s.picked)
                }
                .onChange(of: s.picked) { _, id in if let id { withAnimation(Look.move(Look.fast)) { scroll.scrollTo(id) } } }
            }
        }
    }
}

// MARK: - The icon

/// Speech turning into typing: voice bars that end in a text cursor. The bars go red while the microphone is on.
struct Icon: View {
    var live = false
    var body: some View {
        ZStack {
            RoundedRectangle(cornerRadius: 185, style: .continuous)
                .fill(LinearGradient(colors: [Color(red: 0.19, green: 0.23, blue: 0.33), Color(red: 0.08, green: 0.10, blue: 0.16)], startPoint: .top, endPoint: .bottom))
                .overlay(RoundedRectangle(cornerRadius: 185, style: .continuous).strokeBorder(.white.opacity(0.14), lineWidth: 5))
                .frame(width: 824, height: 824)
                .shadow(color: .black.opacity(0.3), radius: 14, y: 10)
            HStack(spacing: 44) {
                ForEach(Array([150.0, 310, 440, 250].enumerated()), id: \.offset) { _, h in
                    Capsule().fill(live ? Color(red: 1, green: 0.33, blue: 0.30) : Color(red: 0.52, green: 0.80, blue: 1)).frame(width: 58, height: h)
                }
                Beam().stroke(.white, style: StrokeStyle(lineWidth: 38, lineCap: .round, lineJoin: .round)).frame(width: 120, height: 440).padding(.leading, 14)
            }
        }.frame(width: 1024, height: 1024)
    }
    struct Beam: SwiftUI.Shape {
        func path(in r: CGRect) -> Path {
            var p = Path()
            for y in [r.minY, r.maxY] {
                let bend = y == r.minY ? r.minY + 40 : r.maxY - 40
                p.move(to: CGPoint(x: r.minX, y: y))
                p.addQuadCurve(to: CGPoint(x: r.midX, y: bend), control: CGPoint(x: r.midX, y: y))
                p.addQuadCurve(to: CGPoint(x: r.maxX, y: y), control: CGPoint(x: r.midX, y: y))
            }
            p.move(to: CGPoint(x: r.midX, y: r.minY + 40))
            p.addLine(to: CGPoint(x: r.midX, y: r.maxY - 40))
            return p
        }
    }
    @MainActor static func image(live: Bool) -> NSImage? { ImageRenderer(content: Icon(live: live)).nsImage }
}
