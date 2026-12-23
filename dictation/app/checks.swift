// Looking at the app without using it: pictures of any state, the real windows with made-up rows, and what a drag, a click and
// a redraw do. Only the tests and pictures.py run these.

import AppKit
import SwiftUI

/// Made-up dictations and one named state, for pictures and for looking at the real windows.
func sample(_ state: String, _ s: Showing) {
    let c = Calendar.current, noon = c.date(bySettingHour: 12, minute: 0, second: 0, of: Date())!.timeIntervalSince1970
    let said = [Entry(id: "a", at: noon - 20, text: "Can you add a snooze to the timers, and make the photo backup pause when the battery is low?", to: "Typed in Ghostty", seconds: 6, audio: "x", app: "com.mitchellh.ghostty"),
                Entry(id: "b", at: noon - 300, text: "Remind me to clean up the trial models.", to: "Draft FD-70 · local-models", seconds: 4, audio: "x"),
                Entry(id: "c", at: noon - 7200, text: "The search box should keep what I typed when I come back to it.", to: "", seconds: 3, audio: "x"),
                Entry(id: "d", at: noon - 90000, text: "The demo went well. They want the pricing page by Friday, and somebody has to check the numbers on the second slide before it goes out again.", to: "On the clipboard", seconds: 11)]
    let lost = Entry(id: "e", at: noon - 60, text: "", to: "Dropped", seconds: 42, audio: "x")
    var waiting = said[0]
    (waiting.to, waiting.app) = ("", nil)
    var rows = said
    (s.voice.level, s.voice.seconds) = (0.7, 5)
    (s.keys, s.target, s.mic) = ("fn or right ⌥", "Ghostty", "MacBook Pro Microphone")
    var m = Machine()
    func run(_ events: Event...) { for e in events { _ = m.on(e) } }
    let name = state.hasPrefix("list-") ? String(state.dropFirst(5)) : state
    if name != state || state == "list" { run(.open(.list)) } else { run(.open(.floater)) }
    switch name {
    case "idle", "list": break
    case "armed": run(.down(0)); s.voice.level = 0.05
    case "silent": run(.down(0), .quiet); s.voice.level = 0
    case "listening": run(.down(0), .voice)
    case "worded", "wordedwriting":
        run(.start(0), .voice)
        if name != "worded" { run(.stop) }
        s.worded = true
        (s.voice.words, s.voice.seconds) = ("Can you add a snooze to the timers, and make the photo backup pause when the battery is low? It should say so in one word", 9)
    case "longworded":
        run(.start(0), .voice)
        s.worded = true
        (s.voice.words, s.voice.seconds) = (Array(repeating: "Can you add a snooze to the timers, and make the photo backup pause when the battery is low?", count: 6).joined(separator: " ") + " This is the end", 41)
    case "handsfree": run(.start(0), .voice)
    case "writing": run(.start(0), .stop)
    case "ready": run(.start(0), .stop, .heard(waiting, 1)); (rows[0], s.picked) = (waiting, "a")
    case "typed": run(.start(0), .stop, .heard(said[0], 1))
    case "drafted": run(.start(0), .stop, .heard(said[1], 1))
    case "sorting": run(.start(0), .stop, .heard(said[0], 1)); s.busy = said[0].id
    case "doubt": run(.start(0), .stop, .doubted(Entry(text: "Selamat pagi, apa kabar?", to: "Not typed", language: "Malay"), 1))
    case "flagged", "noting":
        var e = said[0]
        e.flag = name == "flagged" ? "It wrote slash as a word" : ""
        run(.start(0), .stop, .heard(e, 1)); rows[0] = e
        if name == "noting" { s.noting = e.id }
    case "fixing": run(.start(0), .stop, .heard(said[0], 1)); s.fixing = "a"
    case "learned": run(.start(0), .stop, .heard(said[0], 1)); s.learned = ("a", ["csync"], [:])
    case "edited", "editedundone", "editedopen":
        let was = "Give the timers a new look, and ask an open sub agent for ten versions of it, you know, so I can pick one. Actually, make that nine."
        func at(_ w: String, _ now: String) -> Edit.Span { let r = was.range(of: w)!; let a = was[..<r.lowerBound].unicodeScalars.count; return .init(from: a, to: a + w.unicodeScalars.count, now: now) }
        var e = Entry(id: "a", at: noon - 20, text: "", to: "Typed in Ghostty", seconds: 11, audio: "x", app: "com.mitchellh.ghostty")
        e.before = was
        e.edits = [Edit(id: 1, kind: "misheard", spans: [at("open", "Opus")]), Edit(id: 0, kind: "changed", spans: [at("ten", "nine"), at(" Actually, make that nine.", "")]), Edit(id: 2, kind: "filler", spans: [at(", you know,", "")])]
        if name == "editedundone" { e.edits![2].off = true }
        e.text = e.edited
        run(.start(0), .stop, .heard(e, 1)); rows[0] = e
        if name == "editedopen" { s.changing = 0 } else if name == "edited" { s.pointed = 0 }
    case "doubted", "doubtedused", "doubtedmany":
        let many = name == "doubtedmany"
        let was = many ? "Take the lags on the mac, and tell the court team to play the player." : "Check the lags on the server and tell me what broke."
        func at(_ w: String, _ now: String) -> Edit.Span { let r = was.range(of: w)!; let a = was[..<r.lowerBound].unicodeScalars.count; return .init(from: a, to: a + w.unicodeScalars.count, now: now) }
        var e = Entry(id: "a", at: noon - 20, text: was, to: "Typed in Ghostty", seconds: 4, audio: "x", app: "com.mitchellh.ghostty")
        e.before = was
        e.edits = [Edit(id: 0, kind: "doubt", spans: [at("lags", "logs")], off: name != "doubtedused")]
        if many { e.edits! += [("Take", "Check"), ("mac", "mark"), ("court", "quote"), ("player", "flair")].enumerated().map { Edit(id: $0 + 1, kind: "doubt", spans: [at($1.0, $1.1)], off: true) } }
        e.text = e.edited
        run(.start(0), .stop, .heard(e, 1)); rows[0] = e
    case "listed", "listedundone", "bulleted":
        let was = "Two things. First, the tabs are too wide. And secondly, the icons do not line up."
        func at(_ w: String, _ now: String) -> Edit.Span { let r = was.range(of: w)!; let a = was[..<r.lowerBound].unicodeScalars.count; return .init(from: a, to: a + w.unicodeScalars.count, now: now) }
        var e = Entry(id: "a", at: noon - 20, text: "", to: "Typed in Ghostty", seconds: 7, audio: "x", app: "com.mitchellh.ghostty")
        e.before = was
        e.edits = [Edit(id: 0, kind: "list", spans: [at(" First, t", "\n1. T"), at(". And secondly, t", "\n2. T"), .init(from: was.count - 1, to: was.count, now: "")])]
        if name == "bulleted" {
            e.before = "Put a bullet list: the tabs, the icons and the speed."
            e.edits = [Edit(id: 0, kind: "list", spans: [.init(from: 18, to: 20, now: "\n- T"), .init(from: 27, to: 30, now: "\n- T"), .init(from: 38, to: 44, now: "\n- T"), .init(from: 52, to: 53, now: "")])]
        }
        if name == "listedundone" { e.edits![0].off = true }
        e.text = e.edited
        run(.start(0), .stop, .heard(e, 1)); rows[0] = e
    case "dropped": run(.start(0), .voice, .escape(42), .unwritten(lost, "", 1)); rows.insert(lost, at: 0)
    case "unanswered":
        let e = Entry(id: "e", at: noon, text: "", to: "No answer from lm hear", seconds: 12, audio: "x")
        run(.start(0), .stop, .unwritten(e, "Run lm doctor", 1)); rows.insert(e, at: 0)
    case "nothing": run(.start(0), .stop, .nothing(1))
    case "problem": run(.trouble("Frontdesk did not answer", "The words are on the clipboard"))
    case "refused": run(.start(0), .refused)
    case "picked": s.picked = "c"
    case "playing", "peeking":
        // Made-up times: a word every third of a second.
        let e = name == "playing" && m.shape == .floater ? said[0] : said[3]
        if m.shape == .floater { run(.start(0), .stop, .heard(e, 1)) } else { s.picked = e.id }
        s.player.know(e, (0..<Player.words(e.text).count).map { Double($0) * 0.33 })
        s.player.rehearse(e, at: 2.8, of: Double(Player.words(e.text).count) * 0.33, peek: name == "peeking" ? 5.6 : nil)
    case "removed": s.removed = lost
    case "long": run(.start(0), .stop, .heard(Entry(id: "a", at: noon, text: Array(repeating: said[3].text, count: 5).joined(separator: " "), to: "Typed in Ghostty", seconds: 70, audio: "x", app: "com.mitchellh.ghostty"), 1))
    case "empty": rows = []
    case "nomatch": s.search = "giraffe"
    case "search": (s.search, s.picked) = ("the", "c")
    default: FileHandle.standardError.write(Data("no such state: \(state)\n".utf8)); exit(2)
    }
    if let e = m.phase.entry { s.picked = e.id }
    s.take(rows)
    s.m = m
}

private func write(_ view: NSView, _ size: NSSize, to file: String, light: Bool) {
    view.appearance = NSAppearance(named: light ? .aqua : .darkAqua)
    let window = NSWindow(contentRect: NSRect(origin: .zero, size: size), styleMask: .borderless, backing: .buffered, defer: false)
    window.appearance = view.appearance
    window.contentView = view
    view.frame = NSRect(origin: .zero, size: size)
    view.layoutSubtreeIfNeeded()
    RunLoop.main.run(until: Date().addingTimeInterval(0.3))
    // Twice the size, so a picture is as sharp as a Mac screen.
    guard let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: Int(size.width * 2), pixelsHigh: Int(size.height * 2), bitsPerSample: 8, samplesPerPixel: 4,
                                     hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0) else { exit(1) }
    rep.size = size
    view.cacheDisplay(in: view.bounds, to: rep)
    try? rep.representation(using: .png, properties: [:])?.write(to: URL(fileURLWithPath: file))
}

/// The main window with a made-up dictation that went through every step.
func studio(_ state: String, _ s: Showing = Showing()) -> Studio {
    sample("list", s)
    let d = Studio(s)
    d.quiet = true
    let reply = #"{"ok": true, "text": "1. Ask csync for 9 versions of the header\n2. Run /code-review.", "before": "1. Ask csync for 10 versions of the header\n2. Run /code-review. Actually, make that 9 versions.", "said": "First point, ask csync for 10 versions of the header. Secondly, run slash code review. Actually, make that 9 versions.", "edits": [{"id": 0, "kind": "changed", "spans": [{"from": 17, "to": 19, "now": "9"}, {"from": 63, "to": 95, "now": ""}]}], "flow": {"steps": [{"id": "heard", "ms": 363, "text": "First point, ask C sync for 10 versions of the header. Secondly, run slash code review. Actually, make that 9 versions.", "other": "First point: Ask CSync for ten versions of the header. Secondly, run /code review. Actually, make that nine versions."}, {"id": "names", "ms": 0.4, "text": "First point, ask csync for 10 versions of the header. Secondly, run slash code review. Actually, make that 9 versions.", "changes": [{"from": 3, "to": 5, "was": "C sync", "now": "csync"}]}, {"id": "marks", "ms": 6, "text": "1. Ask csync for 10 versions of the header\n2. Run /code-review. Actually, make that 9 versions.", "changes": [{"from": 0, "to": 2, "was": "First point,", "now": "1."}, {"from": 11, "to": 12, "was": "Secondly,", "now": "\n2."}, {"from": 13, "to": 16, "was": "slash code review.", "now": "/code-review."}]}, {"id": "changes", "ms": 630, "text": "1. Ask csync for 9 versions of the header\n2. Run /code-review.", "changes": [{"from": 6, "to": 7, "was": "10", "now": "9", "kind": "changed", "edit": 0}, {"from": 16, "to": 21, "was": " Actually, make that 9 versions.", "now": "", "kind": "changed", "edit": 0}]}], "typed": [{"word": "1.", "from": 0, "to": 2}, {"word": "Ask", "from": 2, "to": 3}, {"word": "csync", "from": 3, "to": 5}, {"word": "for", "from": 5, "to": 6}, {"word": "9", "from": 6, "to": 7}, {"word": "versions", "from": 7, "to": 8}, {"word": "of", "from": 8, "to": 9}, {"word": "the", "from": 9, "to": 10}, {"word": "header", "from": 10, "to": 11}, {"word": "2.", "from": 11, "to": 12, "line": true}, {"word": "Run", "from": 12, "to": 13}, {"word": "/code-review.", "from": 13, "to": 16}], "preset": "prompts"}}"#
    guard case .words(var e) = Dictation.sort((try! JSONSerialization.jsonObject(with: Data(reply.utf8))) as! [String: Any], seconds: 9.5) else { exit(2) }
    if state.contains("doubt") {
        e.edits!.append(Edit(id: 1, kind: "doubt", spans: [.init(from: 36, to: 42, now: "folder")], off: state.contains("used") ? nil : true))
        e.flow!.steps[0].changes = [.init(from: 10, to: 11, was: "header", now: "folder", kind: "doubt", edit: 1)]
        e.text = e.edited
    }
    (e.id, e.at, e.to, e.app, e.audio) = ("flow", Calendar.current.startOfDay(for: Date()).addingTimeInterval(43300).timeIntervalSince1970, "Typed in Ghostty", "com.mitchellh.ghostty", "x")
    if state.hasSuffix("undone") { e.edits![0].off = true; e.text = e.edited }
    s.take([e] + s.rows)
    d.peaks["flow"] = (0..<170).map { i in Float(0.12 + 0.88 * pow(abs(sin(Double(i) / 170 * 9.4)), 0.6) * (0.35 + 0.65 * abs(sin(Double(i) * 1.9) * cos(Double(i) * 0.7)))) }
    d.starts["flow"] = [0.1, 0.5, 1.0, 1.35, 1.6, 1.9, 2.2, 2.55, 3.1, 3.3, 3.45, 4.3, 5.1, 5.45, 5.9, 6.2, 7.1, 7.7, 8.0, 8.25, 8.6]
    if state.contains("saying") {
        s.m = { var m = Machine(); _ = m.on(.start(0)); _ = m.on(.voice); return m }()
        for i in 0..<110 { s.voice.level = Float(0.1 + 0.8 * pow(abs(sin(Double(i) / 110 * 12)), 0.7) * (0.4 + 0.6 * abs(sin(Double(i) * 1.7)))) }
        (s.voice.words, s.voice.seconds) = ("First point, ask csync for ten versions of the header. Secondly, run slash code", 6)
    }
    d.mark = state.contains("doubt") ? "heard-e1" : "changes-e0"
    d.page = Studio.Page.allCases.first { state.contains($0.rawValue) } ?? .pipeline
    if let w = Studio.Way.allCases.first(where: { state.contains($0.rawValue) }) { d.way = w } else { d.way = .timeline }
    if state.contains("none") { d.mark = nil }
    if d.page == .history { s.picked = "flow" }
    d.presets.all = (try! JSONDecoder().decode([Presets.Preset].self, from: Data(#"[{"id": "prompts", "name": "Prompts", "symbol": "terminal", "apps": ["com.mitchellh.ghostty", "com.googlecode.iterm2", "com.apple.Terminal", "com.microsoft.VSCode", "com.todesktop.230313mzl4w4u92", "com.anthropic.claudefordesktop"], "hums": true, "marks": true, "commands": true, "lists": true, "tidy": true, "stop": true, "after": ""}, {"id": "messages", "name": "Messages", "symbol": "bubble.left.and.bubble.right", "apps": ["com.tinyspeck.slackmacgap", "net.whatsapp.WhatsApp", "com.apple.MobileSMS", "com.hnc.Discord", "ru.keepcoder.Telegram", "org.whispersystems.signal-desktop"], "hums": true, "marks": true, "commands": false, "lists": false, "tidy": true, "stop": false, "after": ""}, {"id": "writing", "name": "Notes and mail", "symbol": "note.text", "apps": ["com.apple.Notes", "com.apple.mail", "com.apple.TextEdit", "com.apple.iWork.Pages", "md.obsidian"], "hums": true, "marks": true, "commands": false, "lists": true, "tidy": true, "stop": true, "after": ""}, {"id": "asis", "name": "As I said it", "symbol": "quote.opening", "apps": [], "hums": false, "marks": false, "commands": false, "lists": false, "tidy": false, "stop": true, "after": ""}, {"id": "usual", "name": "Everywhere else", "symbol": "text.cursor", "apps": [], "hums": true, "marks": true, "commands": true, "lists": true, "tidy": true, "stop": true, "after": ""}]"#.utf8)))
    let lines = [("Two questions. Why is the build slow? And do we still need the cache?", "Two questions.\n1. Why is the build slow?\n2. Do we still need the cache?"), ("Put it on the left. Actually, the right.", "Put it on the right."),
                 ("The second time I ran it, it was faster.", "The second time I ran it, it was faster."), ("Run slash code review on this.", "Run /code-review on this."), ("Open bracket only on the Mac close bracket.", "(Only on the Mac).")]
    d.bench.cases = lines.enumerated().map { .init(id: "t\($0)", heard: $1.0, want: $1.1, app: nil, note: $0 == 2 ? "Two clauses, not a stammer" : nil, mine: $0 == 1) }
    for (i, l) in lines.enumerated() where i < 4 { d.bench.results["t\(i)"] = .init(id: "t\(i)", ok: i != 2, got: i == 2 ? "The second time I ran it was faster." : l.1, ms: 640) }
    d.bench.picked = "t2"
    if state.contains("failed") { e.flow = nil; s.take([e] + s.rows.dropFirst()); d.failed = ["flow"] }
    if state.contains("unwritten") { s.take([Entry(id: "u", at: e.at + 60, text: "", to: "No answer from lm hear", seconds: 14, audio: "x")] + s.rows) }
    if state.contains("hollow") { s.take([]) }
    if state.contains("long") { (e.seconds, e.at) = (40, e.at + 5); s.take([e] + s.rows.dropFirst()); d.starts["flow"] = d.starts["flow"]!.map { $0 * 4.2 } }
    if state.contains("keys") { d.keysShown = true }
    if state.contains("undo") { d.offer("Test removed") {} }
    if state.contains("editing") { d.bench.editing = "t2" }
    if state.contains("tried") { d.bench.trying = e.flow!.steps[0].text; d.bench.tried = e.flow }
    return d
}

/// One state drawn to a PNG without showing it, so every state can be looked at.
func picture(_ file: String, _ state: String, light: Bool) {
    _ = NSApplication.shared
    if state == "tipdiff" || state == "tiplist" {
        let s = Showing()
        sample(state == "tipdiff" ? "edited" : "listed", s)
        let e = s.m.phase.entry!, v = NSHostingView(rootView: TipView(words: "", rich: Change.shown(e.diff(e.edits![state == "tipdiff" ? 1 : 0]))))
        v.appearance = NSAppearance(named: light ? .aqua : .darkAqua)
        return write(v, v.fittingSize, to: file, light: light)
    }
    if state == "tip" || state == "tipkeys" {
        let v = NSHostingView(rootView: TipView(words: state == "tip" ? "Fix the words  E" : Keys.list))
        v.appearance = NSAppearance(named: light ? .aqua : .darkAqua)
        return write(v, v.fittingSize, to: file, light: light)
    }
    if state.hasPrefix("settings-"), let page = Preferences.Page(rawValue: state == "settings-find" ? "keys" : String(state.dropFirst(9))) {
        let p = Preferences(run: { _, done in done(Data()) })
        p.made(page)
        if state == "settings-find" { (p.search, p.flash) = ("key", "Hold to talk") }
        return write(NSHostingView(rootView: PreferencesView(p: p, plain: true)), PreferencesView.size, to: file, light: light)
    }
    if state.hasPrefix("studio") {
        let d = studio(state), p = Preferences(run: { _, done in done(Data()) })
        p.made(.general)
        return write(NSHostingView(rootView: StudioView(d: d, s: d.s, p: p, plain: true)), StudioView.size, to: file, light: light)
    }
    let s = Showing()
    sample(state, s)
    if s.m.shape == .list { return write(NSHostingView(rootView: ListView(s: s, plain: true)), NSSize(width: 420, height: 480), to: file, light: light) }
    let view = NSHostingView(rootView: FloaterView(s: s, plain: true))
    view.appearance = NSAppearance(named: light ? .aqua : .darkAqua)
    write(view, view.intrinsicContentSize, to: file, light: light)
}

/// How much of the floater can be taken hold of to move it, in one state: the share of points whose view lets the window move.
func grab(_ state: String) {
    _ = NSApplication.shared
    let w = Windows()
    sample(state, w.s)
    let (share, clicks) = w.grip(w.s.m)
    print(String(format: "%.2f %d", share, clicks))
}

/// The icon as a 1024 px PNG, which the build turns into the app's icon file.
@MainActor func icon(_ file: String, live: Bool) {
    let r = ImageRenderer(content: Icon(live: live))
    guard let made = r.cgImage else { exit(1) }
    try? NSBitmapImageRep(cgImage: made).representation(using: .png, properties: [:])?.write(to: URL(fileURLWithPath: file))
}

/// The real window in one state for a few seconds, with made-up rows, to look at on the real screen. It takes no keys.
func show(_ state: String, seconds: Double, dark: Bool) {
    let app = NSApplication.shared
    app.setActivationPolicy(.accessory)
    if dark { app.appearance = NSAppearance(named: .darkAqua) }
    let w = Windows()
    sample(state, w.s)
    w.draw(w.s.m)
    if w.s.m.phase == .listening {          // a made-up voice, at the rate the real one is read
        var t = 0.0
        Timer.scheduledTimer(withTimeInterval: 0.06, repeats: true) { _ in t += 0.06; w.s.voice.level = Float(0.5 + 0.45 * sin(t * 5) * sin(t * 1.3)) }
    }
    DispatchQueue.main.asyncAfter(deadline: .now() + 0.6) { print(w.number); fflush(stdout) }     // for screencapture -l
    DispatchQueue.main.asyncAfter(deadline: .now() + seconds) { exit(0) }
    withExtendedLifetime(w) { app.run() }
}

/// What one tick costs with this many dictations in the history, in milliseconds: the microphone's level, then the player's clock.
func cost(_ rows: Int) {
    _ = NSApplication.shared
    let w = Windows(), s = w.s
    sample("list", s)
    let now = Date().timeIntervalSince1970
    s.take((0..<rows).map { i in
        Entry(id: "r\(i)", at: now - Double(i) * 5400, text: "Row \(i). Can you add a snooze to the timers, and make the photo backup pause when the battery is low?", to: "Typed in Ghostty", seconds: 6, audio: "x", app: "com.mitchellh.ghostty")
    })
    w.present()
    func settle(_ t: Double) { RunLoop.main.run(until: Date().addingTimeInterval(t)) }
    settle(0.8)
    func used() -> Double { var u = rusage(); getrusage(RUSAGE_SELF, &u); return Double(u.ru_utime.tv_sec + u.ru_stime.tv_sec) * 1000 + Double(u.ru_utime.tv_usec + u.ru_stime.tv_usec) / 1000 }
    func each(_ n: Int, _ tick: (Int) -> Void) -> Double {
        let from = used()
        for i in 0..<n { tick(i); settle(0.012) }
        return (used() - from) / Double(n)
    }
    let idle = each(60) { _ in }
    let mic = each(60) { s.voice.level = Float($0 % 7) / 7 }
    let e = s.rows[1]
    s.picked = e.id
    s.player.know(e, (0..<Player.words(e.text).count).map { Double($0) * 0.33 })
    s.player.rehearse(e, at: 0, of: 7, peek: nil)
    settle(0.5)
    let play = each(60) { s.player.seek(Double($0) * 0.05) }
    let move = each(30) { _ in s.move(1) }
    print(String(format: "rows %d  idle %.2f  microphone %.2f  player %.2f  arrow key %.2f", rows, idle, mic, play, move))
}

extension Windows {
    /// The share of points in the floater that a drag can start from, and how many plain clicks pressed a button. Each try
    /// is a made-up press, drag and release.
    func grip(_ m: Machine) -> (Double, Int) {
        (s.m, shown) = (m, .floater)
        fit()
        small.alphaValue = 0.01                 // on the screen, since buttons answer only there, but not to be seen
        small.orderFrontRegardless()
        func settle(_ s: Double) { RunLoop.main.run(until: Date().addingTimeInterval(s)) }
        settle(0.3)
        var moved = 0, all = 0, pressed = 0
        s.press = { _ in pressed += 1 }
        func send(_ kind: NSEvent.EventType, _ at: NSPoint) {
            small.sendEvent(NSEvent.mouseEvent(with: kind, location: at, modifierFlags: [], timestamp: ProcessInfo.processInfo.systemUptime,
                                               windowNumber: small.windowNumber, context: nil, eventNumber: 0, clickCount: 1, pressure: 1)!)
        }
        for x in stride(from: 8.0, to: host.bounds.width, by: 24) {
            for y in stride(from: 6.0, to: host.bounds.height, by: 12) {
                let was = small.frame.origin, at = NSPoint(x: x, y: y)
                send(.leftMouseDown, at)
                send(.leftMouseDragged, NSPoint(x: x + 9, y: y + 7))
                send(.leftMouseUp, at)
                settle(0.002)
                all += 1
                if small.frame.origin == NSPoint(x: was.x + 9, y: was.y + 7) { moved += 1 }
            }
        }
        guard pressed == 0 else { return (-1, pressed) }                    // a drag must never press a button
        for x in stride(from: 8.0, to: host.bounds.width, by: 18) {
            for y in stride(from: 6.0, to: host.bounds.height, by: 12) {
                send(.leftMouseDown, NSPoint(x: x, y: y))
                settle(0.002)
                send(.leftMouseUp, NSPoint(x: x, y: y))
                settle(0.002)
            }
        }
        settle(0.2)
        return (Double(moved) / Double(max(all, 1)), pressed)
    }
}

/// What typing does in the small panel's two boxes: every press it leads to, and what the box holds.
func smallKeys() {
    _ = NSApplication.shared
    let w = Windows(), s = w.s
    sample("edited", s)
    (s.pointed, w.shown) = (nil, .floater)
    w.fit()
    w.small.alphaValue = 0.01
    w.small.orderFrontRegardless()
    func settle(_ t: Double) { RunLoop.main.run(until: Date().addingTimeInterval(t)) }
    func hit(_ code: Int, _ text: String) {
        for kind in [NSEvent.EventType.keyDown, .keyUp] {
            w.small.sendEvent(NSEvent.keyEvent(with: kind, location: .zero, modifierFlags: [], timestamp: ProcessInfo.processInfo.systemUptime, windowNumber: w.small.windowNumber,
                                               context: nil, characters: text, charactersIgnoringModifiers: text, isARepeat: false, keyCode: UInt16(code))!)
        }
        settle(0.06)
    }
    var out: [String] = []
    s.press = { p in
        switch p {
        case .changed(_, _, let words): out.append("changed:\(words)")
        case .fixed(_, let words): out.append("fixed:\(words.suffix(14))")
        case .start: out.append("START")
        case .leave: out.append("leave")
        default: out.append("other:\(p)".prefix(14).description)
        }
    }
    settle(0.5)
    let e = s.m.phase.entry!
    s.changing = 0
    w.small.takeCursor()                     // as type() does, without taking the keyboard from the app in front
    settle(0.6)
    out.append("writing:\(s.writing)")
    for (c, t) in [(28, "8"), (49, " "), (14, "e"), (46, "m")] { hit(c, t) }
    hit(36, "\r")
    (s.changing, s.fixing) = (nil, e.id)
    settle(0.1)
    w.small.takeCursor()
    settle(0.6)
    out.append("writing:\(s.writing)")
    for (c, t) in [(49, " "), (14, "e"), (46, "m")] { hit(c, t) }
    hit(36, "\r")
    s.fixing = nil
    settle(0.4)
    out.append("writing:\(s.writing)")
    hit(49, " ")
    print(out.joined(separator: "|"))
}

/// What the keys do in the list while a correction is written: every press they lead to, then whether the picked row moved.
func keys() {
    _ = NSApplication.shared
    let w = Windows(), s = w.s
    sample("list", s)
    s.picked = "b"
    w.present()
    func settle(_ t: Double) { RunLoop.main.run(until: Date().addingTimeInterval(t)) }
    func hit(_ code: Int, _ text: String) {
        w.big.sendEvent(NSEvent.keyEvent(with: .keyDown, location: .zero, modifierFlags: [], timestamp: ProcessInfo.processInfo.systemUptime, windowNumber: w.big.windowNumber,
                                         context: nil, characters: text, charactersIgnoringModifiers: text, isARepeat: false, keyCode: UInt16(code))!)
        settle(0.15)
    }
    settle(0.5)
    // Where a right click is on words that can be selected: the picked row's, and never the search box.
    let tall = w.big.frame.height, on = stride(from: 0, to: tall, by: 6).filter { w.big.words(at: NSPoint(x: 150, y: tall - $0)) != nil }
    var out = ["words:\(!on.isEmpty && on.min()! > 100 && on.count < 12)"]
    s.press = { p in
        switch p {
        case .fix(let e): s.fixing = e.id; out.append("fix")
        case .fixed(_, let words): out.append("fixed:\(words)")
        case .leave: out.append("leave")
        case .send: out.append("send")
        default: out.append("other")
        }
    }
    hit(14, "e")
    settle(0.5)
    hit(7, "x")
    func command(_ code: Int, _ text: String) {
        _ = w.big.performKeyEquivalent(with: NSEvent.keyEvent(with: .keyDown, location: .zero, modifierFlags: .command, timestamp: ProcessInfo.processInfo.systemUptime, windowNumber: w.big.windowNumber,
                                         context: nil, characters: text, charactersIgnoringModifiers: text, isARepeat: false, keyCode: UInt16(code))!)
        settle(0.15)
    }
    command(6, "z")
    out.append("undone:\(s.drafts["b"]?.hasSuffix("x") == false)")
    command(0, "a")
    hit(7, "y")
    out.append("all:\(s.drafts["b"] ?? "")")
    command(6, "z")
    hit(7, "x")
    hit(126, "\u{F700}")
    hit(36, "\r")
    hit(53, "\u{1B}")
    print(out.joined(separator: "|"), s.picked ?? "none", s.drafts["b"] ?? "none", separator: "|")
}

/// What the main window's keys and the Test bench do, on made-up dictations and with nothing on screen. `lm` is a stand-in that
/// answers like the real one.
@MainActor func studioKeys() {
    _ = NSApplication.shared
    let w = Windows(), d = studio("studio-timeline", w.s), s = w.s
    let win = StudioWindow(d, Preferences(run: { _, done in done(Data()) }), w, closed: {})
    var asked: [String] = [], pressed: [String] = []
    d.run = { args, _, done in
        asked.append(args.dropFirst().prefix(2).joined(separator: " "))
        done(Data(args.contains("run") ? args.indices.filter { $0 > 0 && args[$0 - 1] == "--only" }.map { "{\"id\": \"" + args[$0] + "\", \"ok\": true, \"got\": \"x\", \"ms\": 5}" }.joined(separator: "\n").utf8
            : args.contains("add") ? #"{"ok": true, "id": "my-1", "heard": "a", "want": "b"}"#.utf8 : "".utf8))
    }
    s.press = { p in
        if case .turn(let e, let edit) = p { var e = e; e.edits![e.edits!.firstIndex { $0.id == edit.id }!].off = edit.on; e.text = e.edited; s.take([e] + s.rows.dropFirst()); pressed.append("turn") }
        else { pressed.append(String(describing: p).prefix { $0.isLetter }.description) }
    }
    func hit(_ code: Int, _ text: String = "", _ mods: NSEvent.ModifierFlags = [], typing: Bool = false) {
        _ = win.press(NSEvent.keyEvent(with: .keyDown, location: .zero, modifierFlags: mods, timestamp: 0, windowNumber: 0, context: nil, characters: text, charactersIgnoringModifiers: text, isARepeat: false, keyCode: UInt16(code))!, typing: typing)
    }
    let mark = d.mark
    var ways = [d.way.rawValue]
    for _ in 0..<3 { hit(48, "\t", .control); ways.append(d.way.rawValue) }
    print("ways", ways.joined(separator: ","), d.mark == mark, separator: "|")
    d.mark = nil
    var marks: [String] = []
    for _ in 0..<6 { hit(124); marks.append(d.mark ?? "none") }
    hit(123); marks.append(d.mark ?? "none")
    print("marks", marks.joined(separator: ","), separator: "|")
    d.mark = "changes-e0"
    func typed() -> String { d.typed.map(\.word).joined(separator: " ") }
    hit(32, "u"); print("undone", typed(), s.rows[0].text.contains("10 versions"), separator: "|")
    hit(32, "u"); print("again", typed(), s.rows[0].text.contains("9 versions"), separator: "|")
    hit(32, "u", typing: true); hit(49, " "); hit(53); print("play", pressed.joined(separator: ","), d.mark ?? "none", separator: "|")
    var pages: [String] = []
    for n in 1...4 { hit(17 + n, "\(n)", .command); pages.append(d.page.rawValue) }
    print("pages", pages.joined(separator: ","), separator: "|")
    hit(19, "2", .command); hit(15, "r", .command)
    print("bench", d.bench.right, d.bench.wrong, d.bench.running, asked.joined(separator: ","), separator: "|")
    d.keepTest("a", "b"); print("kept", d.bench.picked ?? "none", asked.suffix(2).joined(separator: ","), separator: "|")
    d.page = .bench; d.bench.picked = "t0"; hit(125); hit(125); hit(126); let test = d.bench.picked ?? "none"
    d.page = .presets; d.presets.picked = "prompts"; hit(125); print("arrows", test, d.presets.picked, separator: "|")
    d.offer("gone") { asked.append("put back") }; hit(6, "z", .command); hit(6, "z", .command); print("undo", asked.filter { $0 == "put back" }.count, d.undo == nil, separator: "|")
    d.page = .history; pressed = []; s.search = "snooze"; hit(53, typing: true); let cleared = s.search.isEmpty
    s.picked = "a"; hit(36, "\r"); let opened = "\(d.page.rawValue) \(d.chosen ?? "none")"
    d.page = .history; hit(36, "\r", .command); print("history", cleared, opened, pressed.joined(separator: ","), separator: "|")
    (d.page, d.chosen, s.search) = (.pipeline, nil, "")
    d.mark = "changes-e0"; hit(53); let let_go = d.mark == nil
    d.mark = "changes-e0"
    s.m = { var m = Machine(); _ = m.on(.start(0)); _ = m.on(.voice); return m }()
    hit(53); print("escape", let_go, d.mark == nil, separator: "|")
    // Its steps worked out again with spoken marks off: the change that was number 1 is number 0 now.
    let steps = #"{"steps": [{"id": "heard", "text": "Send it. Scratch that. Keep the the log."}, {"id": "changes", "text": "", "changes": [{"from": 5, "to": 7, "was": "the the", "now": "the", "kind": "twice", "edit": 0}]}], "typed": [], "preset": "usual"}"#
    var old = Entry(id: "old", text: "Keep the log.", to: "Typed")
    (old.before, old.edits) = ("Send it. Scratch that. Keep the the log.", [Edit(id: 0, kind: "back", spans: [.init(from: 0, to: 23, now: "")]), Edit(id: 1, kind: "twice", spans: [.init(from: 28, to: 35, now: "the")])])
    let was = s.rows
    s.take([old])
    (d.chosen, d.flows["old"]) = ("old", try! JSONDecoder().decode(Flow.self, from: Data(steps.utf8)))
    if let m = d.marks.first { d.turn(m) }
    print("again-later", s.rows[0].text, separator: "|")
    d.chosen = nil
    s.take(was)
    // The history in the main window stays as it is while its owner is in another app.
    func away(_ open: Bool) -> String { (w.reading, s.picked, s.fixing) = ({ open }, "a", "a"); w.draw(Machine()); return "\(s.picked ?? "none") \(s.fixing ?? "none")" }
    print("away", away(true), away(false), separator: "|")
    // Every change is where it was heard, in words that are there.
    let n = d.flow!.heard.count
    print("places", d.marks.allSatisfy { m in m.places.allSatisfy { $0.from <= $0.to && $0.to <= n } }, d.time(n) >= d.time(0), separator: "|")
}

/// Taking a dictation out of the history and putting it back, with the real buttons and a history file of its own.
func undo(_ file: String) {
    let config = try! JSONDecoder().decode(Config.self, from: Data("""
    {"keys": [], "shown": "fn", "lm": "/usr/bin/true", "status": "\(file).status", "history": "\(file)", "types": false, "dock": false}
    """.utf8))
    let d = Dictation(config)
    d.windows.unseen = true
    func ids() -> String { d.history.rows.map(\.id).joined(separator: ",") }
    for (i, id) in ["old", "middle", "new"].enumerated() { d.history.put(Entry(id: id, at: Double(i), text: id, to: "Typed")) }
    d.s.take(d.history.rows)
    d.s.picked = "middle"
    d.pressed(.delete(d.history.rows[1]))
    print(ids(), d.s.picked ?? "none", d.s.removed?.id ?? "none", separator: "|")
    d.pressed(.undelete)
    print(ids(), d.s.picked ?? "none", d.s.removed?.id ?? "none", History(URL(fileURLWithPath: file)).rows.count, separator: "|")
    print([(63, ""), (61, ""), (58, "")].map { c, _ in Preferences.name(NSEvent.keyEvent(with: .flagsChanged, location: .zero, modifierFlags: [], timestamp: 0, windowNumber: 0, context: nil, characters: "", charactersIgnoringModifiers: "", isARepeat: false, keyCode: UInt16(c))!) ?? "no" }
        + [(97, "", []), (49, " ", [NSEvent.ModifierFlags.control, .option]), (2, "d", []), (2, "d", [.option, .control])].map { c, t, m in
            Preferences.name(NSEvent.keyEvent(with: .keyDown, location: .zero, modifierFlags: NSEvent.ModifierFlags(m), timestamp: 0, windowNumber: 0, context: nil, characters: t, charactersIgnoringModifiers: t, isARepeat: false, keyCode: UInt16(c))!) ?? "no" })
}

/// The panel's width every 8 ms while a recording ends and its words arrive, to see that it eases from one size to the next.
func morph() {
    _ = NSApplication.shared
    let w = Windows()
    w.solid = 0.01                          // on the screen, but not to be seen
    func settle(_ t: Double) { RunLoop.main.run(until: Date().addingTimeInterval(t)) }
    var m = Machine()
    let said = Entry(id: "a", text: "Can you add a snooze to the timers?", to: "Typed in Ghostty", seconds: 4)
    _ = m.on(.start(0))
    _ = m.on(.voice)
    w.draw(m)
    settle(0.6)
    _ = m.on(.stop)
    _ = m.on(.heard(said, m.job))
    w.draw(m)
    var widths: [Int] = []
    for _ in 0..<60 { settle(0.008); widths.append(Int(w.small.frame.width)) }
    print(widths.map(String.init).joined(separator: " "))
}

/// What Settings finds, counts and lights, and what a search in the history picks, on made-up dictations.
func settings() {
    for q in ["theme", "size", "update", "path", "model warm", "key", "giraffe"] { print(q, Preferences.find(q).map(\.title).joined(separator: ","), separator: "|") }
    let nine = Calendar.current.date(bySettingHour: 9, minute: 0, second: 0, of: Date())!.timeIntervalSince1970
    let rows = [0.0, 10, 50, 75, 600].map { Entry(text: "x", to: "", seconds: 30).at(nine + $0 * 60) }
    func count(_ warm: String, _ day: (Int, Int)?) -> Int { Preferences.ready(rows, warm: Preferences.seconds(warm), day: day).filter(\.ready).count }
    print("ready", count("30m", nil), count("1h", nil), count("10m", (9, 11)), separator: "|")
    let (on, more) = KeyboardPreview.lit(["fn", "ctrl+option+d", "f5", "off"])
    print("lit", on.sorted().joined(separator: ","), more.joined(separator: ","), separator: "|")
    let bars = WaveView.heights([60.0, 3, 900].map { Entry(text: "x", to: "", seconds: $0) })
    print("wave", bars.count, bars.suffix(4).map { String(format: "%.2f", $0) }.joined(separator: ","), separator: "|")
    let s = Showing()
    s.take(["the tabs", "a timer", "the list"].enumerated().map { Entry(id: "\($0)", text: $1, to: "") })
    s.picked = "1"
    s.search = "the"; let first = s.picked ?? "none"
    s.search = "the l"; let next = s.picked ?? "none"
    s.search = ""; let back = s.picked ?? "none"
    s.search = "the"; s.move(1); s.search = ""
    print("search", first, next, back, s.picked ?? "none", separator: "|")
    print("mark", String(marked(near: String(repeating: "word ", count: 30) + "then a Giraffe walked by", "giraffe").characters.prefix(24)), separator: "|")
}

private extension Entry { func at(_ t: Double) -> Entry { var e = self; e.at = t; return e } }
