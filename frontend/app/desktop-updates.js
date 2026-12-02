"use client";

import { useEffect, useState } from "react";
import { isTauri } from "@tauri-apps/api/core";

export default function DesktopUpdates() {
  const [update, setUpdate] = useState(null);
  const [installing, setInstalling] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    async function check() {
      try {
        if (!isTauri()) return;
        const { check } = await import("@tauri-apps/plugin-updater");
        const available = await check();
        if (active && available) setUpdate(available);
      } catch (reason) {
        if (active) setError(reason?.message || "Update check unavailable");
      }
    }
    check();
    return () => { active = false; };
  }, []);

  if (!update) return null;
  async function install() {
    setInstalling(true);
    setError("");
    try {
      await update.downloadAndInstall();
      const { relaunch } = await import("@tauri-apps/plugin-process");
      await relaunch();
    } catch (reason) {
      setError(reason?.message || "Could not install update");
      setInstalling(false);
    }
  }
  return <aside className="platform-update" role="status">
    <span>Version {update.version} is ready.</span>
    <button type="button" disabled={installing} onClick={install}>
      {installing ? "Installing…" : "Install and restart"}
    </button>
    {error && <small>{error}</small>}
  </aside>;
}
