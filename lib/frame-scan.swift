// Reads every frame of a recording and prints how much of the picture changed since the one before.
//
//   frame-scan VIDEO                  one line a frame: seconds, changed share (0-1), change box x y w h (0-1), vertical shift
//   frame-scan VIDEO OUT WIDTH T ...  writes the frame showing at each time T as OUT/f<ms>.jpg, WIDTH px wide
//
// T is given in whole milliseconds, so a frame up to 2 ms after it still counts as the one showing.
// The change is measured on a small grey copy, so compression noise does not count as movement.
// lib/see-video.py builds and runs it. lib/frames.swift is the quick reader for a few loose times.
import AVFoundation
import CoreImage
import Foundation
import ImageIO
import UniformTypeIdentifiers

let args = CommandLine.arguments
guard args.count >= 2 else { print("usage: frame-scan VIDEO [OUT WIDTH T ...]"); exit(2) }
let asset = AVURLAsset(url: URL(fileURLWithPath: args[1]))
guard let track = asset.tracks(withMediaType: .video).first, let reader = try? AVAssetReader(asset: asset) else {
    FileHandle.standardError.write("no video track in \(args[1])\n".data(using: .utf8)!); exit(3)
}
let out = AVAssetReaderTrackOutput(track: track, outputSettings: [kCVPixelBufferPixelFormatTypeKey as String: kCVPixelFormatType_420YpCbCr8BiPlanarFullRange])
out.alwaysCopiesSampleData = false
reader.add(out)
reader.startReading()

var wanted = args.count > 4 ? args[4...].compactMap(Double.init).sorted() : []
let folder = args.count > 2 ? URL(fileURLWithPath: args[2]) : nil
let outWidth = args.count > 3 ? Double(args[3]) ?? 640 : 640
let ci = CIContext()
func save(_ buffer: CVPixelBuffer, _ t: Double) {
    guard let folder else { return }
    var im = CIImage(cvPixelBuffer: buffer)
    let k = outWidth / im.extent.width
    im = im.transformed(by: CGAffineTransform(scaleX: k, y: k))
    guard let cg = ci.createCGImage(im, from: im.extent),
          let dest = CGImageDestinationCreateWithURL(folder.appendingPathComponent(String(format: "f%07d.jpg", Int((t * 1000).rounded()))) as CFURL, UTType.jpeg.identifier as CFString, 1, nil) else { return }
    CGImageDestinationAddImage(dest, cg, [kCGImageDestinationLossyCompressionQuality: 0.9] as CFDictionary)
    CGImageDestinationFinalize(dest)
}

let GW = 160
var GH = 90
var last: [Int16] = []
var lastBuffer: CVPixelBuffer?
var text = ""
while let sample = out.copyNextSampleBuffer() {
    guard let buffer = CMSampleBufferGetImageBuffer(sample) else { continue }
    let t = CMTimeGetSeconds(CMSampleBufferGetPresentationTimeStamp(sample))
    if !wanted.isEmpty {
        while let w = wanted.first, t > w + 0.002 { if let b = lastBuffer { save(b, w) }; wanted.removeFirst() }
        lastBuffer = buffer
        continue
    }
    if folder != nil { break }
    CVPixelBufferLockBaseAddress(buffer, .readOnly)
    let w = CVPixelBufferGetWidthOfPlane(buffer, 0), h = CVPixelBufferGetHeightOfPlane(buffer, 0), row = CVPixelBufferGetBytesPerRowOfPlane(buffer, 0)
    let px = CVPixelBufferGetBaseAddressOfPlane(buffer, 0)!.assumingMemoryBound(to: UInt8.self)
    GH = max(1, GW * h / w)
    var now = [Int16](repeating: 0, count: GW * GH)
    for gy in 0..<GH {
        let y0 = gy * h / GH, y1 = max(y0 + 1, (gy + 1) * h / GH)
        for gx in 0..<GW {
            let x0 = gx * w / GW, x1 = max(x0 + 1, (gx + 1) * w / GW)
            var sum = 0, n = 0
            for y in y0..<y1 { let p = px + y * row; for x in x0..<x1 { sum += Int(p[x]); n += 1 } }
            now[gy * GW + gx] = Int16(sum / n)
        }
    }
    CVPixelBufferUnlockBaseAddress(buffer, .readOnly)
    var changed = 0, minX = GW, minY = GH, maxX = -1, maxY = -1, shift = 0
    if !last.isEmpty {
        for i in 0..<now.count where abs(now[i] - last[i]) > 3 {
            changed += 1
            let x = i % GW, y = i / GW
            minX = min(minX, x); maxX = max(maxX, x); minY = min(minY, y); maxY = max(maxY, y)
        }
        // How far the changed part moved up or down, in grid rows: the shift that matches best.
        if changed > 40, maxY - minY > 12 {
            var best = Int.max
            for d in -8...8 {
                var cost = 0, n = 0
                for y in max(minY, minY - d)...min(maxY, maxY - d) where y + d >= minY && y + d <= maxY {
                    for x in minX...maxX { cost += Int(abs(now[y * GW + x] - last[(y + d) * GW + x])); n += 1 }
                }
                let score = n > 0 ? cost * 1000 / n : Int.max
                if score < best || (score == best && abs(d) < abs(shift)) { best = score; shift = d }
            }
        }
    }
    let share = Double(changed) / Double(GW * GH)
    let box = changed > 0 ? String(format: "%.3f %.3f %.3f %.3f", Double(minX) / Double(GW), Double(minY) / Double(GH), Double(maxX - minX + 1) / Double(GW), Double(maxY - minY + 1) / Double(GH)) : "0 0 0 0"
    text += String(format: "%.4f %.5f ", t, share) + box + " \(shift)\n"
    last = now
}
if let b = lastBuffer { for w in wanted { save(b, w) } }
print(text, terminator: "")
