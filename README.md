# Stickers 💖

**Express more with cute stickers.** An iOS app (SwiftUI) with 18 sticker categories and
413 stickers. You can copy, paste, drag or share any sticker into WhatsApp, iMessage
and other chat apps. The project also includes an iMessage sticker app and an
"Add to WhatsApp" import for each category.

| Category | Stickers | Free or Pro |
|---|---|---|
| Love | 20 | **Free** (all) |
| Lovers | 25 | **Free** (all) |
| Little Miss | 30 | **Free** (all) |
| Pip & Poppy | 27 | **Free** (all) |
| Poppy | 19 | 6 free + 13 Pro |
| Pip | 19 | 6 free + 13 Pro |
| Couples | 29 | 6 free + 23 Pro |
| Family | 21 | 6 free + 15 Pro |
| Birthday | 21 | 6 free + 15 Pro |
| Sisters | 21 | 6 free + 15 Pro |
| Friendship | 21 | 6 free + 15 Pro |
| Celebrations | 25 | 6 free + 19 Pro |
| Wishes | 12 | 6 free + 6 Pro |
| Emotions | 26 | 6 free + 20 Pro |
| Hearts | 21 | 6 free + 15 Pro |
| Encouragement | 24 | 6 free + 18 Pro |
| Inspire | 24 | 6 free + 18 Pro |
| Self-Love & Self-Care | 28 | 6 free + 22 Pro |

All artwork is your own. 186 stickers are free and 227 need **Stickers Pro**.

---

## 1. Run it in Xcode

**Requirements:** a Mac with Xcode 15 or newer. The app runs on iOS 16 or newer (iPhone and iPad).

1. Open `Stickers.xcodeproj`.
2. Select the **Stickers** project, then the **Signing & Capabilities** tab.
3. Choose your **Team** for **both** targets: `Stickers` and `StickersMessages`.
4. The bundle identifiers are already set:

   | Target | Bundle identifier |
   |---|---|
   | `Stickers` (app) | `com.regina.stickers` |
   | `StickersMessages` (iMessage extension) | `com.regina.stickers.MessagesExtension` |

   The extension ID must always start with the app ID.
5. Pick the **Stickers** scheme and a device, then press **Run** (⌘R).

> To test WhatsApp, use a real iPhone with WhatsApp installed. WhatsApp is not
> available in the Simulator.

> **Testing Pro in Xcode:** the Stickers scheme uses `Stickers/Products.storekit`, a local
> test store. Purchases there are free and not real. To reset them: **Debug → StoreKit →
> Manage Transactions**, then delete the purchase.

## 2. How people use it

| Action | What happens |
|---|---|
| Open the app | A splash with the girl and her puppy and a loading bar (2.5 seconds), then a sticker intro: 10 stickers from the main categories pop in one by one. **Next** opens the home screen. The gold **👑 Pro** button at the top right of the intro opens Stickers Pro. |
| **‹** back button (top left of the home screen) | Goes back to the intro page. |
| Tap a category | Opens all stickers in that category. |
| Tap a sticker | Copies it as a transparent PNG. Paste it in any chat. |
| Touch, hold and drag a sticker | Drops it into another app. On iPhone, keep holding and switch apps with your other hand. On iPad, use Split View. |
| Touch and hold → **Share…** | Opens the share sheet (WhatsApp, Messages, Instagram, Telegram and more). |
| **+** button → **Add to WhatsApp** | Adds the category to WhatsApp as a real sticker pack. Without Pro, only its free stickers. |
| Tap a locked sticker 🔒 | Opens **Stickers Pro**. |
| **+** button → **Use in iMessage** | Shows how to open the Stickers app inside Messages. |
| Search bar | Finds stickers by name, word or emoji (for example *love*, *hug*, *mom*, 😂). |

**In iMessage:** open a chat → tap **+** → **More** → **Stickers**. Pick a category,
then tap a sticker to send it, or drag it onto any message bubble (peel and stick).

## 3. Free and Pro

- **Love, Lovers, Little Miss and Pip & Poppy** are completely free.
- **Every other category** opens with **6 free stickers** (the best ones for that category).
  The rest are shown with a lock 🔒 and need **Stickers Pro**.
- **Stickers Pro** is a one-time In-App Purchase (non-consumable) that unlocks every
  sticker, in the app, in WhatsApp and in iMessage. Product ID: `com.regina.stickers.pro`.
- Without Pro, "Add to WhatsApp" sends only the free stickers, and the iMessage app shows
  only the free stickers, with a "more stickers with Pro" button that opens the app.
  After buying Pro, tap "Add to WhatsApp" again to update the pack in WhatsApp.
- **Restore Purchases** is on the Pro screen. The Pro screen opens from the **👑 Pro** button
  on the intro page, or by tapping any locked sticker.
- To change which stickers are free, edit the `"free"` list of a category in
  `Tools/generate_assets.py` (`"free": "all"` makes every sticker free).

### Set up Stickers Pro in App Store Connect

1. **Business** → sign the **Paid Apps Agreement** and add bank and tax details.
   In-App Purchases do not work until this is active.
2. Your app → **Monetization → In-App Purchases** → **+** → type **Non-Consumable**.
   - Reference name: `Stickers Pro`
   - Product ID: `com.regina.stickers.pro` (must match exactly)
3. Set the **price**, add a **display name** and **description**, and upload a
   **review screenshot** of the Pro screen.
4. On the app version page, add the In-App Purchase under **In-App Purchases and
   Subscriptions**, so it is reviewed together with the app.

## 4. Project structure

```
Stickers.xcodeproj
Stickers/                     Main app (SwiftUI)
  App/          StickersApp.swift, Theme.swift
  Views/        LaunchViews (splash, sticker intro), HomeView (home screen), CategoryCard, PackDetailView,
                StickerGrid (tile, preview, lock), IMessageHelpSheet, ProPaywallView
  Services/     StickerSharing (copy, drag, share), WhatsAppStickerService,
                StickerImageLoader (downsampled, cached images), ToastCenter,
                ProStore (buy and restore Stickers Pro, StoreKit 2)
  Products.storekit           Local test store for Stickers Pro (Xcode only)
  Assets.xcassets             App icon, hero banner, category pictures, colors
StickersMessages/             iMessage app extension (MSStickerBrowserViewController)
Shared/
  StickerCatalog.swift        Data model, used by both targets
  ProAccess.swift             "Does this Apple Account own Pro?", used by both targets
  StickerLibrary/             Bundled in both targets
    catalog.json              Categories, names, emojis, search words
    png/                      512 × 512 transparent PNG stickers
    webp/                     512 × 512 WebP stickers for WhatsApp
    tray/                     96 × 96 WhatsApp tray icons
Design/                       Your original icon and landing page images
Tools/generate_assets.py      Rebuilds every image above
```

## 5. Add or change stickers

All sticker images are generated by one script, so sizes and limits are always right.

```bash
pip3 install Pillow numpy scipy
python3 Tools/generate_assets.py
```

Edit the `PACKS` list at the top of `Tools/generate_assets.py`:

- `emoji("Teddy bear", "🧸", "Teddy Bear", "bear hug cute")` uses a Fluent Emoji picture.
- `text("Love\nYou", "❤️", "Love You", "love", style="heart")` draws a text sticker.
- `art((x1, y1, x2, y2), "🤗", "Name")` cuts a picture out of `Design/LandingPage-reference.png`.
- `png("Friendship/01-bff-girls.png", "👭", "BFF Girls", "bff", label="BFF")` uses one sticker
  drawn on a transparent background (any size; it is cleaned, bordered and scaled to 512).
- `grid("Sisters/sheet-1.jpg", [(0, 512, 5), (512, 1024, 5)], 0, "💕", "Name", "words")` cuts
  sticker number 0 from a tightly packed sheet, using its rows (top, bottom, stickers per row).
- `sheet("Love-sheet-1.png", 0, "❤️", "Love You", "love", label="Love You")` cuts sticker
  number 0 (reading order, 10 per sheet) out of a sticker sheet in `Design/`.

The script checks every limit below and stops with an error if one is broken.
No Swift change is needed: the app reads `catalog.json`.

## 6. Limits this project follows (from the official sources)

| Rule | Value | Source |
|---|---|---|
| WhatsApp sticker size | exactly 512 × 512 px | [WhatsApp stickers iOS README](https://github.com/WhatsApp/stickers/tree/main/iOS) |
| WhatsApp static sticker file | WebP, ≤ 100 KB | same |
| WhatsApp tray icon | PNG, 96 × 96 px, ≤ 50 KB | same |
| Stickers per WhatsApp pack | 3 to 30 | same (`Limits.swift`) |
| Emojis per sticker | up to 3 | same |
| Import method | JSON on pasteboard type `net.whatsapp.third-party.sticker-pack`, then open `whatsapp://stickerPack` | same (`Interoperability.swift`) |
| iMessage sticker file | PNG/APNG/GIF/JPEG, < 500 KB, 300–618 px | [Apple: `MSSticker init(contentsOfFileURL:localizedDescription:)`](https://developer.apple.com/documentation/messages/mssticker/init(contentsoffileurl:localizeddescription:)) |
| iMessage app icon sizes | 27×20, 32×24, 60×45, 67×50, 74×55, 1024×768 pt | [Apple: Messages Extension Icon Type](https://developer.apple.com/library/archive/documentation/Xcode/Reference/xcode_ref-Asset_Catalog_Format/MessagesIconType.html) |

`COMPRESS_PNG_FILES` is turned off, so Xcode copies the PNG files unchanged.
WhatsApp warns that Xcode's PNG optimization can break its size limits.

## 7. Good to know

- **Pasted or shared stickers arrive as pictures.** WhatsApp and iMessage show a
  copied PNG as an image message. To send a *real* sticker, use **Add to WhatsApp**
  (WhatsApp sticker tray) or the **Stickers iMessage app** (peel and stick).
- **Before the App Store:**
  - Fill in `iOSAppStoreLink` in `WhatsAppStickerService.swift`.
  - Add the keyword `WAStickers` in App Store Connect, so WhatsApp can list your app.
  - Your bundle ID must not contain `WA.WAStickersThirdParty`.
  - Stickers Pro must use Apple's In-App Purchase, with a **Restore Purchases** button
    (App Review Guideline 3.1.1). Both are built in.
  - Your App Store description and screenshots must say that some stickers need
    Stickers Pro (Guideline 2.3.2).
  - Submit the Stickers Pro In-App Purchase together with the app version, so the
    reviewer can buy it (Guideline 2.1(b)). See section 3.
- **Artwork credits** are in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md):
  every sticker (20 Love, 21 Friendship, 21 Sisters, 21 Family, 26 Emotions, 28 Self-Care, 21 Birthday, 24 Encouragement, 25 Celebrations, 12 Wishes, 29 Couples, 25 Lovers, 19 Poppy, 19 Pip, 27 Pip & Poppy, 21 Hearts and 24 Inspire and 30 Little Miss),
  the landing page pictures and the app icon come from your own designs. Only the small WhatsApp
  tray icons use Microsoft Fluent Emoji (MIT).
