import Foundation

/// What the desktop widget knows about dictation: whether you can talk now,
/// and how much is waiting. Never a word of what was said. The app and its
/// widget both compile this file.
struct VoiceState: Codable, Equatable {
    var ready: Bool
    /// What is missing, in a few words, when it is not ready.
    var needs = ""
    /// Dictations made today, and the minutes of talking in them.
    var today = 0
    var minutes = 0.0
    /// Dictations with nowhere to go yet.
    var waiting = 0
    /// How many were made in each hour of today, midnight first.
    var hours: [Int]?

    /// The part worth redrawing the widget for at once.
    var headline: String { "\(ready)\(needs)\(waiting)" }
}
