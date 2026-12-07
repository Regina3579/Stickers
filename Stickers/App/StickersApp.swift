import SwiftUI
import UIKit

@main
struct StickersApp: App {
    @StateObject private var toast = ToastCenter()
    @StateObject private var pro = ProStore()

    var body: some Scene {
        WindowGroup {
            NavigationStack {
                HomeView()
                    .navigationDestination(for: StickerPack.self) { pack in
                        PackDetailView(pack: pack)
                    }
            }
            .tint(Theme.accent)
            // "Unlock with Pro" in the iMessage app opens com.regina.stickers://pro.
            .onOpenURL { url in
                if url.host == ProAccess.unlockURL.host, !pro.hasPro {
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
}
