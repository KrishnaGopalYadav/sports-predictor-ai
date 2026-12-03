import "./globals.css";
import Link from "next/link";
import PwaRegister from "./pwa-register";
import DesktopUpdates from "./desktop-updates";
import MobileUpdates from "./mobile-updates";
import {AuthProvider,AuthNav} from "../components/AuthProvider";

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
  return <html lang="en"><body><PwaRegister /><DesktopUpdates /><MobileUpdates />
    <AuthProvider>
      <nav className="platform-nav"><Link href="/">Overview</Link><Link href="/fixtures">Fixtures</Link><Link href="/live">Live centre</Link><Link href="/research">Research / RAG</Link><Link href="/models">Model lab</Link><Link href="/players">Players</Link><Link href="/operations">Operations</Link><AuthNav /></nav>
      {children}
    </AuthProvider>
  </body></html>;
}
