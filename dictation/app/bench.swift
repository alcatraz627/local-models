// The Test bench page: sentences whose typed form is known, run again; and a box to try a new one.

import SwiftUI

struct Bench {
    struct Case: Codable, Identifiable, Equatable { var id: String, heard: String, want: String, app: String?, note: String?, mine: Bool? }
    struct Result: Codable, Equatable { var id: String, ok: Bool, got: String, ms: Double }
    var cases: [Case] = [], results: [String: Result] = [:]
    var picked: String?, search = "", failing = false
    var left = Set<String>()                // still to run
    var trying = "", tried: Flow?, busy = false
    var trouble: String?, editing: String?  // what went wrong, and the test whose answer is being written
    var running: Bool { !left.isEmpty }
    var right: Int { cases.filter { results[$0.id]?.ok == true }.count }
    var wrong: Int { cases.filter { results[$0.id]?.ok == false }.count }
    var shown: [Case] {
        cases.filter { (!failing || results[$0.id]?.ok == false) && (search.isEmpty || "\($0.heard) \($0.want) \($0.note ?? "")".localizedCaseInsensitiveContains(search)) }
    }
}

extension Studio {
    private func rows<T: Decodable>(_ data: Data) -> [T] { data.split(separator: 10).compactMap { try? JSONDecoder().decode(T.self, from: Data($0)) } }

    func loadCases() {
        guard !quiet else { return }
        run(["hear", "test", "list", "--json"], 30) { [weak self] data in
            guard let self else { return }
            let got: [Bench.Case] = self.rows(data)
            self.bench.trouble = got.isEmpty ? "Tests not loaded" : nil
            if !got.isEmpty { self.bench.cases = got }          // an answer that never came takes nothing away
            if !self.bench.cases.contains(where: { $0.id == self.bench.picked }) { self.bench.picked = self.bench.cases.first?.id }
        }
    }

    /// Run these, a few at a time, so that each answer shows as it comes and another dictation is never held up for long.
    func test(_ ids: [String]) {
        bench.left.formUnion(ids)
        next(ids)
    }
    private func next(_ ids: [String]) {
        guard !ids.isEmpty, bench.running else { bench.left = []; return }
        let now = Array(ids.prefix(6))
        run(["hear", "test", "run", "--json"] + now.flatMap { ["--only", $0] }, 90) { [weak self] data in
            guard let self else { return }
            for r in self.rows(data) as [Bench.Result] { self.bench.results[r.id] = r }
            self.bench.left.subtract(now)
            self.next(Array(ids.dropFirst(6)))
        }
    }

    func tryIt() {
        let words = bench.trying.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !words.isEmpty else { return }
        bench.busy = true
        run(["hear", "desk", "--if-called", "--dry-run", "--json", "--field", "{\"app\": \"com.mitchellh.ghostty\"}", "--text", words], 60) { [weak self] data in
            self?.bench.busy = false
            self?.bench.tried = Self.flow(in: data)
            self?.bench.trouble = self?.bench.tried == nil ? "No answer" : nil
        }
    }

    /// EDIT opens the answer for writing, since what came out may be just what is wrong.
    func keepTest(_ heard: String, _ want: String, app: String? = nil, edit: Bool = true) {
        run(["hear", "test", "add", "--json", "--heard", heard, "--want", want] + (app.map { ["--app", $0] } ?? []), 30) { [weak self] data in
            guard let self, let c = (self.rows(data) as [Bench.Case]).first else { return }
            (self.bench.picked, self.bench.editing) = (c.id, edit ? c.id : nil)
            self.loadCases()
            self.test([c.id])
        }
    }
    func dropTest(_ c: Bench.Case) {
        run(["hear", "test", "drop", c.id, "--json"], 30) { [weak self] _ in
            self?.loadCases()
            self?.offer("Test removed") { self?.keepTest(c.heard, c.want, app: c.app, edit: false) }
        }
    }
}

struct BenchPage: View {
    @ObservedObject var d: Studio
    @FocusState private var searching: Bool
    var body: some View {
        VStack(spacing: 14.pt) {
            trial
            HStack(spacing: 14.pt) {
                list.frame(width: 320.pt)
                detail.frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading).padding(16.pt).modifier(Card())
            }
        }.padding(18.pt).onAppear { if d.bench.cases.isEmpty { d.loadCases() } }.onChange(of: d.searching) { _, _ in searching = true }
    }

    private var trial: some View {
        VStack(alignment: .leading, spacing: 10.pt) {
            HStack(spacing: 8.pt) {
                Image(systemName: "text.bubble").foregroundStyle(.purple)
                TextField("Try", text: $d.bench.trying, prompt: Text("What you would say")).textFieldStyle(.plain).onSubmit { d.tryIt() }
                if d.bench.busy { ProgressView().controlSize(.small) }
                if let t = d.bench.trouble { Label(t, systemImage: "exclamationmark.circle.fill").foregroundStyle(.orange) }
                Button { d.tryIt() } label: { Label("Try It", systemImage: "arrow.right") }.disabled(d.bench.trying.trimmingCharacters(in: .whitespaces).isEmpty || d.bench.busy)
            }
            if let f = d.bench.tried {
                HStack(alignment: .bottom) {
                    Text(f.step(.changes)?.text ?? "").font(.system(size: 14.pt)).textSelection(.enabled).frame(maxWidth: .infinity, alignment: .leading)
                    ForEach(f.marks.prefix(4)) { m in Text(m.title).font(Look.small).lineLimit(1).padding(.horizontal, 8.pt).frame(height: 22.pt).background(m.stage.tint.opacity(0.2), in: Capsule()).help(m.why) }
                    Button { d.keepTest(f.steps[0].text, f.step(.changes)?.text ?? "") } label: { Label("Keep as a Test", systemImage: "plus") }.help("It is checked from now on")
                }.transition(.opacity)
            }
        }.font(Look.body).padding(14.pt).modifier(Card()).animation(Look.move(Look.slow), value: d.bench.tried)
    }

    private var list: some View {
        VStack(spacing: 10.pt) {
            HStack(spacing: 10.pt) {
                Ring(right: d.bench.right, wrong: d.bench.wrong, all: d.bench.cases.count).frame(width: 34.pt, height: 34.pt)
                VStack(alignment: .leading, spacing: 0) {
                    Text(d.bench.results.isEmpty ? "\(d.bench.cases.count) tests" : "\(d.bench.right) of \(d.bench.right + d.bench.wrong) right").font(Look.strong).monospacedDigit()
                    Text(d.bench.running ? "\(d.bench.left.count) to go" : d.bench.results.isEmpty ? "Not run yet" : d.bench.wrong > 0 ? "\(d.bench.wrong) to look at" : d.bench.right == d.bench.cases.count ? "All good" : "\(d.bench.cases.count - d.bench.right) not run").font(Look.small).foregroundStyle(.secondary).monospacedDigit()
                }
                Spacer()
                if d.bench.running { Button { d.bench.left = [] } label: { Label("Stop", systemImage: "stop.fill") }.help("Stop after these few") }
                else { Button { d.bench.results = [:]; d.test(d.bench.cases.map(\.id)) } label: { Label("Run All", systemImage: "play.fill") }.help("Run All  ⌘R").disabled(d.bench.cases.isEmpty) }
            }
            HStack(spacing: 8.pt) {
                HStack(spacing: 6.pt) {
                    Image(systemName: "magnifyingglass").foregroundStyle(.secondary)
                    TextField("Search", text: $d.bench.search, prompt: Text("Search")).textFieldStyle(.plain).focused($searching)
                }.padding(.horizontal, 8.pt).frame(height: 26.pt).background(Look.fill, in: RoundedRectangle(cornerRadius: 7))
                Toggle("Wrong", isOn: $d.bench.failing).toggleStyle(.button).help("Only the ones that came out wrong")
            }
            ScrollViewReader { scroll in ScrollView {
                LazyVStack(spacing: 2.pt) {
                    ForEach(d.bench.shown) { c in
                        let on = d.bench.picked == c.id
                        HStack(alignment: .firstTextBaseline, spacing: 8.pt) {
                            state(c).frame(width: 16.pt)
                            Text(c.heard).lineLimit(2).frame(maxWidth: .infinity, alignment: .leading)
                            if c.mine == true { Image(systemName: "person.fill").font(.system(size: 9.pt)).foregroundStyle(.secondary).help("Yours, kept on this Mac") }
                        }.padding(.horizontal, 9.pt).padding(.vertical, 7.pt).background(on ? Look.pressed : .clear, in: RoundedRectangle(cornerRadius: 8)).contentShape(Rectangle())
                            .onTapGesture { d.bench.picked = c.id }.accessibilityAddTraits(on ? .isSelected : [])
                    }
                    if d.bench.shown.isEmpty && !d.bench.cases.isEmpty { Text(d.bench.failing ? "None wrong" : "No match").foregroundStyle(.secondary).padding(20.pt) }
                }.padding(6.pt)
            }.onChange(of: d.bench.picked) { _, id in if let id { withAnimation(Look.move(Look.fast)) { scroll.scrollTo(id) } } } }.modifier(Card())
        }.font(Look.body)
    }

    @ViewBuilder private func state(_ c: Bench.Case) -> some View {
        if d.bench.left.contains(c.id) { ProgressView().controlSize(.mini) }
        else if let r = d.bench.results[c.id] { Image(systemName: r.ok ? "checkmark.circle.fill" : "xmark.circle.fill").foregroundStyle(r.ok ? .green : .red) }
        else { Image(systemName: "circle").foregroundStyle(.tertiary) }
    }

    @ViewBuilder private var detail: some View {
        if let c = d.bench.cases.first(where: { $0.id == d.bench.picked }) {
            let r = d.bench.results[c.id]
            VStack(alignment: .leading, spacing: 16.pt) {
                block("Said", "ear", .blue, Text(c.heard))
                if d.bench.editing == c.id { Answer(d: d, c: c) } else { block("Should be typed", "checkmark", .green, Text(c.want)) }
                if let r, !r.ok { block("Came out as", "xmark", .red, Text(Self.differ(r.got, c.want))) }
                if let n = c.note, !n.isEmpty { Label(n, systemImage: "info.circle").foregroundStyle(.secondary) }
                Spacer(minLength: 0)
                HStack(spacing: 8.pt) {
                    if let r { Label(r.ok ? "Right" : "Wrong", systemImage: r.ok ? "checkmark.circle.fill" : "xmark.circle.fill").foregroundStyle(r.ok ? .green : .red); Text(took(r.ms)).foregroundStyle(.secondary) }
                    Spacer()
                    if c.mine == true && d.bench.editing != c.id {
                        Button { d.bench.editing = c.id } label: { Label("Edit", systemImage: "pencil") }.help("Write what should be typed")
                        if let r, !r.ok { Button("Accept This") { d.keepTest(c.heard, r.got, app: c.app) }.help("Take what came out as the right answer") }
                        Button { d.dropTest(c) } label: { Label("Remove", systemImage: "trash") }
                    }
                    Button { d.test([c.id]) } label: { Label("Run", systemImage: "play.fill") }.disabled(d.bench.running)
                }
            }.font(Look.body)
        } else { Empty(symbol: "testtube.2", title: "No test picked", words: "") }
    }
    private func block(_ title: String, _ symbol: String, _ tint: Color, _ words: Text) -> some View {
        VStack(alignment: .leading, spacing: 4.pt) {
            Label(title, systemImage: symbol).font(Look.small).foregroundStyle(tint)
            words.font(.system(size: 15.pt)).lineSpacing(4).textSelection(.enabled)
        }
    }

    /// What came out, with the words that should not be there marked.
    static func differ(_ got: String, _ want: String) -> AttributedString {
        var out = AttributedString(got)
        let a = Player.words(got), b = Player.words(want).map { String(want[$0]) }
        for change in a.map({ String(got[$0]) }).difference(from: b) {
            if case .insert(let i, _, _) = change, let r = Range(a[i], in: out) { out[r].backgroundColor = .red.opacity(0.2) }
        }
        return out
    }
}

/// What should be typed, being written.
private struct Answer: View {
    @ObservedObject var d: Studio
    let c: Bench.Case
    @State private var words = ""
    @FocusState private var typing: Bool
    var body: some View {
        VStack(alignment: .leading, spacing: 6.pt) {
            Label("Should be typed", systemImage: "pencil").font(Look.small).foregroundStyle(.green)
            TextField("Should be typed", text: $words, axis: .vertical).textFieldStyle(.plain).font(.system(size: 15.pt)).lineLimit(1...8).focused($typing)
                .padding(8.pt).background(Look.fill, in: RoundedRectangle(cornerRadius: 7)).onSubmit(save).onExitCommand { d.bench.editing = nil }
            HStack { Button("Save", action: save).keyboardShortcut(.defaultAction).disabled(words.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty); Button("Cancel") { d.bench.editing = nil } }
        }.onAppear { (words, typing) = (c.want, true) }
    }
    private func save() { d.keepTest(c.heard, words, app: c.app, edit: false) }
}

private struct Ring: View {
    let right: Int, wrong: Int, all: Int
    var body: some View {
        let n = max(Double(all), 1)
        ZStack {
            Circle().stroke(Look.fill, lineWidth: 5)
            Circle().trim(from: 0, to: Double(right) / n).stroke(.green, style: .init(lineWidth: 5, lineCap: .round)).rotationEffect(.degrees(-90))
            Circle().trim(from: Double(right) / n, to: Double(right + wrong) / n).stroke(.red, style: .init(lineWidth: 5, lineCap: .round)).rotationEffect(.degrees(-90))
        }.animation(Look.move(Look.slow), value: right + wrong).accessibilityHidden(true)
    }
}
