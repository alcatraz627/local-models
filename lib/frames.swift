// Pulls still frames out of a video at chosen times, with no ffmpeg.
//
// `lm hear` uses it to read what was on screen while someone spoke: the name label on a
// Meet speaker tile, or a shared screen. It uses AVFoundation, which ships with macOS.
//
// Usage:
//   frames VIDEO OUTDIR [--width N] [--every SECONDS] [T ...]
//   frames VIDEO --info
// Times are seconds (decimals allowed). Each frame is written as OUTDIR/f<milliseconds>.jpg,
// and one line per frame goes to stdout: "<seconds>\t<path>". --info prints the
// duration and size as JSON.
//
// Build: swiftc -O lib/frames.swift -o outputs/.bin/frames  (lib/meeting.py does this).

import AVFoundation
import CoreGraphics
import Foundation
import ImageIO
import UniformTypeIdentifiers

func fail(_ msg: String, _ code: Int32 = 2) -> Never {
    FileHandle.standardError.write((msg + "\n").data(using: .utf8)!)
    exit(code)
}

var args = Array(CommandLine.arguments.dropFirst())
guard let videoPath = args.first else { fail("usage: frames VIDEO OUTDIR [--width N] [--every S] [T ...] | frames VIDEO --info") }
args.removeFirst()

let asset = AVURLAsset(url: URL(fileURLWithPath: videoPath))
let duration = CMTimeGetSeconds(asset.duration)
guard duration.isFinite, duration > 0 else { fail("cannot read a video duration from \(videoPath)", 3) }
let track = asset.tracks(withMediaType: .video).first

if args.first == "--info" {
    let size = track?.naturalSize ?? .zero
    print("{\"seconds\": \(duration), \"width\": \(Int(size.width)), \"height\": \(Int(size.height)), \"video\": \(track != nil)}")
    exit(0)
}
guard track != nil else { fail("\(videoPath) has no video track", 3) }
guard !args.isEmpty else { fail("missing OUTDIR") }
let outDir = URL(fileURLWithPath: args.removeFirst())
try? FileManager.default.createDirectory(at: outDir, withIntermediateDirectories: true)

var width = 1280.0
var every = 0.0
var times: [Double] = []
var i = 0
while i < args.count {
    switch args[i] {
    case "--width": i += 1; width = Double(args[i]) ?? width
    case "--every": i += 1; every = Double(args[i]) ?? 0
    default:
        guard let t = Double(args[i]) else { fail("not a time in seconds: \(args[i])") }
        times.append(t)
    }
    i += 1
}
if every > 0 {
    var t = 0.0
    while t < duration { times.append(t); t += every }
}
guard !times.isEmpty else { fail("no times given") }

let gen = AVAssetImageGenerator(asset: asset)
gen.appliesPreferredTrackTransform = true
gen.maximumSize = CGSize(width: width, height: width)
// A quarter second either way keeps seeks fast; a speaker label does not change faster.
let slack = CMTime(seconds: 0.25, preferredTimescale: 600)
gen.requestedTimeToleranceBefore = slack
gen.requestedTimeToleranceAfter = slack

var failures = 0
for t in times.sorted() where t >= 0 && t < duration {
    do {
        var actual = CMTime.zero
        let img = try gen.copyCGImage(at: CMTime(seconds: t, preferredTimescale: 600), actualTime: &actual)
        let url = outDir.appendingPathComponent(String(format: "f%08d.jpg", Int((t * 1000).rounded())))
        guard let dest = CGImageDestinationCreateWithURL(url as CFURL, UTType.jpeg.identifier as CFString, 1, nil) else {
            failures += 1; continue
        }
        CGImageDestinationAddImage(dest, img, [kCGImageDestinationLossyCompressionQuality: 0.85] as CFDictionary)
        if CGImageDestinationFinalize(dest) { print("\(t)\t\(url.path)") } else { failures += 1 }
    } catch {
        failures += 1
        FileHandle.standardError.write("no frame at \(t)s: \(error.localizedDescription)\n".data(using: .utf8)!)
    }
}
exit(failures == 0 ? 0 : 1)
