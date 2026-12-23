// Talk anywhere on the Mac and the words are typed where the cursor is.
//
// It waits for one key, or for any of several. Hold the key and talk, then let go; or tap it, talk,
// and tap again. The recording goes to `lm hear` on this Mac and the text comes back to the app in
// front. Words that open with "Frontdesk," become drafts there and are not typed. Its Dock icon
// opens and closes the panel.
//
// This file does the work: keys, microphone, `lm`, typing. machine.swift decides what happens next,
// floater.swift draws it, windows.swift puts it on the screen, and ../dictate.py builds, installs
// and stops the program.
//
// macOS permissions: the microphone, always. Accessibility, to type the words and to watch a
// modifier pressed alone. Without Accessibility a key combination still works and the words are
// left on the clipboard.
//
//   gcc-lm-dictate CONFIG.json            run
//   gcc-lm-dictate                        opened from Finder or the Dock: start the installed one
//   gcc-lm-dictate --replay "EVENTS"      the state machine over written-down events, for tests
//   gcc-lm-dictate --picture FILE STATE [--light]   draw one state to a PNG, unseen
//   gcc-lm-dictate --show STATE SECONDS [--dark]   the real window in one state, with made-up rows
//   gcc-lm-dictate --rehearse CONFIG [WAV SECONDS [voiced] [--live] [--edits] [--doubt] [--hurry] [--fix WORDS] [--field JSON] [--front APP] [--then ID] [--desk WORDS] [--remove]]   write that recording as if it had just been said, with no window
//   gcc-lm-dictate --grab STATE            how much of the floater can be dragged by, 0 to 1, and whether clicks still press
//   gcc-lm-dictate --cost ROWS             what one tick costs with that many dictations in the history, in milliseconds
//   gcc-lm-dictate --morph                 the panel's width over time as words arrive
//   gcc-lm-dictate --keys [small]          what typing, arrows, return and escape do while a correction is written
//   gcc-lm-dictate --undo FILE            remove a dictation and put it back, with FILE as the history
//   gcc-lm-dictate --field [PID]           what it can tell about the field with the cursor; a selection only by its length
//   gcc-lm-dictate --settings              what Settings and the searches work out, on made-up dictations
//   gcc-lm-dictate --studio                what the main window's keys and Test bench do, on made-up dictations
//   gcc-lm-dictate --icon FILE [--live]   the icon as a PNG

import AppKit
import AVFoundation
import Carbon.HIToolbox
import Combine

// MARK: - The program

struct Key: Decodable { var name: String, code: Int, mods: [String], bare: Bool }

struct Config: Decodable {
    var keys: [Key], shown: String
    var lm: String, status: String, history: String
    var types: Bool                         // type the words when they are ready, or wait to be told where they go
    var dock: Bool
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

/// What `lm hear` made of a recording.
enum Heard {
    case words(Entry), doubt(Entry), drafts(Entry)
    case stuck(Entry, String, String)       // the words are known but Frontdesk did not take them
    case silence                            // nobody spoke
    case lost(String, String)               // it could not say; what went wrong, and what may help
}

/// One recording, on disk from its first moment so that a crash or a restart cannot lose it.
struct Recording {
    var id: String, file: URL, mic: String
    var seconds = 0.0, voiced = false
    var worthKeeping: Bool { voiced || seconds >= Machine.worthKeeping }

    /// Whether somebody speaks in this file: a tenth of a second or more that is well above its quietest, which a tap of the key is not.
    static func voice(in file: URL) -> Bool {
        guard let sound = (try? Data(contentsOf: file)).map({ [UInt8]($0.dropFirst(4096)) }) else { return false }
        let piece = 1280                    // 40 ms
        let loud = stride(from: piece * 4, through: sound.count - piece, by: piece).map { at in       // the first moments of a recording read as silence
            10 * log10(max(stride(from: at, to: at + piece, by: 2).reduce(0.0) { sum, i in
                let v = Double(Int16(bitPattern: UInt16(sound[i]) | UInt16(sound[i + 1]) << 8)) / 32768
                return sum + v * v
            } / Double(piece / 2), 1e-10))
        }
        let least = max((loud.min() ?? 0) + 12, -48)
        var together = 0
        for l in loud {
            together = l > least ? together + 1 : 0
            if together == 3 { return true }
        }
        return false
    }
}

/// A recording whose words are being worked out, and the field they are fitted to.
struct Awaited {
    var job: Int, take: Recording, field: [String: String]
    var got: Heard?
    var before: Entry?                      // the same words, fitted to the app that was in front when they were said
}

final class Dictation: NSObject, NSApplicationDelegate, NSMenuDelegate, NSMenuItemValidation {
    static let longest = 300.0, undoable = 10.0, forgotten = 40.0       // seconds of one recording, to take back a removal, and of quiet before hands free ends
    static var patience = 90.0              // many times what a busy Mac has needed to write the words
    static let refitting = 15.0             // to fit words already heard to another app
    static var board = NSPasteboard.general
    /// The app that typed words would go to now, by its id; none when they cannot be typed.
    static var front: () -> String? = { AXIsProcessTrusted() ? NSWorkspace.shared.frontmostApplication?.bundleIdentifier : nil }
    static var bin: (URL) -> Void = { try? FileManager.default.trashItem(at: $0, resultingItemURL: nil) }
    static let shape = "lastShape"
    let config: Config
    let windows = Windows()
    let history: History
    var machine: Machine
    var held: Int?                          // the key that started this recording; none when a button did
    var recorder: AVAudioRecorder?
    var field: [String: String] = [:]       // where the cursor was when the key went down
    var take: Recording?                    // the recording being made, or the one to write next
    var awaited: [Awaited] = []             // in the order they were said
    let folder: URL                         // recordings whose words are still to come
    var ending: DispatchSourceSignal?
    var spoke = 0.0                         // when a voice was last heard in this recording
    var floor: Float = 0                    // the quietest this recording has been, in decibels
    var meter: Timer?
    var hotkeys: [Hotkey] = [], escape: Hotkey?
    var registered = true
    var watching = false
    var warming: Process?
    var follower: Process?                  // reads the recording while it is being made
    var previous: NSRunningApplication?     // the app the owner was in before this one
    var reopened = 0.0
    let born = ProcessInfo.processInfo.systemUptime
    lazy var live = MainActor.assumeIsolated { Icon.image(live: true) }     // the Dock icon while the microphone is on

    lazy var preferences = Preferences { [weak self] args, done in
        guard let self else { return }
        DispatchQueue.global(qos: .userInitiated).async {
            let data = self.answer(args, within: 120, errors: true)
            DispatchQueue.main.async { done(data ?? Data()) }
        }
    }
    lazy var settingsWindow = MainActor.assumeIsolated { PreferencesWindow(preferences, windows.s, resized: { [weak self] in self?.resized() }, closed: { [weak self] in self?.giveBack() }) }

    lazy var studio: Studio = {
        let d = Studio(windows.s)
        d.run = { [weak self] args, limit, done in
            guard let self else { return }
            DispatchQueue.global(qos: .userInitiated).async {
                let data = self.answer(args, within: limit)
                DispatchQueue.main.async { done(data ?? Data()) }
            }
        }
        return d
    }()
    lazy var studioWindow = MainActor.assumeIsolated { StudioWindow(studio, preferences, windows, left: { [weak self] in self?.leftStudio() }, closed: { [weak self] in self?.giveBack() }) }

    private var host: WidgetHost?, rowsChanged: AnyCancellable?

    var s: Showing { windows.s }
    var now: Double { ProcessInfo.processInfo.systemUptime }
    var bare: [Key] { config.keys.filter(\.bare) }

    init(_ c: Config) {
        config = c
        history = History(URL(fileURLWithPath: c.history))
        folder = history.file.deletingLastPathComponent().appendingPathComponent("unwritten")
        machine = Machine(last: UserDefaults.standard.string(forKey: Self.shape).flatMap(Shape.init) ?? .list)
        super.init()
        adopt()
        s.keys = c.shown
        s.take(history.rows)
        s.press = { [weak self] in self?.pressed($0) }
        s.player.ask = { [weak self] e, done in
            guard let self, let f = e.audio else { return done(nil) }
            DispatchQueue.global(qos: .utility).async {
                let got = (try? JSONSerialization.jsonObject(with: self.answer(["hear", "times", f, "--text", e.text, "--json"], within: 120) ?? Data())) as? [String: Any]
                DispatchQueue.main.async { done((got?["starts"] as? [NSNumber])?.map(\.doubleValue)) }
            }
        }
    }

    func applicationDidFinishLaunching(_ n: Notification) {
        menus()
        follow()
        host = MainActor.assumeIsolated { let h = WidgetHost(folder: "zdictator"); h.start(); return h }
        rowsChanged = s.$rows.debounce(for: .seconds(1), scheduler: DispatchQueue.main).sink { [weak self] _ in self?.tellWidget() }
        // launchd asks a program to end with this signal. Close the recording so that the next start finds it whole.
        signal(SIGTERM, SIG_IGN)
        ending = DispatchSource.makeSignalSource(signal: SIGTERM, queue: .main)
        ending?.setEventHandler { NSApp.terminate(nil) }
        ending?.resume()
        escape = Hotkey(id: 1) { [weak self] down in if down, let self { self.on(.escape(self.now)) } }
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
        ask()
    }

    /// Permissions are given and taken away while this runs, and macOS says nothing. So look often until they are there, then
    /// once in five minutes, which costs nothing that can be measured.
    func ask() {
        let whole = AVCaptureDevice.authorizationStatus(for: .audio) == .authorized && AXIsProcessTrusted()
        let t = Timer(timeInterval: whole ? 300 : 3, repeats: false) { [weak self] _ in
            guard let self else { return }
            if !self.bare.isEmpty && !self.watching && AXIsProcessTrusted() { self.watch() }
            self.report()
            self.ask()
        }
        t.tolerance = t.timeInterval * 0.2
        RunLoop.main.add(t, forMode: .common)
    }

    func applicationWillTerminate(_ n: Notification) { halt() }

    /// Put recordings that never got their words, because the program ended first, into the history.
    func adopt() {
        try? FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true, attributes: [.posixPermissions: 0o700])
        let known = Set(history.rows.map(\.id))
        for f in (try? FileManager.default.contentsOfDirectory(at: folder, includingPropertiesForKeys: [.contentModificationDateKey, .fileSizeKey])) ?? [] {
            if f.pathExtension == Self.removed { throwOut(f.deletingPathExtension()); continue }
            let id = f.deletingPathExtension().lastPathComponent
            guard f.pathExtension == "wav", !known.contains(id), let v = try? f.resourceValues(forKeys: [.contentModificationDateKey, .fileSizeKey]) else { continue }
            let seconds = Double(max((v.fileSize ?? 0) - 4096, 0)) / 32000       // 16-bit, 16 kHz, after the header
            if seconds < 1 && !Recording.voice(in: f) { try? FileManager.default.removeItem(at: f); continue }
            history.put(Entry(id: id, at: (v.contentModificationDate ?? Date()).timeIntervalSince1970, text: "", to: "Not written", seconds: seconds, audio: f.path))
        }
        history.sort()
    }

    // MARK: Keys

    /// A lone modifier is not a hotkey to macOS, so watch for it. This only looks; keys go on as usual.
    func watch() {
        watching = true
        let masks: [Int: NSEvent.ModifierFlags] = [54: .command, 55: .command, 58: .option, 61: .option, 59: .control,
                                                   62: .control, 56: .shift, 60: .shift, 63: .function]
        // The flag for a side, so holding left ⌥ does not hide the release of right ⌥.
        let sides: [Int: UInt] = [59: 0x1, 56: 0x2, 60: 0x4, 55: 0x8, 54: 0x10, 58: 0x20, 61: 0x40, 62: 0x2000]
        let look = { [weak self] (e: NSEvent) in
            guard let self else { return }
            guard e.type == .flagsChanged, let k = self.bare.first(where: { $0.code == Int(e.keyCode) }) else {
                return self.on(.other(self.now))
            }
            let down = sides[k.code].map { e.modifierFlags.rawValue & $0 != 0 } ?? e.modifierFlags.contains(masks[k.code] ?? [])
            self.key(k, down)
        }
        // The first sees keys typed in other apps, the second keys typed in this one.
        NSEvent.addGlobalMonitorForEvents(matching: [.flagsChanged, .keyDown], handler: look)
        NSEvent.addLocalMonitorForEvents(matching: [.flagsChanged, .keyDown]) { look($0); return $0 }
    }

    func key(_ k: Key, _ down: Bool) {
        if !machine.phase.capturing { (held, machine.bare) = (k.code, k.bare) }
        guard held == nil || held == k.code else { return }     // a second key does nothing while the first one records
        on(down ? .down(now) : .up(now))
    }

    // MARK: The machine

    /// Every change goes through here: tell the machine, do what it asks, draw it.
    func on(_ event: Event) {
        let was = machine
        let work = machine.on(event)
        for w in work {
            switch w {
            case .record: record()
            case .write: halt(); write()
            case .hold:
                halt()
                if let t = take { on(.unwritten(keep(t, "Dropped"), "", machine.job)) }
            case .discard: halt(); forget(take)
            }
        }
        guard machine != was || !work.isEmpty else { return }
        if machine.last != was.last { UserDefaults.standard.set(machine.last.rawValue, forKey: Self.shape) }
        if machine.phase.capturing != was.phase.capturing { NSApp.applicationIconImage = machine.phase.capturing ? live : nil }
        s.take(history.rows)
        windows.draw(machine)
        if case .problem(_, "") = machine.phase, machine.phase != was.phase {
            let seen = machine.phase
            DispatchQueue.main.asyncAfter(deadline: .now() + 2.5) { if self.machine.phase == seen { self.on(.fade) } }
        }
    }

    func record() {
        guard AVCaptureDevice.authorizationStatus(for: .audio) == .authorized else { return on(.refused) }
        let id = UUID().uuidString, url = folder.appendingPathComponent(id + ".wav")
        let shape: [String: Any] = [AVFormatIDKey: kAudioFormatLinearPCM, AVSampleRateKey: 16000, AVNumberOfChannelsKey: 1,
                                    AVLinearPCMBitDepthKey: 16, AVLinearPCMIsFloatKey: false]
        guard let r = try? AVAudioRecorder(url: url, settings: shape), r.record() else {
            return on(.broken("Microphone unavailable", "Choose another in System Settings, Sound, Input"))
        }
        r.isMeteringEnabled = true
        (s.voice.level, s.voice.seconds, s.voice.words, s.worded) = (0, 0, "", false)
        s.voice.past = []
        s.mic = AVCaptureDevice.default(for: .audio)?.localizedName ?? "Microphone"
        (recorder, floor, spoke, take) = (r, 0, 0, Recording(id: id, file: url, mic: s.mic))
        escape?.on(code: kVK_Escape)
        look(id)
        // The speech model loads while the words are being said, and stays for as long as the owner set.
        warming = launch(["warm", "on", "hear", "--json"])
        follow(url, id)
        meter = Timer.scheduledTimer(withTimeInterval: 0.06, repeats: true) { [weak self] _ in self?.listen() }
    }

    /// Show the words while they are being said. Only shown: nothing is typed from it.
    func follow(_ file: URL, _ id: String) {
        let pipe = Pipe()
        follower = launch(["hear", "follow", file.path], into: pipe)
        var rest = Data()
        pipe.fileHandleForReading.readabilityHandler = { h in
            let new = h.availableData
            if new.isEmpty { return h.readabilityHandler = nil }
            rest.append(new)
            guard let end = rest.lastIndex(of: 10) else { return }
            let line = rest[..<end].split(separator: 10).last ?? Data()
            rest = Data(rest[rest.index(after: end)...])
            guard let words = ((try? JSONSerialization.jsonObject(with: line)) as? [String: Any])?["words"] as? String else { return }
            DispatchQueue.main.async {
                guard self.take?.id == id, self.machine.phase.busy else { return }
                self.s.voice.words = words
                if !self.s.worded { self.s.worded = true; self.windows.refit() }
            }
        }
    }

    /// Note which app and field have the cursor and what is selected there, before talking changes any of it. A slow app
    /// must not hold up the microphone, so this happens beside it.
    func look(_ id: String) {
        field = [:]
        guard AXIsProcessTrusted(), !NSApp.isActive, let app = NSWorkspace.shared.frontmostApplication else { return }
        DispatchQueue.global(qos: .userInitiated).async {
            let got = Field.read(app)
            DispatchQueue.main.async { if self.take?.id == id { self.field = got } }
        }
    }

    /// One look at the microphone. A voice is a sound well above the quietest this recording has been.
    func listen() {
        guard let r = recorder else { return }
        r.updateMeters()
        let loud = r.averagePower(forChannel: 0)
        let long = r.currentTime
        take?.seconds = long
        s.voice.level = max(0, min(1, (loud + 50) / 40))
        if s.voice.seconds != Int(long) { s.voice.seconds = Int(long) }
        if long > 0.15 {                    // the first moments of a recording read as silence
            floor = min(floor, loud)
            if loud > max(floor + 12, -48) { spoke = long }
            if machine.phase == .armed && loud > max(floor + 12, -48) {
                take?.voiced = true
                on(.voice)
            }
        }
        if long > 2.5 && machine.phase == .armed && !machine.silent { on(.quiet) }
        // Hands free and quiet this long means it was forgotten, or started by mistake.
        if long > Self.longest || machine.latched && long - spoke > Self.forgotten { on(.tooLong) }
    }

    func halt() {
        meter?.invalidate()
        recorder?.stop()
        recorder = nil
        follower?.terminate()
        follower = nil
        escape?.off()
    }

    /// Keep a recording without its words, where the list can offer to write it.
    func keep(_ t: Recording, _ why: String) -> Entry {
        let old = history.rows.first { $0.id == t.id }
        let e = Entry(id: t.id, at: old?.at ?? Date().timeIntervalSince1970, text: "", to: why, seconds: t.seconds, audio: t.file.path)
        history.put(e)
        return e
    }

    func forget(_ t: Recording?) { if let t { try? FileManager.default.removeItem(at: t.file) } }

    func write() {
        guard let t = take else { return }
        awaited.append(Awaited(job: machine.job, take: t, field: field))
        ask(for: awaited.last!)
    }

    /// Work out the words of one recording. HEARD is what the speech models made of it before, so that they do not run again.
    func ask(for a: Awaited, heard: String? = nil) {
        let (job, t, field) = (a.job, a.take, a.field)
        let aim = (try? JSONSerialization.data(withJSONObject: field)).flatMap { String(data: $0, encoding: .utf8) } ?? "{}"
        DispatchQueue.global(qos: .userInitiated).async {
            // Asking while the model loads would load a second copy, so wait for it, but not for ever.
            let until = Date().addingTimeInterval(60)
            while heard == nil && self.warming?.isRunning == true && Date() < until { usleep(20000) }
            let got = self.read(["hear", "desk", t.file.path, "--if-called", "--json", "--field", aim, "--source", "dictation, \(t.mic)"] + (heard.map { ["--heard", $0] } ?? []),
                                within: heard == nil ? Self.patience + t.seconds * 3 : Self.refitting, seconds: t.seconds)
            DispatchQueue.main.async { self.arrived(got, job) }
        }
    }

    /// Words go out in the order they were said, so those of a later recording wait for an earlier one's. Drafts and failures wait for nothing.
    /// When another app has come to the front, the words are fitted to that one first.
    func arrived(_ got: Heard, _ job: Int) {
        guard let i = awaited.firstIndex(where: { $0.job == job }) else { return }
        awaited[i].got = awaited[i].before.map { Self.refitted($0, got) } ?? got
        func next() -> Int? {
            awaited.indices.first { i in
                switch awaited[i].got {
                case nil: return false
                case .words: return i == 0
                default: return true
                }
            }
        }
        while let i = next() {
            if case .words(let e) = awaited[i].got, let app = elsewhere(awaited[i].field["app"]) {
                (awaited[i].got, awaited[i].before, awaited[i].field) = (nil, awaited[i].before ?? e, ["app": app])
                ask(for: awaited[i], heard: Self.heard(awaited[i].before!))
                continue
            }
            let a = awaited.remove(at: i)
            came(a.got!, of: a.take, a.job)
        }
    }

    /// The app that typed words would go to now, when it is not the one they were fitted to.
    func elsewhere(_ app: String?) -> String? {
        guard let now = Self.front(), now != app, !NSApp.isActive, !windows.hasKeyboard else { return nil }
        return now
    }

    /// What the speech models heard, the way hear_desk.py takes it back.
    static func heard(_ e: Entry) -> String {
        var out: [String: Any] = ["text": e.said ?? e.text]
        if let first = e.flow?.steps.first {
            out["asr_ms"] = first.ms
            out["heard"] = ["english": first.text, "names": first.other].compactMapValues { $0 }
        }
        return (try? JSONSerialization.data(withJSONObject: out)).flatMap { String(data: $0, encoding: .utf8) } ?? "{}"
    }

    /// The words fitted to the second app. If that failed they wait in the panel as they were heard, with nothing of the first app in them.
    static func refitted(_ first: Entry, _ got: Heard) -> Heard {
        if case .words(var e) = got {
            (e.audio, e.language) = (first.audio, first.language)
            return .words(e)
        }
        var e = first
        (e.text, e.said, e.before, e.edits, e.flow, e.waits) = (first.said ?? first.text, nil, nil, nil, nil, true)
        return .words(e)
    }

    /// The words are kept first and sent second, and a recording is let go only once its words are safe.
    func came(_ got: Heard, of t: Recording, _ job: Int) {
        func filed(_ e: Entry, _ to: String? = nil) -> Entry {
            var e = e
            (e.id, e.to) = (t.id, to ?? e.to)
            e.at = history.rows.first { $0.id == t.id }?.at ?? e.at
            let copied = e.audio != nil
            if !copied { e.audio = t.file.path }
            if history.put(e) && copied { forget(t) }
            return e
        }
        switch got {
        case .words(let e):
            let e = filed(e)
            // With the panel itself in front there is no cursor to type at, so the words wait.
            guard e.waits.map(!) ?? config.types, !NSApp.isActive, !windows.hasKeyboard else { on(.heard(e, job)); break }
            let done = typed(e)
            history.put(done)
            on(.heard(done, job))
        case .drafts(let e): on(.heard(filed(e), job))
        case .doubt(let e): on(.doubted(filed(e, "Not typed"), job))
        case .stuck(let e, let what, let fix):
            on(.heard(filed(e, e.to.isEmpty ? "On the clipboard" : nil), job))
            on(.trouble(what, fix))
        case .silence where t.worthKeeping: on(.unwritten(keep(t, "No words found"), "", job))
        case .silence: forget(t); on(.nothing(job))
        case .lost(let what, let help): on(.unwritten(keep(t, what), help, job))
        }
        s.take(history.rows)
    }

    // MARK: Buttons

    func pressed(_ what: Press) {
        switch what {
        case .start: held = nil; on(.start(now))
        case .stop: on(.stop)
        case .rescue(let e):
            guard !machine.phase.busy, let f = e.audio, FileManager.default.fileExists(atPath: f) else { return on(.trouble("Recording not found", "")) }
            field = [:]
            (s.voice.words, s.worded) = ("", false)
            take = Recording(id: e.id, file: URL(fileURLWithPath: f), mic: "kept recording", seconds: e.seconds, voiced: true)
            warming = launch(["warm", "on", "hear", "--json"])
            on(.rescue)
        case .close:
            on(.close)
            if machine.shape == .closed { giveBack() }
        case .list: on(.open(.list)); windows.focus()
        case .floater: on(.open(.floater))
        case .microphone: NSWorkspace.shared.open(URL(string: "x-apple.systempreferences:com.apple.preference.security?Privacy_Microphone")!)
        case .send(let place, let e): send(e, to: place)
        case .play(let e):
            if machine.shape == .list { s.picked = e.id }
            if !s.player.toggle(e) { on(.trouble("Recording not found", "")) }
            windows.refit()
        // Marked at once; the note is extra. Marks stay in the history file, where `lm hear marked` reads them.
        case .flag(let e):
            if e.flag == nil { mark(e, "") }
            if s.noting != e.id { windows.type() }
            s.noting = s.noting == e.id ? nil : e.id
            s.fixing = nil
            windows.refit()
        case .note(let e, let words): mark(e, words.trimmingCharacters(in: .whitespacesAndNewlines)); done()
        case .unflag(let e): mark(e, nil); done()
        case .turn(let e, let edit):
            let was = e.text
            alter(e, edit) { $0.off = $0.on }
            if edit.isDoubt && !edit.on, let now = history.rows.first(where: { $0.id == e.id })?.text { learn(e.id, was, now) }
        case .change(_, let edit):
            windows.type()
            (s.changing, s.fixing, s.noting) = (edit.id, nil, nil)
            windows.refit()
        case .changed(let e, let edit, let words):
            alter(e, edit) { if !$0.spans.isEmpty { $0.spans[0].now = words.trimmingCharacters(in: .whitespaces) } }
            done()
        case .fix(let e):
            if machine.shape == .list { s.picked = e.id }
            windows.type()
            (s.fixing, s.noting, s.learned, s.changing) = (e.id, nil, nil, nil)
            windows.refit()
        case .fixed(let e, let words): fix(e, words.trimmingCharacters(in: .whitespacesAndNewlines)); done()
        case .unfix(let e): s.drafts[e.id] = nil; done()
        case .leave: done()
        case .forget(let name):
            _ = launch(["hear", "names", "--forget", name, "--restore", s.learned?.replaced[name] ?? ""])
            s.learned?.names.removeAll { $0 == name }
            windows.refit()
        case .delete(let e):
            let e = history.rows.first { $0.id == e.id } ?? e
            gone()
            if s.player.id == e.id { s.player.close() }
            if s.picked == e.id { s.move(1); if s.picked == e.id { s.move(-1) } }
            history.remove(e)
            if e.unwritten, let f = e.audio, !awaited.contains(where: { $0.take.id == e.id }) { setAside(URL(fileURLWithPath: f)) }
            s.take(history.rows)
            if s.picked == e.id { s.picked = nil }
            s.removed = e
            on(.removed(e))
            if windows.main() != nil && !machine.phase.busy { on(.close) }         // the row is gone from the page that is open; no other window is needed
            DispatchQueue.main.asyncAfter(deadline: .now() + Self.undoable) { if self.s.removed?.id == e.id { self.gone() } }
        case .undelete:
            guard let e = s.removed else { return }
            s.removed = nil
            if e.unwritten, let f = e.audio { takeBack(URL(fileURLWithPath: f)) }
            history.restore(e)
            s.take(history.rows)
            s.picked = e.id
        case .reveal(let e):
            guard let f = e.audio, FileManager.default.fileExists(atPath: f) else { return on(.trouble("Recording not found", "")) }
            NSWorkspace.shared.activateFileViewerSelecting([URL(fileURLWithPath: f)])
        case .settings: showSettings()
        case .size(let by): if Look.set(by == 0 ? Look.usual : Look.size + by) { resized() }
        case .studio(let page): showStudio(page)
        case .steps(let e): showStudio(.pipeline); studio.show(e)
        }
    }

    /// The last removal can no longer be taken back. A recording that never got its words goes to the Trash with it.
    func gone() {
        guard let e = s.removed else { return }
        s.removed = nil
        if e.unwritten, let f = e.audio { throwOut(URL(fileURLWithPath: f)) }
    }

    // A removed recording has another name until its removal is final, so that a restart in between does not take it for a lost one.
    static let removed = "removed"
    func setAside(_ f: URL) { try? FileManager.default.moveItem(at: f, to: f.appendingPathExtension(Self.removed)) }
    func takeBack(_ f: URL) { try? FileManager.default.moveItem(at: f.appendingPathExtension(Self.removed), to: f) }
    func throwOut(_ f: URL) { takeBack(f); Self.bin(f) }

    func mark(_ e: Entry, _ note: String?) {
        var e = history.rows.first { $0.id == e.id } ?? e
        e.flag = note
        history.put(e)
        s.take(history.rows)
        on(.sent(e))                        // the same words with a mark on them, so the panel shows that too
    }

    /// The note or the correction is written, so the keyboard goes back where it was.
    func done() {
        (s.noting, s.fixing, s.changing) = (nil, nil, nil)
        [windows.small, windows.big].forEach { $0.settled() }
        windows.refit()
        if machine.shape == .floater && windows.main() == nil { windows.yield(); giveBack() }
    }

    /// Undo, redo or reword one change, and write the words again from what was said.
    func alter(_ old: Entry, _ edit: Edit, _ how: (inout Edit) -> Void) {
        var e = history.rows.first { $0.id == old.id } ?? old
        guard let i = e.edits?.firstIndex(where: { $0.id == edit.id }) else { return }
        how(&e.edits![i])
        e.text = e.edited
        (s.pointed, s.hint.words) = (nil, "")
        s.player.forget(e)
        if s.player.id == e.id { s.player.times(e) }
        sent(e)
    }

    /// The words the Mac's spelling checker does not know, which is where a new name would be.
    static func unknown(_ text: String) -> [String] {
        let checker = NSSpellChecker.shared
        return text.split { $0.isWhitespace || $0 == "-" }.map { $0.trimmingCharacters(in: .punctuationCharacters) }.filter { w in
            !w.isEmpty && checker.checkSpelling(of: w, startingAt: 0, language: "en", wrap: false, inSpellDocumentWithTag: 0, wordCount: nil).location != NSNotFound
        }
    }

    /// Put the owner's words in place of the heard ones, and let `lm hear` learn any name among them.
    func fix(_ old: Entry, _ words: String) {
        s.drafts[old.id] = nil
        var e = history.rows.first { $0.id == old.id } ?? old
        guard !words.isEmpty, words != e.text else { return }
        let was = e.text
        (e.said, e.text, e.before, e.edits, e.flow) = (e.said ?? was, words, nil, nil, nil)       // the places of the changes no longer fit these words
        history.put(e)
        s.player.forget(e)
        if s.player.id == e.id { s.player.times(e) }
        s.take(history.rows)
        on(.sent(e))
        learn(e.id, was, words)
    }

    /// Let `lm hear` keep any name that is in the words NOW and was not in them before.
    func learn(_ id: String, _ was: String, _ words: String) {
        let unknown = Self.unknown(words).joined(separator: " ")
        DispatchQueue.global(qos: .utility).async {
            let data = self.answer(["hear", "names", "--was", was, "--now", words, "--unknown", unknown, "--json"], within: 60)
            guard let got = (try? JSONSerialization.jsonObject(with: data ?? Data())) as? [String: Any], let new = got["learned"] as? [String], !new.isEmpty else { return }
            DispatchQueue.main.async { self.s.learned = (id, new, got["replaced"] as? [String: String] ?? [:]); self.windows.refit() }
        }
    }

    /// The one place words leave from. The entry remembers where it went last.
    func send(_ e: Entry, to place: Place) {
        switch place {
        case .clipboard:
            copy(e.text)
            s.copied = e.id
            DispatchQueue.main.asyncAfter(deadline: .now() + 1.5) { if self.s.copied == e.id { self.s.copied = nil } }
            if e.waiting { var done = e; done.to = "On the clipboard"; sent(done) }
        case .cursor:
            windows.yield()
            giveBack { self.sent(self.typed(e)) }
        case .desk:
            s.busy = e.id
            DispatchQueue.global(qos: .userInitiated).async {
                let got = self.read(["hear", "desk", "--text", e.text, "--json"], within: Self.patience + e.seconds * 3, seconds: e.seconds)
                DispatchQueue.main.async {
                    self.s.busy = nil
                    let row = self.history.rows.first { $0.id == e.id }        // as it is now: a word may have been put right meanwhile
                    switch got {
                    case .drafts(let d):
                        guard var done = row else { return }
                        (done.to, done.app) = (d.to, nil)
                        self.sent(done)
                    case .stuck(let d, let what, let fix):
                        if !d.to.isEmpty, var done = row {          // some drafts were made, and the row keeps the words of the others
                            if done.text == e.text { (done.said, done.text, done.before, done.edits, done.flow) = (done.said ?? done.text, d.text, nil, nil, nil) }
                            (done.to, done.app) = (d.to, nil)
                            self.sent(done)
                        }
                        self.on(.trouble(what, fix))
                    case .lost(let what, let fix): self.on(.trouble(what, fix))
                    default: self.on(.trouble("Frontdesk did not answer", "Run lm doctor"))
                    }
                }
            }
        }
    }

    func sent(_ e: Entry) {
        history.put(e)
        s.take(history.rows)
        on(.sent(e))
    }

    // MARK: The Dock and the app in front

    /// Remember the app the owner was in, which is where typed words go and who gets the keyboard back.
    func follow() {
        let note = { [weak self] (a: NSRunningApplication?) in
            guard let self, let a, a != .current, a.activationPolicy == .regular else { return }       // not a system prompt
            (self.previous, self.s.target) = (a, a.localizedName)
        }
        note(NSWorkspace.shared.frontmostApplication)
        NSWorkspace.shared.notificationCenter.addObserver(forName: NSWorkspace.didActivateApplicationNotification, object: nil, queue: .main) {
            note($0.userInfo?[NSWorkspace.applicationUserInfoKey] as? NSRunningApplication)
        }
    }

    /// Put the app the owner was in back in front, then go on. Goes on at once when it already is.
    func giveBack(_ then: @escaping () -> Void = {}) {
        guard NSApp.isActive, let p = previous, !p.isTerminated else { return then() }
        NSApp.yieldActivation(to: p)
        p.activate(from: .current)
        func wait(_ left: Int) {
            if left == 0 || !NSApp.isActive { return then() }
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.03) { wait(left - 1) }
        }
        wait(20)
    }

    func applicationShouldHandleReopen(_ app: NSApplication, hasVisibleWindows: Bool) -> Bool {
        reopened = now
        if MainActor.assumeIsolated({ studioWindow.isOpen }) { showStudio(nil); return false }       // with its window open, the icon brings that forward
        on(.dock)
        machine.shape == .list ? windows.focus() : giveBack()
        return false
    }

    /// ⌘Tab brings the app forward without a click on its icon, so show something.
    func applicationDidBecomeActive(_ n: Notification) {
        guard now - born > 2 else { return }
        let at = now
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.3) {
            guard NSApp.isActive, self.reopened < at - 0.3, self.machine.shape == .closed, !NSApp.windows.contains(where: { $0.isVisible && $0.styleMask.contains(.titled) }) else { return }
            self.on(.open(.list))
            self.windows.focus()
        }
    }

    @MainActor func menus() {
        AppMenu.install(appName: "zdictator", settings: (self, #selector(showSettings)), menus: [("View", [
            item("Open zdictator", #selector(openStudio), "o"), item("Show Floater", #selector(showFloater), "1"), item("Show History", #selector(showList), "2")])])
        preferences.restyle()
        if preferences.wasOpen() { showSettings() }          // a new key restarts the program, which must not close its window
    }

    /// ⌘1 to ⌘4 are pages while the main window is in front, so the two small windows have ⌥ as well then.
    func validateMenuItem(_ i: NSMenuItem) -> Bool {
        if [#selector(showFloater), #selector(showList)].contains(i.action) && !i.keyEquivalent.isEmpty { i.keyEquivalentModifierMask = windows.main() == nil ? .command : [.command, .option] }
        return true
    }

    func item(_ title: String, _ action: Selector, _ key: String = "") -> NSMenuItem {
        let i = NSMenuItem(title: title, action: action, keyEquivalent: key)
        i.target = self
        return i
    }

    func applicationDockMenu(_ app: NSApplication) -> NSMenu? {
        let menu = NSMenu()
        if machine.phase.capturing { menu.addItem(item("Stop and Write", #selector(stop))) }
        else if !machine.phase.busy { menu.addItem(item("Start Dictation", #selector(start))) }
        menu.addItem(item("Open zdictator", #selector(openStudio)))
        menu.addItem(item("Show Floater", #selector(showFloater)))
        menu.addItem(item("Show History", #selector(showList)))
        menu.addItem(item("Settings…", #selector(showSettings)))
        let recent = history.rows.filter { !$0.unwritten }.prefix(3)
        if !recent.isEmpty {
            menu.addItem(.separator())
            menu.addItem(.sectionHeader(title: "Copy"))
            for e in recent {
                let i = item(e.text.count > 40 ? e.text.prefix(40) + "…" : e.text, #selector(copyRecent))
                i.representedObject = e.text
                menu.addItem(i)
            }
        }
        return menu
    }

    /// Everything again at a new text size.
    func resized() { windows.resize(); MainActor.assumeIsolated { if studioWindow.isOpen { studioWindow.fill() } } }
    /// The main window, with the floating ones put away so that they do not lie over it.
    func showStudio(_ page: Studio.Page?) {
        if machine.shape != .closed && !machine.phase.busy { on(.close) }
        windows.inside = { [weak self] in self.map { d in MainActor.assumeIsolated { d.studioWindow.follows } } ?? false }
        windows.reading = { [weak self] in self.map { d in MainActor.assumeIsolated { d.studioWindow.isOpen && d.studio.page == .history } } ?? false }
        windows.main = { [weak self] in self.flatMap { d in MainActor.assumeIsolated { d.studioWindow.keyed } } }
        MainActor.assumeIsolated { studioWindow.show(page) }
    }
    /// Someone went from the main window to another while it was showing a dictation: the small panel takes over, or lets it go.
    func leftStudio() { if machine.phase.busy { windows.draw(machine) } else if machine.shape == .floater { on(.close) } }
    @objc func openStudio() { showStudio(nil) }
    @objc func showSettings() { MainActor.assumeIsolated { settingsWindow.show(beside: windows.frame) } }
    @objc func start() { pressed(.start) }
    @objc func stop() { pressed(.stop) }
    @objc func showFloater() { pressed(.floater); giveBack() }
    @objc func showList() { pressed(.list) }
    @objc func copyRecent(_ i: NSMenuItem) { if let t = i.representedObject as? String { copy(t) } }

    // MARK: Running lm

    /// What one `lm` command says, or nil when it could not start or took longer than this. Nothing here waits for ever.
    func answer(_ args: [String], within limit: Double, errors: Bool = false) -> Data? {
        let pipe = Pipe(), over = DispatchSemaphore(value: 0)
        var data = Data()
        pipe.fileHandleForReading.readabilityHandler = { h in
            let more = h.availableData
            if more.isEmpty { h.readabilityHandler = nil; over.signal() } else { data.append(more) }
        }
        guard let p = launch(args, into: pipe, errors: errors) else { pipe.fileHandleForReading.readabilityHandler = nil; return nil }
        if over.wait(timeout: .now() + limit) == .success { return data }
        pipe.fileHandleForReading.readabilityHandler = nil
        p.terminate()
        return nil
    }

    func launch(_ args: [String], into pipe: Pipe? = nil, errors: Bool = false) -> Process? {
        let p = Process()
        p.executableURL = URL(fileURLWithPath: config.lm)
        p.arguments = args
        var env = ProcessInfo.processInfo.environment
        env["PATH"] = "/opt/homebrew/bin:/usr/local/bin:\(NSHomeDirectory())/.local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
        p.environment = env
        p.standardOutput = pipe ?? FileHandle.nullDevice as Any
        p.standardError = errors ? (pipe ?? FileHandle.nullDevice as Any) : FileHandle.nullDevice
        p.standardInput = FileHandle.nullDevice
        return (try? p.run()) == nil ? nil : p
    }

    /// The answer from `lm hear`, which also keeps the audio and logs the run.
    func read(_ args: [String], within limit: Double, seconds: Double) -> Heard {
        guard FileManager.default.isExecutableFile(atPath: config.lm) else { return .lost("lm not found", "Run lm hear key restart") }
        // The recording is kept either way.
        guard let data = answer(args, within: limit) else { return .lost("Took too long", "The Mac is busy. Try again in a minute") }
        guard let reply = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any] else {
            return .lost("No answer from lm hear", "Run lm doctor")
        }
        return Self.sort(reply, seconds: seconds)
    }

    static func sort(_ reply: [String: Any], seconds: Double) -> Heard {
        let text = (reply["text"] as? String ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        var e = Entry(text: text, to: "", seconds: seconds, language: reply["language"] as? String)
        e.said = reply["said"] as? String
        e.waits = (reply["after"] as? String).map { $0 == "wait" }
        if let made = reply["edits"], let d = try? JSONSerialization.data(withJSONObject: made), let edits = try? JSONDecoder().decode([Edit].self, from: d) {
            (e.before, e.edits) = (reply["before"] as? String, edits)
        }
        e.flow = reply["flow"].flatMap { try? JSONSerialization.data(withJSONObject: $0) }.flatMap { try? JSONDecoder().decode(Flow.self, from: $0) }
        if let folder = reply["artifact"] as? String { e.audio = folder + "/audio.wav" }
        guard reply["ok"] as? Bool == true else {
            if text.isEmpty { return reply["error"] as? String == "no_speech" ? .silence : .lost("Could not read that", "Run lm doctor") }
            board.clearContents()       // the desk could not take it, so the words are not lost
            board.setString(text, forType: .string)
            let made = (reply["cards"] as? [[String: Any]] ?? []).compactMap { $0["card"] as? String }
            guard let last = made.last else { return .stuck(e, "Frontdesk did not answer", "The words are on the clipboard") }
            e.to = made.joined(separator: ", ") + ", the rest on the clipboard"
            return .stuck(e, "Frontdesk stopped after \(last)", "The rest is on the clipboard")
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
        Self.board.clearContents()
        Self.board.setString(text, forType: .string)
    }

    /// Type the words at the cursor, and note where that was.
    func typed(_ e: Entry) -> Entry {
        var e = e
        let front = NSWorkspace.shared.frontmostApplication, text = e.text
        guard AXIsProcessTrusted() else { copy(text); e.to = "On the clipboard"; return e }
        let source = CGEventSource(stateID: .privateState)
        // The cursor may have moved since the words were said, so ask again.
        let flat = text.contains("\n") && Field.oneLine(front)
        for (i, line) in text.components(separatedBy: "\n").enumerated() {
            if i > 0 { flat ? type(" ", source) : breakLine(source) }
            type(line, source)
        }
        (e.to, e.app) = ("Typed in \(front?.localizedName ?? "the app in front")", front?.bundleIdentifier)
        return e
    }

    /// A line break that sends nothing: shift with return, which chat boxes and Claude Code take as a new line.
    private func breakLine(_ source: CGEventSource?) {
        for down in [true, false] {
            let e = CGEvent(keyboardEventSource: source, virtualKey: CGKeyCode(kVK_Return), keyDown: down)
            e?.flags = down ? .maskShift : []       // or shift would still count as held
            e?.post(tap: .cghidEventTap)
        }
        usleep(12000)
    }

    private func type(_ text: String, _ source: CGEventSource?) {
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
    }

    /// What the desktop widget shows: whether the owner can talk now, how many dictations wait, and the day so far. Never a word.
    func tellWidget() {
        guard let host else { return }
        let day = s.rows.filter { Calendar.current.isDateInToday(Date(timeIntervalSince1970: $0.at)) }
        var v = VoiceState(ready: true, today: day.count, minutes: day.reduce(0) { $0 + $1.seconds } / 60)
        v.needs = AVCaptureDevice.authorizationStatus(for: .audio) != .authorized ? "Microphone off" : !AXIsProcessTrusted() ? "Typing off" : registered && (bare.isEmpty || watching) ? "" : "Key in use"
        v.ready = v.needs.isEmpty
        v.waiting = day.filter { $0.waiting && $0.to != "Not typed" }.count
        v.hours = (0..<24).map { h in day.filter { Calendar.current.component(.hour, from: Date(timeIntervalSince1970: $0.at)) == h }.count }
        MainActor.assumeIsolated { host.publish(v, headline: v.headline) }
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
        tellWidget()
    }
}

@main
enum Program {
    @MainActor static func main() {
        let args = Array(CommandLine.arguments.dropFirst())
        if args.first == "--replay" {
            replay(args.count > 1 ? args[1] : "", bare: args.contains("--bare"))
        } else if args.first == "--picture", args.count > 2 {
            picture(args[1], args[2], light: args.contains("--light"))
        } else if args.first == "--show", args.count > 2 {
            show(args[1], seconds: Double(args[2]) ?? 5, dark: args.contains("--dark"))
        } else if args.first == "--morph" {
            morph()
        } else if args.first == "--field" {
            let app = args.count > 1 ? NSRunningApplication(processIdentifier: Int32(args[1]) ?? 0) : NSWorkspace.shared.frontmostApplication
            var f = app.map(Field.read) ?? [:]
            f["selected"] = f["selected"].map { "\($0.count) letters" }
            print(f)
        } else if args.first == "--keys" {
            args.contains("small") ? smallKeys() : keys()
        } else if args.first == "--studio" {
            studioKeys()
        } else if args.first == "--settings" {
            settings()
        } else if args.first == "--undo", args.count > 1 {
            undo(args[1])
        } else if args.first == "--cost", args.count > 1 {
            cost(Int(args[1]) ?? 500)
        } else if args.first == "--grab", args.count > 1 {
            grab(args[1])
        } else if args.first == "--rehearse", args.count > 1 {
            rehearse(Array(args.dropFirst()))
        } else if args.first == "--icon", args.count > 1 {
            icon(args[1], live: args.contains("--live"))
        } else if args.isEmpty {
            begin()
        } else if let path = args.first, let data = FileManager.default.contents(atPath: path),
                  let config = try? JSONDecoder().decode(Config.self, from: data) {
            let app = NSApplication.shared
            app.setActivationPolicy(config.dock ? .regular : .accessory)
            let dictation = Dictation(config)
            app.delegate = dictation
            app.run()
        } else {
            FileHandle.standardError.write(Data("gcc-lm-dictate: needs its config file; run it through lm hear key\n".utf8))
            exit(2)
        }
    }

    /// Everything after the microphone, on a recording from a file. For the tests that no failure loses one.
    @MainActor static func rehearse(_ args: [String]) {
        guard let data = FileManager.default.contents(atPath: args[0]), var config = try? JSONDecoder().decode(Config.self, from: data) else { exit(2) }
        config.types = false                // whatever the file says: nothing is typed into the app in front
        let d = Dictation(config)
        d.windows.unseen = true
        Dictation.board = NSPasteboard(name: .init("dictation-rehearsal"))      // never the owner's clipboard
        func after(_ flag: String) -> String? { args.firstIndex(of: flag).flatMap { $0 + 1 < args.count ? args[$0 + 1] : nil } }
        func wait(until done: () -> Bool) {
            let end = Date().addingTimeInterval(10)
            while !done() && Date() < end { RunLoop.main.run(until: Date().addingTimeInterval(0.02)) }
        }
        let front = after("--front")
        (Dictation.front, Dictation.bin) = ({ front }, { try? FileManager.default.removeItem(at: $0) })        // nor the app in front, nor the owner's Trash
        if args.contains("--hurry") { Dictation.patience = 1 }
        if args.count > 2 {
            let file = d.folder.appendingPathComponent("rehearsal.wav")
            try? FileManager.default.copyItem(atPath: args[1], toPath: file.path)
            d.take = Recording(id: "rehearsal", file: file, mic: "test", seconds: Double(args[2]) ?? 0, voiced: args.contains("voiced"))
            _ = d.machine.on(.start(0))
            if let f = after("--field"), let field = try? JSONDecoder().decode([String: String].self, from: Data(f.utf8)) { d.field = field }
            if args.contains("--live") {
                d.follow(file, "rehearsal")
                let until = Date().addingTimeInterval(5)
                while d.s.voice.words.isEmpty && Date() < until { RunLoop.main.run(until: Date().addingTimeInterval(0.02)) }
                print("live|\(d.s.voice.words)")
            }
            d.on(.stop)
            if let id = after("--then") {           // talk again at once, while the first words are still being written
                let next = d.folder.appendingPathComponent(id + ".wav")
                try? FileManager.default.copyItem(atPath: args[1], toPath: next.path)
                _ = d.machine.on(.start(1))
                d.take = Recording(id: id, file: next, mic: "test", seconds: 2, voiced: true)
                d.on(.stop)
                wait { d.history.rows.count == 2 }
            }
            while d.machine.phase.busy { RunLoop.main.run(until: Date().addingTimeInterval(0.02)) }
            if let words = after("--desk"), let e = d.machine.phase.entry {
                d.pressed(.send(.desk, e))
                if words != e.text { d.pressed(.fixed(e, words)) }
                wait { d.s.busy == nil }
            }
            if args.contains("--remove"), let e = d.machine.phase.entry, let file = e.audio {
                d.pressed(.delete(e))
                d.pressed(.undelete)
                print("undone", d.history.rows.count, FileManager.default.fileExists(atPath: file), separator: "|")
                d.pressed(.delete(e))
                print("restarted", Dictation(config).history.rows.count, separator: "|")
            }
            if args.contains("--edits"), let e = d.machine.phase.entry, let first = e.edits?.first {
                func say() { let e = d.machine.phase.entry!; print(e.text, e.diff(e.edits![0]).map { ($0.sign < 0 ? "[-" : $0.sign > 0 ? "[+" : "") + $0.words + ($0.sign == 0 ? "" : "]") }.joined(), separator: "|") }
                say()
                d.pressed(.turn(e, first))
                say()
                d.pressed(.turn(d.machine.phase.entry!, d.machine.phase.entry!.edits![0]))
                d.pressed(.changed(d.machine.phase.entry!, first, "eight"))
                say()
            }
            if args.contains("--doubt"), let first = d.machine.phase.entry {
                print(first.text)
                for _ in 0..<2 {
                    d.pressed(.turn(d.machine.phase.entry!, d.machine.phase.entry!.edits![0]))
                    print(d.machine.phase.entry!.text)
                }
            }
            if let i = args.firstIndex(of: "--fix"), i + 1 < args.count, let e = d.machine.phase.entry {
                d.pressed(.fixed(e, args[i + 1]))
                let until = Date().addingTimeInterval(5)
                while d.s.learned == nil && Date() < until { RunLoop.main.run(until: Date().addingTimeInterval(0.02)) }
                print(d.machine.phase.entry?.text ?? "", d.s.learned?.names.joined(separator: ",") ?? "", separator: "|")
            }
        }
        print(d.machine.phase.name)
    }

    /// Opened by hand. launchd keeps the one copy that runs, so ask it to start that one.
    @MainActor static func begin() {
        let p = Process()
        p.executableURL = URL(fileURLWithPath: "/bin/launchctl")
        p.arguments = ["kickstart", "gui/\(getuid())/com.alcatraz.gcc-lm-dictate"]
        p.standardError = FileHandle.nullDevice
        try? p.run()
        p.waitUntilExit()
        guard p.terminationStatus != 0 else { return }
        let a = NSAlert()
        (a.messageText, a.informativeText) = ("No dictation key", "Run lm hear key press to choose one.")
        NSApplication.shared.setActivationPolicy(.regular)
        NSApp.activate()
        a.runModal()
    }
}
