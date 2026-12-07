import Foundation
import StoreKit

/// "Stickers Pro": a one-time In-App Purchase (non-consumable) that unlocks every sticker.
/// Used by the app and by the iMessage extension. Purchases go through Apple's StoreKit 2;
/// the app has no server and keeps no account.
enum ProAccess {
    /// Must match the product ID created in App Store Connect (and in Stickers/Products.storekit).
    static let productID = "com.regina.stickers.pro"

    /// The iMessage app opens this link to show the Pro screen in the Stickers app.
    static let unlockURL = URL(string: "com.regina.stickers://pro")!

    private static let cacheKey = "hasStickersPro"

    /// The last known answer, so locks don't flash on launch. StoreKit stays the source of truth.
    static var cachedHasPro: Bool {
        get { UserDefaults.standard.bool(forKey: cacheKey) }
        set { UserDefaults.standard.set(newValue, forKey: cacheKey) }
    }

    /// Asks StoreKit whether this Apple Account owns Pro (a verified, not refunded purchase).
    static func checkHasPro() async -> Bool {
        var owned = false
        for await result in Transaction.currentEntitlements {
            if case .verified(let transaction) = result,
               transaction.productID == productID,
               transaction.revocationDate == nil {
                owned = true
            }
        }
        cachedHasPro = owned
        return owned
    }
}
