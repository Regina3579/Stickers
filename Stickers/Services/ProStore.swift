import StoreKit
import SwiftUI

/// Buys and restores "Stickers Pro" with StoreKit 2, and tells every view whether Pro is unlocked.
@MainActor
final class ProStore: ObservableObject {
    @Published private(set) var hasPro = ProAccess.cachedHasPro
    @Published private(set) var product: Product?
    @Published private(set) var isLoadingProduct = false
    @Published private(set) var isPurchasing = false
    /// Set when the paywall should be shown (a locked sticker was tapped, "Unlock" was pressed...).
    @Published var showingPaywall = false

    /// Lives as long as the app (ProStore is created once, in StickersApp).
    private var updatesTask: Task<Void, Never>?

    init() {
        // Purchases made on another device, Ask to Buy approvals and refunds arrive here.
        updatesTask = Task { [weak self] in
            for await result in Transaction.updates {
                if case .verified(let transaction) = result {
                    await transaction.finish()
                }
                await self?.refresh()
            }
        }
        Task {
            await refresh()
            await loadProduct()
        }
    }

    /// Price text such as "₹249" or "$2.99", in the person's own App Store currency.
    var priceText: String? { product?.displayPrice }

    func refresh() async {
        hasPro = await ProAccess.checkHasPro()
    }

    func loadProduct() async {
        guard product == nil, !isLoadingProduct else { return }
        isLoadingProduct = true
        defer { isLoadingProduct = false }
        product = try? await Product.products(for: [ProAccess.productID]).first
    }

    /// Returns a message to show, or nil when there is nothing to say (for example, cancelled).
    func purchase() async -> String? {
        if product == nil { await loadProduct() }
        guard let product else {
            return "The App Store is not reachable right now. Check your internet connection and try again."
        }
        isPurchasing = true
        defer { isPurchasing = false }
        do {
            switch try await product.purchase() {
            case .success(.verified(let transaction)):
                await transaction.finish()
                await refresh()
                return hasPro ? nil : "The purchase could not be confirmed. Tap Restore Purchases to try again."
            case .success(.unverified):
                return "The App Store could not verify this purchase. Please try again."
            case .pending:
                return "Your purchase is waiting for approval. Pro unlocks as soon as it is approved."
            case .userCancelled:
                return nil
            @unknown default:
                return nil
            }
        } catch {
            return error.localizedDescription
        }
    }

    /// Syncs with the App Store, for people who bought Pro before or on another device.
    func restore() async -> String {
        isPurchasing = true
        defer { isPurchasing = false }
        do {
            try await AppStore.sync()
        } catch {
            return error.localizedDescription
        }
        await refresh()
        return hasPro ? "Pro restored. Every sticker is unlocked." : "No Pro purchase was found for this Apple Account."
    }
}
