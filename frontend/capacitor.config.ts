import type { CapacitorConfig } from "@capacitor/cli";

const config: CapacitorConfig = {
  appId: "ai.sportspredictor.app",
  appName: "Sports Predictor AI",
  webDir: "out",
  bundledWebRuntime: false,
  ios: { contentInset: "automatic", backgroundColor: "#f6f8f5" },
  android: { backgroundColor: "#f6f8f5" },
  server: { androidScheme: "https" },
};
export default config;
