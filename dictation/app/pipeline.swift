// The Pipeline page: one dictation going from voice to typed words, drawn three ways. The three share the dictation and the
// change that is open, so going from one to another shows the same thing again.

import SwiftUI

struct PipelinePage: View {
    @ObservedObject var d: Studio
    @ObservedObject var s: Showing
    var body: some View {
        VStack(spacing: 0) {
            if s.m.phase.capturing || s.m.phase == .writing {
                Saying(s: s, voice: s.voice).transition(.opacity)
            } else {
                if d.chosen == nil { trouble }
                if let e = d.entry, let flow = d.flow {
                    switch d.way {
                    case .timeline: TimelineWay(d: d, e: e, flow: flow)
                    case .proof: ProofWay(d: d, e: e, flow: flow)
                    case .signal: SignalWay(d: d, e: e, flow: flow)
                    }
                } else if let e = d.entry, d.failed.contains(e.id) {
                    VStack(alignment: .leading, spacing: 14.pt) {
                        HStack { Label("Steps not found", systemImage: "exclamationmark.circle.fill").foregroundStyle(.orange); Button("Try Again") { d.again(e) } }
                        Typed(s: s, e: e)
                    }.font(Look.body).padding(18.pt).modifier(Card()).padding(18.pt)
                } else if d.entry != nil {
                    VStack(spacing: 8.pt) { ProgressView().controlSize(.small); Text("Working out the steps").font(Look.small).foregroundStyle(.secondary) }.frame(maxHeight: .infinity)
                } else if s.rows.isEmpty {
                    Empty(symbol: "waveform.badge.mic", title: "Nothing said yet", words: "Hold \(s.keys) and talk")
                } else { Spacer() }
            }
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .onAppear { d.fetch() }
        .onChange(of: d.entry?.id) { _, _ in d.mark = nil; d.fetch() }
    }

    /// The last recording, when it did not become words: why, and the way to get them.
    @ViewBuilder private var trouble: some View {
        let told: Bool = { switch s.m.phase { case .problem, .refused, .doubt: return true; default: return false } }()
        if told {
            VStack(alignment: .leading, spacing: 8.pt) { Now(s: s); Said(s: s) }.padding(14.pt).frame(maxWidth: .infinity, alignment: .leading).modifier(Card()).padding([.horizontal, .top], 18.pt)
        } else if let e = s.rows.first, e.unwritten {
            HStack(spacing: 10.pt) {
                Image(systemName: "waveform").foregroundStyle(.orange)
                Text(e.to).font(Look.strong)
                Text("\(day(e.at)) \(clock(e.at)), \(length(Int(e.seconds)))").font(Look.small).foregroundStyle(.secondary).monospacedDigit()
                Spacer()
                Button { s.press(.rescue(e)) } label: { Label("Write It", systemImage: "text.append") }.buttonStyle(Quiet(filled: true)).disabled(e.audio == nil)
            }.font(Look.body).padding(14.pt).modifier(Card()).padding([.horizontal, .top], 18.pt)
        }
    }
}

/// A dictation while it is being said: the shape of the voice so far, and the words as they are made out.
struct Saying: View {
    @ObservedObject var s: Showing
    @ObservedObject var voice: Voice
    private let shown = 150
    var body: some View {
        VStack(alignment: .leading, spacing: 18.pt) {
            Now(s: s)
            Wave(peaks: Array(repeating: 0, count: max(shown - voice.past.count, 0)) + voice.past.suffix(shown)).padding(12.pt).frame(height: 120.pt).modifier(Card())
            ScrollView {
                Text(voice.words.isEmpty ? " " : voice.words).font(.system(size: 22.pt)).lineSpacing(6).foregroundStyle(.secondary)
                    .frame(maxWidth: .infinity, alignment: .leading).contentTransition(.opacity).animation(Look.move(Look.fast), value: voice.words)
            }.defaultScrollAnchor(.bottom, for: .sizeChanges)
        }.padding(24.pt)
    }
}

/// Where these words can go next, from the main window.
struct Sends: View {
    @ObservedObject var s: Showing
    let e: Entry
    var body: some View {
        HStack(spacing: 2.pt) {
            ForEach(Place.allCases.filter { $0.takes(e) }) { p in
                Button { s.press(.send(p, e)) } label: { Label(p == .clipboard ? (s.copied == e.id ? "Copied" : "Copy") : s.title(p, e), systemImage: p == .clipboard && s.copied == e.id ? "checkmark" : p.symbol).lineLimit(1) }
                    .buttonStyle(Quiet(filled: p == .cursor && e.waiting)).disabled(p == .desk && s.busy != nil)
            }
        }.font(Look.small).padding(.leading, e.waiting ? 0 : -7.pt)
    }
}

struct Empty: View {
    let symbol: String, title: String, words: String
    var body: some View {
        VStack(spacing: 8.pt) {
            Image(systemName: symbol).font(.system(size: 30.pt, weight: .light)).foregroundStyle(.tertiary)
            Text(title).font(Look.strong)
            Text(words).foregroundStyle(.secondary)
        }.font(Look.body).frame(maxWidth: .infinity, maxHeight: .infinity)
    }
}

// MARK: - The tabs beside the title

/// Three tabs, each a small drawing of its view.
struct Ways: View {
    @ObservedObject var d: Studio
    var body: some View {
        HStack(spacing: 4.pt) {
            ForEach(Studio.Way.allCases) { w in
                let on = d.way == w
                Button { withAnimation(Look.move(Look.fast)) { d.way = w } } label: {
                    HStack(spacing: 7.pt) {
                        Thumb(way: w, on: on).frame(width: 34.pt, height: 20.pt)
                        Text(w.title).font(.system(size: 12.pt, weight: on ? .semibold : .regular))
                    }
                    .padding(.horizontal, 9.pt).frame(height: 32.pt)
                    .background(on ? Look.pressed : .clear, in: RoundedRectangle(cornerRadius: 8))
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain).help(w.says).accessibilityLabel(w.title).accessibilityAddTraits(on ? .isSelected : [])
            }
        }
        .padding(3.pt).background(Look.fill, in: RoundedRectangle(cornerRadius: 11)).focusEffectDisabled()
    }
}

private struct Thumb: View {
    let way: Studio.Way, on: Bool
    var body: some View {
        Canvas { c, size in
            func bar(_ x: Double, _ y: Double, _ w: Double, _ h: Double, _ t: Color) {
                c.fill(Path(roundedRect: CGRect(x: x * size.width, y: y * size.height, width: w * size.width, height: h * size.height), cornerRadius: 1.5), with: .color(on ? t : .secondary.opacity(0.6)))
            }
            switch way {
            case .timeline:
                for (i, h) in [0.2, 0.34, 0.16, 0.4, 0.28, 0.36, 0.18, 0.3, 0.22].enumerated() { bar(Double(i) * 0.11, 0.2 - h / 2 + 0.02, 0.06, h, .blue) }
                bar(0, 0.5, 0.3, 0.18, .teal); bar(0.36, 0.5, 0.2, 0.18, .purple); bar(0.62, 0.5, 0.38, 0.18, .orange)
                bar(0, 0.78, 0.56, 0.18, .green); bar(0.62, 0.78, 0.2, 0.18, .green)
            case .proof:
                bar(0, 0.12, 0.18, 0.1, .teal); bar(0, 0.3, 1, 0.12, .secondary); bar(0.5, 0.52, 0.24, 0.1, .orange); bar(0, 0.7, 0.74, 0.12, .secondary)
                bar(0, 0.35, 0.22, 0.03, .teal); bar(0.44, 0.75, 0.3, 0.03, .orange)
            case .signal:
                for (i, t) in [Color.blue, .purple, .orange, .green].enumerated() { bar(Double(i) * 0.27, 0.22, 0.18, 0.56, t); if i < 3 { bar(Double(i) * 0.27 + 0.18, 0.47, 0.09, 0.07, t) } }
            }
        }
    }
}

// MARK: - Shared parts

/// The open change: what it was, what it became and why, with its undo.
struct Open: View {
    @ObservedObject var d: Studio
    let e: Entry
    var body: some View {
        if let m = d.open {
            let on = e.on(m)
            VStack(alignment: .leading, spacing: 5.pt) {
                HStack(spacing: 6.pt) {
                    Image(systemName: m.stage.symbol).foregroundStyle(m.stage.tint)
                    Text(m.why).foregroundStyle(.secondary)
                    Spacer(minLength: 0)
                    if e.edit(m) != nil {
                        Button { d.turn(m) } label: { Label(m.press(on), systemImage: m.sign(on)) }.buttonStyle(Quiet(filled: true)).help("\(m.press(on))  U")
                    }
                }.font(Look.small)
                HStack(alignment: .firstTextBaseline, spacing: 8.pt) {
                    if !m.isList && !m.was.isEmpty {
                        Text(m.was).strikethrough(on).foregroundStyle(on ? .red : .primary)
                        if m.isDoubt && !on { Text("or").font(Look.body).foregroundStyle(.tertiary) }
                        else if !m.now.isEmpty { Image(systemName: "arrow.right").font(.system(size: 11.pt, weight: .semibold)).foregroundStyle(.tertiary) }
                    }
                    if !m.now.isEmpty { Text(m.now).strikethrough(!on && !m.isDoubt).foregroundStyle(on ? .green : .secondary) }
                    else if m.first.now.contains("\n") { Label("New line", systemImage: "return").foregroundStyle(.green) }
                }.font(.system(size: 18.pt, weight: .medium)).lineLimit(2).textSelection(.enabled)
            }
        } else {
            VStack(alignment: .leading, spacing: 5.pt) {
                let made = d.marks.filter { !$0.isDoubt || e.on($0) }.count
                Text(made == 0 ? "No changes" : "\(made) change\(made == 1 ? "" : "s")").font(.system(size: 18.pt, weight: .medium))
                Text(d.marks.isEmpty ? "Typed as heard" : "← →").font(Look.small).foregroundStyle(.secondary)
            }
        }
    }
}

/// The words as they were typed, and where.
struct Typed: View {
    let s: Showing, e: Entry
    var later: String?                      // what today's steps make of it, when they were not kept
    var body: some View {
        VStack(alignment: .leading, spacing: 5.pt) {
            HStack(spacing: 6.pt) {
                Where(e: e)
                Text(e.to.isEmpty ? "Not sent" : e.to)
                Spacer(minLength: 4)
                if e.said != nil && e.before == nil && e.edits == nil && e.flow == nil && e.text != later { Label("Fixed by you", systemImage: "pencil") }
                else if e.flow == nil && later != nil { Label("Worked out later", systemImage: "clock.arrow.circlepath").help("The steps as they would run today") }
            }.font(Look.small).foregroundStyle(.secondary)
            ScrollView { Text(e.text).font(.system(size: 14.pt)).lineSpacing(3).textSelection(.enabled).frame(maxWidth: .infinity, alignment: .leading) }
            Sends(s: s, e: e)
        }
    }
}

struct Card: ViewModifier {
    func body(content: Content) -> some View {
        content.background(Look.ground, in: RoundedRectangle(cornerRadius: 12)).overlay(RoundedRectangle(cornerRadius: 12).strokeBorder(Look.line))
    }
}

/// How long a step took, in the fewest words.
func took(_ ms: Double?) -> String {
    guard let ms else { return "" }
    return ms < 1 ? "under 1 ms" : ms < 1000 ? "\(Int(ms.rounded())) ms" : String(format: "%.1f s", ms / 1000)
}

// MARK: - Timeline

private struct TimelineWay: View {
    @ObservedObject var d: Studio
    let e: Entry, flow: Flow
    private let label = 96.0, foot = 176.0
    @State private var lane = 46.0          // grows with the window, and the voice with it
    private var voice: Double { lane * 2 }
    private struct Clip: Identifiable { var id: Int, words: String, from: Int, to: Int, mark: Mark?, cut = false }

    /// Heard words side by side: the words of one change together, the rest in short runs that end at a comma or a full stop.
    private var heard: [Clip] {
        var out: [Clip] = []
        for (i, w) in flow.heard.enumerated() {
            let m = d.marks.last { !$0.isList && $0.covers(i) && !$0.was.isEmpty }
            if let last = out.last, last.mark?.id == m?.id, m != nil || !(last.words.last.map { ",.?!".contains($0) } ?? false) {
                out[out.count - 1].words += " " + w
                out[out.count - 1].to = i + 1
            } else { out.append(Clip(id: i, words: w, from: i, to: i + 1, mark: m)) }
        }
        return out
    }
    private func clips(_ k: Stage) -> [Clip] {
        if k == .heard { return heard }
        if k == .typed {
            return d.typed.enumerated().reduce(into: [Clip]()) { out, x in
                let (i, w) = x
                let plain = w.to == w.from + 1 && !(w.line ?? false)
                if plain, let last = out.last, last.mark == nil, !last.cut, last.to == w.from, last.words.count < 22 { out[out.count - 1].words += " " + w.word; out[out.count - 1].to = w.to }
                else { out.append(Clip(id: i, words: w.word, from: w.from, to: max(w.to, w.from + 1), mark: nil, cut: !plain)) }
            }.map { var c = $0; c.cut = false; return c }
        }
        return d.marks.filter { $0.stage == k }.flatMap { m in
            m.places.enumerated().map { i, c in
                let now = c.now.replacingOccurrences(of: "\n", with: "↵ ").trimmingCharacters(in: .whitespaces)
                return Clip(id: c.from * 100 + i, words: now.isEmpty ? "cut" : now, from: c.from, to: max(c.to, c.from + 1), mark: m, cut: now.isEmpty)
            }
        }
    }

    var body: some View {
        VStack(spacing: 14.pt) {
            GeometryReader { g in
                let wide = max(g.size.width - label.pt - 8.pt, CGFloat(e.seconds) * 42.pt)         // whole up to 15 seconds or so, then it scrolls
                HStack(alignment: .top, spacing: 8.pt) {
                    names.frame(width: label.pt, alignment: .leading)
                    ScrollViewReader { scroll in ScrollView(.horizontal) {
                        ZStack(alignment: .topLeading) {
                            HStack(spacing: 0) { ForEach(0..<max(Int(e.seconds.rounded(.up)), 1), id: \.self) { i in Color.clear.frame(width: wide / max(e.seconds, 1), height: 1).id("second \(i)") } }.accessibilityHidden(true)
                            VStack(alignment: .leading, spacing: 6.pt) {
                                ruler(wide)
                                Wave(peaks: d.peaks[e.id] ?? []).padding(.vertical, 6.pt).frame(width: wide, height: voice.pt).background(Look.ground, in: RoundedRectangle(cornerRadius: 8))
                                    .contentShape(Rectangle()).gesture(scrub(wide)).accessibilityLabel("Recording")
                                ForEach(Stage.allCases) { track($0, wide) }
                            }
                            Playhead(d: d, player: d.s.player, head: d.s.player.head, e: e, wide: wide).allowsHitTesting(false)
                            Following(player: d.s.player, head: d.s.player.head, e: e, scroll: scroll)
                        }.frame(width: wide, alignment: .leading)
                    }.scrollBounceBehavior(.basedOnSize, axes: .horizontal)
                    .onChange(of: d.mark) { _, _ in if let m = d.open, d.s.player.id != e.id { withAnimation(Look.move(Look.slow)) { scroll.scrollTo("second \(Int(d.time(m.first.from)))", anchor: .center) } } } }
                }
                .onChange(of: g.size.height, initial: true) { _, h in lane = min(max((h / 1.pt - 56) / 7, 38), 62) }
            }
            HStack(alignment: .top, spacing: 22.pt) {
                Open(d: d, e: e).frame(maxWidth: .infinity, alignment: .topLeading)
                Divider()
                Typed(s: d.s, e: e, later: flow.step(.changes)?.text).frame(maxWidth: .infinity, alignment: .topLeading)
            }.padding(16.pt).frame(height: foot.pt, alignment: .top).modifier(Card())
        }.padding(18.pt)
    }

    private var names: some View {
        VStack(alignment: .leading, spacing: 6.pt) {
            Color.clear.frame(height: 14.pt)
            HStack(spacing: 7.pt) {
                Button { d.s.press(.play(e)) } label: { Playing(player: d.s.player, e: e) }.buttonStyle(Quiet(filled: true)).help("Play  Space").disabled(e.audio == nil)
                VStack(alignment: .leading, spacing: 0) { Text("Voice").font(Look.strong); Text(String(format: "%.1f s", e.seconds)).font(Look.small).foregroundStyle(.secondary) }
            }.frame(height: voice.pt)
            ForEach(Stage.allCases) { k in
                HStack(spacing: 7.pt) {
                    Image(systemName: k.symbol).foregroundStyle(k.tint).frame(width: 18.pt)
                    VStack(alignment: .leading, spacing: 0) {
                        Text(k.title).font(Look.strong)
                        Text(k == .typed ? e.to.replacingOccurrences(of: "Typed in ", with: "") : took(flow.step(k)?.ms)).font(Look.small).foregroundStyle(.secondary).lineLimit(1)
                    }
                }.frame(height: lane.pt).help(k.by)
            }
        }
    }

    private func ruler(_ wide: CGFloat) -> some View {
        Canvas { c, size in
            let every = e.seconds > 60 ? 10.0 : e.seconds > 25 ? 5.0 : 1.0
            for t in stride(from: 0, through: max(e.seconds - every * 0.4, 0), by: every) {
                c.draw(Text("\(Int(t))s").font(.system(size: 10.pt)).foregroundStyle(.secondary), at: CGPoint(x: t / max(e.seconds, 0.1) * size.width + (t == 0 ? 6 : 0), y: size.height / 2))
            }
        }.frame(width: wide, height: 14.pt).accessibilityHidden(true)
    }

    private func track(_ k: Stage, _ wide: CGFloat) -> some View {
        let all = max(e.seconds, 0.1)
        return ZStack(alignment: .topLeading) {
            RoundedRectangle(cornerRadius: 8).fill(Look.ground)
            ForEach(clips(k)) { c in
                let x = d.time(c.from) / all * wide, w = max((d.time(c.to) - d.time(c.from)) / all * wide - 3, 14)
                clip(c, k).frame(width: w, height: (lane - 12).pt).offset(x: x + 1, y: 6.pt)
            }
        }.frame(width: wide, height: lane.pt)
    }

    @ViewBuilder private func clip(_ c: Clip, _ k: Stage) -> some View {
        let doubt = c.mark.map { $0.isDoubt && !e.on($0) } ?? false, on = doubt || c.mark.map(e.on) ?? true
        let tint = doubt ? .orange : c.mark?.stage.tint ?? (k == .typed ? Stage.typed.tint : .secondary), picked = c.mark != nil && c.mark?.id == d.mark
        Button { if let m = c.mark { d.mark = picked ? nil : m.id } } label: {
            Text(c.words).font(.system(size: 11.pt)).lineLimit(1).fixedSize().padding(.horizontal, c.words.count < 6 ? 3.pt : 6.pt)
                .foregroundStyle(c.cut || !on ? .secondary : .primary).strikethrough(!on)
                .frame(minWidth: 0, maxWidth: .infinity, maxHeight: .infinity, alignment: .leading).clipped()
                .background { RoundedRectangle(cornerRadius: 6).fill(tint.opacity(!on ? 0.08 : c.mark == nil && k == .heard ? 0.12 : 0.26)); if c.cut { Stripes(tint: tint).clipShape(RoundedRectangle(cornerRadius: 6)) } }
                .overlay { if picked { RoundedRectangle(cornerRadius: 6).strokeBorder(tint, lineWidth: 1.5) } }
                .contentShape(Rectangle())
        }.buttonStyle(.plain).help(c.words).allowsHitTesting(c.mark != nil)
    }

    private func scrub(_ wide: CGFloat) -> some Gesture {
        DragGesture(minimumDistance: 0).onChanged { g in
            guard d.s.player.open(e) else { return }
            let t = min(max(g.location.x / wide, 0), 1) * e.seconds
            d.s.player.seek(t)
            d.pick(at: t)
        }
    }
}

private struct Playing: View {
    @ObservedObject var player: Player
    let e: Entry
    var body: some View { Image(systemName: player.id == e.id && player.running ? "pause.fill" : "play.fill") }
}

/// Where the recording is. Apart, so that only this line is drawn again as it plays.
private struct Playhead: View {
    let d: Studio
    @ObservedObject var player: Player
    @ObservedObject var head: Head
    let e: Entry, wide: CGFloat
    var body: some View {
        let t = player.id == e.id ? head.at : d.open.map { d.time($0.first.from) }
        if let t {
            VStack(spacing: 0) {
                RoundedRectangle(cornerRadius: 3).fill(.red).frame(width: 11.pt, height: 8.pt)
                Rectangle().fill(.red).frame(width: 1.5)
            }.offset(x: t / max(e.seconds, 0.1) * wide - 5.5.pt, y: 12.pt)
        }
    }
}

/// Keeps the place that is playing in sight.
private struct Following: View {
    @ObservedObject var player: Player
    @ObservedObject var head: Head
    let e: Entry, scroll: ScrollViewProxy
    var body: some View {
        Color.clear.frame(width: 1, height: 1).onChange(of: player.id == e.id && player.running ? Int(head.at) : -1) { _, t in
            if t >= 0 { withAnimation(Look.move(Look.slow)) { scroll.scrollTo("second \(t)", anchor: .center) } }
        }
    }
}

struct Wave: View {
    let peaks: [Float]
    var body: some View {
        Canvas { c, size in
            guard !peaks.isEmpty else { return }
            let slot = size.width / CGFloat(peaks.count), thick = max(min(slot * 0.62, 5), 1)
            for (i, p) in peaks.enumerated() {
                let h = max(3, CGFloat(p) * size.height)
                c.fill(Path(roundedRect: CGRect(x: (CGFloat(i) + 0.5) * slot - thick / 2, y: (size.height - h) / 2, width: thick, height: h), cornerRadius: thick / 2),
                       with: .linearGradient(Gradient(colors: [.teal, .blue]), startPoint: .zero, endPoint: CGPoint(x: 0, y: size.height)))
            }
        }
    }
}

private struct Stripes: View {
    let tint: Color
    var body: some View {
        Canvas { c, size in
            for x in stride(from: -size.height, to: size.width, by: 9) {
                var p = Path()
                p.move(to: CGPoint(x: x, y: size.height)); p.addLine(to: CGPoint(x: x + size.height, y: 0))
                c.stroke(p, with: .color(tint.opacity(0.35)), lineWidth: 3)
            }
        }
    }
}

// MARK: - Proof sheet

private struct ProofWay: View {
    @ObservedObject var d: Studio
    let e: Entry, flow: Flow
    private struct Piece: Identifiable { var id: Int, words: String, mark: Mark?, above: String }

    /// Words one by one, so that lines can break anywhere; a short change stays in one piece with its new words above it.
    private var pieces: [Piece] {
        var out: [Piece] = [], i = 0
        let words = flow.heard
        while i < words.count {
            guard let m = d.marks.last(where: { !$0.isList && $0.covers(i) }) else { out.append(Piece(id: i, words: words[i], mark: nil, above: "")); i += 1; continue }
            let c = m.places.first { $0.from <= i && i < max($0.to, $0.from + 1) }!, end = min(max(c.to, i + 1), words.count)
            let now = c.now.replacingOccurrences(of: "\n", with: "¶ ").trimmingCharacters(in: .whitespaces)
            if c.from == c.to { out.append(Piece(id: i, words: words[i], mark: nil, above: now)); i += 1; continue }        // added before this word, which stays
            if end - i <= 3 { out.append(Piece(id: i, words: words[i..<end].joined(separator: " "), mark: m, above: i == c.from ? now : "")) }
            else { for j in i..<end { out.append(Piece(id: j, words: words[j], mark: m, above: j == c.from ? now : "")) } }
            i = end
        }
        return out
    }

    var body: some View {
        VStack(spacing: 14.pt) {
            HStack(alignment: .top, spacing: 0) {
                ScrollView {
                    Lines(gap: 0, lead: 12.pt) { ForEach(pieces) { piece($0) } }.frame(maxWidth: .infinity, alignment: .topLeading).padding(24.pt)
                }
                Rectangle().fill(.red.opacity(0.35)).frame(width: 1)
                margin.frame(width: 216.pt)
            }.modifier(Card())
            HStack(alignment: .top, spacing: 16.pt) {
                Typed(s: d.s, e: e, later: flow.step(.changes)?.text)
                if flow.step(.heard)?.ms != nil { Spend(flow: flow, sent: !e.to.isEmpty).frame(width: 210.pt) }      // not known for one worked out again later
            }.padding(14.pt).frame(height: 142.pt).background(Color.green.opacity(0.10), in: RoundedRectangle(cornerRadius: 12))
        }.padding(18.pt)
    }

    @ViewBuilder private func piece(_ p: Piece) -> some View {
        let on = p.mark.map(e.on) ?? true, tint = !on && p.mark?.isDoubt == true ? .orange : p.mark?.stage.tint ?? .teal, gone = p.mark != nil && on
        VStack(alignment: .leading, spacing: -3.pt) {
            Text(p.above.isEmpty || !on && p.mark?.isDoubt != true ? " " : on ? p.above : p.above + "?").font(.custom("Noteworthy", size: 15.pt).weight(.bold)).foregroundStyle(tint).fixedSize()
            Text(p.words).font(.system(size: 19.pt, design: .serif)).strikethrough(gone, color: tint).foregroundStyle(gone ? .secondary : .primary).fixedSize()
        }
        .padding(.horizontal, 3.pt)
        .background(p.mark != nil && p.mark?.id == d.mark ? tint.opacity(0.18) : .clear)
        .contentShape(Rectangle())
        .onTapGesture { d.mark = p.mark?.id }
    }

    private var margin: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 4.pt) {
                if d.marks.isEmpty { Text("Typed as it was heard").foregroundStyle(.secondary).padding(10.pt) }
                ForEach(d.marks) { m in
                    let on = e.on(m), picked = d.mark == m.id
                    VStack(alignment: .leading, spacing: 2.pt) {
                        HStack(spacing: 7.pt) {
                            Circle().fill(on ? m.stage.tint : m.isDoubt ? .orange : .secondary).frame(width: 7.pt, height: 7.pt)
                            Text(m.isList || m.was.isEmpty || m.now.isEmpty ? m.title : "\(m.was) \(m.isDoubt && !on ? "or" : "→") \(m.now)").font(Look.strong).strikethrough(!on && !m.isDoubt).lineLimit(picked ? 4 : 1)
                        }
                        Text(m.why).font(Look.small).foregroundStyle(.secondary).padding(.leading, 14.pt)
                        if picked && e.edit(m) != nil {
                            Button { d.turn(m) } label: { Label(m.press(on), systemImage: m.sign(on)) }.buttonStyle(Quiet()).font(Look.small).padding(.leading, 7.pt)
                        }
                    }
                    .padding(.horizontal, 10.pt).padding(.vertical, 7.pt).frame(maxWidth: .infinity, alignment: .leading)
                    .background(picked ? m.stage.tint.opacity(0.15) : .clear, in: RoundedRectangle(cornerRadius: 8)).contentShape(Rectangle())
                    .onTapGesture { d.mark = picked ? nil : m.id }
                }
            }.padding(10.pt)
        }
    }
}

/// Words laid out like text, over as many lines as they need.
struct Lines: Layout {
    let gap: CGFloat, lead: CGFloat
    private func rows(_ wide: CGFloat, _ v: Subviews) -> (places: [CGPoint], tall: CGFloat) {
        var at = CGPoint.zero, line: CGFloat = 0, out: [CGPoint] = []
        for s in v.map({ $0.sizeThatFits(.unspecified) }) {
            if at.x > 0 && at.x + s.width > wide { at = CGPoint(x: 0, y: at.y + line + lead); line = 0 }
            out.append(at)
            at.x += s.width + gap
            line = max(line, s.height)
        }
        return (out, at.y + line)
    }
    func sizeThatFits(proposal p: ProposedViewSize, subviews: Subviews, cache: inout ()) -> CGSize { CGSize(width: p.width ?? 500, height: rows(p.width ?? 500, subviews).tall) }
    func placeSubviews(in b: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) {
        for (v, at) in zip(subviews, rows(b.width, subviews).places) { v.place(at: CGPoint(x: b.minX + at.x, y: b.minY + at.y), proposal: .unspecified) }
    }
}

/// Where the time went, one stretch for each step.
private struct Spend: View {
    let flow: Flow, sent: Bool
    var body: some View {
        let parts = Stage.allCases.compactMap { k in flow.step(k)?.ms.map { (k, $0) } }.filter { $0.1 > 0 }, all = parts.reduce(0) { $0 + $1.1 }
        VStack(alignment: .trailing, spacing: 6.pt) {
            Text(took(all)).font(.system(size: 15.pt, weight: .semibold)).monospacedDigit()
            GeometryReader { g in
                HStack(spacing: 2) { ForEach(parts, id: \.0) { k, ms in Capsule().fill(k.tint).frame(width: max(ms / max(all, 1) * (g.size.width - 8), 3)).help("\(k.title)  \(took(ms))") } }
            }.frame(height: 7.pt)
            Text(sent ? "until typed" : "until written").font(Look.small).foregroundStyle(.secondary)
        }
    }
}

// MARK: - Signal chain

private struct SignalWay: View {
    @ObservedObject var d: Studio
    let e: Entry, flow: Flow
    private func made(_ k: Stage) -> [Mark] { d.marks.filter { $0.stage == k } }
    private func note(_ k: Stage) -> String {
        if k == .heard { return "\(flow.heard.count) words" }
        if k == .typed { return e.text.contains("\n") ? "\(e.text.split(separator: "\n").count) lines" : "1 line" }
        let n = made(k).count
        return n == 0 ? "none" : n == 1 ? made(k)[0].title : "\(n) changes"
    }

    var body: some View {
        VStack(spacing: 16.pt) {
            Wave(peaks: d.peaks[e.id] ?? []).padding(12.pt).frame(height: 88.pt).modifier(Card())
            HStack(spacing: 0) {
                ForEach(Stage.allCases) { k in
                    unit(k)
                    if k != .typed { Rectangle().fill(k.tint.opacity(0.5)).frame(width: 18.pt, height: 2.5).overlay(Circle().fill(k.tint).frame(width: 8.pt)) }
                }
            }.frame(height: 122.pt)
            panel.padding(16.pt).frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading).modifier(Card())
        }.padding(18.pt)
    }

    /// One bar for each stretch of the words, tall where this step changed something.
    private func meter(_ k: Stage) -> [Double] {
        let n = flow.heard.count, slots = min(max(n, 1), 22)
        return (0..<slots).map { i in
            let words = (i * n / slots)..<max((i + 1) * n / slots, i * n / slots + 1)
            if k == .heard { return 0.25 + 0.75 * min(words.reduce(0) { $0 + d.time($1 + 1) - d.time($1) } / Double(words.count) / 0.7, 1) }
            if k == .typed { return d.typed.contains { t in words.contains { t.from <= $0 && $0 < max(t.to, t.from + 1) } } ? 0.7 : 0.12 }
            return made(k).contains { m in words.contains { m.covers($0) } } ? 1 : 0.12
        }
    }

    private func unit(_ k: Stage) -> some View {
        let on = d.stage == k, busy = k == .heard || k == .typed || !made(k).isEmpty
        return Button { d.stage = k; if d.open?.stage != k { d.mark = made(k).first?.id; d.stage = k } } label: {
            VStack(alignment: .leading, spacing: 8.pt) {
                HStack(spacing: 6.pt) {
                    Image(systemName: k.symbol).foregroundStyle(k.tint)
                    Text(k.title).font(Look.strong)
                    Spacer(minLength: 0)
                    Circle().fill(busy ? k.tint : .secondary.opacity(0.35)).frame(width: 7.pt, height: 7.pt)
                }
                HStack(alignment: .bottom, spacing: 2) { ForEach(Array(meter(k).enumerated()), id: \.offset) { _, h in RoundedRectangle(cornerRadius: 1.5).fill(k.tint.opacity(h > 0.2 ? 0.85 : 0.35)).frame(height: h * 38.pt) } }.frame(height: 38.pt, alignment: .bottom)
                HStack { Text(k == .typed ? "" : took(flow.step(k)?.ms)); Spacer(minLength: 4); Text(note(k)).lineLimit(1) }.font(Look.small).foregroundStyle(.secondary)
            }
            .padding(11.pt).frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
            .modifier(Card()).overlay(RoundedRectangle(cornerRadius: 12).strokeBorder(on ? k.tint : .clear, lineWidth: 1.5)).contentShape(Rectangle())
        }.buttonStyle(.plain).help(k.by).accessibilityLabel("\(k.title), \(note(k))")
    }

    private var before: String {
        switch d.stage {
        case .heard: return flow.steps.first?.other ?? flow.steps.first?.text ?? ""
        case .typed: return flow.step(.changes)?.text ?? e.text
        default: return flow.steps[max((flow.steps.firstIndex { $0.id == d.stage.rawValue } ?? 1) - 1, 0)].text
        }
    }
    private var panel: some View {
        VStack(alignment: .leading, spacing: 14.pt) {
            HStack(spacing: 8.pt) {
                Image(systemName: d.stage.symbol).foregroundStyle(d.stage.tint)
                Text(d.stage.title).font(.system(size: 14.pt, weight: .semibold))
                Text(d.stage.by).foregroundStyle(.secondary)
            }.font(Look.body)
            HStack(alignment: .top, spacing: 24.pt) {
                side(d.stage == .heard ? (flow.steps.first?.other == nil ? "Heard" : "The model that knows names") : "In", colour(before, out: false))
                side(d.stage == .heard ? "The model that hears English best" : "Out", colour(d.stage == .typed ? e.text : flow.step(d.stage)?.text ?? e.text, out: true))
            }
            Spacer(minLength: 0)
            if d.stage != .typed && (d.stage != .heard || d.open?.stage == .heard) { Open(d: d, e: e) }
        }
    }
    private func side(_ title: String, _ words: AttributedString) -> some View {
        VStack(alignment: .leading, spacing: 5.pt) {
            Text(title).font(Look.small).foregroundStyle(.secondary)
            ScrollView { Text(words).font(.system(size: 15.pt)).lineSpacing(5).textSelection(.enabled).frame(maxWidth: .infinity, alignment: .leading) }
        }.frame(maxWidth: .infinity, alignment: .topLeading)
    }
    /// The words of one side with what this step took out or put in marked.
    private func colour(_ text: String, out: Bool) -> AttributedString {
        var a = AttributedString(text)
        guard d.stage != .heard, d.stage != .typed else { return a }
        var from = text.startIndex
        for c in made(d.stage).filter(e.on).flatMap(\.places).sorted(by: { $0.from < $1.from }) {
            let w = (out ? c.now : c.was).trimmingCharacters(in: .whitespacesAndNewlines)
            guard !w.isEmpty, let r = text.range(of: w, range: from..<text.endIndex) ?? text.range(of: w), let at = Range(r, in: a) else { continue }
            if out { a[at].foregroundColor = .green; a[at].backgroundColor = .green.opacity(0.16) } else { a[at].foregroundColor = .red; a[at].strikethroughStyle = .single }
            if r.lowerBound >= from { from = r.upperBound }
        }
        return a
    }
}
