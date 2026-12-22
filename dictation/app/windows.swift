// The two windows of dictation, one on the screen at a time.
//
// The floater sits near the bottom of the screen and never takes the keyboard. The list floats too, keeps
// its size and place, takes keys when it is clicked or opened, and is resized by the kit's glowing edge.
// Neither one makes this program the active app; only its Dock icon does that.

import AppKit
import SwiftUI

final class Panel: NSPanel {
    var keys: (NSEvent, Bool) -> Bool = { _, _ in false }      // the event, and whether a text box has the cursor
    var escape: () -> Void = {}
    var offers: () -> NSMenu? = { nil }     // for a right click on words that can be selected, where macOS would show its own
    var grip: CGFloat = 0                   // how far down from its top it moves by a drag, its words and buttons included
    private var from: NSPoint?, moving = false
    private var early: [NSEvent]?           // keys pressed while a box was opening, typed into it once its cursor has settled
    private var opening = 0
    override var canBecomeKey: Bool { true }
    /// Words that can be selected but not written in. SwiftUI draws them with a view of its own, known only by its name.
    func words(at p: NSPoint) -> NSView? {
        guard let v = contentView?.hitTest(p) else { return nil }
        if let box = v as? NSTextField { return box.isEditable ? nil : v }
        if let text = v as? NSTextView { return text.isEditable ? nil : v }
        return String(describing: type(of: v)).contains("TextInteraction") ? v : nil
    }
    private var typing: Bool { firstResponder is NSTextView && (firstResponder as? NSTextView)?.isFieldEditor == true }
    override func cancelOperation(_ sender: Any?) { escape() }
    override func performKeyEquivalent(with e: NSEvent) -> Bool { typing && edit(e) || keys(e, typing) || super.performKeyEquivalent(with: e) }

    /// Put the cursor in the box that just opened. In a panel that was given the keyboard a moment ago, SwiftUI's own way leaves it
    /// on the first button instead, or hands it back to the panel while the box is still being laid out. So this looks for two
    /// seconds, since a busy Mac is slow to draw the box, and is done once the cursor has stayed for a third of one.
    func takeCursor() {
        opening += 1
        early = early ?? []
        takeCursor(60, stayed: 0, opening)
    }
    private func takeCursor(_ tries: Int, stayed: Int, _ mine: Int) {
        guard mine == opening else { return }
        guard tries > 0, stayed < 10 else { return early = nil }
        func boxes(_ v: NSView) -> [NSTextField] { (v as? NSTextField).map { $0.isEditable && $0.placeholderString != "Search" ? [$0] : [] } ?? v.subviews.flatMap(boxes) }
        if !typing, let box = contentView.map(boxes)?.last, makeFirstResponder(box) {
            toEnd()
        }
        let on = typing
        if on && stayed == 2, let keys = early {
            early = nil
            toEnd()
            keys.forEach(sendEvent)
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.03) { self.takeCursor(tries - 1, stayed: on ? stayed + 1 : 0, mine) }
    }
    /// No box is opening any more, so keys go where they always do.
    func settled() { (opening, early) = (opening + 1, nil) }
    private func toEnd() { (firstResponder as? NSTextView).map { $0.setSelectedRange(NSRange(location: ($0.string as NSString).length, length: 0)) } }

    /// Undo, cut, copy, paste and select all, straight to the box being typed in. The menu bar does this only for the app in front.
    private func edit(_ e: NSEvent) -> Bool {
        let flags = e.modifierFlags.intersection([.command, .shift, .option, .control])
        guard flags == .command || flags == [.command, .shift], let box = firstResponder as? NSTextView else { return false }
        switch (e.charactersIgnoringModifiers?.lowercased(), flags.contains(.shift)) {
        case ("a", false): box.selectAll(nil)
        case ("x", false): box.cut(nil)
        case ("c", false): box.copy(nil)
        case ("v", false): box.pasteAsPlainText(nil)
        case ("z", let again):
            guard let undo = box.undoManager else { return false }
            guard again ? undo.canRedo : undo.canUndo else { return true }
            again ? undo.redo() : undo.undo()
            box.didChangeText()                 // or what is saved would still be the words from before
        default: return false
        }
        return true
    }
    override func sendEvent(_ e: NSEvent) {
        if e.type == .keyDown && early != nil {
            if e.keyCode != 53 { return early!.append(e) }
            settled()
        }
        if e.type == .keyDown && !e.modifierFlags.contains(.command) && keys(e, typing) { return }
        // With macOS keyboard navigation on, a button can hold the keyboard, and a space typed for a box would press it: once that
        // started a recording. Every button here has a key of its own, so none is pressed this way.
        if [.keyDown, .keyUp].contains(e.type) && !typing && ([36, 49, 76].contains(e.keyCode) || [" ", "\r"].contains(e.characters)) { return }
        if e.type == .rightMouseDown || e.type == .leftMouseDown && e.modifierFlags.contains(.control) {
            if let under = words(at: e.locationInWindow), let menu = offers() { return NSMenu.popUpContextMenu(menu, with: e, for: under) }
        }
        if grip > 0 && drag(e) { return }
        super.sendEvent(e)
    }

    /// macOS moves a window by its background only where nothing under the pointer wants the press, and words and
    /// buttons do. So a press that travels a few points becomes a move here, and whatever was pressed is let go of.
    private func drag(_ e: NSEvent) -> Bool {
        switch e.type {
        case .leftMouseDown:
            let under = contentView?.hitTest(e.locationInWindow)
            let held = under is TrackView || under is NSText || under is NSTextField || under is ResizeEdge
            from = held || frame.height - e.locationInWindow.y > grip ? nil : e.locationInWindow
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
    let big = Panel(contentRect: ResizeEdge.windowFrame(for: NSRect(x: 0, y: 0, width: 420, height: 560)), styleMask: [.borderless, .nonactivatingPanel], backing: .buffered, defer: false)
    private let card = NSView(frame: NSRect(x: 0, y: 0, width: 420, height: 560))         // the list, inside its edge
    let host: NSHostingView<FloaterView>
    var shown = Shape.closed
    var unseen = false                      // a rehearsal, which puts nothing on the screen
    var inside: () -> Bool = { false }      // whether the main window is showing this dictation, so the small panel stays away
    var main: () -> NSWindow? = { nil }     // the main window, while it has the keyboard
    var reading: () -> Bool = { false }     // the main window is open on its history, in front or not
    var solid: CGFloat = 1                  // how much of a shown window can be seen; the timing check hardly shows it
    var placing = false
    private let glide = Glide()
    private var tip: Tip?
    private static let place = "floaterPlace", frame = "DictationList"

    override init() {
        host = NSHostingView(rootView: FloaterView(s: s))
        super.init()
        s.resized = { [weak self] in self?.refit() }
        // macOS selects everything in a box that gets the cursor, and then one key would replace all of it.
        s.toEnd = { [weak self] in
            DispatchQueue.main.async {
                guard let self, let box = (self.main() ?? (self.shown == .list ? self.big : self.small)).firstResponder as? NSTextView else { return }
                box.setSelectedRange(NSRange(location: (box.string as NSString).length, length: 0))
            }
        }
        // Inside a plain view: as the window's own content it would force the window to its new size at once, with no easing.
        let holder = NSView()
        host.autoresizingMask = [.width, .height]
        holder.addSubview(host)
        small.contentView = holder
        small.keys = { [weak self] e, typing in self?.floaterKey(e, typing) ?? false }
        (small.title, small.grip) = ("zdictator", .infinity)
        fill()
        let edge = ResizeEdge(card)
        (edge.cornerRadius, edge.minimum) = (Look.radius, NSSize(width: 340, height: 320))
        edge.ended = { [weak self] in self?.big.saveFrame(usingName: Self.frame) }
        big.contentView = edge
        (big.title, big.grip, big.isReleasedWhenClosed) = ("zdictator history", ResizeEdge.outside + 46, false)
        for p in [small, big] {
            (p.isOpaque, p.backgroundColor, p.hasShadow, p.isMovableByWindowBackground) = (false, .clear, true, false)
            (p.level, p.hidesOnDeactivate, p.becomesKeyOnlyIfNeeded) = (.floating, false, true)
            p.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary]
            p.animationBehavior = .none
            p.delegate = self
            p.escape = { [weak self] in self?.back() }
        }
        small.level = .statusBar
        tip = Tip(s.hint)
        big.keys = { [weak self] e, typing in self?.key(e, typing) ?? false }
        big.offers = { [weak self] in self.flatMap { w in w.s.found.first { $0.id == w.s.picked }.map(w.menu) } }
        // Forced, or macOS would put back only the place of a window that has no resizing of its own. And a screen that has gone away
        // would leave it out of sight.
        if !big.setFrameUsingName(Self.frame, force: true) || !NSScreen.screens.contains(where: { $0.visibleFrame.intersects(big.frame.insetBy(dx: 60, dy: 60)) }) { big.setFrameOrigin(corner()) }
        big.setFrameAutosaveName(Self.frame)
    }

    /// Draw the list again, at the text size in use.
    private func fill() {
        let v = NSHostingView(rootView: ListView(s: s))
        (v.frame, v.autoresizingMask, v.sizingOptions) = (card.bounds, [.width, .height], [])
        card.subviews = [v]
    }

    /// The same choices as the right click on any other part of a row.
    private func menu(_ e: Entry) -> NSMenu {
        let out = NSMenu()
        for (i, group) in s.choices(e).enumerated() {
            if i > 0 { out.addItem(.separator()) }
            for c in group {
                let item = NSMenuItem(title: c.title, action: #selector(chose), keyEquivalent: "")
                (item.target, item.representedObject) = (self, c.press)
                out.addItem(item)
            }
        }
        return out
    }
    @objc private func chose(_ i: NSMenuItem) { if let p = i.representedObject as? Press { s.press(p) } }

    var number: Int { (shown == .list ? big : small).windowNumber }
    var frame: NSRect? { shown == .closed ? nil : shown == .list ? ResizeEdge.contentFrame(for: big.frame) : small.frame }
    var hasKeyboard: Bool { small.isKeyWindow || big.isKeyWindow }

    /// Put the machine on the screen: the right window, at the right size.
    func draw(_ m: Machine) {
        guard !unseen else { return s.m = m }
        let was = shown
        if let e = m.phase.entry, e.id != s.m.phase.entry?.id { s.picked = e.id }
        (s.m, shown) = (m, m.shape)
        if m.shape == .closed || m.phase.capturing { s.player.close() }       // never into an open microphone
        if m.shape != .list && main() == nil && !reading() { (s.search, s.picked, s.hint.words) = ("", nil, "") }
        if m.shape == .closed && !reading() || m.phase.capturing {
            let box = s.noting != nil || s.fixing != nil || s.changing != nil
            (s.noting, s.fixing, s.learned, s.changing, s.pointed) = (nil, nil, nil, nil, nil)
            if box && was == .floater && small.isKeyWindow { yield() }          // or the new words would find no cursor to go to
        }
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
                if self.inside() { return self.small.orderOut(nil) }
                let there = was == .floater && self.small.isVisible
                self.fit(eased: there)
                if !there { self.fade(self.small, out: false) }
            }
        }
    }

    /// Show the list at once, for timing it.
    func present() { (shown, big.alphaValue) = (.list, 0.01); big.orderFrontRegardless() }

    /// Everything again at the text size the owner just picked.
    func resize() {
        host.rootView = FloaterView(s: s)
        fill()
        refit()
    }

    /// Make room when something opened inside the floater.
    func refit() { if shown == .floater && small.isVisible { DispatchQueue.main.async { self.fit(eased: true) } } }

    /// Give the keyboard to the window on the screen, for the note and the correction.
    func type() {
        if let w = main() {                 // the history in the main window has the same boxes
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.08) { if self.s.changing != nil || self.s.fixing != nil || self.s.noting != nil { Self.takeCursor(in: w) } }
            return
        }
        let p = shown == .list ? big : small
        p.makeKeyAndOrderFront(nil)
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.08) { if self.s.changing != nil || self.s.fixing != nil || self.s.noting != nil { p.takeCursor() } }
    }

    /// Put the cursor in the last box of an ordinary window, trying for as long as the box takes to appear.
    private static func takeCursor(in w: NSWindow, _ tries: Int = 30) {
        func boxes(_ v: NSView) -> [NSTextField] { (v as? NSTextField).map { $0.isEditable && $0.placeholderString != "Search" ? [$0] : [] } ?? v.subviews.flatMap(boxes) }
        guard tries > 0, (w.firstResponder as? NSTextView)?.isEditable != true else { return }
        if let box = w.contentView.map(boxes)?.last, w.makeFirstResponder(box) { return (w.firstResponder as? NSTextView)?.setSelectedRange(NSRange(location: (box.stringValue as NSString).length, length: 0)) ?? () }
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.03) { takeCursor(in: w, tries - 1) }
    }

    /// Give the list the keyboard, for someone who opened it to use it.
    func focus() { if shown == .list { big.makeKeyAndOrderFront(nil) } }

    /// Let go of the keyboard so that typed words land in the app behind.
    func yield() {
        for p in [small, big] where p.isKeyWindow { p.orderOut(nil); p.orderFrontRegardless() }
    }

    private func fade(_ p: NSPanel, out: Bool) {
        if !out { (p.alphaValue) = 0; p.orderFrontRegardless() }
        let done = { if out { p.orderOut(nil); p.alphaValue = 1 } }
        guard Look.move(1) != nil else { p.alphaValue = solid; return done() }
        NSAnimationContext.runAnimationGroup({ c in
            (c.duration, c.timingFunction) = (out ? Look.fast : Look.slow, CAMediaTimingFunction(controlPoints: 0.2, 0, 0, 1))
            p.animator().alphaValue = out ? 0 : solid
        }, completionHandler: { if out && (p === self.small ? self.shown != .floater : self.shown != .list) { done() } })
    }

    /// Escape leaves the box being written in, then clears the search, then closes.
    private func back() { s.writing ? s.press(.leave) : s.search.isEmpty ? s.press(.close) : (s.search = "") }

    /// The floater has the keyboard only after a click on it or while something is typed there.
    private func floaterKey(_ e: NSEvent, _ typing: Bool) -> Bool {
        guard let entry = s.m.phase.entry, !s.writing else { return shared(e) }
        if e.modifierFlags.contains(.command) {
            if e.charactersIgnoringModifiers == "c" && !entry.unwritten { s.press(.send(.clipboard, entry)); return true }
            return shared(e)
        }
        if s.player.id != nil, e.keyCode == 123 || e.keyCode == 124 { s.player.seek(s.player.at + (e.keyCode == 123 ? -2 : 2)); return true }
        switch e.charactersIgnoringModifiers {
        case "e" where !entry.unwritten: s.press(.fix(entry))
        case "m": s.press(.flag(entry))
        case " " where entry.audio != nil: s.press(.play(entry))
        default: return false
        }
        return true
    }

    /// The keys that mean the same in both windows.
    private func shared(_ e: NSEvent) -> Bool {
        guard e.modifierFlags.contains(.command) else { return false }
        switch e.charactersIgnoringModifiers {
        case "w": s.press(.close)
        case ",": s.press(.settings)
        case "o": s.press(.studio(nil))
        case "/", "?": keysShown()
        case "=", "+": s.press(.size(1))
        case "-": s.press(.size(-1))
        case "0": s.press(.size(0))
        default: return false
        }
        return true
    }

    /// The list of keys beside its icon, until the same press or any other.
    private func keysShown() {
        let words = shown == .list ? Keys.list : Keys.floater, on = s.hint.words == words, f = frame ?? .zero
        (s.hint.rich, s.hint.at) = (nil, NSPoint(x: f.maxX - 70.pt, y: f.maxY - 16.pt))
        s.hint.words = on ? "" : words
        s.hint.at = nil
    }

    func key(_ e: NSEvent, _ typing: Bool) -> Bool {
        let command = e.modifierFlags.intersection(.deviceIndependentFlagsMask).contains(.command)
        if s.hint.words == Keys.list && !(command && ["/", "?"].contains(e.charactersIgnoringModifiers)) {
            s.hint.words = ""
            if e.keyCode == 53 { return true }
        }
        let picked = s.found.first { $0.id == s.picked }
        if command {
            switch e.charactersIgnoringModifiers {
            case "f", "k", "l": s.searching += 1; return true
            case "c" where !typing && picked?.unwritten == false: s.press(.send(.clipboard, picked!)); return true
            case "z" where !typing && s.removed != nil: s.press(.undelete); return true
            default: return shared(e)
            }
        }
        if s.writing { return false }                           // every other key is for the note or the correction
        switch Int(e.keyCode) {
        case 125: s.move(1); return true                        // down
        case 126: s.move(-1); return true                       // up
        case 53: back(); return true                            // escape
        case 123 where !typing && s.player.id != nil: s.player.seek(s.player.at - 2); return true     // left and right
        case 124 where !typing && s.player.id != nil: s.player.seek(s.player.at + 2); return true
        // From the search box, return goes to the row found. Typing its words into another app takes a second one.
        case 36 where typing: big.makeFirstResponder(nil); return true
        case 36 where picked != nil: s.press(picked!.unwritten ? .rescue(picked!) : .send(.cursor, picked!)); return true
        default: break
        }
        guard !typing else { return false }
        switch e.charactersIgnoringModifiers {
        case "j": s.move(1)
        case "k": s.move(-1)
        case "e" where picked?.unwritten == false: s.press(.fix(picked!))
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
