// The pictures in Settings that answer a change at once: the app's icon drawn from the last dictations, the panel in miniature,
// the week against the hours the speech model is ready, and the keys on a keyboard. None of them starts work of its own.

import AppKit
import SwiftUI

/// The app's icon with a bar for each of the last four dictations, as tall as they were long. Red while the microphone is on.
struct LiveIcon: View {
    @ObservedObject var p: Preferences
    static func bars(_ rows: [Entry]) -> [Double] {
        let last = rows.prefix(4).reversed().map { 130 + 320 * min(log2(1 + $0.seconds) / log2(61), 1) }
        return last.count == 4 ? last : Icon.usual
    }
    var body: some View {
        GeometryReader { g in
            Icon(live: p.talking, bars: Self.bars(p.recent)).scaleEffect(g.size.width / 1024 * 1.12).frame(width: g.size.width, height: g.size.height)
        }.help("One bar for each of your last four dictations").accessibilityHidden(true)
    }
}

/// The picture behind the app's name: a sound wave with a bar for each recent dictation, the newest at the right and each as tall
/// as it was long. Light passes along it as it would in playback, the bars under the pointer rise, and all of it is red while the
/// microphone is on.
final class WaveView: SettingsKit.BannerView {
    static let most = 44
    private let dim = CALayer(), lit = CALayer(), light = CAGradientLayer()
    private var heights: [Double] = [], red = false

    override init() {
        super.init()
        for row in [dim, lit] {
            stage.addSublayer(row)
            for _ in 0..<Self.most { row.addSublayer(CALayer()) }
        }
        (light.startPoint, light.endPoint) = (CGPoint(x: 0, y: 0.5), CGPoint(x: 1, y: 0.5))
        light.colors = [0, 1, 0].map { NSColor.black.withAlphaComponent($0).cgColor }
        lit.mask = light
    }
    required init?(coder: NSCoder) { nil }

    /// How tall each bar is, 0 to 1, oldest first. A minute of talking fills it; fewer dictations than bars leave low ones at the left.
    static func heights(_ rows: [Entry]) -> [Double] {
        let said = rows.prefix(most).reversed().map { min(log2(1 + $0.seconds) / log2(61), 1) }
        return Array(repeating: 0.06, count: most - said.count) + said
    }

    func show(_ rows: [Entry], talking: Bool) {
        let new = Self.heights(rows)
        guard new != heights || talking != red else { return }
        (heights, red) = (new, talking)
        refresh()
    }

    override func place() {
        let slot = bounds.width / CGFloat(Self.most), tint = red ? NSColor.systemRed : .systemBlue
        for (row, strength) in [(dim, 0.12), (lit, 0.32)] {
            row.frame = bounds
            for (i, bar) in (row.sublayers ?? []).enumerated() where i < heights.count {
                let tall = max(3, bounds.height * 0.78 * heights[i])
                bar.bounds = CGRect(x: 0, y: 0, width: max(slot * 0.56, 1.5), height: tall)
                bar.position = CGPoint(x: (CGFloat(i) + 0.5) * slot, y: bounds.midY)
                bar.cornerRadius = bar.bounds.width / 2
                bar.backgroundColor = tint.withAlphaComponent(strength).cgColor
            }
        }
        light.frame = CGRect(x: bounds.width * 0.45, y: 0, width: bounds.width * 0.5, height: bounds.height)
    }

    override func move() {
        let a = CABasicAnimation(keyPath: "position.x")
        (a.fromValue, a.toValue, a.duration, a.repeatCount) = (-bounds.width * 0.3, bounds.width * 1.3, 7, .infinity)
        light.add(a, forKey: "pass")
    }

    override func pointer(at p: CGPoint?) {
        CATransaction.begin()
        CATransaction.setAnimationDuration(0.18)
        for row in [dim, lit] {
            for bar in row.sublayers ?? [] {
                let near = p.map { max(0, 1 - abs(bar.position.x - $0.x) / 34) } ?? 0
                bar.transform = CATransform3DMakeScale(1, 1 + near * 0.9, 1)
            }
        }
        CATransaction.commit()
    }
}

struct Waves: NSViewRepresentable {
    @ObservedObject var p: Preferences
    func makeNSView(context: Context) -> WaveView { WaveView() }
    func updateNSView(_ v: WaveView, context: Context) { v.show(p.recent, talking: p.talking) }
}

/// The surface each picture sits on, with what it is in the corner.
private struct Frame<C: View>: View {
    let name: String
    var figure = ""
    @ViewBuilder let content: () -> C
    var body: some View {
        VStack(alignment: .leading, spacing: 8.pt) {
            HStack { Text(name); Spacer(); Text(figure).monospacedDigit() }.font(Look.small).foregroundStyle(.secondary)
            content()
        }
        .padding(12.pt).frame(maxWidth: .infinity).modifier(SettingsKit.Surface())
        .padding(.horizontal, 20.pt).padding(.top, 4.pt)
    }
}

/// The panel as it would look after one made-up sentence.
struct PanelPreview: View {
    let tidy: Bool, wait: Bool
    @StateObject private var s = Showing()
    private func show() {
        let was = "Ask for ten versions of the header. Actually, make that nine."
        func at(_ w: String, _ now: String) -> Edit.Span { let r = was.range(of: w)!; let a = was[..<r.lowerBound].unicodeScalars.count; return .init(from: a, to: a + w.unicodeScalars.count, now: now) }
        var e = Entry(id: "example", text: was, to: wait ? "" : "Typed in Notes", seconds: 5, app: wait ? nil : "com.apple.Notes")
        if tidy {
            (e.before, e.edits) = (was, [Edit(id: 0, kind: "changed", spans: [at("ten", "nine"), at(" Actually, make that nine.", "")])])
            e.text = e.edited
        }
        var m = Machine()
        for event in [Event.open(.floater), .start(0), .stop, .heard(e, 1)] { _ = m.on(event) }
        (s.target, s.m) = ("Notes", m)
    }
    var body: some View {
        Frame(name: "Example") {
            FloaterView(s: s, plain: true).fixedSize().shadow(color: .black.opacity(0.15), radius: 6, y: 2)
                .frame(maxWidth: .infinity, minHeight: 142.pt).allowsHitTesting(false).accessibilityHidden(true)
        }
        .onAppear(perform: show)
        .onChange(of: tidy) { _, _ in show() }
        .onChange(of: wait) { _, _ in show() }
    }
}

/// The last week of dictations, a row for each day on one clock, and which of them would have found the speech model ready.
struct DayPreview: View {
    let rows: [Entry], warm: Double, day: (Int, Int)?
    private static func ago(_ at: Double) -> Int {
        let c = Calendar.current
        return c.dateComponents([.day], from: c.startOfDay(for: Date(timeIntervalSince1970: at)), to: c.startOfDay(for: Date())).day ?? 99
    }
    var body: some View {
        let week = Preferences.ready(rows.filter { Self.ago($0.at) < 7 }, warm: warm, day: day), good = week.filter(\.ready).count
        Frame(name: "Your last week", figure: week.isEmpty ? "" : "\(good) of \(week.count) ready at once") {
            if week.isEmpty { Text("Nothing said in the last week").foregroundStyle(.secondary).frame(height: 52.pt) } else {
                Canvas { g, size in
                    let tall = size.height - 14.pt, c = Calendar.current
                    func x(_ h: Double) -> CGFloat { h / 24 * size.width }
                    g.fill(Path(roundedRect: CGRect(x: 0, y: 0, width: size.width, height: tall), cornerRadius: 6), with: .color(.primary.opacity(0.05)))
                    if let day, day.1 > day.0 { g.fill(Path(roundedRect: CGRect(x: x(Double(day.0)), y: 0, width: x(Double(day.1 - day.0)), height: tall), cornerRadius: 6), with: .color(.orange.opacity(0.22))) }
                    for h in [6, 12, 18] {
                        g.fill(Path(CGRect(x: x(Double(h)), y: 0, width: 1, height: tall)), with: .color(.primary.opacity(0.10)))
                        g.draw(Text("\(h):00").font(.system(size: 9.pt)).foregroundStyle(.secondary), at: CGPoint(x: x(Double(h)), y: size.height - 5.pt))
                    }
                    for d in week {
                        let t = c.dateComponents([.hour, .minute], from: Date(timeIntervalSince1970: d.at)), at = x(Double(t.hour!) + Double(t.minute!) / 60)
                        let spot = CGRect(x: at - 3.pt, y: 4.pt + CGFloat(6 - Self.ago(d.at)) * (tall - 14.pt) / 6, width: 6.pt, height: 6.pt)
                        if d.ready { g.fill(Path(ellipseIn: spot), with: .color(.accentColor)) } else { g.stroke(Path(ellipseIn: spot.insetBy(dx: 0.5, dy: 0.5)), with: .color(.secondary), lineWidth: 1) }
                    }
                }.frame(height: 84.pt).accessibilityLabel("\(good) of \(week.count) dictations in the last week found the speech model ready")
            }
        }
        .animation(Look.move(Look.fast), value: good)
    }
}

/// The bottom row of a Mac keyboard with the talk keys lit. A key that is not on that row is drawn after it.
struct KeyboardPreview: View {
    let keys: [String]
    private static let row: [(id: String, cap: String, wide: Double)] = [("fn", "fn", 1), ("ctrl", "⌃", 1), ("option", "⌥", 1), ("cmd", "⌘", 1.25), ("space", "", 4.2), ("right-cmd", "⌘", 1.25), ("right-option", "⌥", 1)]
    /// The caps to light for one key or a combination, and what is missing from the row.
    static func lit(_ keys: [String]) -> (on: Set<String>, more: [String]) {
        let all = keys.flatMap { $0 == "off" ? [] : $0.contains("+") ? $0.split(separator: "+").map(String.init) : [$0] }, known = Set(row.map(\.id))
        return (Set(all), all.filter { !known.contains($0) })
    }
    private func cap(_ words: String, _ on: Bool, _ wide: Double) -> some View {
        Text(words).font(.system(size: 13.pt, weight: .medium, design: .rounded)).foregroundStyle(on ? Color.white : .secondary)
            .frame(width: wide * 34.pt, height: 34.pt)
            .background(on ? AnyShapeStyle(Color.accentColor.gradient) : AnyShapeStyle(Color.primary.opacity(0.07)), in: RoundedRectangle(cornerRadius: 6))
            .overlay(RoundedRectangle(cornerRadius: 6).strokeBorder(Look.line))
    }
    var body: some View {
        let (on, more) = Self.lit(keys)
        Frame(name: "Your talk keys") {
            HStack(spacing: 4.pt) {
                ForEach(Self.row, id: \.id) { k in cap(k.cap, on.contains(k.id), k.wide) }
                ForEach(more, id: \.self) { cap(Preferences.shown($0).replacingOccurrences(of: "right ", with: ""), true, 1.2).padding(.leading, 6.pt) }
            }.frame(maxWidth: .infinity)
        }.accessibilityElement(children: .ignore).accessibilityLabel("Talk keys: \(keys.map(Preferences.shown).joined(separator: ", "))")
    }
}
