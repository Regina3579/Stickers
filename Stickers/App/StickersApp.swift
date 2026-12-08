import SwiftUI
import UIKit

@main
struct StickersApp: App {
    @StateObject private var toast = ToastCenter()
    @StateObject private var pro = ProStore()
    /// Every launch starts with the splash, then the sticker intro, then the home screen.
    /// The home screen's back button returns to the intro.
    @State private var stage: LaunchStage = .splash

    var body: some Scene {
        WindowGroup {
            ZStack {
                switch stage {
                case .splash:
                    SplashView { show(.intro) }
                        .transition(.opacity)
                case .intro:
                    StickerIntroView { show(.home) }
                        .transition(.opacity)
                case .home:
                    NavigationStack {
                        // Back returns to the intro page, where Stickers Pro is.
                        HomeView { show(.intro) }
                            .navigationDestination(for: StickerPack.self) { pack in
                                PackDetailView(pack: pack)
                            }
                    }
                    .transition(.opacity)
                }
            }
            .tint(Theme.accent)
            // "Unlock with Pro" in the iMessage app opens com.regina.stickers://pro:
            // go straight to the home screen and show Pro.
            .onOpenURL { url in
                if url.host == ProAccess.unlockURL.host, !pro.hasPro {
                    stage = .home
                    pro.showingPaywall = true
                }
            }
            .onReceive(NotificationCenter.default.publisher(for: UIApplication.willEnterForegroundNotification)) { _ in
                Task { await pro.refresh() }
            }
            .overlay(alignment: .bottom) { ToastView() }
            .sheet(isPresented: $pro.showingPaywall) {
                ProPaywallView()
                    .environmentObject(pro)
                    .environmentObject(toast)
            }
            .environmentObject(toast)
            .environmentObject(pro)
        }
    }

    private func show(_ next: LaunchStage) {
        withAnimation(.easeInOut(duration: 0.45)) { stage = next }
    }
}
