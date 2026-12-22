// What the Settings window shows: the sidebar with its live card and search, and the five pages. The values and the keys are in
// preferences.swift, the pictures above the controls in previews.swift, and the card, the foot and About come from ClaudeMacKit.

import AppKit
import SwiftUI

struct PreferencesView: View {
    static var size: NSSize { NSSize(width: 720.pt, height: 560.pt) }
    @ObservedObject var p: Preferences
    var plain = false                       // for pictures, where the blur cannot be drawn
    var resize: (Int) -> Void = { _ in }

    static let facts = SettingsKit.Facts(
        name: "Dictation", line: "Talk anywhere on the Mac and the words are typed where the cursor is. Nothing leaves this Mac.",
        version: Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? "0",
        repo: URL(string: "https://github.com/alcatraz627/local-models")!,
        places: [.init("App", "app.dashed", Bundle.main.bundlePath), .init("History", "list.bullet", "~/.config/lm/dictate/history.jsonl"),
                 .init("Unwritten", "waveform", "~/.config/lm/dictate/unwritten"), .init("Settings", "gearshape", "~/.config/lm/settings.toml")])

    var body: some View {
        HStack(spacing: 0) {
            sidebar
                .frame(width: 210.pt)
                .background { if plain { Color(nsColor: .underPageBackgroundColor).opacity(0.5) } else { VisualEffect(material: .sidebar).ignoresSafeArea() } }
            Divider().ignoresSafeArea()
            VStack(alignment: .leading, spacing: 0) {
                HStack {
                    Text(p.page.title).font(.system(size: 18.pt, weight: .semibold))
                    Spacer()
                    if let t = p.trouble { Label(t, systemImage: "exclamationmark.circle.fill").foregroundStyle(.orange).font(Look.small).lineLimit(1).help(t) }
                    else if p.saving != nil { ProgressView().controlSize(.small) }
                }.padding(.horizontal, 20.pt).padding(.top, 18.pt).frame(height: 50.pt)
                content.id(p.page).transition(.opacity).frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .top)
            }
            .background(Color(nsColor: .windowBackgroundColor).ignoresSafeArea())
            .animation(Look.move(Look.fast), value: p.page)
        }
        .font(Look.body)
        .environment(\.settingsKitScale, Look.scale)
        .environment(\.flash, p.flash)
        .controlSize(Look.size == 0 ? .small : Look.size == 1 ? .regular : .large)
        .frame(width: Self.size.width, height: Self.size.height)
    }

    private var sidebar: some View {
        VStack(alignment: .leading, spacing: 2.pt) {
            SettingsKit.Header(Self.facts, icon: { LiveIcon(p: p) }, back: { Waves(p: p) }).padding(.top, 30.pt).padding(.bottom, 6.pt)
            Finder(p: p).padding(.bottom, 6.pt)
            if p.search.trimmingCharacters(in: .whitespaces).isEmpty {
                ForEach(Preferences.Page.allCases) { page in
                    SettingsKit.PageRow(page.title, page.symbol, page.tint, on: p.page == page) { p.page = page }.focusEffectDisabled()
                }
            } else { Matches(p: p) }
            Spacer(minLength: 0)
            SettingsKit.Foot(look: p.theme, size: sizes(p, resize)).focusEffectDisabled()
        }.padding(10.pt)
    }

    @ViewBuilder private var content: some View {
        switch p.page {
        case .general: GeneralPage(p: p, resize: resize)
        case .names: NamesPage(p: p)
        case .speech: SpeechPage(p: p)
        case .keys: KeysPage(p: p)
        case .about:
            SettingsKit.About(Self.facts, notes: Self.notes, icon: { LiveIcon(p: p) }, back: { Waves(p: p) }, checker: { Built(p: p) })
        }
    }

    /// The changelog is the whole toolkit's, by date. Only the lines about dictation belong here.
    static let notes: [SettingsKit.Notes] = SettingsKit.Notes.bundled.compactMap { n in
        var n = n
        n.groups = n.groups.map { g in var g = g; g.items = g.items.filter { $0.localizedCaseInsensitiveContains("dictation") || $0.contains("lm hear") }; return g }.filter { !$0.items.isEmpty }
        if let d = try? Date(n.version, strategy: .iso8601.year().month().day()) { n.version = d.formatted(.dateTime.day().month(.wide).year()) }
        return n.groups.isEmpty ? nil : n
    }
}

private func sizes(_ p: Preferences, _ resize: @escaping (Int) -> Void) -> Binding<SettingsKit.Size> {
    Binding(get: { SettingsKit.Size.allCases[min(p.size, 2)] }, set: { resize(SettingsKit.Size.allCases.firstIndex(of: $0) ?? Look.usual) })
}
extension Preferences {
    var theme: Binding<SettingsKit.Look> { Binding(get: { SettingsKit.Look(rawValue: self.look) ?? .system }, set: { self.style($0.rawValue) }) }
}

/// When the app was built. It comes from the source on this Mac, so a newer version is one build away and not a download.
private struct Built: View {
    @ObservedObject var p: Preferences
    private var at: Date? { Bundle.main.executableURL.flatMap { try? FileManager.default.attributesOfItem(atPath: $0.path)[.modificationDate] as? Date } }
    var body: some View {
        if p.saving == "app" { ProgressView().controlSize(.small); Text("Building").foregroundStyle(.secondary) }
        else if p.stale { Button("Build Again") { p.rebuild() }.controlSize(.small).help("The source on this Mac is newer than the app") }
        else if let at { Text("Built \(at.formatted(.relative(presentation: .named)))").foregroundStyle(.secondary).help(at.formatted(date: .long, time: .shortened)) }
    }
}

// MARK: - Search

private struct Finder: View {
    @ObservedObject var p: Preferences
    @FocusState private var typing: Bool
    var body: some View {
        HStack(spacing: 6.pt) {
            Image(systemName: "magnifyingglass").foregroundStyle(.secondary)
            TextField("Search", text: $p.search, prompt: Text("Search")).textFieldStyle(.plain).focused($typing)
            if !p.search.isEmpty {
                Button { p.search = "" } label: { Image(systemName: "xmark.circle.fill").foregroundStyle(.secondary) }.buttonStyle(.plain).help("Clear the search").accessibilityLabel("Clear the search")
            }
        }
        .padding(.horizontal, 8.pt).frame(height: 28.pt)
        .background(Look.fill, in: RoundedRectangle(cornerRadius: 7))
        .onChange(of: p.searching) { _, _ in typing = true }
        .onChange(of: typing) { _, on in p.typingSearch = on }
        .onDisappear { p.typingSearch = false }
    }
}

private struct Matches: View {
    @ObservedObject var p: Preferences
    var body: some View {
        let all = p.matches
        if all.isEmpty { Text("No match").foregroundStyle(.secondary).padding(8.pt) }
        ForEach(Array(all.enumerated()), id: \.element.title) { i, m in
            Button { p.open(i) } label: {
                HStack(spacing: 9.pt) {
                    Image(systemName: m.page.symbol).font(.system(size: 11.pt, weight: .semibold)).foregroundStyle(.white)
                        .frame(width: 22.pt, height: 22.pt).background(m.page.tint.gradient, in: RoundedRectangle(cornerRadius: 6.pt))
                    VStack(alignment: .leading, spacing: 0) {
                        Text(marked(m.title, p.search)).lineLimit(1)
                        Text(m.page.title).font(Look.small).foregroundStyle(.secondary)
                    }
                    Spacer(minLength: 0)
                }
                .padding(.horizontal, 8.pt).padding(.vertical, 4.pt)
                .background(i == p.chosen ? Look.pressed : .clear, in: RoundedRectangle(cornerRadius: 7)).contentShape(Rectangle())
            }.buttonStyle(.plain).focusEffectDisabled()
        }
    }
}

private struct FlashKey: EnvironmentKey { static let defaultValue: String? = nil }
extension EnvironmentValues { var flash: String? { get { self[FlashKey.self] } set { self[FlashKey.self] = newValue } } }

/// A setting's symbol and name, marked for a moment when a search has just led to it.
private struct Named: View {
    let title: String, symbol: String
    @Environment(\.flash) private var flash
    init(_ title: String, _ symbol: String) { (self.title, self.symbol) = (title, symbol) }
    var body: some View {
        HStack(spacing: 9.pt) {
            Image(systemName: symbol).foregroundStyle(.secondary).frame(width: 18.pt)
            Text(title).padding(.horizontal, 4.pt).background(flash == title ? Color.yellow.opacity(0.45) : .clear, in: RoundedRectangle(cornerRadius: 4)).padding(.horizontal, -4.pt)
        }.animation(Look.move(Look.slow), value: flash)
    }
}

/// A setting's name on the left and its control on the right.
private struct Line<C: View>: View {
    let title: String, symbol: String
    @ViewBuilder let control: () -> C
    init(_ title: String, _ symbol: String, @ViewBuilder control: @escaping () -> C) { (self.title, self.symbol, self.control) = (title, symbol, control) }
    var body: some View { LabeledContent { control() } label: { Named(title, symbol) } }
}

/// A page: what it changes, drawn above, and the controls that scroll under it.
private struct Sheet<Top: View, C: View>: View {
    @ViewBuilder let top: () -> Top
    @ViewBuilder let content: () -> C
    var body: some View {
        VStack(spacing: 0) {
            top()
            Form { content() }.formStyle(.grouped).scrollContentBackground(.hidden).font(Look.body)
        }
    }
}

// MARK: - The pages

private struct GeneralPage: View {
    @ObservedObject var p: Preferences
    let resize: (Int) -> Void
    private func on(_ key: String) -> Binding<Bool> { Binding(get: { p.values[key] == "true" }, set: { p.set(key, $0 ? "true" : "false") }) }
    var body: some View {
        Sheet { PanelPreview(tidy: p.values["hear.tidy"] != "false", wait: p.values["hear.after"] == "wait") } content: {
            Section {
                Line("Hold to talk", "mic") { TalkKeys(p: p) }
                Picker(selection: Binding(get: { p.values["hear.after"] ?? "type" }, set: { p.set("hear.after", $0) })) {
                    Text("Type them").tag("type")
                    Text("Wait for me").tag("wait")
                } label: { Named("When the words are ready", "text.cursor") }.accessibilityLabel("When the words are ready")
                Toggle(isOn: on("hear.tidy")) { Named("Tidy what I say", "wand.and.stars") }.accessibilityLabel("Tidy what I say")
            }
            Section {
                Line("Microphone", "mic.badge.plus") {
                    if p.micAllowed { Text(p.mic).foregroundStyle(.secondary).lineLimit(1).help(p.mic); Button("Sound") { open("com.apple.Sound-Settings.extension?input") } }
                    else { Label("Not allowed", systemImage: "exclamationmark.circle.fill").foregroundStyle(.orange); Button("Allow") { open("com.apple.preference.security?Privacy_Microphone") } }
                }
                Line("Typing for you", "keyboard") {
                    if p.typingAllowed { Label("Allowed", systemImage: "checkmark.circle.fill").foregroundStyle(.green) }
                    else { Label("Not allowed", systemImage: "exclamationmark.circle.fill").foregroundStyle(.orange); Button("Allow") { open("com.apple.preference.security?Privacy_Accessibility") } }
                }
            }
            Section {
                Toggle(isOn: on("hear.dock")) { Named("Show in the Dock", "dock.rectangle") }.accessibilityLabel("Show in the Dock")
                Line("Theme", "circle.lefthalf.filled") { SettingsKit.LookPicker(p.theme).focusEffectDisabled() }
                Line("Text size", "textformat.size") { SettingsKit.SizePicker(sizes(p, resize)).focusEffectDisabled() }
            }
        }
    }
    private func open(_ pane: String) { NSWorkspace.shared.open(URL(string: "x-apple.systempreferences:\(pane)")!) }
}

/// The keys that start dictation, each of which can be taken out while another is left, and a way to add one by pressing it.
private struct TalkKeys: View {
    @ObservedObject var p: Preferences
    var body: some View {
        HStack(spacing: 6.pt) {
            ForEach(p.keys, id: \.self) { k in
                HStack(spacing: 4.pt) {
                    Text(Preferences.shown(k)).font(.system(size: 11.pt, weight: .medium, design: .rounded))
                    if p.keys.count > 1 {
                        Button { p.drop(key: k) } label: { Image(systemName: "xmark").font(.system(size: 8.pt, weight: .bold)).foregroundStyle(.secondary).contentShape(Rectangle()) }
                            .buttonStyle(.plain).help("Stop using this key").accessibilityLabel("Stop using \(Preferences.shown(k))")
                    }
                }
                .padding(.horizontal, 7.pt).frame(minWidth: 26.pt, minHeight: 21.pt)
                .background(Look.fill, in: RoundedRectangle(cornerRadius: 5)).overlay(RoundedRectangle(cornerRadius: 5).strokeBorder(Look.line))
            }
            if p.catching { Text("Press a key").foregroundStyle(.secondary); Button("Cancel") { p.catching = false } }
            else { Button("Add") { p.catching = true }.help("Add a key by pressing it") }
        }
    }
}

struct KeyCap: View {
    let text: String
    init(_ text: String) { self.text = text }
    var body: some View {
        Text(text).font(.system(size: 11.pt, weight: .medium, design: .rounded)).padding(.horizontal, 7.pt).padding(.vertical, 2.pt).frame(minWidth: 26.pt)
            .background(Look.fill, in: RoundedRectangle(cornerRadius: 5)).overlay(RoundedRectangle(cornerRadius: 5).strokeBorder(Look.line))
    }
}

private struct NamesPage: View {
    @ObservedObject var p: Preferences
    @State private var new = ""
    private func add() {
        let n = new.trimmingCharacters(in: CharacterSet(charactersIn: ", ").union(.whitespaces))
        guard !n.isEmpty, !p.names.contains(n) else { return }
        p.set("hear.names", (p.names + [n]).joined(separator: ", "))
        new = ""
    }
    var body: some View {
        Sheet { EmptyView() } content: {
            Section {
                HStack {
                    TextField("Name", text: $new, prompt: Text("Add a name")).labelsHidden().onSubmit(add)
                    Button("Add", action: add).disabled(new.trimmingCharacters(in: .whitespaces).isEmpty).help("Spell this name right from now on")
                }
                if p.names.isEmpty { Text("Names you add, and ones learned when you fix a word").font(Look.small).foregroundStyle(.secondary) }
                else { Chips(p.names) { gone in p.set("hear.names", p.names.filter { $0 != gone }.joined(separator: ", ")) } }
            } header: { Named("Your names", "person.text.rectangle") }
            if !p.known.isEmpty { Section { Chips(p.known) } header: { Named("Names from projects and agents", "folder") } }
        }
    }
}

/// Short words side by side, over as many lines as they need.
private struct Chips: View {
    let words: [String], remove: ((String) -> Void)?
    init(_ words: [String], remove: ((String) -> Void)? = nil) { (self.words, self.remove) = (words, remove) }
    var body: some View {
        Flow(gap: 6.pt) {
            ForEach(words, id: \.self) { w in
                HStack(spacing: 5.pt) {
                    Text(w)
                    if let remove { Button { remove(w) } label: { Image(systemName: "xmark").font(.system(size: 8.pt, weight: .bold)).foregroundStyle(.secondary).contentShape(Rectangle()) }.buttonStyle(.plain).help("Remove").accessibilityLabel("Remove \(w)") }
                }.font(.system(size: 12.pt)).padding(.horizontal, 9.pt).frame(height: 24.pt).background(Look.fill, in: Capsule())
            }
        }.padding(.vertical, 2.pt)
    }
}

private struct Flow: Layout {
    let gap: CGFloat
    private func rows(_ wide: CGFloat, _ subviews: Subviews) -> (places: [CGPoint], tall: CGFloat) {
        var at = CGPoint.zero, line: CGFloat = 0, out: [CGPoint] = []
        for v in subviews {
            let s = v.sizeThatFits(.unspecified)
            if at.x > 0 && at.x + s.width > wide { at = CGPoint(x: 0, y: at.y + line + gap); line = 0 }
            out.append(at)
            at.x += s.width + gap
            line = max(line, s.height)
        }
        return (out, at.y + line)
    }
    func sizeThatFits(proposal p: ProposedViewSize, subviews: Subviews, cache: inout ()) -> CGSize {
        let wide = p.width ?? 400
        return CGSize(width: wide, height: rows(wide, subviews).tall)
    }
    func placeSubviews(in b: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) {
        for (v, at) in zip(subviews, rows(b.width, subviews).places) { v.place(at: CGPoint(x: b.minX + at.x, y: b.minY + at.y), proposal: .unspecified) }
    }
}

private struct SpeechPage: View {
    @ObservedObject var p: Preferences
    private let hours = (0..<24).map { String(format: "%02d:00", $0) }
    private func value(_ key: String, _ usual: String) -> Binding<String> { Binding(get: { p.values[key].flatMap { $0.isEmpty ? nil : $0 } ?? usual }, set: { p.set(key, $0) }) }
    private func speaks(_ l: String) -> Binding<Bool> {
        Binding(get: { p.languages.contains(l) }, set: { on in p.set("hear.languages", (on ? p.languages + [l] : p.languages.filter { $0 != l }).joined(separator: ", ")) })
    }
    private func hour(_ key: String, _ usual: Int) -> Int { p.values[key].flatMap { Int($0.prefix(2)) } ?? usual }
    private func long(_ s: String) -> String { s == "1h" ? "1 hour" : s.replacingOccurrences(of: "m", with: " minutes").replacingOccurrences(of: "h", with: " hours") }
    var body: some View {
        let auto = p.values["hear.auto"] == "true", kept = p.values["hear.keep_warm"].flatMap { $0.isEmpty ? nil : $0 } ?? "30m"
        Sheet { DayPreview(rows: p.recent, warm: Preferences.seconds(kept), day: auto ? (hour("hear.auto_from", 9), hour("hear.auto_until", 19)) : nil) } content: {
            Section {
                Picker(selection: value("hear.keep_warm", "30m")) { ForEach(["10m", "15m", "30m", "45m", "1h", "2h"], id: \.self) { Text(long($0)).tag($0) } } label: { Named("Stays ready for", "timer") }.accessibilityLabel("Stays ready for")
                Toggle(isOn: Binding(get: { auto }, set: { p.set("hear.auto", $0 ? "true" : "false") })) { Named("Ready all day", "sun.max") }.accessibilityLabel("Ready all day")
                if auto {
                    Line("Between", "clock") {
                        Picker("From", selection: value("hear.auto_from", "09:00")) { ForEach(hours, id: \.self) { Text($0).tag($0) } }.labelsHidden().fixedSize()
                        Text("and").foregroundStyle(.secondary)
                        Picker("Until", selection: value("hear.auto_until", "19:00")) { ForEach(hours, id: \.self) { Text($0).tag($0) } }.labelsHidden().fixedSize()
                    }
                }
            } footer: { Text("Ready means the words come in about a quarter of a second, not two.").font(Look.small).foregroundStyle(.secondary) }
            Section {
                ForEach(["English", "Hindi"] + p.languages.filter { !["English", "Hindi"].contains($0) }, id: \.self) { l in Toggle(isOn: speaks(l)) { Named(l, "globe") }.accessibilityLabel(l) }
            } header: { Named("Languages you speak", "bubble.left.and.text.bubble.right") } footer: { Text("Words heard in another language are shown and not typed.").font(Look.small).foregroundStyle(.secondary) }
        }
    }
}

private struct KeysPage: View {
    @ObservedObject var p: Preferences
    private var rows: [(String, String)] { Keys.list.split(separator: "\n").map { let p = $0.split(separator: "\t"); return (String(p[0]), String(p[1])) } }
    var body: some View {
        Sheet { KeyboardPreview(keys: p.keys) } content: {
            Section {
                Line("Hold to talk", "mic") { TalkKeys(p: p) }
                LabeledContent("Stop and keep the recording") { KeyCap("Esc") }
                LabeledContent("Listen without holding") { Text("Tap the key").foregroundStyle(.secondary) }
            } header: { Named("Keys while talking", "waveform") }
            Section { ForEach(rows, id: \.0) { r in LabeledContent(r.1) { HStack(spacing: 4.pt) { ForEach(r.0.split(separator: " "), id: \.self) { KeyCap(String($0)) } } } } } header: { Named("Keys in the history", "list.bullet") }
        }
    }
}
