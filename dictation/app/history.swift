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
    func restore(_ e: Entry) { rows.append(e); sort(); save() }
    func remove(_ e: Entry) { rows.removeAll { $0.id == e.id }; save() }

    private func save() {
        let lines = rows.reversed().compactMap { try? String(data: JSONEncoder().encode($0), encoding: .utf8) }
        try? (lines.joined(separator: "\n") + "\n").write(to: file, atomically: true, encoding: .utf8)
        try? FileManager.default.setAttributes([.posixPermissions: 0o600], ofItemAtPath: file.path)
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
