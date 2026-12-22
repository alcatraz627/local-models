// Playing a recording back: a track to move around on, and the words lighting up under it.
//
// The word times come from `lm hear times`, once for each recording. Until they arrive the track
// already plays and moves; only the light is missing.

import AppKit
import AVFoundation
import SwiftUI

/// Where a recording is, twenty times a second. Apart from the player, so that only the open track and its words redraw for it.
final class Head: ObservableObject {
    @Published fileprivate(set) var at = 0.0
    @Published var peek: Double?            // where the pointer is on the track, whose words are shown before a click
}

final class Player: NSObject, ObservableObject, AVAudioPlayerDelegate {
    @Published private(set) var id: String?         // the entry whose track is open
    @Published private(set) var running = false
    let head = Head()
    var at: Double { get { head.at } set { head.at = newValue } }
    var peek: Double? { get { head.peek } set { head.peek = newValue } }
    private(set) var length = 0.0
    private(set) var peaks: [Float] = []
    @Published private var starts: [String: [Double]] = [:]
    private var asked = Set<String>()
    private var sound: AVAudioPlayer?
    private var clock: Timer?
    var ask: (Entry, @escaping ([Double]?) -> Void) -> Void = { _, done in done(nil) }

    func open(_ e: Entry) -> Bool {
        if id == e.id { return true }
        close()
        guard let file = e.audio.map(URL.init(fileURLWithPath:)), let p = try? AVAudioPlayer(contentsOf: file) else { return false }
        p.delegate = self
        (sound, length, peaks, at, id) = (p, p.duration, Self.shape(file), 0, e.id)
        times(e)
        return true
    }

    /// Play, or pause where it is. False when there is no recording to play.
    func toggle(_ e: Entry) -> Bool {
        if id == e.id && running { pause(); return true }
        guard open(e), let sound else { return false }
        if at >= length - 0.05 { at = 0 }
        sound.currentTime = at
        running = sound.play()
        clock = Timer.scheduledTimer(withTimeInterval: 1.0 / 20, repeats: true) { [weak self] _ in
            guard let self, let s = self.sound, self.running else { return }
            self.at = s.currentTime
        }
        return running
    }

    func pause() {
        clock?.invalidate()
        sound?.pause()
        running = false
    }

    func close() {
        pause()
        (sound, id, peek, peaks) = (nil, nil, nil, [])
    }

    func seek(_ t: Double) {
        at = min(max(t, 0), length)
        sound?.currentTime = at
    }

    func audioPlayerDidFinishPlaying(_ p: AVAudioPlayer, successfully: Bool) {
        pause()
        at = length
    }

    /// Fetch the word times ahead of need, once.
    func times(_ e: Entry) {
        guard e.audio != nil, !e.unwritten, asked.insert(e.id).inserted else { return }
        ask(e) { [weak self] got in
            if let got, got.count == Self.words(e.text).count { self?.starts[e.id] = got } else { self?.asked.remove(e.id) }
        }
    }

    /// The words changed, so their times are looked up again.
    func forget(_ e: Entry) { (starts[e.id], _) = (nil, asked.remove(e.id)) }
    func know(_ e: Entry, _ s: [Double]) { starts[e.id] = s }
    func rehearse(_ e: Entry, at t: Double, of n: Double, peek p: Double?) {
        (id, running, at, length, peek) = (e.id, true, t, n, p)
        peaks = (0..<Self.bars).map { Float(abs(sin(Double($0) * 0.7) * cos(Double($0) * 0.23))) }
    }

    static func words(_ text: String) -> [Range<String.Index>] {
        text.split(whereSeparator: \.isWhitespace).map { $0.startIndex..<$0.endIndex }
    }

    /// The words with light on them: the one being said, and the ones around the pointer or around it.
    func lit(_ e: Entry) -> AttributedString {
        var out = AttributedString(e.text)
        let all = Self.words(e.text), t = peek ?? at
        guard id == e.id, let from = starts[e.id], from.count == all.count else { return out }
        out.foregroundColor = .secondary
        for (i, r) in all.enumerated() {
            guard let a = Range(r, in: out) else { continue }
            let start = from[i], end = i + 1 < from.count ? from[i + 1] : length
            if start < t + Self.near && end > t - Self.near { out[a].foregroundColor = .primary }
            if start <= t && t < end { out[a].backgroundColor = Color.accentColor.opacity(peek == nil ? 0.38 : 0.24) }
        }
        return out
    }

    static let near = 0.9, bars = 96
    /// How loud each slice of the recording is, 0 to 1.
    static func shape(_ file: URL, bars: Int = bars) -> [Float] {
        guard let f = try? AVAudioFile(forReading: file), f.length > 0,
              let b = AVAudioPCMBuffer(pcmFormat: f.processingFormat, frameCapacity: AVAudioFrameCount(f.length)),
              (try? f.read(into: b)) != nil, let x = b.floatChannelData?[0] else { return [] }
        let n = Int(b.frameLength), step = max(n / bars, 1)
        let loud = (0..<bars).map { i -> Float in
            var top: Float = 0
            for k in stride(from: i * step, to: min((i + 1) * step, n), by: 8) { top = max(top, abs(x[k])) }
            return top
        }
        let most = max(loud.max() ?? 0, 0.02)
        return loud.map { ($0 / most).squareRoot() }
    }
}

/// The track itself. An AppKit view, so that dragging on it moves through the recording and not the window.
final class TrackView: NSView {
    weak var player: Player?
    override var isFlipped: Bool { true }
    override var mouseDownCanMoveWindow: Bool { false }
    override func acceptsFirstMouse(for e: NSEvent?) -> Bool { true }
    override var intrinsicContentSize: NSSize { NSSize(width: NSView.noIntrinsicMetric, height: 26) }

    override func updateTrackingAreas() {
        super.updateTrackingAreas()
        trackingAreas.forEach(removeTrackingArea)
        addTrackingArea(NSTrackingArea(rect: bounds, options: [.activeAlways, .mouseMoved, .mouseEnteredAndExited, .inVisibleRect], owner: self))
    }

    private func time(_ e: NSEvent) -> Double {
        let x = convert(e.locationInWindow, from: nil).x
        return Double(min(max(x / max(bounds.width, 1), 0), 1)) * (player?.length ?? 0)
    }
    override func mouseMoved(with e: NSEvent) { player?.peek = time(e) }
    override func mouseExited(with e: NSEvent) { player?.peek = nil }
    override func mouseDown(with e: NSEvent) { player?.peek = nil; player?.seek(time(e)) }
    override func mouseDragged(with e: NSEvent) { player?.seek(time(e)) }

    /// Two fingers sideways move through the recording; up and down still scroll the list.
    override func scrollWheel(with e: NSEvent) {
        guard let player, abs(e.scrollingDeltaX) > abs(e.scrollingDeltaY) else { return super.scrollWheel(with: e) }
        player.peek = nil
        player.seek(player.at - Double(e.scrollingDeltaX / max(bounds.width, 1)) * player.length)
    }

    override func draw(_ dirty: NSRect) {
        guard let player, !player.peaks.isEmpty, player.length > 0 else { return }
        let n = player.peaks.count, slot = bounds.width / CGFloat(n), here = CGFloat(player.at / player.length)
        for (i, p) in player.peaks.enumerated() {
            let h = max(3, CGFloat(p) * bounds.height), done = (CGFloat(i) + 0.5) / CGFloat(n) <= here
            (done ? NSColor.controlAccentColor : NSColor.tertiaryLabelColor).setFill()
            let bar = NSRect(x: CGFloat(i) * slot, y: (bounds.height - h) / 2, width: max(slot - 1.5, 1), height: h)
            NSBezierPath(roundedRect: bar, xRadius: 1, yRadius: 1).fill()
        }
        func line(_ t: Double, _ c: NSColor) {
            c.setFill()
            NSRect(x: min(CGFloat(t / player.length) * bounds.width, bounds.width - 2), y: 0, width: 2, height: bounds.height).fill()
        }
        if let p = player.peek { line(p, .secondaryLabelColor) }
        line(player.at, .labelColor)
    }
}

struct Track: NSViewRepresentable {
    let player: Player
    @ObservedObject var head: Head
    func makeNSView(context: Context) -> TrackView {
        let v = TrackView()
        v.player = player
        return v
    }
    func updateNSView(_ v: TrackView, context: Context) { v.needsDisplay = true }
}

/// The words of an entry, lit while it plays.
struct Spoken: View {
    @ObservedObject var player: Player
    let e: Entry
    var pointed: Int?                       // a change to mark, while the pointer is on it in the list
    var search = ""
    private var doubts: Set<Int> { Set((e.edits ?? []).filter { $0.isDoubt && !$0.on }.map(\.id)) }
    private func changed(_ id: Int?, _ doubts: Set<Int>) -> AttributedString {
        e.parts.reduce(into: AttributedString()) { out, p in
            var a = AttributedString(p.words)
            let doubt = p.edit.map(doubts.contains) ?? false
            if doubt { a.underlineStyle = .init(pattern: .dot, color: .orange) }
            if let id, p.edit == id { a.backgroundColor = (doubt ? Color.orange : .green).opacity(0.32) }
            out += a
        }
    }
    var body: some View {
        if player.id == e.id && !e.unwritten { Lit(player: player, head: player.head, e: e) } else if !search.isEmpty && !e.unwritten && pointed == nil { Text(marked(e.text, search)) } else if pointed != nil || !doubts.isEmpty { Text(changed(pointed, doubts)) } else { Text(e.words) }
    }
    private struct Lit: View {
        let player: Player
        @ObservedObject var head: Head
        let e: Entry
        var body: some View { Text(player.lit(e)) }
    }
}

/// The open track under the words: play or pause, the recording, and the time.
struct Deck: View {
    let s: Showing
    @ObservedObject var player: Player
    let e: Entry
    var body: some View {
        if player.id == e.id {
            HStack(spacing: 8.pt) {
                Button { s.press(.play(e)) } label: { Image(systemName: player.running ? "pause.fill" : "play.fill") }
                    .buttonStyle(Quiet(filled: true)).hint(player.running ? "Pause" : "Play", s)
                Track(player: player, head: player.head).frame(height: 26.pt).accessibilityLabel("Recording")
                Time(player: player, head: player.head)
            }.frame(height: 30.pt)
        }
    }
    private struct Time: View {
        let player: Player
        @ObservedObject var head: Head
        var body: some View {
            Text("\(length(Int(head.peek ?? head.at))) / \(length(Int(player.length.rounded())))")
                .font(Look.small.monospacedDigit()).foregroundStyle(.secondary).fixedSize()
        }
    }
}
