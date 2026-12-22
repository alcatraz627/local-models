// The two windows of dictation, one on the screen at a time.
//
// The floater sits near the bottom of the screen and never takes the keyboard. The list is an
// ordinary titled window that floats, keeps its size and place, and takes keys when it is clicked or
// opened. Neither one makes this program the active app; only its Dock icon does that.

import AppKit
import SwiftUI

final class Panel: NSPanel {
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

/// Moves a window to a new size, one step for each frame the display draws. AppKit's own window animation draws about
/// sixteen a second, which shows.
private final class Glide: NSObject {
    private(set) var aim: NSRect?           // where it is going, while it is on its way
    private weak var window: NSWindow?
    private var link: CADisplayLink?
    private var from = NSRect.zero, began = 0.0
    private var done: () -> Void = {}

    func run(_ w: NSWindow, to: NSRect, _ then: @escaping () -> Void) {
        (window, from, aim, done, began) = (w, w.frame, to, then, CACurrentMediaTime())
        link = w.displayLink(target: self, selector: #selector(step))
        link?.add(to: .main, forMode: .common)
    }

    func stop() {
        link?.invalidate()
        (link, aim) = (nil, nil)
    }

    @objc private func step() {
        guard let window, let to = aim else { return stop() }
        let t = min((CACurrentMediaTime() - began) / Look.slow, 1), part = 1 - pow(1 - t, 4)       // quick, then settling
        func mix(_ a: CGFloat, _ b: CGFloat) -> CGFloat { a + (b - a) * part }
        window.setFrame(NSRect(x: mix(from.minX, to.minX), y: mix(from.minY, to.minY), width: mix(from.width, to.width), height: mix(from.height, to.height)), display: true)
        window.invalidateShadow()
        if t == 1 {
            stop()
            done()
        }
    }
}

final class Windows: NSObject, NSWindowDelegate {
    let s = Showing()
    let small = Panel(contentRect: .zero, styleMask: [.borderless, .nonactivatingPanel], backing: .buffered, defer: false)
    let big = Panel(contentRect: NSRect(x: 0, y: 0, width: 420, height: 560),
                            styleMask: [.titled, .closable, .resizable, .fullSizeContentView, .nonactivatingPanel], backing: .buffered, defer: false)
    let host: NSHostingView<FloaterView>
    var shown = Shape.closed
    var unseen = false                      // a rehearsal, which puts nothing on the screen
    var placing = false
    private let glide = Glide()
    private static let place = "floaterPlace", frame = "DictationList"

    override init() {
        host = NSHostingView(rootView: FloaterView(s: s))
        super.init()
        // Inside a plain view: as the window's own content it would force the window to its new size at once, with no easing.
        let holder = NSView()
        host.autoresizingMask = [.width, .height]
        holder.addSubview(host)
        small.contentView = holder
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
    var hasKeyboard: Bool { small.isKeyWindow || big.isKeyWindow }

    /// Put the machine on the screen: the right window, at the right size.
    func draw(_ m: Machine) {
        guard !unseen else { return s.m = m }
        let was = shown
        if let e = m.phase.entry, e.id != s.m.phase.entry?.id { s.picked = e.id }
        (s.m, shown) = (m, m.shape)
        if m.shape == .closed || m.phase.capturing { s.player.close() }       // never into an open microphone
        if m.shape != .list { (s.search, s.picked, s.hint.words, s.removing) = ("", nil, "", nil) }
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
                self.fit(eased: was == .floater)
                if was != .floater { self.fade(self.small, out: false) }
            }
        }
    }

    /// Show the list at once, for timing it.
    func present() { (shown, big.alphaValue) = (.list, 0.01); big.orderFrontRegardless() }

    /// Make room when something opened inside the floater.
    func refit() { if shown == .floater { DispatchQueue.main.async { self.fit(eased: true) } } }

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

    /// Fit the floater to what it shows, with its lower edge where it was. Eased when it is already on the screen.
    func fit(eased: Bool = false) {
        host.layoutSubtreeIfNeeded()
        let size = host.intrinsicContentSize
        let was = glide.aim ?? small.frame                 // where it is going, if it is still on its way
        let foot = small.isVisible ? NSPoint(x: was.midX, y: was.minY) : home()
        let here = NSScreen.screens.first { $0.frame.contains(foot) } ?? NSScreen.main
        var at = NSRect(x: foot.x - size.width / 2, y: foot.y, width: size.width, height: size.height)
        if let v = here?.visibleFrame {
            at.origin.x = min(max(at.minX, v.minX + 8), v.maxX - size.width - 8)
            at.origin.y = min(max(at.minY, v.minY + 8), v.maxY - size.height - 8)
        }
        glide.stop()
        guard eased, Look.move(1) != nil, small.frame != at else {
            placing = true
            small.setFrame(at, display: true)
            placing = false
            return small.invalidateShadow()
        }
        placing = true
        glide.run(small, to: at) { self.placing = false }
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
