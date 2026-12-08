import SwiftUI

/// What the app shows when it starts: the splash (2.5 s), the sticker intro, then the home screen.
enum LaunchStage {
    case splash, intro, home
}

// MARK: - Splash

/// The hero art (the "Stickers" title, the girl and her puppy) with a loading bar.
struct SplashView: View {
    let onFinished: () -> Void

    static let duration: TimeInterval = 2.5

    @State private var progress: CGFloat = 0
    @State private var appeared = false

    var body: some View {
        GeometryReader { geo in
            VStack(spacing: 0) {
                Spacer(minLength: 12)
                Image("SplashTitle")
                    .resizable()
                    .scaledToFit()
                    .frame(maxWidth: min(geo.size.width * 0.8, 420))
                    .scaleEffect(appeared ? 1 : 0.9)
                    .opacity(appeared ? 1 : 0)
                Image("SplashCharacter")
                    .resizable()
                    .scaledToFit()
                    .frame(maxWidth: min(geo.size.width, 560))
                    .offset(y: appeared ? 0 : 24)
                    .opacity(appeared ? 1 : 0)
                Spacer(minLength: 12)
                loadingBar
                    .padding(.bottom, 36)
            }
            .frame(maxWidth: .infinity)
        }
        .background(Theme.background.ignoresSafeArea())
        .accessibilityElement(children: .ignore)
        .accessibilityLabel("Stickers. Express more with cute stickers. Loading.")
        .task {
            withAnimation(.spring(response: 0.7, dampingFraction: 0.8)) { appeared = true }
            withAnimation(.linear(duration: Self.duration)) { progress = 1 }
            // Load the intro stickers now, so they are ready the moment the intro starts.
            Task { await StickerIntroView.preloadImages() }
            try? await Task.sleep(nanoseconds: UInt64(Self.duration * 1_000_000_000))
            onFinished()
        }
    }

    private var loadingBar: some View {
        VStack(spacing: 12) {
            ZStack(alignment: .leading) {
                Capsule().fill(Color(hex: "#F3D3E6"))
                Capsule()
                    .fill(LinearGradient(colors: [Color(hex: "#F38BC0"), Theme.accent],
                                         startPoint: .leading, endPoint: .trailing))
                    .frame(width: 200 * progress)
            }
            .frame(width: 200, height: 8)
            Text("Loading…")
                .font(Theme.rounded(.subheadline, .semibold))
                .foregroundStyle(Theme.secondaryInk)
        }
    }
}

// MARK: - Sticker intro

/// "Find 383 Stickers for Every Mood": a calm, hand-placed collage of stickers from the main
/// categories. The stickers pop in one by one, then "Next" opens the home screen.
struct StickerIntroView: View {
    let onNext: () -> Void

    /// Where each sticker sits. x and y are fractions of the collage area, size is a fraction of
    /// its width, angle is in degrees. Love, Pip & Poppy, Couples, Hearts and Wishes come first.
    private struct Spot {
        let stickerID: String
        let x: CGFloat
        let y: CGFloat
        let size: CGFloat
        let angle: Double
    }

    private static let spots: [Spot] = [
        Spot(stickerID: "love-love-you", x: 0.27, y: 0.10, size: 0.40, angle: -6),
        Spot(stickerID: "pippoppy-pip-and-poppy", x: 0.76, y: 0.11, size: 0.34, angle: 6),
        Spot(stickerID: "hearts-love-you", x: 0.15, y: 0.36, size: 0.27, angle: 5),
        Spot(stickerID: "couples-couple-hug", x: 0.50, y: 0.33, size: 0.34, angle: -2),
        Spot(stickerID: "poppy-welcome", x: 0.85, y: 0.37, size: 0.27, angle: -6),
        Spot(stickerID: "goodwishes-congratulations", x: 0.28, y: 0.60, size: 0.36, angle: 4),
        Spot(stickerID: "family-family-hug", x: 0.74, y: 0.60, size: 0.32, angle: -5),
        Spot(stickerID: "birthday-happy-birthday", x: 0.15, y: 0.85, size: 0.28, angle: -4),
        Spot(stickerID: "feelings-love-struck-star", x: 0.50, y: 0.86, size: 0.26, angle: 3),
        Spot(stickerID: "lovers-wink-hug", x: 0.84, y: 0.85, size: 0.30, angle: 6),
    ]

    private static let maxPixel = 400

    /// The stickers of the collage, with their spots. A sticker that no longer exists is skipped.
    private static var collageItems: [(spot: Spot, sticker: Sticker)] {
        let all = Dictionary(StickerCatalog.shared.packs.flatMap(\.stickers).map { ($0.id, $0) },
                             uniquingKeysWith: { first, _ in first })
        return spots.compactMap { spot in all[spot.stickerID].map { (spot, $0) } }
    }

    static func preloadImages() async {
        for item in collageItems {
            _ = await StickerImageLoader.shared.image(for: item.sticker, maxPixel: maxPixel)
        }
    }

    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @EnvironmentObject private var pro: ProStore
    @State private var shownCount = 0
    @State private var showingNext = false
    @State private var floating = false

    private let items = StickerIntroView.collageItems
    private let stickerCount = StickerCatalog.shared.packs.reduce(0) { $0 + $1.stickers.count }

    var body: some View {
        VStack(spacing: 0) {
            // Stickers Pro lives here, top right, out of the way of the stickers. The row keeps
            // its height after Pro is bought so nothing below jumps.
            HStack {
                Spacer()
                if !pro.hasPro {
                    ProCrownButton { pro.showingPaywall = true }
                }
            }
            .frame(height: 30)
            .padding(.horizontal, 20)
            .padding(.top, 6)

            VStack(spacing: 8) {
                Text("Find \(stickerCount) Stickers\nfor Every Mood")
                    .font(Theme.rounded(.largeTitle))
                    .foregroundStyle(Theme.ink)
                    .multilineTextAlignment(.center)
                    .accessibilityAddTraits(.isHeader)
                Text("Love, Pip & Poppy, Couples and more")
                    .font(Theme.rounded(.subheadline, .medium))
                    .foregroundStyle(Theme.secondaryInk)
            }
            .padding(.top, 4)
            .padding(.horizontal, 24)

            collage
                .padding(.vertical, 12)

            Button(action: onNext) {
                Text("Next")
                    .font(Theme.rounded(.headline))
                    .frame(maxWidth: 420)
                    .padding(.vertical, 16)
                    .foregroundStyle(.white)
                    .background(LinearGradient(colors: [Color(hex: "#F06AAE"), Theme.accent],
                                               startPoint: .top, endPoint: .bottom), in: Capsule())
                    .shadow(color: Theme.accent.opacity(0.3), radius: 10, y: 5)
            }
            .buttonStyle(PressableStyle())
            .padding(.horizontal, 24)
            .padding(.bottom, 20)
            .opacity(showingNext ? 1 : 0)
            .offset(y: showingNext ? 0 : 16)
            .disabled(!showingNext)
        }
        .background(Theme.background.ignoresSafeArea())
        .task { await playIntro() }
    }

    /// The stickers keep the layout's proportions: on a wide screen (iPad) the collage is
    /// centered instead of stretched.
    private var collage: some View {
        GeometryReader { geo in
            let width = min(geo.size.width, geo.size.height * 0.8)
            let left = (geo.size.width - width) / 2
            ZStack {
                ForEach(Array(items.enumerated()), id: \.offset) { index, item in
                    let isShown = index < shownCount
                    StickerImageView(sticker: item.sticker, maxPixel: Self.maxPixel)
                        .frame(width: width * item.spot.size, height: width * item.spot.size)
                        .shadow(color: Color(hex: "#B38CF0").opacity(0.18), radius: 8, y: 4)
                        .rotationEffect(.degrees(item.spot.angle))
                        .offset(y: floating ? (index.isMultiple(of: 2) ? -5 : 5) : 0)
                        .scaleEffect(isShown ? 1 : 0.3)
                        .opacity(isShown ? 1 : 0)
                        .position(x: left + width * item.spot.x, y: geo.size.height * item.spot.y)
                }
            }
        }
        .accessibilityHidden(true)
    }

    private func playIntro() async {
        guard !reduceMotion else {
            shownCount = items.count
            showingNext = true
            return
        }
        for index in items.indices {
            try? await Task.sleep(nanoseconds: 170_000_000)
            withAnimation(.spring(response: 0.42, dampingFraction: 0.62)) { shownCount = index + 1 }
        }
        try? await Task.sleep(nanoseconds: 250_000_000)
        withAnimation(.spring(response: 0.5, dampingFraction: 0.8)) { showingNext = true }
        withAnimation(.easeInOut(duration: 2.4).repeatForever(autoreverses: true)) { floating = true }
    }
}
