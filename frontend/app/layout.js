import "./globals.css";

export const metadata = {
  title: "Sports Predictor AI · Research Lab",
  description: "Local-first cricket and football prediction research, evaluation and learning.",
};

export default function RootLayout({ children }) {
  return <html lang="en"><body>{children}</body></html>;
}
