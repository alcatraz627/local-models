// What each step did to one dictation, as pipeline.py wrote it down, and what the main window has open.
//
// Every change points at places in the words as they were heard, so the three pictures of the pipeline draw the same thing
// from the same record. Nothing here is worked out a second time.

import Combine
import SwiftUI

struct Flow: Codable, Equatable {
    struct Change: Codable, Equatable { var from: Int, to: Int, was: String, now: String, kind: String?, edit: Int? }
    struct Step: Codable, Equatable { var id: String, ms: Double?, text: String, other: String?, changes: [Change]? }
    struct Word: Codable, Equatable { var word: String, from: Int, to: Int, line: Bool? }
    var steps: [Step], typed: [Word], preset: String

    /// The words as they were heard, which every place counts from.
    var heard: [String] { (steps.first?.text ?? "").split(whereSeparator: \.isWhitespace).map(String.init) }
    func step(_ k: Stage) -> Step? { steps.first { $0.id == k.rawValue } }

    /// The changes as the owner sees them: the places one change of mind touched are one mark.
    var marks: [Mark] {
        var out: [Mark] = []
        for k in Stage.allCases {
            for (i, c) in (step(k)?.changes ?? []).enumerated() {
                if let e = c.edit, let at = out.firstIndex(where: { $0.stage == k && $0.edit == e }) { out[at].places.append(c) }
                else { out.append(Mark(id: "\(k.rawValue)-\(c.edit.map { "e\($0)" } ?? "\(i)")", stage: k, edit: c.edit, places: [c])) }
            }
        }
        return out
    }
}

/// The steps, in the order they run.
enum Stage: String, CaseIterable, Identifiable {
    case heard, names, marks, changes, typed
    var id: Self { self }
    var title: String { ["Heard", "Names", "Marks", "Changes", "Typed"][Self.allCases.firstIndex(of: self)!] }
    var symbol: String { ["ear", "tag", "list.number", "arrow.left.arrow.right", "text.cursor"][Self.allCases.firstIndex(of: self)!] }
    var tint: Color { [.blue, .purple, .teal, .orange, .green][Self.allCases.firstIndex(of: self)!] }
    /// Who does the work here.
    var by: String {
        ["Two speech models on this Mac", "Your names list", "Fixed rules", "A small model suggests, rules decide", "At your cursor"][Self.allCases.firstIndex(of: self)!]
    }
}

struct Mark: Identifiable, Equatable {
    var id: String, stage: Stage, edit: Int?, places: [Flow.Change]
    var first: Flow.Change { places[0] }
    var isList: Bool { first.kind == "list" }
    var isDoubt: Bool { first.kind == "doubt" }
    /// What stands there now, without the line break that shows only as a new line.
    var now: String { isList ? (first.now.contains("- ") ? "Bullet list" : "Numbered list") : first.now.trimmingCharacters(in: .whitespacesAndNewlines) }
    var was: String { first.was.trimmingCharacters(in: .whitespacesAndNewlines) }
    var title: String { now.isEmpty ? (first.now.contains("\n") ? "New line" : "“\(was)” out") : now }
    var why: String {
        switch (stage, first.kind) {
        case (_, "doubt"): return "Heard two ways"
        case (.names, _): return "A name you use"
        case (_, "changed"): return "You changed your mind"
        case (_, "twice"): return "Said twice"
        case (_, "back"): return "You took it back"
        case (_, "filler"): return "Only a filler"
        case (_, "misheard"): return "Often misheard"
        case (_, "list"): return "You asked for a list"
        default:
            if now.hasPrefix("/") { return "A command you use" }
            if first.now.contains("\n") || now.hasSuffix(".") && now.dropLast().allSatisfy(\.isNumber) || now == "-" { return "You asked for lines" }
            return now.isEmpty ? "Not meant to be written" : "A mark you said"
        }
    }
    /// What the button beside it says, and its icon.
    func press(_ on: Bool) -> String { on ? "Undo" : isDoubt ? "Use “\(now)”" : "Make it again" }
    func sign(_ on: Bool) -> String { on ? "arrow.uturn.backward" : isDoubt ? "checkmark" : "arrow.uturn.forward" }
    func covers(_ word: Int) -> Bool { places.contains { $0.from <= word && word < max($0.to, $0.from + 1) } }
}

extension Entry {
    /// A change that was undone is still drawn, in grey.
    func on(_ m: Mark) -> Bool { m.edit.flatMap { id in edits?.first { $0.id == id } }?.on ?? !m.isDoubt }
}

/// What the main window shows. The history, the panel and this read the same rows.
final class Studio: ObservableObject {
    enum Page: String, CaseIterable, Identifiable {
        case pipeline, bench, history, presets
        var id: Self { self }
        var title: String { ["Pipeline", "Test bench", "History", "Presets"][Self.allCases.firstIndex(of: self)!] }
        var symbol: String { ["point.3.connected.trianglepath.dotted", "testtube.2", "clock.arrow.circlepath", "slider.horizontal.3"][Self.allCases.firstIndex(of: self)!] }
        var tint: Color { [.blue, .purple, .gray, .orange][Self.allCases.firstIndex(of: self)!] }
    }
    /// The three pictures of one flow.
    enum Way: String, CaseIterable, Identifiable {
        case timeline, proof, signal
        var id: Self { self }
        var title: String { rawValue.capitalized }
        var says: String { ["Your words under your voice", "What you said, marked up", "One step at a time"][Self.allCases.firstIndex(of: self)!] }
    }

    let s: Showing
    @Published var page = Page(rawValue: UserDefaults.standard.string(forKey: "studioPage") ?? "") ?? .pipeline { didSet { keep(page.rawValue, "studioPage") } }
    @Published var way = Way(rawValue: UserDefaults.standard.string(forKey: "studioWay") ?? "") ?? .timeline { didSet { keep(way.rawValue, "studioWay") } }
    @Published var chosen: String?          // the dictation on the Pipeline page; none means the newest
    @Published var mark: String? { didSet { if let m = marks.first(where: { $0.id == mark }) { stage = m.stage } } }
    @Published var stage = Stage.changes    // the step open in the signal chain
    @Published var flows: [String: Flow] = [:]       // worked out again for dictations from before steps were kept
    @Published var starts: [String: [Double]] = [:]
    @Published var peaks: [String: [Float]] = [:]
    @Published var bench = Bench()
    @Published var presets = Presets()
    @Published var failed = Set<String>()   // dictations whose steps could not be worked out
    @Published var searching = 0            // goes up to put the cursor in the Test bench's search
    @Published var keysShown = false
    @Published var undo: Undo?
    private var asked = Set<String>(), watch: AnyCancellable?
    var quiet = false                       // a picture or a rehearsal, which saves nothing and asks nothing
    /// Runs one `lm` command away from the screen and gives back what it said.
    var run: ([String], Double, @escaping (Data) -> Void) -> Void = { _, _, done in done(Data()) }

    init(_ s: Showing) {
        self.s = s
        watch = s.$rows.sink { [weak self] _ in DispatchQueue.main.async { self?.objectWillChange.send() } }
    }
    private func keep(_ v: String, _ key: String) { if !quiet { UserDefaults.standard.set(v, forKey: key) } }

    var entry: Entry? { chosen.flatMap { id in s.rows.first { $0.id == id } } ?? s.rows.first { !$0.unwritten } }
    var flow: Flow? { entry.flatMap { $0.flow ?? flows[$0.id] } }
    var marks: [Mark] { flow?.marks ?? [] }
    var open: Mark? { marks.first { $0.id == mark } }

    func again(_ e: Entry) { failed.remove(e.id); fetch() }
    func show(_ e: Entry) { (chosen, mark, page) = (e.id, nil, .pipeline); fetch() }

    /// Get what the page needs for this dictation and does not have: its steps, when each word was said, and its shape.
    func fetch() {
        guard !quiet, let e = entry else { return }
        if flow == nil {
            guard asked.insert("flow \(e.id)").inserted else { return }
            let field = e.app.map { "{\"app\": \"\($0)\"}" } ?? "{}"
            run(["hear", "desk", "--if-called", "--dry-run", "--json", "--field", field, "--text", e.said ?? e.before ?? e.text], 60) { [weak self] data in
                guard let f = Self.flow(in: data) else { self?.asked.remove("flow \(e.id)"); self?.failed.insert(e.id); return }
                self?.flows[e.id] = f
                self?.fetch()
            }
            return
        }
        guard let audio = e.audio, let flow else { return }
        if peaks[e.id] == nil {
            peaks[e.id] = []
            DispatchQueue.global(qos: .userInitiated).async { [weak self] in
                let got = Player.shape(URL(fileURLWithPath: audio), bars: max(Int(e.seconds * 18), 60))
                DispatchQueue.main.async { self?.peaks[e.id] = got }
            }
        }
        guard starts[e.id] == nil, asked.insert("times \(e.id)").inserted else { return }
        run(["hear", "times", audio, "--text", flow.heard.joined(separator: " "), "--json"], 120) { [weak self] data in
            let got = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any]
            if let t = (got?["starts"] as? [NSNumber])?.map(\.doubleValue), t.count == flow.heard.count { self?.starts[e.id] = t }
        }
    }

    static func flow(in data: Data) -> Flow? {
        guard let all = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any], let f = all["flow"], let d = try? JSONSerialization.data(withJSONObject: f) else { return nil }
        return try? JSONDecoder().decode(Flow.self, from: d)
    }

    /// When a heard word starts, or the end after the last one. Until the times are known the words share the time evenly.
    func time(_ word: Int) -> Double {
        guard let e = entry, let flow else { return 0 }
        let n = flow.heard.count, all = max(e.seconds, 0.1)
        if word >= n { return all }
        if let t = starts[e.id], t.count == n { return min(t[max(word, 0)], all) }
        return all * Double(max(word, 0)) / Double(max(n, 1))
    }

    /// Open the change at this moment of the recording, or none.
    func pick(at t: Double) {
        guard let flow else { return }
        let word = (0..<flow.heard.count).last { time($0) <= t } ?? 0
        let hit = marks.last { $0.covers(word) }?.id
        if hit != mark { mark = hit }
    }

    func step(_ by: Int) {
        let all = marks.sorted { ($0.first.from, $0.stage.rawValue) < ($1.first.from, $1.stage.rawValue) }
        guard !all.isEmpty else { return }
        let at = all.firstIndex { $0.id == mark } ?? (by > 0 ? -1 : all.count)
        mark = all[min(max(at + by, 0), all.count - 1)].id
    }

    /// Undo a change, or make it again.
    func turn(_ m: Mark) {
        guard let e = entry, let edit = e.edits?.first(where: { $0.id == m.edit }) else { return }
        s.press(.turn(e, edit))
    }

    /// The words as typed, each with the heard words it came from, with every undone change put back and every doubt settled.
    var typed: [Flow.Word] {
        guard let e = entry, let flow else { return [] }
        var out = flow.typed
        for m in marks where e.on(m) == m.isDoubt {
            for c in m.places {
                out.removeAll { $0.from >= c.from && $0.to <= max(c.to, c.from) }
                let word = (m.isDoubt ? c.now : c.was).trimmingCharacters(in: .whitespaces)
                if !word.isEmpty { out.append(.init(word: word, from: c.from, to: c.to, line: nil)) }
            }
        }
        return out.sorted { ($0.from, $0.to) < ($1.from, $1.to) }
    }
}
