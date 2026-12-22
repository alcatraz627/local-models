// The Settings window. The values live in `lm settings`, where the terminal changes the same ones; this reads and sets them
// through `lm` and keeps no copy. Text size and appearance belong to this app alone.

import AppKit
import AVFoundation
import Combine
import SwiftUI

final class Preferences: ObservableObject {
    enum Page: String, CaseIterable, Identifiable {
        case general, names, speech, keys, about
        var id: Self { self }
        var title: String { self == .names ? "Names" : self == .speech ? "Speech" : self == .keys ? "Keyboard" : self == .about ? "About" : "General" }
        var row: SettingsKit.Page { .init(rawValue, title, symbol, tint) }
        var symbol: String { ["general": "gearshape.fill", "names": "character.book.closed.fill", "speech": "waveform", "keys": "keyboard.fill", "about": "info"][rawValue]! }
        var tint: Color { [.general: .gray, .names: .green, .speech: .orange, .keys: .indigo, .about: .blue][self]! }
    }
    @Published var page = Page.general { didSet { UserDefaults.standard.set(page.rawValue, forKey: "settingsPage") } }
    @Published private(set) var values: [String: String] = [:]
    @Published private(set) var known: [String] = []        // names looked up from the projects and agents
    @Published private(set) var saving: String?
    @Published private(set) var trouble: String?
    @Published var catching = false                         // waiting for the owner to press the new key
    @Published var size = Look.size
    @Published private(set) var look = UserDefaults.standard.string(forKey: "appearance") ?? "system"
    @Published var search = "" { didSet { chosen = 0 } }
    @Published var searching = 0                            // goes up to put the cursor in the search box
    var typingSearch = false
    @Published var chosen = 0                               // which match is selected
    @Published var flash: String?                           // the setting a search just opened, marked for a moment
    @Published private(set) var recent: [Entry] = []        // the history while this window is open, for the pictures of it
    @Published private(set) var talking = false             // the microphone is on
    @Published private(set) var stale = false               // the app's source is newer than the app
    private var watch: [AnyCancellable] = []
    @Published private(set) var mic = ""
    @Published private(set) var micAllowed = true
    @Published private(set) var typingAllowed = true
    private let run: ([String], @escaping (Data) -> Void) -> Void

    init(run: @escaping ([String], @escaping (Data) -> Void) -> Void) {
        self.run = run
        page = UserDefaults.standard.string(forKey: "settingsPage").flatMap(Page.init) ?? .general
    }

    var names: [String] { split("hear.names") }
    var languages: [String] { split("hear.languages") }
    func split(_ key: String) -> [String] { (values[key] ?? "").split(separator: ",").map { $0.trimmingCharacters(in: .whitespaces) }.filter { !$0.isEmpty } }

    func load() {
        allowed()
        run(["settings", "list", "--json"]) { [weak self] data in
            guard let rows = (try? JSONSerialization.jsonObject(with: data)) as? [[String: Any]] else { self?.trouble = "lm settings did not answer"; return }
            self?.values = Dictionary(rows.compactMap { r in (r["key"] as? String).flatMap { k in k.hasPrefix("hear.") ? (k, r["value"] as? String ?? "") : nil } }, uniquingKeysWith: { a, _ in a })
        }
        run(["hear", "key", "--json"]) { [weak self] data in
            self?.stale = ((try? JSONSerialization.jsonObject(with: data)) as? [String: Any])?["stale"] as? Bool ?? false
        }
        run(["hear", "names", "--json"]) { [weak self] data in
            self?.known = ((try? JSONSerialization.jsonObject(with: data)) as? [String: Any])?["looked_up"] as? [String] ?? []
        }
    }

    /// Follow the history and the microphone, only while the window is open.
    func follow(_ s: Showing?) {
        watch = []
        guard let s else { return }
        s.$rows.sink { [weak self] in self?.recent = $0 }.store(in: &watch)
        s.$m.map(\.phase.capturing).removeDuplicates().sink { [weak self] in self?.talking = $0 }.store(in: &watch)
    }

    var keys: [String] { split("hear.key") }
    /// One more key that starts dictation, or one fewer. The last one stays; `lm hear key off` turns it all off.
    func add(key: String) { if !keys.contains(key) { set("hear.key", (keys.filter { $0 != "off" } + [key]).joined(separator: ", ")) } }
    func drop(key: String) { if keys.count > 1 { set("hear.key", keys.filter { $0 != key }.joined(separator: ", ")) } }

    /// Build the app again from its source, which restarts it; this window opens again by itself.
    func rebuild() {
        leaving()
        saving = "app"
        run(["hear", "key", "restart"]) { [weak self] said in       // comes back only when nothing was restarted
            self?.saving = nil
            self?.trouble = String(decoding: said, as: UTF8.self).split(separator: "\n").first.map(String.init) ?? "Not built"
        }
    }

    /// Everything that can be found: what it is called, its page, and other words for it.
    static let index: [(title: String, page: Page, also: String)] = [
        ("Hold to talk", .general, "key keys shortcut hotkey fn option change dictation start"), ("When the words are ready", .general, "type paste wait after"),
        ("Tidy what I say", .general, "edits edit correct corrections change mind filler um clean"), ("Show in the Dock", .general, "icon app switcher"),
        ("Theme", .general, "appearance dark light look"), ("Text size", .general, "bigger smaller zoom font"),
        ("Microphone", .general, "sound input permission allow mic"), ("Typing for you", .general, "accessibility permission allow"),
        ("Your names", .names, "spell spelling words vocabulary add"), ("Names from projects and agents", .names, "spell looked up frontdesk"),
        ("Languages you speak", .speech, "english hindi other"), ("Stays ready for", .speech, "model warm memory loaded minutes"), ("Ready all day", .speech, "model warm hours auto"),
        ("Keys in the history", .keys, "shortcuts keyboard list"), ("Keys while talking", .keys, "esc stop shortcuts keyboard"),
        ("What’s new", .about, "release notes changelog version update"), ("Files on this Mac", .about, "path folder history recordings places"), ("What it costs", .about, "cpu memory performance")]
    /// Every word has to match. A title that begins with the search comes first.
    static func find(_ search: String) -> [(title: String, page: Page, also: String)] {
        let words = search.lowercased().split(separator: " ")
        guard !words.isEmpty else { return [] }
        let hits = index.filter { r in let all = "\(r.title) \(r.also) \(r.page.title)".lowercased(); return words.allSatisfy { all.contains($0) } }
        func rank(_ t: String) -> Int { let t = t.lowercased(); return t.hasPrefix(search.lowercased()) ? 0 : words.allSatisfy { t.contains($0) } ? 1 : 2 }
        return hits.enumerated().sorted { (rank($0.element.title), $0.offset) < (rank($1.element.title), $1.offset) }.map(\.element)
    }
    var matches: [(title: String, page: Page, also: String)] { Self.find(search) }
    func step(_ by: Int) { let n = matches.count; if n > 0 { chosen = (chosen + by + n) % n } }
    func open(_ i: Int) {
        guard matches.indices.contains(i) else { return }
        (chosen, page, flash) = (i, matches[i].page, matches[i].title)
        let mark = flash
        DispatchQueue.main.asyncAfter(deadline: .now() + 1.8) { if self.flash == mark { self.flash = nil } }
    }

    /// How many of these dictations found the speech model already loaded, had these settings been in force.
    static func ready(_ rows: [Entry], warm: Double, day: (Int, Int)?) -> [(at: Double, ready: Bool)] {
        var last = -Double.infinity
        return rows.sorted { $0.at < $1.at }.map { e in
            let hour = Calendar.current.component(.hour, from: Date(timeIntervalSince1970: e.at))
            defer { last = e.at }
            return (e.at, e.at - last <= warm || day.map { hour >= $0.0 && hour < $0.1 } == true)
        }
    }
    static func seconds(_ s: String) -> Double { (Double(s.dropLast()) ?? 30) * (s.hasSuffix("h") ? 3600 : 60) }

    func allowed() {
        mic = AVCaptureDevice.default(for: .audio)?.localizedName ?? "None"
        micAllowed = AVCaptureDevice.authorizationStatus(for: .audio) == .authorized
        typingAllowed = AXIsProcessTrusted()
    }

    /// Shown at once, then read back, so what is on screen is what was really saved.
    func set(_ key: String, _ value: String) {
        guard values[key] != value else { return }
        (values[key], saving, trouble) = (value, key, nil)
        if ["hear.key", "hear.after", "hear.dock"].contains(key) { leaving() }
        run(value.isEmpty ? ["settings", "reset", key] : ["settings", "set", key, value]) { [weak self] said in
            guard let self else { return }
            self.run(["settings", "get", key]) { now in
                let kept = String(decoding: now, as: UTF8.self).trimmingCharacters(in: .whitespacesAndNewlines)
                if kept != value { self.trouble = String(decoding: said, as: UTF8.self).split(separator: "\n").first.map(String.init) ?? "Not saved" }
                (self.values[key], self.saving) = (kept, nil)
            }
        }
    }

    /// A change is about to restart the program. Leave a note of when, and where the window is.
    private func leaving() {
        UserDefaults.standard.set(Date().timeIntervalSince1970, forKey: "settingsOpen")
        if let top = place() { UserDefaults.standard.set([top.x, top.y], forKey: "settingsAt") }
    }
    var place: () -> NSPoint? = { nil }

    /// Whether Settings was on the screen when a change restarted the program a moment ago.
    func wasOpen() -> Bool {
        let at = UserDefaults.standard.double(forKey: "settingsOpen")
        UserDefaults.standard.removeObject(forKey: "settingsOpen")
        return Date().timeIntervalSince1970 - at < 30
    }

    func style(_ new: String) {
        look = new
        UserDefaults.standard.set(new, forKey: "appearance")
        restyle()
    }
    func restyle() { NSApp.appearance = look == "system" ? nil : NSAppearance(named: look == "dark" ? .darkAqua : .aqua) }

    /// Made-up values for pictures.
    func made(_ p: Page) {
        values = ["hear.key": "fn, right-option", "hear.after": "type", "hear.tidy": "true", "hear.dock": "true", "hear.names": "Frontdesk, csync, Switchboard, Ollama", "hear.languages": "English, Hindi",
                  "hear.keep_warm": "30m", "hear.auto": "false", "hear.auto_from": "09:00", "hear.auto_until": "19:00"]
        (known, mic, page) = (["phone-app", "sys-monitor", "robo-opus"], "MacBook Pro Microphone", p)
        (micAllowed, typingAllowed) = (true, false)
        // A made-up week: mornings and afternoons, some of them close together.
        let day = Calendar.current.startOfDay(for: Date()).timeIntervalSince1970
        let hours: [Double] = [9.2, 9.4, 10.1, 11.6, 11.8, 12.0, 14.3, 15.9, 16.1, 16.2, 18.7, 21.4]
        for d in 0..<7 {
            for (i, h) in hours.enumerated() where (i + d) % 4 != 0 {
                let at: Double = day - Double(d) * 86400 + (h + Double(d) * 0.11) * 3600
                recent.append(Entry(id: "\(d)-\(i)", at: at, text: "Words", to: "Typed in Ghostty", seconds: Double(4 + (i * 7 + d * 5) % 38)))
            }
        }
        recent.sort { $0.at > $1.at }
    }

    /// The name `lm hear key` uses for a pressed key, or nil for one that cannot start dictation.
    static func name(_ e: NSEvent) -> String? {
        let alone = [54: "right-cmd", 61: "right-option", 62: "right-ctrl", 60: "right-shift", 63: "fn"]
        if e.type == .flagsChanged { return alone[Int(e.keyCode)] }
        let f = [122: "f1", 120: "f2", 99: "f3", 118: "f4", 96: "f5", 97: "f6", 98: "f7", 100: "f8", 101: "f9", 109: "f10", 103: "f11", 111: "f12", 49: "space"]
        guard let key = f[Int(e.keyCode)] ?? e.charactersIgnoringModifiers?.lowercased(), !key.isEmpty else { return nil }
        let held = [(NSEvent.ModifierFlags.control, "ctrl"), (.option, "option"), (.shift, "shift"), (.command, "cmd")].filter { e.modifierFlags.contains($0.0) }.map(\.1)
        guard !held.isEmpty || key.hasPrefix("f") && key.count > 1 else { return nil }
        return (held + [key]).joined(separator: "+")
    }

    static func shown(_ key: String) -> String {
        let words = ["fn": "fn", "right-option": "right ⌥", "right-cmd": "right ⌘", "right-ctrl": "right ⌃", "right-shift": "right ⇧", "off": "None"]
        if let w = words[key] { return w }
        return key.split(separator: "+").map { ["ctrl": "⌃", "option": "⌥", "shift": "⇧", "cmd": "⌘", "space": "Space"][String($0)] ?? $0.uppercased() }.joined()
    }
}

@MainActor
final class PreferencesWindow: NSObject, NSWindowDelegate {
    private let p: Preferences, resized: () -> Void, closed: () -> Void
    private var window: NSWindow?, watch: Any?
    private weak var showing: Showing?
    private var other: NSRect?              // the dictation window, which this one keeps clear of

    init(_ p: Preferences, _ s: Showing, resized: @escaping () -> Void, closed: @escaping () -> Void) { (self.p, showing, self.resized, self.closed) = (p, s, resized, closed) }

    /// Open in the middle of the screen, or next to the dictation window when that would cover it.
    func show(beside other: NSRect? = nil) {
        p.load()
        p.follow(showing)
        p.place = { [weak self] in self?.window.flatMap { $0.isVisible ? NSPoint(x: $0.frame.minX, y: $0.frame.maxY) : nil } }
        self.other = other
        let back = UserDefaults.standard.array(forKey: "settingsAt") as? [Double]
        UserDefaults.standard.removeObject(forKey: "settingsAt")
        if window == nil {
            let w = NSWindow(contentRect: NSRect(origin: .zero, size: PreferencesView.size), styleMask: [.titled, .closable, .miniaturizable, .fullSizeContentView], backing: .buffered, defer: false)
            (w.title, w.titleVisibility, w.titlebarAppearsTransparent, w.isReleasedWhenClosed, w.delegate) = ("Dictation Settings", .hidden, true, false, self)
            w.isMovableByWindowBackground = true
            window = w
            fill()
        }
        if let w = window, !w.isVisible {
            // The screen under the pointer, since the main one may be asleep.
            let v = (NSScreen.screens.first { NSMouseInRect(NSEvent.mouseLocation, $0.frame, false) } ?? NSScreen.main)?.visibleFrame ?? .zero
            let middle = NSRect(origin: NSPoint(x: v.midX - w.frame.width / 2, y: v.midY - w.frame.height / 2), size: w.frame.size)
            if let back { w.setFrameTopLeftPoint(NSPoint(x: back[0], y: back[1])) } else { w.setFrameOrigin(clear(middle, on: v).origin) }
        }
        front()
        if watch == nil { watch = NSEvent.addLocalMonitorForEvents(matching: [.keyDown, .flagsChanged]) { [weak self] e in self?.key(e) == true ? nil : e } }
    }

    /// Come to the front. Just after a restart macOS may still be giving the front to another app, so ask again until it is ours.
    private func front(_ tries: Int = 8) {
        NSApp.activate(ignoringOtherApps: true)
        window?.makeKeyAndOrderFront(nil)
        guard tries > 0, window?.isVisible == true else { return }
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.15) { if !NSApp.isActive { self.front(tries - 1) } }
    }

    /// The same frame, moved sideways when it would lie under the dictation window.
    private func clear(_ at: NSRect, on v: NSRect) -> NSRect {
        guard let o = other, o.intersects(at) else { return at }
        let left = o.minX - at.width - 16
        return at.offsetBy(dx: (left >= v.minX ? left : min(o.maxX + 16, v.maxX - at.width)) - at.minX, dy: 0)
    }

    private func fill() {
        window?.contentView = NSHostingView(rootView: PreferencesView(p: p, resize: { [weak self] in self?.size($0) }))
    }

    private func size(_ to: Int) {
        guard Look.set(to), let w = window else { return }
        p.size = Look.size
        let top = NSPoint(x: w.frame.minX, y: w.frame.maxY)
        fill()
        w.setContentSize(PreferencesView.size)
        w.setFrameTopLeftPoint(top)
        if let v = w.screen?.visibleFrame { w.setFrameOrigin(clear(w.frame, on: v).origin) }
        resized()
    }

    /// A press goes to the key being chosen first, then to the search, then to the window.
    private func key(_ e: NSEvent) -> Bool {
        guard let w = window, e.window === w else { return false }
        if p.catching {
            if e.type == .keyDown && e.keyCode == 53 { p.catching = false; return true }
            guard let name = Preferences.name(e) else { return e.type == .keyDown }
            p.catching = false
            p.add(key: name)
            return true
        }
        guard e.type == .keyDown else { return false }
        let pages = Preferences.Page.allCases, at = pages.firstIndex(of: p.page) ?? 0
        func turn(_ by: Int) { p.page = pages[(at + by + pages.count) % pages.count] }
        let found = !p.matches.isEmpty, shift = e.modifierFlags.contains(.shift)
        switch Int(e.keyCode) {
        case 53:                                                // escape: the search, then the box being typed in, then the window
            if !p.search.isEmpty { p.search = "" } else if w.firstResponder is NSTextView { w.makeFirstResponder(nil) } else { w.performClose(nil) }
            return true
        case 125 where found: p.step(1); return true
        case 126 where found: p.step(-1); return true
        case 36 where found && !e.modifierFlags.contains(.command) && p.typingSearch: p.open(p.chosen); return true
        case 48 where e.modifierFlags.contains(.control): turn(shift ? -1 : 1); return true
        default: break
        }
        guard e.modifierFlags.contains(.command), let c = e.charactersIgnoringModifiers?.lowercased() else { return false }
        if let n = Int(c), n > 0, n <= pages.count { p.page = pages[n - 1]; return true }
        switch c {
        case "f", "k", "l": p.searching += 1
        case "g" where found: p.step(shift ? -1 : 1); p.open(p.chosen)
        case "[": turn(-1)
        case "]": turn(1)
        case "/", "?": p.page = .keys
        case "=", "+": size(Look.size + 1)
        case "-": size(Look.size - 1)
        case "0": size(Look.usual)
        default: return false
        }
        return true
    }

    func windowDidBecomeKey(_ n: Notification) { p.allowed() }          // back from System Settings, perhaps with a permission given
    func windowWillClose(_ n: Notification) {
        (p.catching, p.search) = (false, "")
        p.follow(nil)
        closed()
    }
}

