// What the two views read and what they report. They decide nothing: a press goes to dictate.swift, which asks machine.swift.

import Foundation
import SwiftUI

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

enum Press { case start, stop, close, list, floater, studio(Studio.Page?), microphone, rescue(Entry), send(Place, Entry), play(Entry), delete(Entry), undelete, reveal(Entry), settings, size(Int), flag(Entry), note(Entry, String), unflag(Entry),
                 turn(Entry, Edit), change(Entry, Edit), changed(Entry, Edit, String), fix(Entry), fixed(Entry, String), unfix(Entry), leave, forget(String), steps(Entry) }

/// The microphone's reading, many times a second. Apart from the rest, so that only the bars, the time and the colour redraw for it.
final class Voice: ObservableObject {
    @Published var level: Float = 0 { didSet { past.append(max(level, 0.03)); if past.count > 400 { past.removeFirst(200) } } }
    var past: [Float] = []                  // the readings so far, for the shape of the voice
    @Published var seconds = 0
    @Published var words = ""               // what it has made out so far; the typed words come from a second, whole pass
}

/// The phrase for whatever the pointer is over.
final class Hint: ObservableObject {
    @Published var words = ""
    var at: NSPoint?                        // where to show it, when not under the pointer
    var rich: AttributedString?             // the same with colours, for a change to the words
}

/// What both views read.
final class Showing: ObservableObject {
    @Published var m = Machine()
    @Published var search = "" { didSet { if search != oldValue { sort(); aim(from: oldValue) } } }
    private var left: (was: String?, aimed: String?)?       // what was picked before the search, and what the search picked
    @Published var searching = 0            // goes up to put the cursor in the search box
    @Published var picked: String?
    @Published private(set) var rows: [Entry] = []
    @Published private(set) var days: [Day] = []
    @Published var busy: String?            // the entry being sorted into Frontdesk drafts
    @Published var copied: String?
    @Published var removed: Entry?          // just taken out of the history, and can still be put back
    @Published var noting: String?          // the entry whose note is being written
    @Published var changing: Int?           // the change being edited, in the entry that is open
    @Published var pointed: Int?            // the change under the pointer, which is marked in the words
    @Published var fixing: String?          // the entry whose words are being corrected
    @Published var learned: (id: String, names: [String], replaced: [String: String])?     // the names a correction has just taught
    var drafts: [String: String] = [:]      // corrections not saved yet, kept when the panel goes away
    @Published var worded = false           // the first words of this recording are in, so the panel is wide
    private var writer: UUID?               // the box with the cursor, the note or the correction, so keys are for it
    var writing: Bool { writer != nil }
    /// A box that lost the cursor clears only its own claim: another may have it already.
    func writes(_ box: UUID, _ on: Bool) { if on { writer = box } else if writer == box { writer = nil } }
    var resized: () -> Void = {}
    var toEnd: () -> Void = {}              // put the cursor after the last word
    @Published var target: String?          // the app that was in front, where "Type" would put the words
    let player = Player()
    let voice = Voice()
    let hint = Hint()
    var mic = "Microphone"
    var keys = "fn"
    var press: (Press) -> Void = { _ in }

    /// The rows said on one day.
    struct Day: Identifiable, Equatable {
        let id: String
        var rows: [Entry]
    }

    /// The rows the search leaves, newest first.
    private(set) var found: [Entry] = []
    private var sorted = Date.distantPast

    /// Take the history as it is now. Sorted again only when it changed, or when "Today" is no longer today.
    func take(_ new: [Entry]) {
        guard new != rows || !Calendar.current.isDateInToday(sorted) else { return }
        rows = new
        sort()
    }

    private func sort() {
        let words = search.lowercased().split(separator: " ")
        found = words.isEmpty ? rows : rows.filter { e in words.allSatisfy { "\(e.text) \(e.to)".lowercased().contains($0) } }
        sorted = Date()
        var out: [Day] = []
        for e in found {
            let name = day(e.at)
            if out.last?.id == name { out[out.count - 1].rows.append(e) } else { out.append(Day(id: name, rows: [e])) }
        }
        days = out
    }

    /// A search picks its newest match. Leaving it goes back to what was picked before, unless another row was opened.
    private func aim(from old: String) {
        if old.isEmpty { left = (picked, nil) }
        if search.isEmpty {
            if let l = left, picked == l.aimed { picked = l.was }
            left = nil
        } else if left?.aimed == picked || old.isEmpty || !found.contains(where: { $0.id == picked }) {
            picked = found.first?.id
            left?.aimed = picked
        }
    }

    func title(_ p: Place, _ e: Entry) -> String {
        switch p {
        case .cursor: return target.map { "Type in \($0)" } ?? "Type"
        case .desk: return "Frontdesk"
        case .clipboard: return copied == e.id ? "Copied" : "Copy"
        }
    }

    /// What a right click offers, in groups.
    func choices(_ e: Entry) -> [[(title: String, press: Press)]] {
        var words: [(String, Press)] = [(target.map { "Type in \($0)" } ?? "Type", .send(.cursor, e))]
        if Place.desk.takes(e) { words.append(("Send to Frontdesk", .send(.desk, e))) }
        words.append(("Copy", .send(.clipboard, e)))
        words.append(("Show Every Step", .steps(e)))
        let mark: (String, Press) = (e.flag == nil ? "Mark as Wrong" : "Edit the Note", .flag(e))
        let sound: [(String, Press)] = e.audio == nil ? [] : [("Play", .play(e)), ("Show Recording in Finder", .reveal(e))]
        return [e.unwritten ? [("Write It", .rescue(e))] : words, e.unwritten ? [mark] : [("Fix the Words", .fix(e)), mark], sound, [("Remove", .delete(e))]].filter { !$0.isEmpty }
    }

    /// Pick the row above or below; with none picked, the first or the last.
    func move(_ by: Int) {
        guard !found.isEmpty else { return }
        let from = found.firstIndex { $0.id == picked } ?? (by > 0 ? -1 : found.count)
        picked = found[min(max(from + by, 0), found.count - 1)].id
    }
}

/// Words with every match of a search on them. The search is any number of words, in any order.
func marked(_ text: String, _ search: String) -> AttributedString {
    var out = AttributedString(text)
    for w in search.split(separator: " ") {
        var from = text.startIndex
        while let r = text.range(of: w, options: [.caseInsensitive, .diacriticInsensitive], range: from..<text.endIndex) {
            if let a = Range(r, in: out) { out[a].backgroundColor = .yellow.opacity(0.42) }
            from = r.upperBound
        }
    }
    return out
}

/// The same for a row of two lines, starting near the first match when that lies further on.
func marked(near text: String, _ search: String) -> AttributedString {
    let first = search.split(separator: " ").compactMap { text.range(of: $0, options: [.caseInsensitive, .diacriticInsensitive])?.lowerBound }.min()
    guard let first, text.distance(from: text.startIndex, to: first) > 70 else { return marked(text, search) }
    let back = text.index(first, offsetBy: -30), from = text[back...].firstIndex(of: " ").map { text.index(after: $0) } ?? back
    return marked("…" + text[from...], search)
}
