// Talk anywhere on the Mac and the words are typed where the cursor is.
//
// It waits for one key. Hold the key and talk, then let go; or tap it, talk, and tap again. The
// recording goes to `lm hear` on this Mac and the text comes back to the app in front. Escape
// drops a recording. lib/dictate.py builds, installs and stops this program.
//
// macOS permissions: the microphone, always. Accessibility, to type the words and to watch a
// modifier pressed alone. Without Accessibility a key combination still works and the words are
// left on the clipboard.
//
//   gcc-lm-dictate CONFIG.json            run
//   gcc-lm-dictate --replay "EVENT ..."   the key rules over written-down events, for tests
//   gcc-lm-dictate --picture FILE STATE   draw the on-screen badge to a PNG without showing it

import AppKit
import AVFoundation
import Carbon.HIToolbox

// MARK: - When to record

enum Step: String { case start, stop, drop }

/// Turns key presses into recordings. Letting go within `tap` seconds keeps it listening until the
/// next press; holding longer makes letting go the end.
struct Talk {
    static let tap = 0.35
    let bare: Bool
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

// MARK: - The badge

enum Badge: Equatable {
    case listening(Float), writing, copied, problem(String)
    var words: String {
        switch self {
        case .listening: return "Listening"
        case .writing: return "Writing"
        case .copied: return "Copied · ⌘V"
        case .problem(let why): return why
        }
    }
}

final class BadgeView: NSView {
    var badge: Badge = .writing { didSet { needsDisplay = true } }
    private var label: NSAttributedString {
        NSAttributedString(string: badge.words, attributes: [.font: NSFont.systemFont(ofSize: 13, weight: .medium),
                                                             .foregroundColor: NSColor.white])
    }
    var fitting: NSSize { NSSize(width: ceil(label.size().width) + 58, height: 34) }

    override func draw(_ dirty: NSRect) {
        NSColor(white: 0.1, alpha: 0.94).setFill()
        NSBezierPath(roundedRect: bounds, xRadius: bounds.height / 2, yRadius: bounds.height / 2).fill()
        NSColor(white: 1, alpha: 0.16).setStroke()
        NSBezierPath(roundedRect: bounds.insetBy(dx: 0.5, dy: 0.5), xRadius: 16.5, yRadius: 16.5).stroke()
        let mid = bounds.midY
        switch badge {
        case .listening(let level):
            // Three bars that follow the voice, so silence from a wrong microphone shows at once.
            NSColor.systemRed.setFill()
            for (i, share) in [0.65, 1.0, 0.75].enumerated() {
                let h = 4 + CGFloat(level) * 16 * share
                NSBezierPath(roundedRect: NSRect(x: 16 + CGFloat(i) * 6, y: mid - h / 2, width: 3.5, height: h), xRadius: 1.75, yRadius: 1.75).fill()
            }
        case .writing: dot(.systemBlue, mid)
        case .copied: dot(.systemGreen, mid)
        case .problem: dot(.systemOrange, mid)
        }
        label.draw(at: NSPoint(x: 42, y: mid - label.size().height / 2))
    }

    private func dot(_ c: NSColor, _ mid: CGFloat) {
        c.setFill()
        NSBezierPath(ovalIn: NSRect(x: 20, y: mid - 4.5, width: 9, height: 9)).fill()
    }
}

/// Shown near the bottom of the screen with the pointer. It never takes the keyboard or the mouse.
final class BadgeWindow {
    private let view = BadgeView(frame: .zero)
    private let panel: NSPanel
    private var hide: DispatchWorkItem?

    init() {
        panel = NSPanel(contentRect: .zero, styleMask: [.borderless, .nonactivatingPanel], backing: .buffered, defer: false)
        panel.isOpaque = false
        panel.backgroundColor = .clear
        panel.hasShadow = true
        panel.level = .statusBar
        panel.ignoresMouseEvents = true
        panel.hidesOnDeactivate = false
        panel.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .stationary]
        panel.contentView = view
    }

    func show(_ b: Badge, for seconds: Double? = nil) {
        hide?.cancel()
        view.badge = b
        let size = view.fitting
        let screen = NSScreen.screens.first { NSMouseInRect(NSEvent.mouseLocation, $0.frame, false) } ?? NSScreen.main
        if let s = screen?.visibleFrame {
            panel.setFrame(NSRect(x: s.midX - size.width / 2, y: s.minY + 72, width: size.width, height: size.height), display: true)
        }
        panel.orderFrontRegardless()
        if let seconds {
            let work = DispatchWorkItem { [weak self] in self?.panel.orderOut(nil) }
            hide = work
            DispatchQueue.main.asyncAfter(deadline: .now() + seconds, execute: work)
        }
    }

    func gone() { hide?.cancel(); panel.orderOut(nil) }
}

// MARK: - The program

struct Config: Decodable {
    var name: String, code: Int, mods: [String], bare: Bool
    var lm: String, status: String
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

final class Dictation: NSObject, NSApplicationDelegate {
    static let longest = 300.0
    let config: Config
    let badge = BadgeWindow()
    var talk: Talk
    var recorder: AVAudioRecorder?
    var file: URL?
    var meter: Timer?
    var main: Hotkey?, escape: Hotkey?
    var registered = false
    var watching = false
    var writing = false

    init(_ c: Config) { config = c; talk = Talk(bare: c.bare) }

    var now: Double { ProcessInfo.processInfo.systemUptime }

    func applicationDidFinishLaunching(_ n: Notification) {
        escape = Hotkey(id: 2) { [weak self] pressed in if pressed { self?.act(self?.talk.escape()) } }
        AVCaptureDevice.requestAccess(for: .audio) { _ in DispatchQueue.main.async { self.report() } }
        // Asks once; macOS shows its own window with a button to the right settings page.
        let trusted = AXIsProcessTrustedWithOptions([kAXTrustedCheckOptionPrompt.takeUnretainedValue() as String: true] as CFDictionary)
        if config.bare {
            if trusted { watch() }
        } else {
            let key = Hotkey(id: 1) { [weak self] pressed in self?.key(pressed) }
            registered = key.on(code: config.code, mods: config.mods)
            main = key
        }
        report()
        // Permissions are given while this runs, so look again until they are there.
        Timer.scheduledTimer(withTimeInterval: 3, repeats: true) { [weak self] _ in
            guard let self else { return }
            if self.config.bare && !self.watching && AXIsProcessTrusted() { self.watch() }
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
            if e.type == .keyDown { return self.act(self.talk.other()) }
            guard Int(e.keyCode) == self.config.code else { return self.act(self.talk.other()) }
            let side = sides[self.config.code]
            let pressed = side.map { e.modifierFlags.rawValue & $0 != 0 } ?? e.modifierFlags.contains(masks[self.config.code] ?? [])
            self.key(pressed)
        }
    }

    func key(_ pressed: Bool) {
        if writing { return }
        act(pressed ? talk.down(now) : talk.up(now))
    }

    func act(_ step: Step?) {
        switch step {
        case .start: start()
        case .stop: finish()
        case .drop: stopRecorder(); cleanUp(); badge.gone()
        case nil: break
        }
    }

    func start() {
        guard AVCaptureDevice.authorizationStatus(for: .audio) == .authorized else {
            _ = talk.escape()
            return badge.show(.problem("Microphone not allowed"), for: 3)
        }
        let url = FileManager.default.temporaryDirectory.appendingPathComponent("dictation-\(UUID().uuidString.prefix(8)).wav")
        let shape: [String: Any] = [AVFormatIDKey: kAudioFormatLinearPCM, AVSampleRateKey: 16000, AVNumberOfChannelsKey: 1,
                                    AVLinearPCMBitDepthKey: 16, AVLinearPCMIsFloatKey: false]
        guard let r = try? AVAudioRecorder(url: url, settings: shape), r.record() else {
            _ = talk.escape()
            return badge.show(.problem("Microphone unavailable"), for: 3)
        }
        r.isMeteringEnabled = true
        (recorder, file) = (r, url)
        escape?.on(code: kVK_Escape)
        badge.show(.listening(0))
        meter = Timer.scheduledTimer(withTimeInterval: 0.06, repeats: true) { [weak self] _ in
            guard let self, let r = self.recorder else { return }
            r.updateMeters()
            self.badge.show(.listening(max(0, min(1, (r.averagePower(forChannel: 0) + 50) / 40))))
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
        stopRecorder()
        guard let f = file else { return badge.gone() }
        writing = true
        badge.show(.writing)
        DispatchQueue.global(qos: .userInitiated).async {
            let got = Self.read(f, lm: self.config.lm, source: "dictation, \(mic)")
            DispatchQueue.main.async {
                self.writing = false
                self.cleanUp()
                switch got {
                case .success(let text): self.place(text)
                case .failure(let why): self.badge.show(.problem(why.words), for: 3)
                }
            }
        }
    }

    struct Failed: Error { let words: String }

    /// The words in a recording, from `lm hear`, which also keeps the audio and logs the run.
    static func read(_ f: URL, lm: String, source: String) -> Result<String, Failed> {
        let p = Process(), pipe = Pipe()
        p.executableURL = URL(fileURLWithPath: lm)
        p.arguments = ["hear", f.path, "--json", "--source", source]
        var env = ProcessInfo.processInfo.environment
        env["PATH"] = "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
        p.environment = env
        p.standardOutput = pipe
        p.standardInput = FileHandle.nullDevice
        guard (try? p.run()) != nil else { return .failure(Failed(words: "lm not found")) }
        let data = pipe.fileHandleForReading.readDataToEndOfFile()
        p.waitUntilExit()
        guard let reply = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any] else {
            return .failure(Failed(words: "lm hear failed"))
        }
        if reply["ok"] as? Bool == true, let text = reply["text"] as? String {
            return .success(text.trimmingCharacters(in: .whitespacesAndNewlines))
        }
        return .failure(Failed(words: reply["error"] as? String == "no_speech" ? "No speech" : "lm hear failed"))
    }

    func place(_ text: String) {
        guard AXIsProcessTrusted() else {
            NSPasteboard.general.clearContents()
            NSPasteboard.general.setString(text, forType: .string)
            return badge.show(.copied, for: 4)
        }
        badge.gone()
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
    }

    /// What `lm hear key` shows: written to a file because this program has no window to ask.
    func report() {
        let mic: String
        switch AVCaptureDevice.authorizationStatus(for: .audio) {
        case .authorized: mic = "allowed"
        case .notDetermined: mic = "not asked yet"
        default: mic = "refused"
        }
        let row: [String: Any] = ["pid": ProcessInfo.processInfo.processIdentifier, "key": config.name, "microphone": mic,
                                  "accessibility": AXIsProcessTrusted(), "ready": config.bare ? watching : registered]
        if let d = try? JSONSerialization.data(withJSONObject: row, options: [.sortedKeys]) {
            try? d.write(to: URL(fileURLWithPath: config.status), options: .atomic)
        }
    }
}

func picture(_ file: String, _ state: String) {
    _ = NSApplication.shared
    let view = BadgeView(frame: .zero)
    view.badge = ["listening": .listening(0.7), "writing": .writing, "copied": .copied][state] ?? .problem(state)
    view.frame = NSRect(origin: .zero, size: view.fitting)
    guard let rep = view.bitmapImageRepForCachingDisplay(in: view.bounds) else { exit(1) }
    view.cacheDisplay(in: view.bounds, to: rep)
    try? rep.representation(using: .png, properties: [:])?.write(to: URL(fileURLWithPath: file))
}

let args = Array(CommandLine.arguments.dropFirst())
if args.first == "--replay" {
    replay(args.count > 1 ? args[1] : "", bare: args.contains("--bare"))
} else if args.first == "--picture", args.count > 2 {
    picture(args[1], args[2])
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
