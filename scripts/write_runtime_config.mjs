#!/usr/bin/env node

import { writeFileSync } from "node:fs";
import path from "node:path";
import process from "node:process";

function normalizeConnection(defaultServerUrl, defaultInviteUrl, defaultAccessKey) {
  const trimmedServerUrl = defaultServerUrl.trim();
  const trimmedInviteUrl = defaultInviteUrl.trim();
  const trimmedAccessKey = defaultAccessKey.trim();

  if (!trimmedInviteUrl) {
    return {
      defaultServerUrl: trimmedServerUrl,
      defaultAccessKey: trimmedAccessKey,
    };
  }

  try {
    const url = new URL(trimmedInviteUrl);
    const inviteAccessKey = url.searchParams.get("access_key") || "";
    url.searchParams.delete("access_key");
    return {
      defaultServerUrl: (trimmedServerUrl || url.toString()).trim(),
      defaultAccessKey: (trimmedAccessKey || inviteAccessKey).trim(),
    };
  } catch {
    return {
      defaultServerUrl: trimmedServerUrl,
      defaultAccessKey: trimmedAccessKey,
    };
  }
}

function parseConnection(value, fallbackAccessKey = "") {
  const trimmed = value.trim();
  if (!trimmed) {
    return { serverUrl: "", accessKey: fallbackAccessKey.trim() };
  }

  const withProtocol =
    trimmed.startsWith("http://") || trimmed.startsWith("https://") ? trimmed : `https://${trimmed}`;

  try {
    const url = new URL(withProtocol);
    const accessKey = (url.searchParams.get("access_key") || fallbackAccessKey || "").trim();
    url.searchParams.delete("access_key");
    url.pathname = url.pathname.replace(/\/+$/, "") || "/";
    return {
      serverUrl: url.toString(),
      accessKey,
    };
  } catch {
    return { serverUrl: "", accessKey: fallbackAccessKey.trim() };
  }
}

function normalizeFallbackServerUrls(value, defaultAccessKey) {
  return value
    .split(/[\n,;]+/)
    .map((item) => parseConnection(item, defaultAccessKey).serverUrl)
    .filter(Boolean);
}

const inputServerUrl = (process.env.CANTEEN_DEFAULT_SERVER_URL || "").trim();
const inputInviteUrl = (process.env.CANTEEN_DEFAULT_INVITE_URL || "").trim();
const inputAccessKey = (process.env.CANTEEN_DEFAULT_ACCESS_KEY || "").trim();
const { defaultServerUrl, defaultAccessKey } = normalizeConnection(
  inputServerUrl,
  inputInviteUrl,
  inputAccessKey,
);
const fallbackServerUrls = normalizeFallbackServerUrls(
  (
    process.env.CANTEEN_FALLBACK_SERVER_URLS ||
    process.env.CANTEEN_DEFAULT_FALLBACK_SERVER_URL ||
    process.env.CANTEEN_DEFAULT_CLOUDFLARE_TUNNEL_URL ||
    ""
  ).trim(),
  defaultAccessKey,
);
const configuredServerLabel =
  (process.env.CANTEEN_CONFIGURED_SERVER_LABEL || "Buero-Server (Funnel)").trim();
const probeTimeoutMs = Math.max(Number(process.env.CANTEEN_SERVER_PROBE_TIMEOUT_MS || "") || 3500, 800);
const frameLoadTimeoutMs = Math.max(Number(process.env.CANTEEN_FRAME_LOAD_TIMEOUT_MS || "") || 6000, 3000);
const appVersion = (process.env.CANTEEN_APP_VERSION || "0.2.0").trim();
const appChannel = (process.env.CANTEEN_APP_CHANNEL || "stable").trim();
const updateManifestPath = (process.env.CANTEEN_UPDATE_MANIFEST_PATH || "/api/app-updates").trim();
const autoCheckUpdates = (process.env.CANTEEN_AUTO_CHECK_UPDATES || "true").trim() !== "false";

const config = {
  defaultServerUrl,
  defaultAccessKey,
  fallbackServerUrls,
  probeTimeoutMs,
  frameLoadTimeoutMs,
  configuredServerLabel,
  appVersion,
  appChannel,
  updateManifestPath,
  autoCheckUpdates,
};

const outputPath = path.resolve(process.cwd(), "native-shell", "runtime-config.js");
const contents = `window.CANTEEN_CONTROL_CONFIG = ${JSON.stringify(config, null, 2)};\n`;

writeFileSync(outputPath, contents);
console.log(`Wrote ${outputPath}`);
