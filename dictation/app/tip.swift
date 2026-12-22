// The phrase for the button under the pointer, in a small window of its own beside it. macOS gives tooltips only to the app in
// front, and this one stays behind the app being typed in.

import AppKit
import Combine
import SwiftUI

struct TipView: View {
    let words: String
    var rich: AttributedString?
    private func wide(_ t: AttributedString) -> CGFloat {
        min(ceil((String(t.characters) as NSString).size(withAttributes: [.font: NSFont.systemFont(ofSize: 12.pt)]).width) + 2, 330.pt)
    }
    /// A phrase, or a list of keys when it has tabs.
    @ViewBuilder private var content: some View {
        if let rich {
            Text(rich).font(.system(size: 12.pt)).lineSpacing(3).frame(width: wide(rich), alignment: .leading)
        } else if words.contains("\t") {
            Grid(alignment: .leading, horizontalSpacing: 14.pt, verticalSpacing: 5.pt) {
                ForEach(words.split(separator: "\n"), id: \.self) { line in
                    let parts = line.split(separator: "\t")
                    GridRow {
                        Text(parts[0]).foregroundStyle(.secondary)
                        Text(parts[1])
                    }
                }
            }.padding(.vertical, 3.pt)
        } else {
            Text(words)
        }
    }
    var body: some View {
        content
            .font(Look.small)
            .fixedSize()
            .padding(.horizontal, 8.pt)
            .padding(.vertical, 5.pt)
            .background(Color(nsColor: .windowBackgroundColor), in: RoundedRectangle(cornerRadius: 6))
            .overlay(RoundedRectangle(cornerRadius: 6).strokeBorder(Look.line))
    }
}

final class Tip {
    static let wait = 0.45
    private let window = NSPanel(contentRect: .zero, styleMask: [.borderless, .nonactivatingPanel], backing: .buffered, defer: true)
    private var watch: AnyCancellable?, due: DispatchWorkItem?, hidden = 0.0

    private let hint: Hint

    init(_ hint: Hint) {
        self.hint = hint
        (window.isOpaque, window.backgroundColor, window.hasShadow, window.ignoresMouseEvents) = (false, .clear, true, true)
        (window.level, window.hidesOnDeactivate, window.animationBehavior) = (.popUpMenu, false, .none)
        window.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary]
        watch = hint.$words.removeDuplicates().sink { [weak self] in self?.change($0) }
    }

    /// The next button's phrase follows at once while one is already showing.
    private func change(_ words: String) {
        due?.cancel()
        let quick = hint.at != nil || window.isVisible || ProcessInfo.processInfo.systemUptime - hidden < 0.2
        guard !words.isEmpty else {
            if window.isVisible { hidden = ProcessInfo.processInfo.systemUptime }
            return window.orderOut(nil)
        }
        let place = hint.at
        let show = DispatchWorkItem { [weak self] in self?.show(words, at: place ?? NSEvent.mouseLocation) }
        due = show
        DispatchQueue.main.asyncAfter(deadline: .now() + (quick ? 0 : Self.wait), execute: show)
    }

    private func show(_ words: String, at p: NSPoint) {
        let view = NSHostingView(rootView: TipView(words: words, rich: hint.rich))
        window.contentView = view
        let size = view.fittingSize, on = NSScreen.screens.first { NSMouseInRect(p, $0.frame, false) }?.visibleFrame ?? .zero
        window.setFrame(Self.place(size, p, on), display: true)
        window.orderFrontRegardless()
    }

    /// Under the pointer, or over it at the foot of the screen, and always whole.
    static func place(_ size: NSSize, _ p: NSPoint, _ on: NSRect) -> NSRect {
        let below = p.y - 20 - size.height
        return NSRect(x: min(max(p.x - size.width / 2, on.minX + 4), on.maxX - size.width - 4), y: below < on.minY + 4 ? p.y + 14 : below, width: size.width, height: size.height)
    }
}
