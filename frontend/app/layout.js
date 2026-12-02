import "./globals.css";
import PwaRegister from "./pwa-register";
import DesktopUpdates from "./desktop-updates";
import MobileUpdates from "./mobile-updates";

export const viewport = { width: "device-width", initialScale: 1, viewportFit: "cover", themeColor: "#14251e" };

export const metadata = {
  title: "Sports Predictor AI · Research Lab",
  description: "Cricket and football intelligence, forecasts and match analysis.",
  manifest: "/manifest.json",
  applicationName: "Sports Predictor AI",
  appleWebApp: { capable: true, title: "Sports Predictor", statusBarStyle: "black-translucent" },
  icons: { icon: "/icon.svg", shortcut: "/icon.svg" },
};

export default function RootLayout({ children }) {
  return <html lang="en"><body><PwaRegister /><DesktopUpdates /><MobileUpdates />{children}</body></html>;
}
