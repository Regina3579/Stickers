import SwiftUI

/// Landing page: hero banner, search and one card per sticker category.
struct HomeView: View {
    @EnvironmentObject private var pro: ProStore
    @State private var query = ""
    @FocusState private var isSearching: Bool

    private let catalog = StickerCatalog.shared
    private var trimmedQuery: String { query.trimmingCharacters(in: .whitespacesAndNewlines) }

    var body: some View {
        ScrollView {
            VStack(spacing: 16) {
                HeroHeader()

                SearchField(text: $query, isFocused: $isSearching)
                    .padding(.horizontal, 16)
                    .padding(.bottom, 4)

                if trimmedQuery.isEmpty {
                    if !pro.hasPro {
                        ProBanner { pro.showingPaywall = true }
                    }
                    ForEach(catalog.packs) { pack in
                        CategoryCard(pack: pack)
                    }
                } else {
                    SearchResultsView(query: trimmedQuery)
                }

                Image("CloudsFooter")
                    .resizable()
                    .scaledToFit()
                    .accessibilityHidden(true)
            }
        }
        .scrollDismissesKeyboard(.interactively)
        // The hero picture starts at the very top, behind the status bar.
        .ignoresSafeArea(.container, edges: .top)
        .background(Theme.background.ignoresSafeArea())
        .toolbar(.hidden, for: .navigationBar)
    }
}

/// Girl, puppy and the "Stickers" title from the design.
private struct HeroHeader: View {
    var body: some View {
        Image("Hero")
            .resizable()
            .scaledToFit()
            .mask(
                LinearGradient(stops: [.init(color: .black, location: 0.82),
                                       .init(color: .black.opacity(0), location: 1)],
                               startPoint: .top, endPoint: .bottom))
            .accessibilityLabel("Stickers. Express more with cute stickers.")
    }
}

/// "Get Stickers Pro" card above the categories, shown until Pro is bought.
private struct ProBanner: View {
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            HStack(spacing: 12) {
                Image(systemName: "crown.fill")
                    .font(.system(size: 24))
                    .foregroundStyle(.white)
                    .frame(width: 46, height: 46)
                    .background(Circle().fill(LinearGradient(colors: [Color(hex: "#FFC94D"), Color(hex: "#F39A1E")],
                                                             startPoint: .top, endPoint: .bottom)))
                VStack(alignment: .leading, spacing: 2) {
                    Text("Get Stickers Pro")
                        .font(Theme.rounded(.headline))
                        .foregroundStyle(Theme.ink)
                    Text("Unlock every sticker in every category")
                        .font(Theme.rounded(.footnote, .medium))
                        .foregroundStyle(Theme.secondaryInk)
                }
                Spacer(minLength: 0)
                Image(systemName: "chevron.right")
                    .font(.system(size: 15, weight: .bold))
                    .foregroundStyle(Color(hex: "#F39A1E"))
            }
            .padding(12)
            .background(
                RoundedRectangle(cornerRadius: 26, style: .continuous)
                    .fill(LinearGradient(colors: [Color(hex: "#FFF3D6"), Color(hex: "#FFFAEE")],
                                         startPoint: .topLeading, endPoint: .bottomTrailing))
                    .overlay(RoundedRectangle(cornerRadius: 26, style: .continuous)
                        .stroke(.white.opacity(0.9), lineWidth: 1.5))
                    .shadow(color: Color(hex: "#F39A1E").opacity(0.18), radius: 10, y: 4))
        }
        .buttonStyle(PressableStyle())
        .padding(.horizontal, 16)
        .accessibilityHint("Shows Stickers Pro")
    }
}

private struct SearchField: View {
    @Binding var text: String
    var isFocused: FocusState<Bool>.Binding

    var body: some View {
        HStack(spacing: 12) {
            Image(systemName: "magnifyingglass")
                .font(.system(size: 20, weight: .semibold))
                .foregroundStyle(Theme.searchPlaceholder)
            TextField("Search stickers...", text: $text)
                .font(Theme.rounded(.body, .medium))
                .foregroundStyle(Theme.ink)
                .focused(isFocused)
                .submitLabel(.search)
                .autocorrectionDisabled()
            if !text.isEmpty {
                Button {
                    text = ""
                } label: {
                    Image(systemName: "xmark.circle.fill")
                        .foregroundStyle(Theme.searchPlaceholder.opacity(0.6))
                }
                .accessibilityLabel("Clear search")
            }
        }
        .padding(.horizontal, 20)
        .frame(height: 54)
        .background(.white, in: Capsule())
        .overlay(Capsule().stroke(Color(hex: "#E7D9FF"), lineWidth: 1.5))
        .shadow(color: Color(hex: "#B38CF0").opacity(0.25), radius: 12, y: 5)
    }
}

private struct SearchResultsView: View {
    let query: String
    private let catalog = StickerCatalog.shared

    var body: some View {
        let packs = catalog.packs.filter { $0.title.localizedCaseInsensitiveContains(query) }
        let stickers = catalog.search(query)

        VStack(alignment: .leading, spacing: 16) {
            ForEach(packs) { pack in
                CategoryCard(pack: pack)
            }

            if !stickers.isEmpty {
                Text("\(stickers.count) sticker\(stickers.count == 1 ? "" : "s")")
                    .font(Theme.rounded(.headline))
                    .foregroundStyle(Theme.ink)
                    .padding(.horizontal, 20)
                StickerGrid(stickers: stickers)
                    .padding(.horizontal, 16)
            }

            if packs.isEmpty && stickers.isEmpty {
                VStack(spacing: 10) {
                    Image(systemName: "heart.text.square")
                        .font(.system(size: 44))
                        .foregroundStyle(Theme.accent.opacity(0.7))
                    Text("No stickers found for “\(query)”")
                        .font(Theme.rounded(.headline))
                        .foregroundStyle(Theme.ink)
                    Text("Try love, hug, happy or family.")
                        .font(Theme.rounded(.subheadline, .medium))
                        .foregroundStyle(Theme.secondaryInk)
                }
                .frame(maxWidth: .infinity)
                .padding(.vertical, 40)
            }
        }
    }
}
