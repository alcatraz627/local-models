// The Settings window. The values live in `lm settings`, where the terminal changes the same ones; this reads and sets them
// through `lm` and keeps no copy. Text size and appearance belong to this app alone.

import AppKit
import AVFoundation
import SwiftUI

final class Preferences: ObservableObject {
    enum Page: String, CaseIterable, Identifiable {
        case general, names, speech, keys, about
        var id: Self { self }
        var title: String { self == .names ? "Names" : self == .speech ? "Speech" : self == .keys ? "Keyboard" : self == .about ? "About" : "General" }
        var symbol: String { ["general": "gearshape.fill", "names": "character.book.closed.fill", "speech": "waveform", "keys": "keyboard.fill", "about": "info"][rawValue]! }
        var tint: Color { [.general: .gray, .names: .green, .speech: .orange, .keys: .indigo, .about: .blue][self]! }
    }
    @Published var page = Page.general { didSet { UserDefaults.standard.set(page.rawValue, forKey: "settingsPage") } }
    @Published private(set) var values: [String: String] = [:]
    @Published private(set) var known: [String] = []        // names looked up from the projects and agents
    @Published private(set) var saving: String?
    @Published private(set) var trouble: String?
    @Published var catching = false                         // waiting for the owner to press the new key
    @Published var size = Look.size
    @Published private(set) var look = UserDefaults.standard.string(forKey: "appearance") ?? "system"
    @Published private(set) var mic = ""
    @Published private(set) var micAllowed = true
    @Published private(set) var typingAllowed = true
    private let run: ([String], @escaping (Data) -> Void) -> Void

    init(run: @escaping ([String], @escaping (Data) -> Void) -> Void) {
        self.run = run
        page = UserDefaults.standard.string(forKey: "settingsPage").flatMap(Page.init) ?? .general
    }

    var names: [String] { split("hear.names") }
    var languages: [String] { split("hear.languages") }
    func split(_ key: String) -> [String] { (values[key] ?? "").split(separator: ",").map { $0.trimmingCharacters(in: .whitespaces) }.filter { !$0.isEmpty } }

    func load() {
        allowed()
        run(["settings", "list", "--json"]) { [weak self] data in
            guard let rows = (try? JSONSerialization.jsonObject(with: data)) as? [[String: Any]] else { self?.trouble = "lm settings did not answer"; return }
            self?.values = Dictionary(rows.compactMap { r in (r["key"] as? String).flatMap { k in k.hasPrefix("hear.") ? (k, r["value"] as? String ?? "") : nil } }, uniquingKeysWith: { a, _ in a })
        }
        run(["hear", "names", "--json"]) { [weak self] data in
            self?.known = ((try? JSONSerialization.jsonObject(with: data)) as? [String: Any])?["looked_up"] as? [String] ?? []
        }
    }

    func allowed() {
        mic = AVCaptureDevice.default(for: .audio)?.localizedName ?? "None"
        micAllowed = AVCaptureDevice.authorizationStatus(for: .audio) == .authorized
        typingAllowed = AXIsProcessTrusted()
    }

    /// Shown at once, then read back, so what is on screen is what was really saved.
    func set(_ key: String, _ value: String) {
        guard values[key] != value else { return }
        (values[key], saving, trouble) = (value, key, nil)
        if ["hear.key", "hear.after", "hear.dock"].contains(key) { UserDefaults.standard.set(Date().timeIntervalSince1970, forKey: "settingsOpen") }
        run(value.isEmpty ? ["settings", "reset", key] : ["settings", "set", key, value]) { [weak self] said in
            guard let self else { return }
            self.run(["settings", "get", key]) { now in
                let kept = String(decoding: now, as: UTF8.self).trimmingCharacters(in: .whitespacesAndNewlines)
                if kept != value { self.trouble = String(decoding: said, as: UTF8.self).split(separator: "\n").first.map(String.init) ?? "Not saved" }
                (self.values[key], self.saving) = (kept, nil)
            }
        }
    }

    /// Whether Settings was on the screen when a change restarted the program a moment ago.
    func wasOpen() -> Bool {
        let at = UserDefaults.standard.double(forKey: "settingsOpen")
        UserDefaults.standard.removeObject(forKey: "settingsOpen")
        return Date().timeIntervalSince1970 - at < 30
    }

    func style(_ new: String) {
        look = new
        UserDefaults.standard.set(new, forKey: "appearance")
        restyle()
    }
    func restyle() { NSApp.appearance = look == "system" ? nil : NSAppearance(named: look == "dark" ? .darkAqua : .aqua) }

    /// Made-up values for pictures.
    func made(_ p: Page) {
        values = ["hear.key": "fn, right-option", "hear.after": "type", "hear.tidy": "true", "hear.dock": "true", "hear.names": "Frontdesk, csync, Switchboard, Ollama", "hear.languages": "English, Hindi",
                  "hear.keep_warm": "30m", "hear.auto": "false", "hear.auto_from": "09:00", "hear.auto_until": "19:00"]
        (known, mic, page) = (["phone-app", "sys-monitor", "robo-opus"], "MacBook Pro Microphone", p)
        (micAllowed, typingAllowed) = (true, false)
    }

    /// The name `lm hear key` uses for a pressed key, or nil for one that cannot start dictation.
    static func name(_ e: NSEvent) -> String? {
        let alone = [54: "right-cmd", 61: "right-option", 62: "right-ctrl", 60: "right-shift", 63: "fn"]
        if e.type == .flagsChanged { return alone[Int(e.keyCode)] }
        let f = [122: "f1", 120: "f2", 99: "f3", 118: "f4", 96: "f5", 97: "f6", 98: "f7", 100: "f8", 101: "f9", 109: "f10", 103: "f11", 111: "f12", 49: "space"]
        guard let key = f[Int(e.keyCode)] ?? e.charactersIgnoringModifiers?.lowercased(), !key.isEmpty else { return nil }
        let held = [(NSEvent.ModifierFlags.control, "ctrl"), (.option, "option"), (.shift, "shift"), (.command, "cmd")].filter { e.modifierFlags.contains($0.0) }.map(\.1)
        guard !held.isEmpty || key.hasPrefix("f") && key.count > 1 else { return nil }
        return (held + [key]).joined(separator: "+")
    }

    static func shown(_ key: String) -> String {
        let words = ["fn": "fn", "right-option": "right ⌥", "right-cmd": "right ⌘", "right-ctrl": "right ⌃", "right-shift": "right ⇧", "off": "None"]
        if let w = words[key] { return w }
        return key.split(separator: "+").map { ["ctrl": "⌃", "option": "⌥", "shift": "⇧", "cmd": "⌘", "space": "Space"][String($0)] ?? $0.uppercased() }.joined()
    }
}

@MainActor
final class PreferencesWindow: NSObject, NSWindowDelegate {
    private let p: Preferences, resized: () -> Void, closed: () -> Void
    private var window: NSWindow?, watch: Any?

    init(_ p: Preferences, resized: @escaping () -> Void, closed: @escaping () -> Void) { (self.p, self.resized, self.closed) = (p, resized, closed) }

    /// Open in the middle of the screen, or next to the dictation window when that would cover it.
    func show(beside other: NSRect? = nil) {
        p.load()
        if window == nil {
            let w = NSWindow(contentRect: NSRect(origin: .zero, size: PreferencesView.size), styleMask: [.titled, .closable, .miniaturizable, .fullSizeContentView], backing: .buffered, defer: false)
            (w.title, w.titleVisibility, w.titlebarAppearsTransparent, w.isReleasedWhenClosed, w.delegate) = ("Dictation Settings", .hidden, true, false, self)
            w.isMovableByWindowBackground = true
            window = w
            fill()
        }
        if let w = window, !w.isVisible {
            // The screen under the pointer, since the main one may be asleep.
            let v = (NSScreen.screens.first { NSMouseInRect(NSEvent.mouseLocation, $0.frame, false) } ?? NSScreen.main)?.visibleFrame ?? .zero
            var at = NSRect(origin: NSPoint(x: v.midX - w.frame.width / 2, y: v.midY - w.frame.height / 2), size: w.frame.size)
            if let o = other, o.intersects(at) {
                let left = o.minX - at.width - 16
                at.origin.x = left >= v.minX ? left : min(o.maxX + 16, v.maxX - at.width)
            }
            w.setFrameOrigin(at.origin)
        }
        NSApp.activate()
        window?.makeKeyAndOrderFront(nil)
        if watch == nil { watch = NSEvent.addLocalMonitorForEvents(matching: [.keyDown, .flagsChanged]) { [weak self] e in self?.key(e) == true ? nil : e } }
    }

    private func fill() {
        window?.contentView = NSHostingView(rootView: PreferencesView(p: p, resize: { [weak self] in self?.size($0) }))
    }

    private func size(_ to: Int) {
        guard Look.set(to), let w = window else { return }
        p.size = Look.size
        let top = NSPoint(x: w.frame.minX, y: w.frame.maxY)
        fill()
        w.setContentSize(PreferencesView.size)
        w.setFrameTopLeftPoint(top)
        resized()
    }

    /// A press goes to the key being chosen first. Otherwise ⌘1 to ⌘5 pick a page, Escape closes, and ⌘+ and ⌘− change the text size.
    private func key(_ e: NSEvent) -> Bool {
        guard let w = window, e.window === w else { return false }
        if p.catching {
            if e.type == .keyDown && e.keyCode == 53 { p.catching = false; return true }
            guard let name = Preferences.name(e) else { return e.type == .keyDown }
            p.catching = false
            p.set("hear.key", name)
            return true
        }
        guard e.type == .keyDown else { return false }
        if e.keyCode == 53 && !(w.firstResponder is NSTextView) { w.performClose(nil); return true }
        guard e.modifierFlags.contains(.command), let c = e.charactersIgnoringModifiers else { return false }
        if let n = Int(c), n > 0, n <= Preferences.Page.allCases.count { p.page = Preferences.Page.allCases[n - 1]; return true }
        switch c {
        case "=", "+": size(Look.size + 1)
        case "-": size(Look.size - 1)
        case "0": size(Look.usual)
        default: return false
        }
        return true
    }

    func windowDidBecomeKey(_ n: Notification) { p.allowed() }          // back from System Settings, perhaps with a permission given
    func windowWillClose(_ n: Notification) {
        p.catching = false
        closed()
    }
}

// MARK: - The view

struct PreferencesView: View {
    static var size: NSSize { NSSize(width: 660.pt, height: 480.pt) }
    @ObservedObject var p: Preferences
    var plain = false
    var resize: (Int) -> Void = { _ in }

    var body: some View {
        HStack(spacing: 0) {
            sidebar
                .frame(width: 190.pt)
                .background { if plain { Color(nsColor: .underPageBackgroundColor).opacity(0.5) } else { VisualEffect(material: .sidebar).ignoresSafeArea() } }
            Divider().ignoresSafeArea()
            VStack(alignment: .leading, spacing: 0) {
                HStack {
                    Text(p.page.title).font(.system(size: 17.pt, weight: .semibold))
                    Spacer()
                    if let t = p.trouble { Label(t, systemImage: "exclamationmark.circle.fill").foregroundStyle(.orange).font(Look.small).lineLimit(1) }
                    else if p.saving != nil { ProgressView().controlSize(.small) }
                }.padding(.horizontal, 20.pt).padding(.top, 18.pt).frame(height: 50.pt)
                content.frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .top)
            }.background(Color(nsColor: .windowBackgroundColor).ignoresSafeArea())
        }
        .font(Look.body)
        .frame(width: Self.size.width, height: Self.size.height)
    }

    private var sidebar: some View {
        VStack(alignment: .leading, spacing: 2.pt) {
            HStack(spacing: 10.pt) {
                Icon(live: false).frame(width: 1024, height: 1024).scaleEffect(40.pt / 1024).frame(width: 40.pt, height: 40.pt)
                VStack(alignment: .leading, spacing: 1.pt) {
                    Text("Dictation").font(.system(size: 13.pt, weight: .semibold))
                    Text(p.values["hear.key"].map { "Hold \($0.split(separator: ",").map { Preferences.shown($0.trimmingCharacters(in: .whitespaces)) }.first ?? "")" } ?? " ").font(Look.small).foregroundStyle(.secondary)
                }
            }.padding(.horizontal, 6.pt).padding(.top, 34.pt).padding(.bottom, 12.pt)
            ForEach(Preferences.Page.allCases) { page in
                Button { p.page = page } label: {
                    HStack(spacing: 8.pt) {
                        Image(systemName: page.symbol).font(.system(size: 11.pt, weight: .semibold)).foregroundStyle(.white)
                            .frame(width: 21.pt, height: 21.pt).background(page.tint.gradient, in: RoundedRectangle(cornerRadius: 5.pt))
                        Text(page.title)
                        Spacer(minLength: 0)
                    }.padding(.horizontal, 6.pt).frame(height: 30.pt)
                        .background(p.page == page ? Look.pressed : .clear, in: RoundedRectangle(cornerRadius: 6)).contentShape(Rectangle())
                }.buttonStyle(.plain).focusEffectDisabled()          // the page in use is marked already
            }
            Spacer()
            HStack(spacing: 4.pt) {
                ForEach([("system", "circle.lefthalf.filled", "Match the Mac"), ("light", "sun.max", "Light"), ("dark", "moon", "Dark")], id: \.0) { id, symbol, words in
                    pick(p.look == id, words) { p.style(id) } label: { Image(systemName: symbol) }
                }
                Spacer(minLength: 0)
                ForEach(Look.sizes.indices, id: \.self) { i in
                    pick(p.size == i, ["Small text", "Usual text", "Large text", "Largest text"][i]) { resize(i) } label: { Text("A").font(.system(size: (10 + CGFloat(i) * 2.2).pt, weight: .medium)) }
                }
            }
        }.padding(10.pt)
    }

    private func pick<L: View>(_ on: Bool, _ words: String, _ act: @escaping () -> Void, @ViewBuilder label: () -> L) -> some View {
        Button(action: act) { label().frame(width: 21.pt, height: 22.pt).foregroundStyle(on ? Color.primary : .secondary).background(on ? Look.pressed : .clear, in: RoundedRectangle(cornerRadius: 5)).contentShape(Rectangle()) }
            .buttonStyle(.plain).focusEffectDisabled().help(words).accessibilityLabel(words)
    }

    @ViewBuilder private var content: some View {
        switch p.page {
        case .general: GeneralPage(p: p)
        case .names: NamesPage(p: p)
        case .speech: SpeechPage(p: p)
        case .keys: KeysPage()
        case .about: AboutPage()
        }
    }
}

/// A setting's name on the left and its control on the right.
private struct Line<C: View>: View {
    let title: String, symbol: String
    @ViewBuilder let control: () -> C
    init(_ title: String, _ symbol: String, @ViewBuilder control: @escaping () -> C) { (self.title, self.symbol, self.control) = (title, symbol, control) }
    var body: some View {
        LabeledContent { control() } label: {
            HStack(spacing: 9.pt) {
                Image(systemName: symbol).foregroundStyle(.secondary).frame(width: 18.pt)
                Text(title)
            }
        }
    }
}

private struct Pages<C: View>: View {
    @ViewBuilder let content: () -> C
    var body: some View { Form { content() }.formStyle(.grouped).scrollContentBackground(.hidden).font(Look.body) }
}

private struct GeneralPage: View {
    @ObservedObject var p: Preferences
    private var keys: [String] { p.split("hear.key") }
    private func on(_ key: String) -> Binding<Bool> { Binding(get: { p.values[key] == "true" }, set: { p.set(key, $0 ? "true" : "false") }) }
    var body: some View {
        Pages {
            Section {
                Line("Hold to talk", "mic") {
                    HStack(spacing: 6.pt) {
                        if p.catching { Text("Press a key").foregroundStyle(.secondary) } else {
                            ForEach(keys, id: \.self) { KeyCap(Preferences.shown($0)) }
                        }
                        Button(p.catching ? "Cancel" : "Change") { p.catching.toggle() }
                    }
                }
                Picker(selection: Binding(get: { p.values["hear.after"] ?? "type" }, set: { p.set("hear.after", $0) })) {
                    Text("Type them").tag("type")
                    Text("Wait for me").tag("wait")
                } label: { Label2("When the words are ready", "text.cursor") }
                Toggle(isOn: on("hear.tidy")) { Label2("Tidy what I say", "wand.and.stars") }
                Toggle(isOn: on("hear.dock")) { Label2("Show in the Dock", "dock.rectangle") }
            }
            Section {
                Line("Microphone", "mic.badge.plus") {
                    if p.micAllowed { Text(p.mic).foregroundStyle(.secondary); Button("Sound") { open("com.apple.Sound-Settings.extension?input") } }
                    else { Label("Not allowed", systemImage: "exclamationmark.circle.fill").foregroundStyle(.orange); Button("Allow") { open("com.apple.preference.security?Privacy_Microphone") } }
                }
                Line("Typing for you", "keyboard") {
                    if p.typingAllowed { Label("Allowed", systemImage: "checkmark.circle.fill").foregroundStyle(.green) }
                    else { Label("Not allowed", systemImage: "exclamationmark.circle.fill").foregroundStyle(.orange); Button("Allow") { open("com.apple.preference.security?Privacy_Accessibility") } }
                }
            }
        }
    }
    private func open(_ pane: String) { NSWorkspace.shared.open(URL(string: "x-apple.systempreferences:\(pane)")!) }
}

private struct Label2: View {
    let title: String, symbol: String
    init(_ title: String, _ symbol: String) { (self.title, self.symbol) = (title, symbol) }
    var body: some View { HStack(spacing: 9.pt) { Image(systemName: symbol).foregroundStyle(.secondary).frame(width: 18.pt); Text(title) } }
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
        Pages {
            Section("Yours") {
                HStack {
                    TextField("Name", text: $new, prompt: Text("Add a name")).labelsHidden().onSubmit(add)
                    Button("Add", action: add).disabled(new.trimmingCharacters(in: .whitespaces).isEmpty)
                }
                Chips(p.names) { gone in p.set("hear.names", p.names.filter { $0 != gone }.joined(separator: ", ")) }
            }
            if !p.known.isEmpty { Section("From your projects and agents") { Chips(p.known) } }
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
    var body: some View {
        Pages {
            Section {
                ForEach(["English", "Hindi"] + p.languages.filter { !["English", "Hindi"].contains($0) }, id: \.self) { l in Toggle(isOn: speaks(l)) { Label2(l, "globe") } }
            } header: { Text("Languages you speak") } footer: { Text("Words heard in another language are shown and not typed.").font(Look.small).foregroundStyle(.secondary) }
            Section("Speech model") {
                Picker(selection: value("hear.keep_warm", "30m")) { ForEach(["10m", "15m", "30m", "45m", "1h", "2h"], id: \.self) { Text($0.replacingOccurrences(of: "m", with: " minutes").replacingOccurrences(of: "1h", with: "1 hour").replacingOccurrences(of: "2h", with: "2 hours")).tag($0) } } label: { Label2("Stays ready for", "timer") }
                Toggle(isOn: Binding(get: { p.values["hear.auto"] == "true" }, set: { p.set("hear.auto", $0 ? "true" : "false") })) { Label2("Ready all day", "sun.max") }
                if p.values["hear.auto"] == "true" {
                    Line("Between", "clock") {
                        Picker("From", selection: value("hear.auto_from", "09:00")) { ForEach(hours, id: \.self) { Text($0).tag($0) } }.labelsHidden().fixedSize()
                        Text("and").foregroundStyle(.secondary)
                        Picker("Until", selection: value("hear.auto_until", "19:00")) { ForEach(hours, id: \.self) { Text($0).tag($0) } }.labelsHidden().fixedSize()
                    }
                }
            }
        }
    }
}

private struct KeysPage: View {
    private var rows: [(String, String)] { Keys.list.split(separator: "\n").map { let p = $0.split(separator: "\t"); return (String(p[0]), String(p[1])) } }
    var body: some View {
        Pages {
            Section("In the history") { ForEach(rows, id: \.0) { r in LabeledContent(r.1) { HStack(spacing: 4.pt) { ForEach(r.0.split(separator: " "), id: \.self) { KeyCap(String($0)) } } } } }
            Section("While talking") {
                LabeledContent("Stop and keep the recording") { KeyCap("Esc") }
                LabeledContent("Listen without holding") { Text("Tap the key").foregroundStyle(.secondary) }
            }
        }
    }
}

private struct AboutPage: View {
    private var home: URL { FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent(".config/lm/dictate") }
    private var places: [(String, String, URL)] {
        [("App", "app.dashed", Bundle.main.bundleURL), ("History", "list.bullet", home.appendingPathComponent("history.jsonl")), ("Recordings", "waveform", home.appendingPathComponent("unwritten")),
         ("Settings", "gearshape", FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent(".config/lm/settings.toml"))].filter { FileManager.default.fileExists(atPath: $0.2.path) }
    }
    private var news: [String] {
        guard let u = Bundle.main.url(forResource: "CHANGELOG", withExtension: "md"), let t = try? String(contentsOf: u, encoding: .utf8) else { return [] }
        return Array(t.components(separatedBy: "\n").filter { $0.hasPrefix("- ") && $0.localizedCaseInsensitiveContains("dictation") }.map { String($0.dropFirst(2)) }.prefix(8))
    }
    var body: some View {
        Pages {
            Section {
                HStack(spacing: 14.pt) {
                    Icon(live: true).frame(width: 1024, height: 1024).scaleEffect(64.pt / 1024).frame(width: 64.pt, height: 64.pt)
                    VStack(alignment: .leading, spacing: 3.pt) {
                        Text("Dictation").font(.system(size: 20.pt, weight: .bold))
                        Text("Talk anywhere on the Mac").foregroundStyle(.secondary)
                        Text("Version \(Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? "dev")").font(Look.small).foregroundStyle(.secondary).monospacedDigit()
                    }
                }.padding(.vertical, 4.pt)
            }
            if !news.isEmpty { Section("What’s new") { ForEach(news, id: \.self) { Text(LocalizedStringKey($0)).font(.system(size: 12.pt)).fixedSize(horizontal: false, vertical: true) } } }
            Section("On this Mac") {
                ForEach(places, id: \.0) { p in
                    Line(p.0, p.1) {
                        Text((p.2.path as NSString).abbreviatingWithTildeInPath).font(.system(size: 11.pt, design: .monospaced)).foregroundStyle(.secondary).lineLimit(1).truncationMode(.middle).textSelection(.enabled)
                        Button { NSWorkspace.shared.activateFileViewerSelecting([p.2]) } label: { Image(systemName: "magnifyingglass") }.buttonStyle(.plain).help("Show in Finder").accessibilityLabel("Show \(p.0) in Finder")
                    }
                }
            }
        }
    }
}
