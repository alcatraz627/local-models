// The Presets page: how dictation writes in each app. The choices live in presets.json, which presets.py reads for every dictation.

import AppKit
import SwiftUI

struct Presets {
    struct Preset: Codable, Identifiable, Equatable {
        var id: String, name: String, symbol: String, apps: [String], after: String
        var hums: Bool, marks: Bool, commands: Bool, lists: Bool, tidy: Bool, stop: Bool
        subscript(_ key: String) -> Bool { ["hums": hums, "marks": marks, "commands": commands, "lists": lists, "tidy": tidy, "stop": stop][key] ?? false }
    }
    struct Answer: Codable { var use: String, presets: [Preset] }
    var use = "auto", all: [Preset] = [], picked = "prompts", trouble: String?
    /// Each switch with a line said and what it becomes, so that nobody has to turn it on to see.
    static let switches: [(key: String, title: String, symbol: String, said: String, typed: String)] = [
        ("hums", "Drop um and uh", "scissors", "um, open the, uh, logs", "Open the logs"),
        ("marks", "Write spoken marks", "textformat.abc.dottedunderline", "open bracket new line close bracket", "(new line)"),
        ("commands", "Write commands, flags and paths", "terminal", "run slash code review", "Run /code-review"),
        ("lists", "Number the things I list", "list.number", "two things. The tabs, and the icons", "1. The tabs  2. The icons"),
        ("tidy", "Carry out changes of mind", "arrow.left.arrow.right", "ten of them. Actually, make that nine", "Nine of them"),
        ("stop", "Keep the last full stop", "smallcircle.filled.circle", "see you there", "See you there."),
    ]
}

extension Studio {
    func loadPresets(_ change: [String] = []) {
        guard !quiet else { return }
        run(["hear", "presets"] + change + ["--json"], 30) { [weak self] data in
            guard let self else { return }
            guard let got = try? JSONDecoder().decode(Presets.Answer.self, from: data) else { self.presets.trouble = change.isEmpty ? "Presets not loaded" : "Not saved"; return }
            (self.presets.use, self.presets.all, self.presets.trouble) = (got.use, got.presets, nil)
        }
    }
    func set(_ p: Presets.Preset, _ key: String, _ value: String) { loadPresets(["set", p.id, key, value]) }
    /// Put a preset back to how it was, one difference at a time.
    func restore(_ p: Presets.Preset) {
        guard let now = presets.all.first(where: { $0.id == p.id }), now != p, presets.trouble == nil else { return }
        if now.apps != p.apps { set(p, "apps", p.apps.joined(separator: ",")) } else if now.after != p.after { set(p, "after", p.after) }
        else if let k = Presets.switches.first(where: { now[$0.key] != p[$0.key] })?.key { set(p, k, p[k] ? "on" : "off") }
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.4) { [weak self] in self?.restore(p) }
    }
}

struct PresetsPage: View {
    @ObservedObject var d: Studio
    var body: some View {
        HStack(alignment: .top, spacing: 16.pt) {
            VStack(alignment: .leading, spacing: 8.pt) {
                ForEach(d.presets.all) { card($0) }
                Spacer(minLength: 0)
                Picker("Use", selection: Binding(get: { d.presets.use }, set: { d.loadPresets(["use", $0]) })) {
                    Text("By the app in front").tag("auto")
                    Divider()
                    ForEach(d.presets.all) { Text("Always \($0.name)").tag($0.id) }
                }.labelsHidden().help("Which preset is used")
            }.frame(width: 250.pt)
            if let p = d.presets.all.first(where: { $0.id == d.presets.picked }) ?? d.presets.all.first { sheet(p).id(p.id) } else {
                VStack(spacing: 8.pt) {
                    if let t = d.presets.trouble { Label(t, systemImage: "exclamationmark.circle.fill").foregroundStyle(.orange); Button("Try Again") { d.presets.trouble = nil; d.loadPresets() } } else { ProgressView().controlSize(.small) }
                }.frame(maxWidth: .infinity, maxHeight: .infinity)
            }
        }.padding(18.pt).font(Look.body).onAppear { if d.presets.all.isEmpty { d.loadPresets() } }
    }

    private func card(_ p: Presets.Preset) -> some View {
        let on = d.presets.picked == p.id, off = Presets.switches.filter { !p[$0.key] }.count, live = d.presets.use == p.id
        return Button { d.presets.picked = p.id } label: {
            HStack(spacing: 10.pt) {
                Image(systemName: p.symbol).font(.system(size: 14.pt)).foregroundStyle(.white).frame(width: 30.pt, height: 30.pt).background(Color.orange.gradient, in: RoundedRectangle(cornerRadius: 8))
                VStack(alignment: .leading, spacing: 1.pt) {
                    Text(p.name).font(Look.strong)
                    Text(off == 0 ? "Everything on" : off == Presets.switches.count - 1 && p.stop ? "Nothing changed" : "\(off) off").font(Look.small).foregroundStyle(.secondary)
                }
                Spacer(minLength: 0)
                if live { Image(systemName: "checkmark.circle.fill").foregroundStyle(.green).help("Used everywhere") }
                HStack(spacing: -5.pt) { ForEach(p.apps.compactMap(Apps.icon).prefix(3), id: \.self) { Image(nsImage: $0).resizable().frame(width: 18.pt, height: 18.pt) } }
            }.padding(10.pt).background(on ? Look.pressed : Look.fill, in: RoundedRectangle(cornerRadius: 11)).contentShape(Rectangle())
        }.buttonStyle(.plain).accessibilityAddTraits(on ? .isSelected : [])
    }

    private func sheet(_ p: Presets.Preset) -> some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 0) {
                HStack {
                    Text(p.name).font(.system(size: 16.pt, weight: .semibold))
                    if let t = d.presets.trouble { Label(t, systemImage: "exclamationmark.circle.fill").foregroundStyle(.orange) }
                    Spacer()
                    Button { d.loadPresets(["reset", p.id]); d.offer("\(p.name) reset") { d.restore(p) } } label: { Label("Reset", systemImage: "arrow.counterclockwise") }.help("Back to how it came")
                }.padding(.bottom, 10.pt)
                ForEach(Presets.switches, id: \.key) { w in
                    let on = p[w.key]
                    HStack(spacing: 12.pt) {
                        Image(systemName: w.symbol).foregroundStyle(on ? .orange : .secondary).frame(width: 20.pt)
                        VStack(alignment: .leading, spacing: 3.pt) {
                            Text(w.title)
                            HStack(spacing: 6.pt) {
                                Text(w.said).strikethrough(on, color: .secondary).foregroundStyle(.secondary)
                                Image(systemName: "arrow.right").foregroundStyle(.tertiary)
                                Text(on ? w.typed : w.key == "stop" ? "See you there" : w.said).foregroundStyle(on ? .green : .primary)
                            }.font(Look.small).fixedSize(horizontal: false, vertical: true)
                        }
                        Spacer(minLength: 8)
                        Toggle(w.title, isOn: Binding(get: { on }, set: { d.set(p, w.key, $0 ? "on" : "off") })).labelsHidden().toggleStyle(.switch)
                    }.padding(.vertical, 9.pt)
                    Divider()
                }
                HStack(spacing: 12.pt) {
                    Image(systemName: "text.cursor").foregroundStyle(.secondary).frame(width: 20.pt)
                    Text("When the words are ready")
                    Spacer()
                    Picker("When the words are ready", selection: Binding(get: { p.after }, set: { d.set(p, "after", $0) })) { Text("As in Settings").tag(""); Text("Type them").tag("type"); Text("Wait for me").tag("wait") }.labelsHidden().fixedSize()
                }.padding(.vertical, 10.pt)
                if p.id != "usual" {
                    Divider()
                    HStack(alignment: .top, spacing: 12.pt) {
                        Image(systemName: "square.grid.2x2").foregroundStyle(.secondary).frame(width: 20.pt)
                        VStack(alignment: .leading, spacing: 8.pt) {
                            Text("Used in")
                            ForEach(p.apps.filter { Apps.icon($0) != nil }, id: \.self) { a in
                                HStack(spacing: 8.pt) {
                                    Image(nsImage: Apps.icon(a)!).resizable().frame(width: 18.pt, height: 18.pt)
                                    Text(Apps.name(a))
                                    Button { d.set(p, "apps", p.apps.filter { $0 != a }.joined(separator: ",")); d.offer("\(Apps.name(a)) taken out") { d.restore(p) } } label: { Image(systemName: "xmark").font(.system(size: 9.pt, weight: .bold)) }.buttonStyle(Quiet()).help("Take it out")
                                }
                            }
                            Menu("Add an App") { ForEach(Apps.open.filter { !p.apps.contains($0) }, id: \.self) { a in Button(Apps.name(a)) { d.set(p, "apps", (p.apps + [a]).joined(separator: ",")) } } }.fixedSize()
                        }
                        Spacer()
                    }.padding(.vertical, 10.pt)
                }
            }.padding(18.pt)
        }.frame(maxWidth: .infinity, maxHeight: .infinity).modifier(Card())
    }
}

/// Names and icons of apps on this Mac.
enum Apps {
    private static var icons: [String: NSImage?] = [:]
    private static func place(_ id: String) -> URL? { NSWorkspace.shared.urlForApplication(withBundleIdentifier: id) }
    static func icon(_ id: String) -> NSImage? {
        if let known = icons[id] { return known }
        let got = place(id).map { NSWorkspace.shared.icon(forFile: $0.path) }
        icons[id] = got
        return got
    }
    static func name(_ id: String) -> String { place(id)?.deletingPathExtension().lastPathComponent ?? id }
    static var open: [String] {
        NSWorkspace.shared.runningApplications.filter { $0.activationPolicy == .regular && $0 != .current }.compactMap(\.bundleIdentifier).sorted { name($0) < name($1) }
    }
}
