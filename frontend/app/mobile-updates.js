"use client";

import { useEffect, useState } from "react";
import { Capacitor } from "@capacitor/core";
import { App } from "@capacitor/app";

function compareVersions(left, right) {
  const a = String(left || "0").split(".").map(Number);
  const b = String(right || "0").split(".").map(Number);
  for (let i = 0; i < Math.max(a.length, b.length); i += 1) {
    const difference = (a[i] || 0) - (b[i] || 0);
    if (difference !== 0) return difference;
  }
  return 0;
}

export default function MobileUpdates() {
  const [release, setRelease] = useState(null);
  useEffect(() => {
    let active = true;
    async function check() {
      if (!Capacitor.isNativePlatform()) return;
      try {
        const [appInfo, response] = await Promise.all([
          App.getInfo(),
          fetch(`${process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000"}/api/v1/app/release`, { cache: "no-store" })
        ]);
        if (!response.ok) return;
        const latest = await response.json();
        if (active && compareVersions(latest.version, appInfo.version) > 0) {
          const platform = Capacitor.getPlatform();
          setRelease({
            version: latest.version,
            required: compareVersions(appInfo.version, latest.minimumSupportedVersion) < 0,
            url: platform === "ios" ? latest.iosStoreUrl : latest.androidStoreUrl,
            notes: latest.releaseNotesUrl
          });
        }
      } catch (error) {
        console.warn("Mobile update check unavailable", error);
      }
    }
    check();
    return () => { active = false; };
  }, []);
  if (!release) return null;
  return <aside className="platform-update" role="status">
    <span>Sports Predictor AI {release.version} is available{release.required ? " and required" : ""}.</span>
    {release.url ? <a href={release.url} target="_blank" rel="noreferrer">Update in app store</a> : <span>Store update link will appear when the app is published.</span>}
    {release.notes && <a href={release.notes}>Release notes</a>}
  </aside>;
}
