import SwiftUI

/// All stickers of one category, with copy, drag, share and "Add to WhatsApp".
struct PackDetailView: View {
    let pack: StickerPack

    @EnvironmentObject private var pro: ProStore
    @StateObject private var importer = WhatsAppImporter()
    @State private var showingIMessageHelp = false

    /// True when this category has Pro stickers that are still locked.
    private var hasLockedStickers: Bool { !pro.hasPro && !pack.isAllFree }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 18) {
                header
                tip
                if hasLockedStickers {
                    sectionTitle("Free", count: pack.freeStickers.count)
                    StickerGrid(stickers: pack.freeStickers, wide: pack.wideStickers)
                    proSectionHeader
                    StickerGrid(stickers: pack.proStickers, wide: pack.wideStickers)
                } else {
                    StickerGrid(stickers: pack.stickers, wide: pack.wideStickers)
                }
            }
            .padding(16)
        }
        .background(pack.background.ignoresSafeArea())
        .navigationTitle(pack.title)
        .navigationBarTitleDisplayMode(.inline)
        .whatsAppErrorAlert(importer)
        .sheet(isPresented: $showingIMessageHelp) { IMessageHelpSheet() }
    }

    private var header: some View {
        VStack(alignment: .leading, spacing: 14) {
            HStack(spacing: 14) {
                Image(pack.banner)
                    .resizable()
                    .scaledToFill()
                    .frame(width: 116, height: 82)
                    .clipShape(RoundedRectangle(cornerRadius: 20, style: .continuous))
                    .accessibilityHidden(true)
                VStack(alignment: .leading, spacing: 4) {
                    Text(pack.title)
                        .font(Theme.rounded(.title2))
                        .foregroundStyle(Theme.ink)
                    Text(pack.subtitle)
                        .font(Theme.rounded(.subheadline, .medium))
                        .foregroundStyle(Theme.secondaryInk)
                    Text(countText)
                        .font(Theme.rounded(.caption, .semibold))
                        .foregroundStyle(pack.tint)
                }
            }

            HStack(spacing: 10) {
                Button {
                    importer.add(pack, hasPro: pro.hasPro)
                } label: {
                    Label(importer.isWorking ? "Opening…" : "Add to WhatsApp", systemImage: "plus.bubble.fill")
                        .font(Theme.rounded(.subheadline))
                        .frame(maxWidth: .infinity)
                        .padding(.vertical, 12)
                        .foregroundStyle(.white)
                        .background(Color(hex: "#25D366"), in: Capsule())
                }
                .disabled(importer.isWorking)

                Button {
                    showingIMessageHelp = true
                } label: {
                    Label("iMessage", systemImage: "message.fill")
                        .font(Theme.rounded(.subheadline))
                        .frame(maxWidth: .infinity)
                        .padding(.vertical, 12)
                        .foregroundStyle(.white)
                        .background(Color(hex: "#2F8CFF"), in: Capsule())
                }
            }
        }
        .padding(16)
        .background(.white.opacity(0.6), in: RoundedRectangle(cornerRadius: 26, style: .continuous))
    }

    private var countText: String {
        if pack.isAllFree { return "\(pack.stickers.count) stickers · all free" }
        if pro.hasPro { return "\(pack.stickers.count) stickers · Pro unlocked" }
        return "\(pack.stickers.count) stickers · \(pack.freeStickers.count) free"
    }

    private func sectionTitle(_ title: String, count: Int) -> some View {
        Text("\(title) · \(count)")
            .font(Theme.rounded(.headline))
            .foregroundStyle(Theme.ink)
            .padding(.horizontal, 4)
    }

    /// "Pro" title with an unlock button. WhatsApp and iMessage get only the free stickers until then.
    private var proSectionHeader: some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack {
                Label("Pro · \(pack.proStickers.count)", systemImage: "crown.fill")
                    .font(Theme.rounded(.headline))
                    .foregroundStyle(Theme.ink)
                    .labelStyle(ProTitleLabelStyle())
                Spacer()
                Button {
                    pro.showingPaywall = true
                } label: {
                    Label("Unlock", systemImage: "lock.open.fill")
                        .font(Theme.rounded(.subheadline))
                        .padding(.horizontal, 14)
                        .padding(.vertical, 8)
                        .foregroundStyle(.white)
                        .background(Color(hex: "#F39A1E"), in: Capsule())
                }
            }
            Text("Get Stickers Pro to use these stickers. Until then, WhatsApp and iMessage get the \(pack.freeStickers.count) free stickers.")
                .font(Theme.rounded(.footnote, .medium))
                .foregroundStyle(Theme.secondaryInk)
        }
        .padding(.horizontal, 4)
        .padding(.top, 8)
    }

    private var tip: some View {
        Label {
            Text("**Tap** a sticker to copy it, then paste it in any chat. **Touch and hold** to drag it into another app or to share it.")
                .font(Theme.rounded(.footnote, .medium))
                .foregroundStyle(Theme.secondaryInk)
        } icon: {
            Image(systemName: "hand.tap.fill")
                .foregroundStyle(pack.tint)
        }
        .padding(.horizontal, 4)
    }
}

/// Crown in gold, title in the normal text color.
private struct ProTitleLabelStyle: LabelStyle {
    func makeBody(configuration: Configuration) -> some View {
        HStack(spacing: 6) {
            configuration.icon.foregroundStyle(Color(hex: "#F39A1E"))
            configuration.title
        }
    }
}
