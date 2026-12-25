import SwiftUI
import WidgetKit

// The desktop widget: can I talk now, and is anything waiting for me? The app
// writes the file it reads, only when the answer changed.

let app = "com.alcatraz.gcc-lm-dictate"

struct VoiceEntry: TimelineEntry {
    let date: Date
    var state: VoiceState?
    var cost: AppCost?

    static func now() -> VoiceEntry {
        let read = WidgetFiles.state("zdictator", as: VoiceState.self, while: app)
        var state = read?.value
        // The counts are of the day they were written on.
        if let at = read?.at, !Calendar.current.isDateInToday(at) { state?.today = 0; state?.minutes = 0; state?.hours = nil }
        return VoiceEntry(date: Date(), state: state, cost: WidgetFiles.cost(of: app))
    }
}

struct VoiceProvider: TimelineProvider {
    func placeholder(in context: Context) -> VoiceEntry { VoiceEntry(date: Date()) }
    func getSnapshot(in context: Context, completion: @escaping (VoiceEntry) -> Void) { completion(.now()) }
    func getTimeline(in context: Context, completion: @escaping (Timeline<VoiceEntry>) -> Void) {
        completion(Timeline(entries: [.now()], policy: .after(Date().addingTimeInterval(1800))))
    }
}

extension WidgetBrand {
    /// The bars of a voice, as in Settings.
    static let app = WidgetBrand(name: "zdictator", tint: Color(red: 0.36, green: 0.66, blue: 1)) { c, size in
        for (i, high) in [12.0, 26, 18, 30, 22, 28, 14, 20, 10, 16].enumerated() {
            let bar = CGRect(x: size.width - 12 - Double(i) * 12, y: 23 - high / 2, width: 4, height: high)
            c.fill(Path(roundedRect: bar, cornerRadius: 2), with: .color(.blue.opacity(0.75)))
        }
    }
}

struct VoiceView: View {
    let family: WidgetFamily
    let entry: VoiceEntry
    private static let blue = Color(red: 0.36, green: 0.66, blue: 1)

    var body: some View {
        Group {
            if let s = entry.state {
                VStack(alignment: .leading, spacing: 6) {
                    WidgetHead(word: s.ready ? "Ready" : s.needs.isEmpty ? "Not ready" : s.needs, color: s.ready ? .green : .orange, at: nil)
                    if family == .systemSmall { small(s) } else { wide(s) }
                }
            } else {
                VStack(spacing: 6) {
                    Image(systemName: "mic.slash").font(.system(size: 24)).foregroundStyle(.tertiary)
                    Text("zdictator is not running").font(.system(size: 11, weight: .medium)).foregroundStyle(.secondary).multilineTextAlignment(.center)
                }
                .frame(maxWidth: .infinity, maxHeight: .infinity)
            }
        }
        .widget(of: .app)
    }

    private func small(_ s: VoiceState) -> some View {
        VStack(alignment: .leading, spacing: 4) {
            Wave(hours: s.hours ?? [], tint: s.ready ? Self.blue : .secondary).frame(maxHeight: .infinity)
            if s.waiting > 0 { waiting(s.waiting) } else { count(s, 20) }
        }
    }

    private func wide(_ s: VoiceState) -> some View {
        VStack(alignment: .leading, spacing: 6) {
            HStack(spacing: 14) {
                VStack(alignment: .leading, spacing: 5) {
                    count(s, 26)
                    if s.waiting > 0 { waiting(s.waiting) }
                }
                .fixedSize()
                VStack(spacing: 2) {
                    Wave(hours: s.hours ?? [], tint: s.ready ? Self.blue : .secondary)
                    HStack { Text("12 AM"); Spacer(); Text("noon"); Spacer(); Text("12 AM") }.font(.system(size: 8.5)).foregroundStyle(.secondary)
                }
            }
            .frame(maxHeight: .infinity)
            WidgetFoot(cost: entry.cost)
        }
    }

    private func count(_ s: VoiceState, _ size: CGFloat) -> some View {
        HStack(alignment: .firstTextBaseline, spacing: 4) {
            Text("\(s.today)").font(.system(size: size, weight: .semibold, design: .rounded)).monospacedDigit()
            Text(s.minutes >= 1 ? "today, \(Int(s.minutes.rounded())) min" : "today").font(.system(size: 10.5)).foregroundStyle(.secondary).lineLimit(1)
        }
    }

    private func waiting(_ n: Int) -> some View {
        Label("\(n) waiting", systemImage: "tray.full.fill").font(.system(size: 11, weight: .semibold)).lineLimit(1)
            .padding(.horizontal, 7).padding(.vertical, 3).background(Capsule().fill(Color.orange.opacity(0.22)))
    }
}

/// The day as a voice: a bar an hour, tall where the most was said, with a
/// tick for the hours that were quiet.
struct Wave: View {
    let hours: [Int], tint: Color

    var body: some View {
        let top = Double(max(hours.max() ?? 0, 1)), now = Calendar.current.component(.hour, from: Date())
        GeometryReader { g in
            HStack(spacing: 0) {
                ForEach(0..<24, id: \.self) { h in
                    let n = h < hours.count ? Double(hours[h]) : 0
                    Capsule().fill(n > 0 ? AnyShapeStyle(tint) : AnyShapeStyle(Color.primary.opacity(h <= now ? 0.22 : 0.1)))
                        .frame(width: max(2.5, g.size.width / 24 * 0.56), height: n > 0 ? max(7, g.size.height * (0.25 + 0.75 * n / top)) : 3)
                        .frame(maxWidth: .infinity)
                }
            }
            .frame(maxHeight: .infinity)
        }
        .accessibilityHidden(true)
    }
}

struct Sized: View {
    @Environment(\.widgetFamily) private var family
    let entry: VoiceEntry
    var body: some View { VoiceView(family: family, entry: entry) }
}

struct VoiceWidget: Widget {
    var body: some WidgetConfiguration {
        StaticConfiguration(kind: "\(app).voice", provider: VoiceProvider()) { Sized(entry: $0) }
            .configurationDisplayName("zdictator")
            .description("Whether you can talk now, and what is waiting for you.")
            .supportedFamilies([.systemSmall, .systemMedium])
    }
}

#if !WIDGET_PREVIEW
@main
struct VoiceWidgets: WidgetBundle {
    var body: some Widget { VoiceWidget() }
}
#endif
