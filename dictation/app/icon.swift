import SwiftUI

/// Speech turning into typing: voice bars that end in a text cursor. The bars go red while the microphone is on.
struct Icon: View {
    static let usual = [150.0, 310, 440, 250]
    var live = false
    var bars = usual
    var body: some View {
        ZStack {
            RoundedRectangle(cornerRadius: 185, style: .continuous)
                .fill(LinearGradient(colors: [Color(red: 0.19, green: 0.23, blue: 0.33), Color(red: 0.08, green: 0.10, blue: 0.16)], startPoint: .top, endPoint: .bottom))
                .overlay(RoundedRectangle(cornerRadius: 185, style: .continuous).strokeBorder(.white.opacity(0.14), lineWidth: 5))
                .frame(width: 824, height: 824)
                .shadow(color: .black.opacity(0.3), radius: 14, y: 10)
            HStack(spacing: 44) {
                ForEach(Array(bars.enumerated()), id: \.offset) { _, h in
                    Capsule().fill(live ? Color(red: 1, green: 0.33, blue: 0.30) : Color(red: 0.52, green: 0.80, blue: 1)).frame(width: 58, height: h)
                }
                Beam().stroke(.white, style: StrokeStyle(lineWidth: 38, lineCap: .round, lineJoin: .round)).frame(width: 120, height: 440).padding(.leading, 14)
            }
        }.frame(width: 1024, height: 1024)
    }
    struct Beam: SwiftUI.Shape {
        func path(in r: CGRect) -> Path {
            var p = Path()
            for y in [r.minY, r.maxY] {
                let bend = y == r.minY ? r.minY + 40 : r.maxY - 40
                p.move(to: CGPoint(x: r.minX, y: y))
                p.addQuadCurve(to: CGPoint(x: r.midX, y: bend), control: CGPoint(x: r.midX, y: y))
                p.addQuadCurve(to: CGPoint(x: r.maxX, y: y), control: CGPoint(x: r.midX, y: y))
            }
            p.move(to: CGPoint(x: r.midX, y: r.minY + 40))
            p.addLine(to: CGPoint(x: r.midX, y: r.maxY - 40))
            return p
        }
    }
    @MainActor static func image(live: Bool) -> NSImage? { ImageRenderer(content: Icon(live: live)).nsImage }
}
