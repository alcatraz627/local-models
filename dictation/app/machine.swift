// What dictation is doing and what its panel shows, as one table of rules with no screen or microphone.
//
// Two things change, and they change separately:
//
//   phase   idle, armed, listening, writing, ready, doubt, kept, problem, refused
//   shape   closed, floater (the small panel), list (everything said before)
//
// Everything that happens, a key, a click or an answer, is an event. `on` takes one and returns the
// work it asks for; the panel is drawn from the machine and decides nothing. The table is written out
// in ../HOW-IT-WORKS.md under "The panel".

import Foundation

enum Phase: Equatable {
    case idle
    case armed                              // the microphone is on and nobody has spoken yet
    case listening                          // a voice is coming in
    case writing                            // the words are being worked out
    case ready(Entry)                       // saved in the history; `to` says where the words went, or is empty
    case doubt(Entry)                       // heard in a language the owner does not use, so it went nowhere
    case kept(Entry, String)                // a recording without its words, which can still be written; and what may help
    case problem(String, String)            // what went wrong, and what clears it
    case refused                            // macOS does not let it use the microphone

    var capturing: Bool { self == .armed || self == .listening }
    var busy: Bool { capturing || self == .writing }
    var entry: Entry? {
        switch self {
        case .ready(let e), .doubt(let e), .kept(let e, _): return e
        default: return nil
        }
    }
    var name: String { String(String(describing: self).prefix { $0 != "(" }) }
}

enum Shape: String { case closed, floater, list }

enum Event {
    case down(Double), up(Double)           // the dictation key, with the time
    case other(Double)                      // any other key
    case escape(Double)
    case voice, quiet                       // the microphone hears someone; or it has heard nobody for a while
    case tooLong
    case start(Double), stop                // the panel's own buttons
    case heard(Entry, Int), doubted(Entry, Int), unwritten(Entry, String, Int), nothing(Int)     // what came of recording number so-and-so
    case broken(String, String), refused    // the microphone did not start
    case trouble(String, String)            // something else went wrong: a recording that will not play, Frontdesk not answering
    case sent(Entry)                        // the words went somewhere, from the panel or the list
    case removed(Entry)                     // taken out of the history; the list is where that can be undone
    case rescue                             // write a kept recording after all
    case dock, open(Shape), close
    case fade                               // "Nothing heard" has been up long enough
}

/// What the program must do: open the microphone, turn the recording into words, stop but keep it, or throw it away.
enum Work: String { case record, write, hold, discard }

struct Machine: Equatable {
    static let tap = 0.35                   // letting go sooner keeps it listening until the next press
    static let shortcut = 1.0               // another key this soon means the modifier was for typing
    static let worthKeeping = 3.0           // a recording this long is kept even if no voice was noticed in it
    static let again = 0.7                  // a held key repeats faster than this

    private(set) var phase = Phase.idle
    private(set) var shape = Shape.closed
    private(set) var latched = false        // hands free: it listens until the next press
    private(set) var silent = false         // the microphone has been on a while and heard nobody
    private(set) var voiced = false         // somebody spoke in this recording
    private(set) var job = 0                // counts recordings, so a late answer is not taken for the newest one
    private(set) var last = Shape.list      // what the Dock icon opens
    var bare = true                         // the key is a modifier pressed alone
    private var since = 0.0
    private var pressed: Double?            // when the key last went down, until it comes up
    private var before = Shape.closed       // the shape to go back to when nothing came of it

    init(last: Shape = .list) { self.last = last }

    mutating func on(_ event: Event) -> [Work] {
        switch event {
        case .down(let t):
            defer { pressed = t }
            if let p = pressed, t - p < Self.again { return [] }
            if phase.capturing { return latched ? write() : [] }
            return arm(t, handsFree: false)     // also while the last words are being written, so nothing is said to a deaf microphone
        case .start(let t):
            return phase.capturing ? [] : arm(t, handsFree: true)
        case .up(let t):
            pressed = nil
            guard phase.capturing, !latched else { return [] }
            if t - since < Self.tap { latched = true; return [] }
            return write()
        case .stop, .tooLong:
            return phase.capturing ? write() : []
        case .other(let t):
            guard bare, phase == .armed, !latched, t - since < Self.shortcut else { return [] }     // never once somebody has spoken
            return fall(.idle, .discard)
        case .escape(let t):
            guard phase.capturing else { return [] }
            if voiced || t - since >= Self.worthKeeping {
                (phase, latched, silent) = (.writing, false, false)     // until the recording is filed
                return [.hold]
            }
            return fall(.idle, .discard)
        case .voice:
            guard phase.capturing else { return [] }
            (phase, silent, voiced) = (.listening, false, true)
        case .quiet:
            silent = phase == .armed
        case .refused:
            (phase, latched) = (.refused, false)
        case .heard(let e, let n): settle(n, .ready(e))
        case .doubted(let e, let n): settle(n, .doubt(e))
        case .unwritten(let e, let help, let n): settle(n, .kept(e, help))
        case .nothing(let n): settle(n, .problem("Nothing heard", ""))
        case .broken(let what, let fix):
            (phase, latched, silent) = (.problem(what, fix), false, false)
        case .trouble(let what, let fix):
            guard !phase.busy else { return [] }
            (phase, before) = (.problem(what, fix), shape)
            if shape == .closed { shape = .floater }
        case .sent(let e):
            guard phase.entry?.id == e.id else { return [] }
            switch phase {                      // a mark on it changes the entry and not what became of it
            case .kept(_, let help) where e.text.isEmpty: phase = .kept(e, help)
            case .doubt where e.to == "Not typed": phase = .doubt(e)
            default: phase = .ready(e)
            }
        case .removed(let e):
            guard phase.entry?.id == e.id else { return [] }
            (phase, shape) = (.idle, .list)
        case .rescue:
            guard !phase.busy else { return [] }
            (phase, job) = (.writing, job + 1)
            if shape == .closed { shape = .floater }
            return [.write]
        case .dock:
            if shape == .closed { shape = last } else if phase.busy { flip() } else { shut() }
        case .open(let s):
            (shape, last) = (s, s)
        case .close:
            if !phase.busy { shut() }           // the panel stays while the microphone is on
        case .fade:
            if case .problem(_, "") = phase { return fall(.idle) }
        }
        return []
    }

    private mutating func arm(_ t: Double, handsFree: Bool) -> [Work] {
        before = shape
        (phase, latched, silent, voiced, since, job) = (.armed, handsFree, false, false, t, job + 1)
        if shape == .closed { shape = .floater }
        return [.record]
    }

    private mutating func write() -> [Work] {
        (phase, latched, silent) = (.writing, false, false)
        return [.write]
    }

    private mutating func fall(_ p: Phase, _ work: Work...) -> [Work] {
        (phase, latched, silent, shape) = (p, false, false, shape == .floater ? before : shape)
        return work
    }

    private mutating func flip() {
        shape = shape == .list ? .floater : .list
        last = shape
    }

    private mutating func shut() { (phase, shape, latched, silent) = (.idle, .closed, false, false) }

    /// Show what came of a recording, unless a newer one is on its way.
    private mutating func settle(_ n: Int, _ p: Phase) {
        if phase == .writing && n == job { phase = p }
    }
}

/// Runs a written-down story through the machine and prints where each step leaves it, for tests.
///
///     d0 v u2 ok      key down at 0 s, a voice, key up at 2 s, words come back
///
/// d, u, o and e take a time: key down, key up, another key, escape. The rest are words.
func replay(_ story: String, bare: Bool) {
    var m = Machine()
    m.bare = bare
    var out: [String] = []
    let said = Entry(id: "1", text: "hello", to: "")
    for word in story.split(separator: " ").map(String.init) {
        let t = Double(word.dropFirst()) ?? 0
        let event: Event
        switch word {
        case "v": event = .voice
        case "quiet": event = .quiet
        case "long": event = .tooLong
        case "ok": event = .heard(said, m.job)
        case "late": event = .heard(said, m.job - 1)
        case "doubt": event = .doubted(said, m.job)
        case "kept": event = .unwritten(said, "", m.job)
        case "nothing": event = .nothing(m.job)
        case "broken": event = .broken("Microphone unavailable", "Choose another")
        case "refused": event = .refused
        case "trouble": event = .trouble("Recording not found", "")
        case "sent": event = .sent(Entry(id: "1", text: "hello", to: "Copied"))
        case "rescue": event = .rescue
        case "removed": event = .removed(said)
        case "dock": event = .dock
        case "list": event = .open(.list)
        case "floater": event = .open(.floater)
        case "close": event = .close
        case "fade": event = .fade
        case "stop": event = .stop
        case "click": event = .start(0)
        default:
            switch word.first {
            case "d": event = .down(t)
            case "u": event = .up(t)
            case "o": event = .other(t)
            case "e": event = .escape(t)
            default: FileHandle.standardError.write(Data("no such event: \(word)\n".utf8)); exit(2)
            }
        }
        let work = m.on(event).map(\.rawValue)
        out.append("\(m.phase.name)\(m.latched ? "*" : "")\(m.silent ? "?" : "")/\(m.shape.rawValue)" + (work.isEmpty ? "" : "+" + work.joined(separator: "+")))
    }
    print(out.joined(separator: " "))
}
