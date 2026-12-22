// The history: every dictation by day, with search.

import SwiftUI

/// One dictation in the history. Only the picked one follows what is going on, so a change elsewhere redraws one row and not all of them.
struct Row: View {
    let s: Showing
    let e: Entry
    let picked: Bool
    var fixing = false
    var pointed: Int?
    var search = ""                         // what is being looked for, to mark it
    @State private var over = false

    /// Text that can be selected, once the row is picked.
    @ViewBuilder private var words: some View {
        if picked { Spoken(player: s.player, e: e, pointed: pointed, search: search).textSelection(.enabled) } else if search.isEmpty || e.unwritten { Spoken(player: s.player, e: e) }
        else { Text(marked(near: e.text, search)) }
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 4.pt) {
            if fixing {
                Fix(s: s, e: e)
            } else {
                words
                    .font(Look.body)
                    .foregroundStyle(e.unwritten ? .secondary : .primary)
                    .lineLimit(picked ? nil : 2)
                    .frame(maxWidth: .infinity, alignment: .leading)
            }
            HStack(spacing: 6.pt) {
                Where(e: e)
                Text(e.to.isEmpty ? "Not sent" : e.to).lineLimit(1)
                Spacer(minLength: 8)
                Text(clock(e.at)).monospacedDigit()
            }
            .font(Look.small)
            .foregroundStyle(.secondary)
            if picked && !fixing { Opened(s: s, e: e).transition(.opacity) }
            if picked || e.flag != nil { Note(s: s, e: e) }
        }
        .padding(.horizontal, 10.pt)
        .padding(.vertical, 8.pt)
        .background(picked ? Look.fill : over ? Look.fill.opacity(0.5) : .clear, in: RoundedRectangle(cornerRadius: 8))
        .contentShape(Rectangle())
        .onHover { over = $0 }
        .onTapGesture { s.picked = picked ? nil : e.id }
        .contextMenu { Choices(s: s, e: e) }
    }
}

/// What a picked row adds: the player and the buttons.
private struct Opened: View {
    let s: Showing
    let e: Entry
    var body: some View {
        VStack(alignment: .leading, spacing: 4.pt) {
            Changes(s: s, e: e)
            Deck(s: s, player: s.player, e: e)
            Actions(s: s, e: e, row: true)
            Learned(s: s, e: e)
        }
    }
}

struct ListView: View {
    @ObservedObject var s: Showing
    var plain = false                       // for pictures, where the blur cannot be drawn

    var body: some View { list.focusEffectDisabled() }     // no button here is pressed by the keyboard's focus, so none is ringed

    private var list: some View {
        VStack(alignment: .leading, spacing: 0) {
            VStack(alignment: .leading, spacing: 8.pt) {
                Now(s: s)
                Said(s: s)
                SearchBox(s: s)
            }
            .animation(Look.move(Look.slow), value: s.m.phase.name)
            .padding(.horizontal, 14.pt)
            .padding(.top, 12.pt)
            .padding(.bottom, 10.pt)
            .background { Aura(s: s, voice: s.voice) }
            Divider()
            Rows(s: s).frame(maxWidth: .infinity, maxHeight: .infinity).background(Color(nsColor: .textBackgroundColor))
                .overlay(alignment: .bottom) { Removed(s: s) }
        }
        .background { if plain { Color(nsColor: .windowBackgroundColor) } else { VisualEffect(material: .popover, cornerRadius: Look.radius) } }
        .clipShape(RoundedRectangle(cornerRadius: Look.radius, style: .continuous))
        .overlay(RoundedRectangle(cornerRadius: Look.radius, style: .continuous).strokeBorder(Look.line))
    }

}

/// The days and their rows, or what stands there when there are none.
struct Rows: View {
    @ObservedObject var s: Showing
    var body: some View {
        if s.days.isEmpty {
            VStack(spacing: 8.pt) {
                Image(systemName: s.rows.isEmpty ? "waveform.badge.mic" : "magnifyingglass").font(.system(size: 26.pt, weight: .light)).foregroundStyle(.tertiary)
                Text(s.rows.isEmpty ? "Nothing said yet" : "No match").foregroundStyle(.secondary)
                if s.rows.isEmpty { Text("What you say shows here, by day").font(Look.small).foregroundStyle(.secondary) }
            }
        } else {
            ScrollViewReader { scroll in
                ScrollView {
                    LazyVStack(alignment: .leading, spacing: 2.pt) {
                        ForEach(s.days) { day in
                            Text(day.id)
                                .font(Look.small.weight(.semibold))
                                .foregroundStyle(.secondary)
                                .padding(.horizontal, 10.pt)
                                .padding(.top, 10.pt)
                                .padding(.bottom, 2.pt)
                            ForEach(day.rows) { Row(s: s, e: $0, picked: s.picked == $0.id, fixing: s.fixing == $0.id, pointed: s.picked == $0.id ? s.pointed : nil, search: s.search) }
                        }
                    }
                    .padding(.horizontal, 6.pt)
                    .padding(.bottom, 8.pt)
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

struct SearchBox: View {
    @ObservedObject var s: Showing
    @FocusState private var typing: Bool
    var body: some View {
        HStack(spacing: 6.pt) {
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
        .padding(.horizontal, 9.pt)
        .frame(height: 28.pt)
        .background(Look.fill, in: RoundedRectangle(cornerRadius: 7))
        .onChange(of: s.searching) { _, _ in typing = true }
    }
}

/// The last removal, for as long as it can be taken back.
struct Removed: View {
    @ObservedObject var s: Showing
    var body: some View {
        ZStack {
            if s.removed != nil {
                HStack(spacing: 10.pt) {
                    Label("Removed", systemImage: "trash")
                    Button { s.press(.undelete) } label: { Label("Undo", systemImage: "arrow.uturn.backward") }.buttonStyle(Quiet(filled: true)).hint("Undo  ⌘Z", s)
                }
                .font(Look.small)
                .padding(.leading, 12.pt)
                .padding(.trailing, 4.pt)
                .frame(height: 32.pt)
                .background(.regularMaterial, in: Capsule())
                .overlay(Capsule().strokeBorder(Look.line))
                .shadow(color: .black.opacity(0.18), radius: 8, y: 2)
                .transition(.opacity)
            }
        }
        .padding(.bottom, 10.pt)
        .animation(Look.move(Look.fast), value: s.removed)
    }
}
