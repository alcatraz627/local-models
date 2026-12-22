// Talk anywhere on the Mac and the words are typed where the cursor is.
//
// It waits for one key, or for any of several. Hold the key and talk, then let go; or tap it, talk,
// and tap again. The recording goes to `lm hear` on this Mac and the text comes back to the app in
// front. Words that open with "Frontdesk," become drafts there and are not typed. Escape drops a
// recording. floater.swift draws the panel; lib/dictate.py builds, installs and stops this program.
//
// macOS permissions: the microphone, always. Accessibility, to type the words and to watch a
// modifier pressed alone. Without Accessibility a key combination still works and the words are
// left on the clipboard.
//
//   gcc-lm-dictate CONFIG.json            run
//   gcc-lm-dictate --replay "EVENT ..."   the key rules over written-down events, for tests
//   gcc-lm-dictate --picture FILE STATE [--light]   draw one state of the panel to a PNG, unseen

import AppKit
import AVFoundation
import Carbon.HIToolbox

// MARK: - When to record

enum Step: String { case start, stop, drop }

/// Turns key presses into recordings. Letting go within `tap` seconds keeps it listening until the
/// next press; holding longer makes letting go the end.
struct Talk {
    static let tap = 0.35
    var bare: Bool
    private(set) var since: Double?
    private var latched = false
    init(bare: Bool) { self.bare = bare }

    mutating func down(_ t: Double) -> Step? {
        if since == nil { since = t; latched = false; return .start }
        guard latched else { return nil }       // a held key repeats
        return end(.stop)
    }

    mutating func up(_ t: Double) -> Step? {
        guard let s = since, !latched else { return nil }
        if t - s < Self.tap { latched = true; return nil }
        return end(.stop)
    }

    /// Another key went down. While a lone modifier is held, that means it is being used to type.
    mutating func other() -> Step? {
        guard bare, since != nil, !latched else { return nil }
        return end(.drop)
    }

    mutating func escape() -> Step? { since == nil ? nil : end(.drop) }
    mutating func tooLong() -> Step? { since == nil ? nil : end(.stop) }

    private mutating func end(_ s: Step) -> Step { since = nil; latched = false; return s }
}

/// Events as "d0.0" (key down at that second), "u0.5" (key up), "o0.2" (another key), "e1" (escape).
func replay(_ script: String, bare: Bool) {
    var talk = Talk(bare: bare)
    var out: [String] = []
    for word in script.split(separator: " ") {
        let t = Double(word.dropFirst()) ?? 0
        let step: Step?
        switch word.first {
        case "d": step = talk.down(t)
        case "u": step = talk.up(t)
        case "o": step = talk.other()
        default: step = talk.escape()
        }
        if let s = step { out.append(s.rawValue) }
    }
    print(out.joined(separator: " "))
}

// MARK: - The program

struct Key: Decodable { var name: String, code: Int, mods: [String], bare: Bool }

struct Config: Decodable {
    var keys: [Key], shown: String
    var lm: String, status: String, history: String
}

/// One system-wide key through Carbon, which needs no permission.
final class Hotkey {
    private var ref: EventHotKeyRef?
    private let id: UInt32
    private static var actions: [UInt32: (Bool) -> Void] = [:]
    private static var installed = false

    init(id: UInt32, _ action: @escaping (Bool) -> Void) {
        self.id = id
        Self.actions[id] = action
        guard !Self.installed else { return }
        Self.installed = true
        var kinds = [EventTypeSpec(eventClass: OSType(kEventClassKeyboard), eventKind: UInt32(kEventHotKeyPressed)),
                     EventTypeSpec(eventClass: OSType(kEventClassKeyboard), eventKind: UInt32(kEventHotKeyReleased))]
        InstallEventHandler(GetApplicationEventTarget(), { _, event, _ in
            var key = EventHotKeyID()
            GetEventParameter(event, EventParamName(kEventParamDirectObject), EventParamType(typeEventHotKeyID), nil,
                              MemoryLayout<EventHotKeyID>.size, nil, &key)
            Hotkey.actions[key.id]?(GetEventKind(event) == UInt32(kEventHotKeyPressed))
            return noErr
        }, 2, &kinds, nil, nil)
    }

    @discardableResult
    func on(code: Int, mods: [String] = []) -> Bool {
        guard ref == nil else { return true }
        let bits = ["ctrl": controlKey, "option": optionKey, "shift": shiftKey, "cmd": cmdKey]
        let m = mods.reduce(0) { $0 | (bits[$1] ?? 0) }
        return RegisterEventHotKey(UInt32(code), UInt32(m), EventHotKeyID(signature: 0x4C4D4454, id: id),
                                   GetApplicationEventTarget(), 0, &ref) == noErr
    }

    func off() { if let r = ref { UnregisterEventHotKey(r) }; ref = nil }
}

/// What a recording turned into.
enum Heard {
    case words(Entry), doubt(Entry), drafts(Entry)
    case nothing(String, String)            // what went wrong and what clears it; the words, if any, are on the clipboard
}

final class Dictation: NSObject, NSApplicationDelegate {
    static let longest = 300.0
    let config: Config
    let floater = Floater()
    let history: History
    var talk = Talk(bare: true)
    var held: Int?                          // the key that started this recording
    var recorder: AVAudioRecorder?
    var file: URL?
    var meter: Timer?
    var hotkeys: [Hotkey] = [], escape: Hotkey?
    var registered = true
    var watching = false
    var writing = false
    var warming: Process?
    var sound: NSSound?

    init(_ c: Config) {
        config = c
        history = History(URL(fileURLWithPath: c.history))
        super.init()
        floater.s.keys = c.shown
        floater.s.rows = history.rows
        floater.s.press = { [weak self] what, entry in self?.pressed(what, entry) }
    }

    var now: Double { ProcessInfo.processInfo.systemUptime }
    var bare: [Key] { config.keys.filter(\.bare) }

    func applicationDidFinishLaunching(_ n: Notification) {
        escape = Hotkey(id: 1) { [weak self] down in if down { self?.act(self?.talk.escape()) } }
        AVCaptureDevice.requestAccess(for: .audio) { _ in DispatchQueue.main.async { self.report() } }
        // Asks once; macOS shows its own window with a button to the right settings page.
        let trusted = AXIsProcessTrustedWithOptions([kAXTrustedCheckOptionPrompt.takeUnretainedValue() as String: true] as CFDictionary)
        if !bare.isEmpty && trusted { watch() }
        for (i, k) in config.keys.enumerated() where !k.bare {
            let key = Hotkey(id: UInt32(i + 2)) { [weak self] down in self?.key(k, down) }
            registered = key.on(code: k.code, mods: k.mods) && registered
            hotkeys.append(key)
        }
        report()
        // Permissions are given while this runs, so look again until they are there.
        Timer.scheduledTimer(withTimeInterval: 3, repeats: true) { [weak self] _ in
            guard let self else { return }
            if !self.bare.isEmpty && !self.watching && AXIsProcessTrusted() { self.watch() }
            self.report()
        }
    }

    /// A lone modifier is not a hotkey to macOS, so watch for it. This only looks; keys go on as usual.
    func watch() {
        watching = true
        let masks: [Int: NSEvent.ModifierFlags] = [54: .command, 55: .command, 58: .option, 61: .option, 59: .control,
                                                   62: .control, 56: .shift, 60: .shift, 63: .function]
        // The flag for a side, so holding left ⌥ does not hide the release of right ⌥.
        let sides: [Int: UInt] = [59: 0x1, 56: 0x2, 60: 0x4, 55: 0x8, 54: 0x10, 58: 0x20, 61: 0x40, 62: 0x2000]
        NSEvent.addGlobalMonitorForEvents(matching: [.flagsChanged, .keyDown]) { [weak self] e in
            guard let self else { return }
            guard e.type == .flagsChanged, let k = self.bare.first(where: { $0.code == Int(e.keyCode) }) else {
                return self.act(self.talk.other())
            }
            let down = sides[k.code].map { e.modifierFlags.rawValue & $0 != 0 } ?? e.modifierFlags.contains(masks[k.code] ?? [])
            self.key(k, down)
        }
    }

    func key(_ k: Key, _ down: Bool) {
        if writing { return }
        if talk.since == nil { (talk.bare, held) = (k.bare, k.code) }
        guard held == k.code else { return }          // a second key does nothing while the first one records
        act(down ? talk.down(now) : talk.up(now))
    }

    func act(_ step: Step?) {
        switch step {
        case .start: start()
        case .stop: finish()
        case .drop: stopRecorder(); cleanUp(); floater.s.open ? floater.show { $0.stage = .idle } : floater.dismiss()
        case nil: break
        }
    }

    func problem(_ what: String, _ fix: String = "") { floater.show { $0.stage = .problem(what, fix) } }

    func start() {
        guard AVCaptureDevice.authorizationStatus(for: .audio) == .authorized else {
            _ = talk.escape()
            return floater.show { $0.stage = .refused }
        }
        let url = FileManager.default.temporaryDirectory.appendingPathComponent("dictation-\(UUID().uuidString.prefix(8)).wav")
        let shape: [String: Any] = [AVFormatIDKey: kAudioFormatLinearPCM, AVSampleRateKey: 16000, AVNumberOfChannelsKey: 1,
                                    AVLinearPCMBitDepthKey: 16, AVLinearPCMIsFloatKey: false]
        guard let r = try? AVAudioRecorder(url: url, settings: shape), r.record() else {
            _ = talk.escape()
            return problem("Microphone unavailable", "Choose another in System Settings, Sound, Input")
        }
        r.isMeteringEnabled = true
        (recorder, file) = (r, url)
        escape?.on(code: kVK_Escape)
        // The speech model loads while the words are being said, and stays for as long as the owner set.
        warming = launch(["warm", "on", "hear", "--json"])
        floater.show { ($0.stage, $0.level, $0.seconds) = (.listening, 0, 0) }
        meter = Timer.scheduledTimer(withTimeInterval: 0.06, repeats: true) { [weak self] _ in
            guard let self, let r = self.recorder else { return }
            r.updateMeters()
            self.floater.s.level = max(0, min(1, (r.averagePower(forChannel: 0) + 50) / 40))
            if self.floater.s.seconds != Int(r.currentTime) { self.floater.s.seconds = Int(r.currentTime) }
            if r.currentTime > Self.longest { self.act(self.talk.tooLong()) }
        }
    }

    func stopRecorder() {
        meter?.invalidate()
        recorder?.stop()
        recorder = nil
        escape?.off()
    }

    func cleanUp() {
        if let f = file { try? FileManager.default.removeItem(at: f) }
        file = nil
    }

    func finish() {
        let mic = AVCaptureDevice.default(for: .audio)?.localizedName ?? "microphone"
        let long = recorder?.currentTime ?? 0
        stopRecorder()
        guard let f = file else { return floater.dismiss() }
        writing = true
        floater.show { $0.stage = .writing }
        DispatchQueue.global(qos: .userInitiated).async {
            self.warming?.waitUntilExit()              // asking while it loads would load a second copy
            let got = self.read(["hear", "desk", f.path, "--if-called", "--json", "--source", "dictation, \(mic)"], seconds: long)
            DispatchQueue.main.async {
                self.writing = false
                self.cleanUp()
                self.take(got)
            }
        }
    }

    func take(_ got: Heard) {
        switch got {
        case .words(let e): let e = typed(e); keep(e, .done(e))
        case .drafts(let e): keep(e, .done(e))
        case .doubt(var e): e.to = "Not typed"; keep(e, .doubt(e))
        case .nothing(let what, let fix): problem(what, fix)
        }
    }

    func keep(_ e: Entry, _ stage: Stage? = nil) {
        history.put(e)
        floater.show { s in
            s.rows = history.rows
            if let stage { s.stage = stage }
        }
    }

    /// What a button on the panel does.
    func pressed(_ what: Press, _ e: Entry) {
        switch what {
        case .copy:
            copy(e.text)
            floater.s.copied = e.id
            DispatchQueue.main.asyncAfter(deadline: .now() + 1.5) { if self.floater.s.copied == e.id { self.floater.s.copied = nil } }
        case .insert:
            floater.yield()
            let done = typed(e)
            keep(done, floater.s.stage == .doubt(e) ? .done(done) : nil)
        case .play:
            sound?.stop()
            sound = e.audio.flatMap { NSSound(contentsOfFile: $0, byReference: true) }
            if sound?.play() != true { problem("Recording not found") }
        case .delete where floater.s.removing != e.id:
            floater.s.removing = e.id
            DispatchQueue.main.asyncAfter(deadline: .now() + 3) { if self.floater.s.removing == e.id { self.floater.s.removing = nil } }
        case .delete:
            history.remove(e)
            floater.show { ($0.rows, $0.removing) = (history.rows, nil) }
        case .settings:
            NSWorkspace.shared.open(URL(string: "x-apple.systempreferences:com.apple.preference.security?Privacy_Microphone")!)
        case .desk:
            floater.show { $0.busy = e.id }
            DispatchQueue.global(qos: .userInitiated).async {
                let got = self.read(["hear", "desk", "--text", e.text, "--json"], seconds: e.seconds)
                DispatchQueue.main.async {
                    let shown = self.floater.s.stage == .done(e) || self.floater.s.stage == .doubt(e)
                    self.floater.show { $0.busy = nil }
                    guard case .drafts(let d) = got else {
                        if case .nothing(let what, let fix) = got { self.problem(what, fix) }
                        return
                    }
                    var done = e
                    (done.to, done.app) = (d.to, nil)
                    self.keep(done, shown ? .done(done) : nil)
                }
            }
        }
    }

    // MARK: Running lm

    func launch(_ args: [String], into pipe: Pipe? = nil) -> Process? {
        let p = Process()
        p.executableURL = URL(fileURLWithPath: config.lm)
        p.arguments = args
        var env = ProcessInfo.processInfo.environment
        env["PATH"] = "/opt/homebrew/bin:/usr/local/bin:\(NSHomeDirectory())/.local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
        p.environment = env
        p.standardOutput = pipe ?? FileHandle.nullDevice as Any
        p.standardError = FileHandle.nullDevice
        p.standardInput = FileHandle.nullDevice
        return (try? p.run()) == nil ? nil : p
    }

    /// The answer from `lm hear`, which also keeps the audio and logs the run.
    func read(_ args: [String], seconds: Double) -> Heard {
        let pipe = Pipe()
        guard let p = launch(args, into: pipe) else { return .nothing("lm not found", "Run lm hear key restart") }
        let data = pipe.fileHandleForReading.readDataToEndOfFile()
        p.waitUntilExit()
        guard let reply = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any] else {
            return .nothing("No answer from lm hear", "Run lm doctor")
        }
        return Self.sort(reply, seconds: seconds)
    }

    static func sort(_ reply: [String: Any], seconds: Double) -> Heard {
        let text = (reply["text"] as? String ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        var e = Entry(text: text, to: "", seconds: seconds, language: reply["language"] as? String)
        if let folder = reply["artifact"] as? String { e.audio = folder + "/audio.wav" }
        guard reply["ok"] as? Bool == true else {
            if text.isEmpty { return reply["error"] as? String == "no_speech" ? .nothing("Nothing heard", "") : .nothing("Could not read that", "Run lm doctor") }
            NSPasteboard.general.clearContents()       // the desk could not take it, so the words are not lost
            NSPasteboard.general.setString(text, forType: .string)
            return .nothing("Frontdesk did not answer", "The words are on the clipboard")
        }
        if let cards = reply["cards"] as? [[String: Any]] {
            let numbers = cards.compactMap { $0["card"] as? String }
            e.to = cards.count == 1 ? "Draft \(numbers.first ?? "") · \(cards[0]["place"] as? String ?? "unsorted")"
                : "\(cards.count) drafts · " + numbers.joined(separator: ", ")
            return .drafts(e)
        }
        return reply["unexpected"] as? Bool == true ? .doubt(e) : .words(e)
    }

    // MARK: Putting words somewhere

    func copy(_ text: String) {
        NSPasteboard.general.clearContents()
        NSPasteboard.general.setString(text, forType: .string)
    }

    /// Type the words at the cursor, and note where that was.
    func typed(_ e: Entry) -> Entry {
        var e = e
        let front = NSWorkspace.shared.frontmostApplication, text = e.text
        guard AXIsProcessTrusted() else { copy(text); e.to = "On the clipboard"; return e }
        let source = CGEventSource(stateID: .privateState)
        let units = Array(text.utf16)
        var at = 0
        // macOS carries at most 20 UTF-16 units in one key event. Never split a pair that makes one character.
        while at < units.count {
            var end = min(at + 20, units.count)
            if end < units.count && UTF16.isLeadSurrogate(units[end - 1]) { end -= 1 }
            let piece = Array(units[at..<end])
            for down in [true, false] {
                let e = CGEvent(keyboardEventSource: source, virtualKey: 0, keyDown: down)
                e?.flags = []
                e?.keyboardSetUnicodeString(stringLength: piece.count, unicodeString: piece)
                e?.post(tap: .cghidEventTap)
            }
            usleep(4000)
            at = end
        }
        (e.to, e.app) = ("Typed in \(front?.localizedName ?? "the app in front")", front?.bundleIdentifier)
        return e
    }

    /// What `lm hear key` shows: written to a file because this program has no window to ask.
    func report() {
        let mic: String
        switch AVCaptureDevice.authorizationStatus(for: .audio) {
        case .authorized: mic = "allowed"
        case .notDetermined: mic = "not asked yet"
        default: mic = "refused"
        }
        let row: [String: Any] = ["pid": ProcessInfo.processInfo.processIdentifier, "key": config.shown, "microphone": mic,
                                  "accessibility": AXIsProcessTrusted(), "ready": registered && (bare.isEmpty || watching)]
        if let d = try? JSONSerialization.data(withJSONObject: row, options: [.sortedKeys]) {
            try? d.write(to: URL(fileURLWithPath: config.status), options: .atomic)
        }
    }
}

@main
enum Program {
    static func main() {
        let args = Array(CommandLine.arguments.dropFirst())
        if args.first == "--replay" {
            replay(args.count > 1 ? args[1] : "", bare: args.contains("--bare"))
        } else if args.first == "--picture", args.count > 2 {
            picture(args[1], args[2], light: args.contains("--light"))
        } else if let path = args.first, let data = FileManager.default.contents(atPath: path),
                  let config = try? JSONDecoder().decode(Config.self, from: data) {
            let app = NSApplication.shared
            app.setActivationPolicy(.accessory)
            let dictation = Dictation(config)
            app.delegate = dictation
            app.run()
        } else {
            FileHandle.standardError.write(Data("gcc-lm-dictate: needs its config file; run it through lm hear key\n".utf8))
            exit(2)
        }
    }
}
