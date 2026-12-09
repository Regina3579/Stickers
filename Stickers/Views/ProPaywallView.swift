import SwiftUI

/// "Stickers Pro" screen: what Pro unlocks, the price, Buy and Restore Purchases.
struct ProPaywallView: View {
    @EnvironmentObject private var pro: ProStore
    @EnvironmentObject private var toast: ToastCenter
    @Environment(\.dismiss) private var dismiss
    @State private var message: String?

    private let catalog = StickerCatalog.shared
    private var stickerCount: Int { catalog.packs.reduce(0) { $0 + $1.stickers.count } }
    private var proCount: Int { catalog.packs.reduce(0) { $0 + $1.proStickers.count } }
    private var proCategoryCount: Int { catalog.packs.filter { !$0.isAllFree }.count }

    var body: some View {
        ScrollView {
            VStack(spacing: 22) {
                header
                benefits
                buttons
                Text("One-time purchase. No subscription. Payment is charged to your Apple Account. Pro works on every iPhone and iPad signed in with the same Apple Account.")
                    .font(Theme.rounded(.caption, .medium))
                    .foregroundStyle(Theme.secondaryInk)
                    .multilineTextAlignment(.center)
            }
            .padding(24)
        }
        .background(Theme.background.ignoresSafeArea())
        .overlay(alignment: .topTrailing) {
            Button {
                dismiss()
            } label: {
                Image(systemName: "xmark.circle.fill")
                    .font(.system(size: 28))
                    .symbolRenderingMode(.hierarchical)
                    .foregroundStyle(Theme.secondaryInk)
            }
            .padding(16)
            .accessibilityLabel("Close")
        }
        .task { await pro.loadProduct() }
        .onChange(of: pro.hasPro) { hasPro in
            if hasPro {
                toast.show("Pro unlocked! Every sticker is yours.", icon: "crown.fill")
                dismiss()
            }
        }
        .alert("Stickers Pro", isPresented: Binding(get: { message != nil }, set: { if !$0 { message = nil } })) {
            Button("OK", role: .cancel) {}
        } message: {
            Text(message ?? "")
        }
    }

    private var header: some View {
        VStack(spacing: 10) {
            Image(systemName: "crown.fill")
                .font(.system(size: 46))
                .foregroundStyle(LinearGradient(colors: [Color(hex: "#FFC94D"), Color(hex: "#F39A1E")],
                                                startPoint: .top, endPoint: .bottom))
                .padding(.top, 24)
            Text("Stickers Pro")
                .font(Theme.rounded(.largeTitle))
                .foregroundStyle(Theme.ink)
            Text("Unlock all \(stickerCount) stickers")
                .font(Theme.rounded(.title3, .semibold))
                .foregroundStyle(Theme.accent)
        }
    }

    private var benefits: some View {
        VStack(alignment: .leading, spacing: 14) {
            benefit("lock.open.fill", "\(proCount) Pro stickers in \(proCategoryCount) categories")
            benefit("plus.bubble.fill", "Add full packs to WhatsApp")
            benefit("message.fill", "Every sticker in iMessage")
            benefit("sparkles", "New stickers as they are added")
        }
        .padding(18)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(.white.opacity(0.7), in: RoundedRectangle(cornerRadius: 24, style: .continuous))
    }

    private func benefit(_ icon: String, _ text: String) -> some View {
        Label {
            Text(text)
                .font(Theme.rounded(.body, .semibold))
                .foregroundStyle(Theme.ink)
        } icon: {
            Image(systemName: icon)
                .foregroundStyle(Theme.accent)
                .frame(width: 26)
        }
    }

    private var buttons: some View {
        VStack(spacing: 12) {
            Button {
                Task { message = await pro.purchase() }
            } label: {
                Group {
                    if pro.isPurchasing {
                        ProgressView().tint(.white)
                    } else if let price = pro.priceText {
                        Text("Unlock Pro for \(price)")
                    } else if pro.isLoadingProduct {
                        Text("Loading price…")
                    } else {
                        Text("Unlock Pro")
                    }
                }
                .font(Theme.rounded(.headline))
                .frame(maxWidth: .infinity)
                .padding(.vertical, 16)
                .foregroundStyle(.white)
                .background(LinearGradient(colors: [Color(hex: "#F06AAE"), Theme.accent],
                                           startPoint: .top, endPoint: .bottom), in: Capsule())
            }
            .disabled(pro.isPurchasing)

            Button("Restore Purchases") {
                Task { message = await pro.restore() }
            }
            .font(Theme.rounded(.subheadline, .semibold))
            .foregroundStyle(Theme.secondaryInk)
            .disabled(pro.isPurchasing)
        }
    }
}

/// Small "PRO" lock shown on a locked sticker.
struct ProLockBadge: View {
    var body: some View {
        Image(systemName: "lock.fill")
            .font(.system(size: 11, weight: .bold))
            .foregroundStyle(.white)
            .frame(width: 24, height: 24)
            .background(Circle().fill(Color(hex: "#F39A1E")))
            .overlay(Circle().stroke(.white, lineWidth: 1.5))
            .shadow(color: .black.opacity(0.15), radius: 2, y: 1)
            .accessibilityHidden(true)
    }
}

/// Small gold "Pro" crown that opens Stickers Pro. Shown on the intro page; hidden once Pro is bought.
struct ProCrownButton: View {
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            HStack(spacing: 4) {
                Image(systemName: "crown.fill")
                    .font(.system(size: 12, weight: .bold))
                Text("Pro")
                    .font(Theme.rounded(.caption, .heavy))
            }
            .foregroundStyle(.white)
            .padding(.horizontal, 10)
            .padding(.vertical, 5)
            .background(Capsule().fill(LinearGradient(colors: [Color(hex: "#FFC94D"), Color(hex: "#F39A1E")],
                                                     startPoint: .top, endPoint: .bottom)))
            .overlay(Capsule().stroke(.white, lineWidth: 1.5))
            .shadow(color: Color(hex: "#F39A1E").opacity(0.3), radius: 4, y: 2)
        }
        .buttonStyle(PressableStyle())
        .accessibilityLabel("Stickers Pro")
        .accessibilityHint("Shows Stickers Pro")
    }
}
