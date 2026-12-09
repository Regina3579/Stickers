import Messages
import UIKit

/// The "Stickers" iMessage app. People pick a category, then tap a sticker to add it
/// to their message or touch, hold and drag it onto any chat bubble.
/// Without Stickers Pro, a category shows only its free stickers, plus a note that opens Pro.
final class MessagesViewController: MSMessagesAppViewController {
    private let catalog = StickerCatalog.shared
    private let browser = PackStickerBrowserViewController(stickerSize: .regular)
    private let chipScrollView = UIScrollView()
    private let chipStack = UIStackView()
    private let contentStack = UIStackView()
    private let proNote = UIButton(type: .system)
    private var chipButtons: [UIButton] = []
    private var hasPro = ProAccess.cachedHasPro
    private var selectedIndex = 0

    private static let lastPackKey = "lastSelectedPackIndex"

    override func viewDidLoad() {
        super.viewDidLoad()
        view.backgroundColor = UIColor(hex: "#FBEFFA")
        setUpChips()
        setUpBrowser()
        let saved = UserDefaults.standard.integer(forKey: Self.lastPackKey)
        select(catalog.packs.indices.contains(saved) ? saved : 0)
    }

    override func willBecomeActive(with conversation: MSConversation) {
        super.willBecomeActive(with: conversation)
        refreshPro()
    }

    /// Asks StoreKit again: Pro may have been bought in the app since this view was made.
    private func refreshPro() {
        Task { @MainActor in
            let owned = await ProAccess.checkHasPro()
            guard owned != hasPro else { return }
            hasPro = owned
            select(selectedIndex)
        }
    }

    private func setUpChips() {
        chipScrollView.showsHorizontalScrollIndicator = false
        chipScrollView.translatesAutoresizingMaskIntoConstraints = false
        chipStack.axis = .horizontal
        chipStack.spacing = 8
        chipStack.translatesAutoresizingMaskIntoConstraints = false

        for (index, pack) in catalog.packs.enumerated() {
            let button = UIButton(configuration: .filled(), primaryAction: UIAction { [weak self] _ in
                self?.select(index)
            })
            button.accessibilityLabel = pack.title
            chipButtons.append(button)
            chipStack.addArrangedSubview(button)
        }

        view.addSubview(chipScrollView)
        chipScrollView.addSubview(chipStack)
        NSLayoutConstraint.activate([
            chipScrollView.topAnchor.constraint(equalTo: view.safeAreaLayoutGuide.topAnchor, constant: 8),
            chipScrollView.leadingAnchor.constraint(equalTo: view.leadingAnchor),
            chipScrollView.trailingAnchor.constraint(equalTo: view.trailingAnchor),
            chipScrollView.heightAnchor.constraint(equalToConstant: 40),

            chipStack.topAnchor.constraint(equalTo: chipScrollView.contentLayoutGuide.topAnchor),
            chipStack.bottomAnchor.constraint(equalTo: chipScrollView.contentLayoutGuide.bottomAnchor),
            chipStack.leadingAnchor.constraint(equalTo: chipScrollView.contentLayoutGuide.leadingAnchor, constant: 12),
            chipStack.trailingAnchor.constraint(equalTo: chipScrollView.contentLayoutGuide.trailingAnchor, constant: -12),
            chipStack.heightAnchor.constraint(equalTo: chipScrollView.frameLayoutGuide.heightAnchor),
        ])
    }

    private func setUpBrowser() {
        var config = UIButton.Configuration.tinted()
        config.cornerStyle = .capsule
        config.baseBackgroundColor = UIColor(hex: "#F39A1E")
        config.baseForegroundColor = UIColor(hex: "#9A5A00")
        config.image = UIImage(systemName: "crown.fill")
        config.imagePadding = 6
        config.contentInsets = NSDirectionalEdgeInsets(top: 6, leading: 12, bottom: 6, trailing: 12)
        proNote.configuration = config
        proNote.addAction(UIAction { [weak self] _ in self?.openPro() }, for: .primaryActionTriggered)
        proNote.accessibilityHint = "Opens the Stickers app to unlock Pro"

        // The note sits in a padded row; when hidden, the stack closes the gap.
        let noteRow = UIStackView(arrangedSubviews: [proNote])
        noteRow.isLayoutMarginsRelativeArrangement = true
        noteRow.directionalLayoutMargins = NSDirectionalEdgeInsets(top: 0, leading: 12, bottom: 0, trailing: 12)

        addChild(browser)
        contentStack.axis = .vertical
        contentStack.spacing = 6
        contentStack.translatesAutoresizingMaskIntoConstraints = false
        contentStack.addArrangedSubview(noteRow)
        contentStack.addArrangedSubview(browser.view)
        view.addSubview(contentStack)
        NSLayoutConstraint.activate([
            contentStack.topAnchor.constraint(equalTo: chipScrollView.bottomAnchor, constant: 6),
            contentStack.leadingAnchor.constraint(equalTo: view.leadingAnchor),
            contentStack.trailingAnchor.constraint(equalTo: view.trailingAnchor),
            contentStack.bottomAnchor.constraint(equalTo: view.bottomAnchor),
        ])
        browser.didMove(toParent: self)
    }

    /// Shows "N more stickers with Pro" for a category whose Pro stickers are locked.
    private func updateProNote(for pack: StickerPack) {
        let locked = hasPro ? 0 : pack.proStickers.count
        proNote.superview?.isHidden = locked == 0
        guard locked > 0, var config = proNote.configuration else { return }
        let base = UIFont.systemFont(ofSize: 14, weight: .semibold)
        var title = AttributedString("\(locked) more stickers with Pro · Unlock")
        title.uiKit.font = base.fontDescriptor.withDesign(.rounded).map { UIFont(descriptor: $0, size: 14) } ?? base
        config.attributedTitle = title
        proNote.configuration = config
    }

    /// Opens the Stickers app on its Pro screen. (Purchases happen in the app.)
    private func openPro() {
        extensionContext?.open(ProAccess.unlockURL, completionHandler: nil)
    }

    private func select(_ index: Int) {
        guard catalog.packs.indices.contains(index) else { return }
        selectedIndex = index
        UserDefaults.standard.set(index, forKey: Self.lastPackKey)
        for (i, button) in chipButtons.enumerated() {
            button.configuration = chipConfiguration(for: catalog.packs[i], selected: i == index)
            button.accessibilityTraits = i == index ? [.button, .selected] : .button
        }
        browser.show(catalog.packs[index], hasPro: hasPro)
        updateProNote(for: catalog.packs[index])
        let chip = chipButtons[index]
        chipScrollView.scrollRectToVisible(chip.frame.insetBy(dx: -24, dy: 0), animated: true)
    }

    private func chipConfiguration(for pack: StickerPack, selected: Bool) -> UIButton.Configuration {
        var config = UIButton.Configuration.filled()
        config.cornerStyle = .capsule
        config.baseBackgroundColor = selected ? UIColor(hex: pack.colors.tint) : .white
        config.baseForegroundColor = selected ? .white : UIColor(hex: "#4A2E3B")
        config.contentInsets = NSDirectionalEdgeInsets(top: 8, leading: 14, bottom: 8, trailing: 14)
        let base = UIFont.systemFont(ofSize: 15, weight: .bold)
        var title = AttributedString(pack.title)
        title.uiKit.font = base.fontDescriptor.withDesign(.rounded).map { UIFont(descriptor: $0, size: 15) } ?? base
        config.attributedTitle = title
        return config
    }
}

/// Apple's sticker browser, fed with the stickers of the selected pack.
/// Every cell is an `MSStickerView`, so tap-to-send and peel-and-stick work out of the box.
final class PackStickerBrowserViewController: MSStickerBrowserViewController {
    private var stickers: [MSSticker] = []
    private var cache: [String: [MSSticker]] = [:]

    override func viewDidLoad() {
        super.viewDidLoad()
        stickerBrowserView.backgroundColor = .clear
    }

    func show(_ pack: StickerPack, hasPro: Bool) {
        let key = "\(pack.id)|\(hasPro)"
        if let cached = cache[key] {
            stickers = cached
        } else {
            stickers = pack.usableStickers(hasPro: hasPro).compactMap { sticker in
                guard let url = sticker.pngURL else { return nil }
                return try? MSSticker(contentsOfFileURL: url,
                                      localizedDescription: String(sticker.accessibilityText.prefix(150)))
            }
            cache[key] = stickers
        }
        stickerBrowserView.reloadData()
        stickerBrowserView.setContentOffset(.zero, animated: false)
    }

    override func numberOfStickers(in stickerBrowserView: MSStickerBrowserView) -> Int {
        stickers.count
    }

    override func stickerBrowserView(_ stickerBrowserView: MSStickerBrowserView, stickerAt index: Int) -> MSSticker {
        stickers[index]
    }
}

private extension UIColor {
    /// Creates a color from a `#RRGGBB` string.
    convenience init(hex: String) {
        let value = UInt64(hex.trimmingCharacters(in: CharacterSet(charactersIn: "#")), radix: 16) ?? 0
        self.init(red: CGFloat((value >> 16) & 0xFF) / 255,
                  green: CGFloat((value >> 8) & 0xFF) / 255,
                  blue: CGFloat(value & 0xFF) / 255,
                  alpha: 1)
    }
}
