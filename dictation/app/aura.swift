// The slow colour behind the panel: red while it hears a voice, violet while it writes, green when
// the words are in, a quiet blue otherwise.
//
// Three soft circles drift behind the words. The drift belongs to Core Animation, which moves them
// without waking this program. It rests a few seconds after the last change and whenever nothing is
// shown, so a panel left open costs nothing. With Reduce Motion on, only the colours change.

import AppKit
import SwiftUI

enum Mood: Equatable {
    case off, calm, open, voice, work, good, care

    init(_ m: Machine) {
        guard m.shape != .closed else { self = .off; return }
        switch m.phase {
        case .idle: self = .calm
        case .armed: self = m.silent ? .care : .open
        case .listening: self = .voice
        case .writing: self = .work
        case .ready: self = .good
        case .doubt, .kept, .problem, .refused: self = .care
        }
    }

    var colors: [NSColor] {
        switch self {
        case .off, .calm: return [.systemBlue, .systemIndigo, .systemTeal]
        case .open: return [.systemCyan, .systemBlue, .systemTeal]
        case .voice: return [.systemRed, .systemPink, .systemOrange]
        case .work: return [.systemPurple, .systemBlue, .systemPink]
        case .good: return [.systemGreen, .systemTeal, .systemMint]
        case .care: return [.systemOrange, .systemYellow, .systemOrange]
        }
    }
    var strength: Float { self == .off ? 0 : self == .calm ? 0.16 : self == .work ? 0.34 : 0.24 }
    var pace: Double { self == .work ? 2.4 : self == .voice ? 5 : 9 }          // seconds for one pass
    var rests: Bool { ![.voice, .work, .open].contains(self) }
}

final class AuraLayerView: NSView {
    private let blobs = (0..<3).map { _ in CAGradientLayer() }
    private var mood = Mood.off
    private var level: Float = 0

    override init(frame: NSRect) {
        super.init(frame: frame)
        layer = CALayer()
        wantsLayer = true
        layer?.masksToBounds = true
        for b in blobs {
            (b.type, b.startPoint, b.endPoint, b.opacity) = (.radial, CGPoint(x: 0.5, y: 0.5), CGPoint(x: 1, y: 1), 0)
            layer?.addSublayer(b)
        }
    }
    required init?(coder: NSCoder) { nil }
    override func hitTest(_ p: NSPoint) -> NSView? { nil }

    override func layout() {
        super.layout()
        let side = max(bounds.width * 0.8, 200)
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        for (i, b) in blobs.enumerated() {
            b.bounds = CGRect(x: 0, y: 0, width: side, height: side)
            b.position = CGPoint(x: bounds.width * [0.12, 0.55, 0.92][i], y: bounds.height * [0.9, 0.05, 0.8][i])
        }
        CATransaction.commit()
    }

    func show(_ m: Mood, _ l: Float) {
        let changed = m != mood
        guard changed || (m == .voice && abs(l - level) > 0.02) else { return }
        (mood, level) = (m, l)
        CATransaction.begin()
        CATransaction.setAnimationDuration(changed ? 0.6 : 0.12)
        for (i, b) in blobs.enumerated() {
            if changed {
                let c = m.colors[i]
                b.colors = [c.cgColor, c.withAlphaComponent(0.35).cgColor, c.withAlphaComponent(0).cgColor]
            }
            // The voice lifts the colour, each circle by a different share.
            let lift = m == .voice ? l * [0.36, 0.24, 0.30][i] : 0
            b.opacity = m.strength + lift
            let size = CGFloat(1 + lift)
            b.transform = CATransform3DMakeScale(size, size, 1)
        }
        CATransaction.commit()
        if changed { drift() }
    }

    private func drift() {
        guard mood != .off, Look.move(1) != nil else { return blobs.forEach { $0.removeAnimation(forKey: "drift") } }
        for (i, b) in blobs.enumerated() {
            let reach = max(bounds.width, 280) * 0.16
            let a = CABasicAnimation(keyPath: "transform.translation.x")
            // Starts from where it is now, so a change of pace never jumps.
            let now = (b.presentation()?.value(forKeyPath: "transform.translation.x") as? CGFloat) ?? 0
            a.fromValue = now
            a.toValue = (now > 0 ? -1 : 1) * reach * [1, 0.8, 1.1][i]
            (a.duration, a.autoreverses) = (mood.pace * [1, 1.35, 1.7][i], true)
            a.repeatCount = mood.rests ? 1 : .infinity          // one slow pass, or as long as the voice or the writing lasts
            a.timingFunction = CAMediaTimingFunction(name: .easeInEaseOut)
            b.add(a, forKey: "drift")
        }
    }
}

struct Aura: NSViewRepresentable {
    @ObservedObject var s: Showing
    @ObservedObject var voice: Voice
    func makeNSView(context: Context) -> AuraLayerView { AuraLayerView() }
    func updateNSView(_ v: AuraLayerView, context: Context) { v.show(Mood(s.m), voice.level) }
}
