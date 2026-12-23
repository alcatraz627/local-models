// Everything said before: one dictation, the file that keeps them, and how their times are written.

import Foundation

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
    var before: String?                     // the words before the edits below were made to them
    var edits: [Edit]?                      // what was changed the way the owner would have, each of which can be undone
    var waits: Bool?                        // the app's preset says to wait, or to type at once, whatever Settings says
    var flow: Flow?                         // what each step did, for the newest dictations
    var flag: String?                       // marked as wrong, with the owner's note, which may be empty
    var drafted: Bool { to.hasPrefix("Draft") || to.contains(" drafts") }
    var waiting: Bool { to.isEmpty || to == "Not typed" }
    var unwritten: Bool { text.isEmpty }     // a recording whose words are still to come; `to` says why
    var words: String { unwritten ? "Recording \(length(Int(seconds)))" : text }
}

/// One change made to what was said: a change of mind carried out, a filler dropped, a misheard name put right. A doubt is a word
/// the two speech models heard differently, and starts off. Places are in `before`, counted in Unicode scalars, as edits.py does.
struct Edit: Codable, Identifiable, Equatable {
    struct Span: Codable, Equatable { var from: Int, to: Int, now: String }
    var id: Int
    var kind: String
    var spans: [Span]
    var off: Bool?                          // undone
    var on: Bool { off != true }
    var isDoubt: Bool { kind == "doubt" }
    var listTitle: String { spans.first?.now.contains("- ") == true ? "Bullet list" : "Numbered list" }
}

extension Entry {
    private var letters: [Unicode.Scalar] { Array((before ?? text).unicodeScalars) }
    private static func words(_ s: ArraySlice<Unicode.Scalar>) -> String { var v = String.UnicodeScalarView(); v.append(contentsOf: s); return String(v) }
    /// Where each change stands. A doubt that is off keeps its own word there, so that it can be marked.
    private var places: [(Edit.Span, Int)] {
        let all = letters
        return (edits ?? []).filter { $0.on || $0.isDoubt }.flatMap { e in
            e.spans.map { s in (e.on || s.from > s.to || s.to > all.count ? s : .init(from: s.from, to: s.to, now: Self.words(all[s.from..<s.to])), e.id) }
        }.sorted { $0.0.from < $1.0.from }
    }

    /// The words with every change that is not undone.
    var edited: String { parts.map(\.words).joined() }

    /// The same in pieces, each with the change it came from.
    var parts: [(words: String, edit: Int?)] {
        let all = letters
        var out: [(String, Int?)] = [], at = 0
        for (s, id) in places where s.from >= at && s.to <= all.count && s.from <= s.to {
            out.append((Self.words(all[at..<s.from]), nil))
            out.append((s.now, id))
            at = s.to
        }
        return out + [(Self.words(all[at...]), nil)]
    }

    /// What one change took out and put in, with a few words around it.
    func diff(_ e: Edit) -> [(words: String, sign: Int)] {
        let all = letters
        var out: [(String, Int)] = [], at: Int?
        for s in e.spans.sorted(by: { $0.from < $1.from }) where s.from <= s.to && s.to <= all.count {
            let near = Self.words(all[max(at ?? 0, s.from - 28)..<max(s.from, at ?? 0)])
            let whole = (at ?? 0) >= s.from - 28
            out.append(((whole ? "" : (at == nil ? "…" : " … ")) + (whole ? near : String(near.drop { $0 != " " }.dropFirst())), 0))
            if s.to > s.from { out.append((Self.words(all[s.from..<s.to]), -1)) }
            if !s.now.isEmpty { out.append((s.now, 1)) }
            at = s.to
        }
        if let at, at < all.count { let rest = Self.words(all[at..<min(at + 24, all.count)]); out.append((at + 24 < all.count ? rest + "…" : rest, 0)) }
        return out
    }
    /// The change this mark stands for. Steps worked out again after a preset changed count their changes anew, so a change is known by its kind and
    /// the words it replaced, and its number only settles which of two alike is meant.
    func edit(_ m: Mark) -> Edit? {
        guard m.edit != nil, let edits else { return nil }
        let all = letters
        let same = edits.filter { e in
            e.kind == m.first.kind && e.spans.count == m.places.count
                && zip(e.spans, m.places).allSatisfy { s, c in s.from <= s.to && s.to <= all.count && Self.words(all[s.from..<s.to]) == c.was }
        }
        return same.first { $0.id == m.edit } ?? (same.count == 1 ? same[0] : nil)
    }
    func was(_ e: Edit) -> String { e.spans.first.map { Self.words(letters[min($0.from, letters.count)..<min(max($0.to, $0.from), letters.count)]) }?.trimmingCharacters(in: CharacterSet(charactersIn: " ,")) ?? "" }
}

/// The owner's past dictations, newest first, in one private file on this Mac.
final class History {
    static let most = 500, detailed = 60
    let file: URL
    private(set) var rows: [Entry] = []

    init(_ file: URL) {
        self.file = file
        let text = (try? String(contentsOf: file, encoding: .utf8)) ?? ""
        rows = text.split(separator: "\n").compactMap { try? JSONDecoder().decode(Entry.self, from: Data($0.utf8)) }
        rows = Array(rows.sorted { $0.at > $1.at }.prefix(Self.most))
    }

    /// True once it is safely in the file.
    @discardableResult
    func put(_ e: Entry) -> Bool {
        if let i = rows.firstIndex(where: { $0.id == e.id }) { rows[i] = e } else { rows.insert(e, at: 0) }
        rows = Array(rows.prefix(Self.most))
        for i in rows.indices.dropFirst(Self.detailed) where rows[i].flow != nil { rows[i].flow = nil }     // worked out again when it is looked at
        return save()
    }

    func sort() { rows.sort { $0.at > $1.at } }
    func restore(_ e: Entry) { rows.append(e); sort(); save() }
    func remove(_ e: Entry) { rows.removeAll { $0.id == e.id }; save() }

    @discardableResult
    private func save() -> Bool {
        let lines = rows.reversed().compactMap { try? String(data: JSONEncoder().encode($0), encoding: .utf8) }
        guard (try? (lines.joined(separator: "\n") + "\n").write(to: file, atomically: true, encoding: .utf8)) != nil else { return false }
        try? FileManager.default.setAttributes([.posixPermissions: 0o600], ofItemAtPath: file.path)
        return true
    }
}

/// The heading a dictation goes under: "Today", "Yesterday", or the date.
func day(_ t: Double) -> String {
    let date = Date(timeIntervalSince1970: t), calendar = Calendar.current
    if calendar.isDateInToday(date) { return "Today" }
    if calendar.isDateInYesterday(date) { return "Yesterday" }
    let thisYear = calendar.isDate(date, equalTo: Date(), toGranularity: .year)
    return (thisYear ? Dates.day : Dates.dayAndYear).string(from: date)
}

func clock(_ t: Double) -> String { Dates.time.string(from: Date(timeIntervalSince1970: t)) }

func length(_ s: Int) -> String { String(format: "%d:%02d", s / 60, s % 60) }

/// Made once: a date formatter costs more to make than to use.
private enum Dates {
    static let day = made { $0.dateFormat = "EEEE d MMMM" }
    static let dayAndYear = made { $0.dateFormat = "d MMMM yyyy" }
    static let time = made { $0.timeStyle = .short }
    private static func made(_ set: (DateFormatter) -> Void) -> DateFormatter {
        let f = DateFormatter()
        set(f)
        return f
    }
}
