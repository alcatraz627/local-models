import SwiftUI
import WidgetKit

/// Draws the widget to pictures, in each state, dark and light.
@main
struct Preview {
    @MainActor static func main() {
        let out = CommandLine.arguments.dropFirst().first ?? "."
        let cost = AppCost(id: "a", name: "Dictation", cpu: 0.004, mem: 92, hours: [.init(h: 1, c: 14, w: 0, s: 3600)])
        let day = [2, 1, 0, 0, 0, 0, 0, 0, 0, 3, 7, 12, 5, 0, 4, 9, 14, 6, 2, 0, 0, 5, 3, 0]
        let all: [(String, VoiceState?)] = [
            ("ready", .init(ready: true, today: 73, minutes: 41, hours: day)),
            ("waiting", .init(ready: true, today: 73, minutes: 41, waiting: 2, hours: day)),
            ("needs", .init(ready: false, needs: "Needs the microphone", today: 4, minutes: 2, hours: Array(day.prefix(10)))),
            ("fresh", .init(ready: true)),
            ("none", nil),
        ]
        for (n, s) in all {
            WidgetShots.draw(n, [.systemSmall, .systemMedium], to: out) { VoiceView(family: $0, entry: .init(date: Date(), state: s, cost: cost)) }
        }
    }
}
