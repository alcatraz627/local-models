// The two windows of dictation, one on the screen at a time, and pictures of them for checking.
//
// The floater sits near the bottom of the screen and never takes the keyboard. The list is an
// ordinary titled window that floats, keeps its size and place, and takes keys when it is clicked or
// opened. Neither one makes this program the active app; only its Dock icon does that.

import AppKit
import SwiftUI

private final class Panel: NSPanel {
    var keys: (NSEvent, Bool) -> Bool = { _, _ in false }      // the event, and whether a text box has the cursor
    var escape: () -> Void = {}
    var drags = false                       // moves by a drag from anywhere, its words and buttons included
    private var from: NSPoint?, moving = false
    override var canBecomeKey: Bool { true }
    private var typing: Bool { firstResponder is NSTextView && (firstResponder as? NSTextView)?.isFieldEditor == true }
    override func cancelOperation(_ sender: Any?) { escape() }
    override func performKeyEquivalent(with e: NSEvent) -> Bool { keys(e, typing) || super.performKeyEquivalent(with: e) }
    override func sendEvent(_ e: NSEvent) {
        if e.type == .keyDown && !e.modifierFlags.contains(.command) && keys(e, typing) { return }
        if drags && drag(e) { return }
        super.sendEvent(e)
    }

    /// macOS moves a window by its background only where nothing under the pointer wants the press, and words and
    /// buttons do. So a press that travels a few points becomes a move here, and whatever was pressed is let go of.
    private func drag(_ e: NSEvent) -> Bool {
        switch e.type {
        case .leftMouseDown:
            let under = contentView?.hitTest(e.locationInWindow)
            from = under is TrackView || under is NSText || under is NSTextField ? nil : e.locationInWindow
            moving = false
        case .leftMouseDragged:
            guard let from else { return false }
            let (dx, dy) = (e.locationInWindow.x - from.x, e.locationInWindow.y - from.y)
            if !moving && hypot(dx, dy) < 4 { return true }
            if !moving, let away = NSEvent.mouseEvent(with: .leftMouseUp, location: NSPoint(x: -9999, y: -9999), modifierFlags: [], timestamp: e.timestamp,
                                                      windowNumber: windowNumber, context: nil, eventNumber: 0, clickCount: 1, pressure: 0) { super.sendEvent(away) }
            moving = true
            setFrameOrigin(NSPoint(x: frame.minX + dx, y: frame.minY + dy))
            return true
        case .leftMouseUp:
            defer { (from, moving) = (nil, false) }
            return moving
        default: break
        }
        return false
    }
}

final class Windows: NSObject, NSWindowDelegate {
    let s = Showing()
    private let small = Panel(contentRect: .zero, styleMask: [.borderless, .nonactivatingPanel], backing: .buffered, defer: false)
    private let big = Panel(contentRect: NSRect(x: 0, y: 0, width: 420, height: 560),
                            styleMask: [.titled, .closable, .resizable, .fullSizeContentView, .nonactivatingPanel], backing: .buffered, defer: false)
    private let host: NSHostingView<FloaterView>
    private var shown = Shape.closed
    var unseen = false                      // a rehearsal, which puts nothing on the screen
    private var placing = false
    private static let place = "floaterPlace", frame = "DictationList"

    override init() {
        host = NSHostingView(rootView: FloaterView(s: s))
        super.init()
        small.contentView = host
        (small.isOpaque, small.backgroundColor, small.hasShadow) = (false, .clear, true)
        (small.isMovableByWindowBackground, small.drags, small.title) = (false, true, "Dictation")
        big.contentView = NSHostingView(rootView: ListView(s: s))
        (big.title, big.titlebarAppearsTransparent, big.isMovableByWindowBackground) = ("Dictation", true, true)
        (big.minSize, big.isReleasedWhenClosed) = (NSSize(width: 340, height: 320), false)
        big.standardWindowButton(.miniaturizeButton)?.isHidden = true
        big.standardWindowButton(.zoomButton)?.isHidden = true
        for p in [small, big] {
            (p.level, p.hidesOnDeactivate, p.becomesKeyOnlyIfNeeded) = (.floating, false, true)
            p.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary]
            p.animationBehavior = .none
            p.delegate = self
            p.escape = { [weak self] in self?.back() }
        }
        small.level = .statusBar
        big.keys = { [weak self] e, typing in self?.key(e, typing) ?? false }
        if !big.setFrameUsingName(Self.frame) { big.setFrameOrigin(corner()) }
        big.setFrameAutosaveName(Self.frame)
    }

    var number: Int { (shown == .list ? big : small).windowNumber }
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
    var hasKeyboard: Bool { small.isKeyWindow || big.isKeyWindow }

    /// Put the machine on the screen: the right window, at the right size.
    func draw(_ m: Machine) {
        guard !unseen else { return s.m = m }
        let was = shown
        if let e = m.phase.entry, e.id != s.m.phase.entry?.id { s.picked = e.id }
        (s.m, shown) = (m, m.shape)
        if m.shape == .closed || m.phase.capturing { s.player.close() }       // never into an open microphone
        if m.shape != .list { (s.search, s.picked, s.hint, s.removing) = ("", nil, "", nil) }
        if m.shape == .closed || m.phase.capturing { s.noting = nil }
        if was != m.shape {
            if was == .floater { fade(small, out: true) }
            if was == .list { fade(big, out: true) }
        }
        switch m.shape {
        case .closed: break
        case .list where was != .list: fade(big, out: false)
        case .list: break
        case .floater:
            DispatchQueue.main.async {
                guard self.shown == .floater else { return }
                self.fit()
                if was != .floater { self.fade(self.small, out: false) }
            }
        }
    }

    /// Make room when something opened inside the floater.
    func refit() { if shown == .floater { DispatchQueue.main.async { self.fit() } } }

    /// Give the keyboard to the window on the screen, for the note box.
    func type() { (shown == .list ? big : small).makeKeyAndOrderFront(nil) }

    /// Give the list the keyboard, for someone who opened it to use it.
    func focus() { if shown == .list { big.makeKeyAndOrderFront(nil) } }

    /// Let go of the keyboard so that typed words land in the app behind.
    func yield() {
        for p in [small, big] where p.isKeyWindow { p.orderOut(nil); p.orderFrontRegardless() }
    }

    private func fade(_ p: NSPanel, out: Bool) {
        if !out { (p.alphaValue) = 0; p.orderFrontRegardless() }
        let done = { if out { p.orderOut(nil); p.alphaValue = 1 } }
        guard Look.move(1) != nil else { p.alphaValue = 1; return done() }
        NSAnimationContext.runAnimationGroup({ c in
            (c.duration, c.timingFunction) = (out ? Look.fast : Look.slow, CAMediaTimingFunction(controlPoints: 0.2, 0, 0, 1))
            p.animator().alphaValue = out ? 0 : 1
        }, completionHandler: { if out && (p === self.small ? self.shown != .floater : self.shown != .list) { done() } })
    }

    /// Escape clears the search, then closes.
    private func back() { s.search.isEmpty ? s.press(.close) : (s.search = "") }

    private func key(_ e: NSEvent, _ typing: Bool) -> Bool {
        let command = e.modifierFlags.intersection(.deviceIndependentFlagsMask).contains(.command)
        let picked = s.found.first { $0.id == s.picked }
        if command {
            switch e.charactersIgnoringModifiers {
            case "f", "l": s.searching += 1; return true
            case "c" where !typing && picked?.unwritten == false: s.press(.send(.clipboard, picked!)); return true
            case "w": s.press(.close); return true
            default: return false
            }
        }
        switch Int(e.keyCode) {
        case 125: s.move(1); return true                        // down
        case 126: s.move(-1); return true                       // up
        case 53: back(); return true                            // escape
        case 123 where !typing && s.player.id != nil: s.player.seek(s.player.at - 2); return true     // left and right
        case 124 where !typing && s.player.id != nil: s.player.seek(s.player.at + 2); return true
        case 36 where picked != nil: s.press(picked!.unwritten ? .rescue(picked!) : .send(.cursor, picked!)); return true
        default: break
        }
        guard !typing else { return false }
        switch e.charactersIgnoringModifiers {
        case "j": s.move(1)
        case "k": s.move(-1)
        case "m" where picked != nil: s.press(.flag(picked!))
        case " " where picked?.audio != nil: s.press(.play(picked!))
        case "/": s.searching += 1
        case "\u{7F}" where picked != nil: s.press(.delete(picked!))
        default: return false
        }
        return true
    }

    /// Fit the floater to what it shows, with its lower edge where it was.
    private func fit() {
        host.layoutSubtreeIfNeeded()
        let size = host.fittingSize
        let foot = small.isVisible ? NSPoint(x: small.frame.midX, y: small.frame.minY) : home()
        let here = NSScreen.screens.first { $0.frame.contains(foot) } ?? NSScreen.main
        var at = NSRect(x: foot.x - size.width / 2, y: foot.y, width: size.width, height: size.height)
        if let v = here?.visibleFrame {
            at.origin.x = min(max(at.minX, v.minX + 8), v.maxX - size.width - 8)
            at.origin.y = min(max(at.minY, v.minY + 8), v.maxY - size.height - 8)
        }
        placing = true
        small.setFrame(at, display: true)
        placing = false
        small.invalidateShadow()
    }

    private var screen: NSRect {
        (NSScreen.screens.first { NSMouseInRect(NSEvent.mouseLocation, $0.frame, false) } ?? NSScreen.main)?.visibleFrame ?? .zero
    }

    private func home() -> NSPoint {
        let v = screen
        if let kept = UserDefaults.standard.array(forKey: Self.place) as? [Double], kept.count == 2 {
            return NSPoint(x: v.minX + v.width * kept[0], y: v.minY + v.height * kept[1])
        }
        return NSPoint(x: v.midX, y: v.minY + 72)
    }

    private func corner() -> NSPoint { NSPoint(x: screen.maxX - big.frame.width - 24, y: screen.minY + 72) }

    func windowDidMove(_ n: Notification) {
        guard !placing, n.object as? NSWindow === small, NSEvent.pressedMouseButtons != 0, let v = small.screen?.visibleFrame, v.width > 0 else { return }
        UserDefaults.standard.set([(small.frame.midX - v.minX) / v.width, (small.frame.minY - v.minY) / v.height], forKey: Self.place)
    }

    func windowShouldClose(_ w: NSWindow) -> Bool {
        s.press(.close)
        return false
    }
}

// MARK: - Pictures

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
    (s.rows, s.level, s.seconds, s.keys, s.target, s.mic) = (said, 0.7, 5, "fn or right ⌥", "Ghostty", "MacBook Pro Microphone")
    var m = Machine()
    func run(_ events: Event...) { for e in events { _ = m.on(e) } }
    let name = state.hasPrefix("list-") ? String(state.dropFirst(5)) : state
    if name != state || state == "list" { run(.open(.list)) } else { run(.open(.floater)) }
    switch name {
    case "idle", "list": break
    case "armed": run(.down(0)); s.level = 0.05
    case "silent": run(.down(0), .quiet); s.level = 0
    case "listening": run(.down(0), .voice)
    case "handsfree": run(.start(0), .voice)
    case "writing": run(.start(0), .stop)
    case "ready": run(.start(0), .stop, .heard(waiting, 1)); (s.rows[0], s.picked) = (waiting, "a")
    case "typed": run(.start(0), .stop, .heard(said[0], 1))
    case "drafted": run(.start(0), .stop, .heard(said[1], 1))
    case "sorting": run(.start(0), .stop, .heard(said[0], 1)); s.busy = said[0].id
    case "doubt": run(.start(0), .stop, .doubted(Entry(text: "Selamat pagi, apa kabar?", to: "Not typed", language: "Malay"), 1))
    case "flagged", "noting":
        var e = said[0]
        e.flag = name == "flagged" ? "It wrote slash as a word" : ""
        run(.start(0), .stop, .heard(e, 1)); s.rows[0] = e
        if name == "noting" { s.noting = e.id }
    case "dropped": run(.start(0), .voice, .escape(42), .unwritten(lost, "", 1)); s.rows.insert(lost, at: 0)
    case "unanswered":
        let e = Entry(id: "e", at: noon, text: "", to: "No answer from lm hear", seconds: 12, audio: "x")
        run(.start(0), .stop, .unwritten(e, "Run lm doctor", 1)); s.rows.insert(e, at: 0)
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
    case "removing": (s.picked, s.removing) = ("b", "b")
    case "empty": s.rows = []
    case "nomatch": s.search = "giraffe"
    case "search": (s.search, s.picked) = ("the", "c")
    default: FileHandle.standardError.write(Data("no such state: \(state)\n".utf8)); exit(2)
    }
    if let e = m.phase.entry { s.picked = e.id }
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
    guard let rep = view.bitmapImageRepForCachingDisplay(in: view.bounds) else { exit(1) }
    view.cacheDisplay(in: view.bounds, to: rep)
    try? rep.representation(using: .png, properties: [:])?.write(to: URL(fileURLWithPath: file))
}

/// One state drawn to a PNG without showing it, so every state can be looked at.
func picture(_ file: String, _ state: String, light: Bool) {
    _ = NSApplication.shared
    let s = Showing()
    sample(state, s)
    if s.m.shape == .list { return write(NSHostingView(rootView: ListView(s: s, plain: true)), NSSize(width: 420, height: 480), to: file, light: light) }
    let view = NSHostingView(rootView: FloaterView(s: s, plain: true))
    view.appearance = NSAppearance(named: light ? .aqua : .darkAqua)
    write(view, view.fittingSize, to: file, light: light)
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
        Timer.scheduledTimer(withTimeInterval: 0.06, repeats: true) { _ in t += 0.06; w.s.level = Float(0.5 + 0.45 * sin(t * 5) * sin(t * 1.3)) }
    }
    DispatchQueue.main.asyncAfter(deadline: .now() + 0.6) { print(w.number); fflush(stdout) }     // for screencapture -l
    DispatchQueue.main.asyncAfter(deadline: .now() + seconds) { exit(0) }
    withExtendedLifetime(w) { app.run() }
}
