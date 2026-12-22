// The history: every dictation by day, with search.

import SwiftUI

/// One dictation in the history. Only the picked one follows what is going on, so a change elsewhere redraws one row and not all of them.
struct Row: View {
    let s: Showing
    let e: Entry
    let picked: Bool
    @State private var over = false

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            Spoken(player: s.player, e: e)
                .font(Look.body)
                .foregroundStyle(e.unwritten ? .secondary : .primary)
                .lineLimit(picked ? nil : 2)
                .frame(maxWidth: .infinity, alignment: .leading)
            HStack(spacing: 6) {
                Where(e: e)
                Text(e.to.isEmpty ? "Not sent" : e.to).lineLimit(1)
                Spacer(minLength: 8)
                Text(clock(e.at)).monospacedDigit()
            }
            .font(Look.small)
            .foregroundStyle(.secondary)
            if picked { Opened(s: s, e: e).transition(.opacity) }
            if picked || e.flag != nil { Note(s: s, e: e) }
        }
        .padding(.horizontal, 10)
        .padding(.vertical, 8)
        .background(picked ? Look.fill : over ? Look.fill.opacity(0.5) : .clear, in: RoundedRectangle(cornerRadius: 8))
        .contentShape(Rectangle())
        .onHover { over = $0 }
        .onTapGesture { s.picked = picked ? nil : e.id }
    }
}

/// What a picked row adds: the player and the buttons.
private struct Opened: View {
    let s: Showing
    let e: Entry
    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            Deck(s: s, player: s.player, e: e)
            Actions(s: s, e: e, row: true)
        }
    }
}

struct ListView: View {
    @ObservedObject var s: Showing
    var plain = false                       // for pictures, where the blur cannot be drawn

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            VStack(alignment: .leading, spacing: 8) {
                Now(s: s)
                Said(s: s)
                SearchBox(s: s)
            }
            .animation(Look.move(Look.slow), value: s.m.phase.name)
            .padding(.horizontal, 14)
            .padding(.top, plain ? 12 : 2)
            .padding(.bottom, 10)
            .background { Aura(s: s, voice: s.voice).ignoresSafeArea() }
            Divider()
            rows.frame(maxWidth: .infinity, maxHeight: .infinity).background(Color(nsColor: .textBackgroundColor))
                .overlay(alignment: .bottom) { Tip(hint: s.hint) }
        }
        .background { if plain { Color(nsColor: .windowBackgroundColor) } else { VisualEffect(material: .popover).ignoresSafeArea() } }
    }

    @ViewBuilder private var rows: some View {
        if s.days.isEmpty {
            Text(s.rows.isEmpty ? "Nothing said yet" : "No match").foregroundStyle(.secondary)
        } else {
            ScrollViewReader { scroll in
                ScrollView {
                    LazyVStack(alignment: .leading, spacing: 2) {
                        ForEach(s.days) { day in
                            Text(day.id)
                                .font(Look.small.weight(.semibold))
                                .foregroundStyle(.secondary)
                                .padding(.horizontal, 10)
                                .padding(.top, 10)
                                .padding(.bottom, 2)
                            ForEach(day.rows) { Row(s: s, e: $0, picked: s.picked == $0.id) }
                        }
                    }
                    .padding(.horizontal, 6)
                    .padding(.bottom, 8)
                    .animation(Look.move(Look.fast), value: s.picked)
                    .animation(Look.move(Look.slow), value: s.rows.count)
                }
                .onChange(of: s.picked) { _, id in
                    if let id { withAnimation(Look.move(Look.fast)) { scroll.scrollTo(id) } }
                }
            }
        }
    }
}

private struct SearchBox: View {
    @ObservedObject var s: Showing
    @FocusState private var typing: Bool
    var body: some View {
        HStack(spacing: 6) {
            Image(systemName: "magnifyingglass").foregroundStyle(.secondary)
            TextField("Search", text: $s.search, prompt: Text("Search").foregroundStyle(.secondary)).textFieldStyle(.plain).focused($typing)
            if !s.search.isEmpty {
                Text("\(s.found.count)").font(Look.small.monospacedDigit()).foregroundStyle(.secondary)
                Button { s.search = "" } label: { Image(systemName: "xmark.circle.fill").foregroundStyle(.secondary) }
                    .buttonStyle(.plain)
                    .hint("Clear the search", s)
            }
        }
        .font(Look.body)
        .padding(.horizontal, 9)
        .frame(height: 28)
        .background(Look.fill, in: RoundedRectangle(cornerRadius: 7))
        .onChange(of: s.searching) { _, _ in typing = true }
    }
}

/// Says what the pointer is over, at the foot of the list, since macOS shows no tooltips on a panel like this.
private struct Tip: View {
    @ObservedObject var hint: Hint
    var body: some View {
        ZStack {
            if !hint.words.isEmpty {
                Text(hint.words)
                    .font(Look.small)
                    .lineLimit(1)
                    .padding(.horizontal, 10)
                    .frame(height: 24)
                    .background(.regularMaterial, in: Capsule())
                    .overlay(Capsule().strokeBorder(Look.line))
                    .transition(.opacity)
            }
        }
        .padding(.bottom, 8)
        .animation(Look.move(Look.fast), value: hint.words.isEmpty)
        .allowsHitTesting(false)
    }
}
