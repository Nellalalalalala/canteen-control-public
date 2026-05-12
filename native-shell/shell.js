const storageKey = "canteen-control-server-connection";
const shellConfig = window.CANTEEN_CONTROL_CONFIG || {};
const ACCESS_QUERY_PARAM = "access_key";
const localhostHosts = new Set(["127.0.0.1", "localhost", "[::1]"]);
const configuredConnection = readConfiguredConnection(shellConfig);
const configuredServerUrl = configuredConnection.serverUrl;
const configuredAccessKey = configuredConnection.accessKey;
const configuredFallbackConnections = readConfiguredFallbackConnections(shellConfig);
const configuredServerLabel = (shellConfig.configuredServerLabel || "Buero-Server (Funnel)").trim();
const configuredConnections = listConfiguredConnections();
const probeTimeoutMs = Math.max(Number(shellConfig.probeTimeoutMs) || 3500, 800);
const frameLoadTimeoutMs = Math.max(Number(shellConfig.frameLoadTimeoutMs) || 6000, 3000);
const immersiveShell = configuredConnections.length > 0;
const downloadMessageType = "canteen-control-download";
const currentAppVersion = String(shellConfig.appVersion || "0.0.0").trim() || "0.0.0";
const appChannel = String(shellConfig.appChannel || "stable").trim() || "stable";
const updateManifestPath = shellConfig.updateManifestPath || "/api/app-updates";
const autoCheckUpdates = shellConfig.autoCheckUpdates !== false;
const updateDismissStorageKey = "canteen-control-dismissed-updates";

const elements = {
  shellContextLabel: document.getElementById("shell-context-label"),
  serverUrl: document.getElementById("server-url"),
  connectButton: document.getElementById("connect-button"),
  officeButton: document.getElementById("office-button"),
  localButton: document.getElementById("local-button"),
  localTipCard: document.getElementById("local-tip-card"),
  reloadButton: document.getElementById("reload-button"),
  disconnectButton: document.getElementById("disconnect-button"),
  status: document.getElementById("status"),
  activeServerLabel: document.getElementById("active-server-label"),
  officeServerHint: document.getElementById("office-server-hint"),
  emptyState: document.getElementById("empty-state"),
  frame: document.getElementById("app-frame"),
  frameOverlay: document.getElementById("frame-overlay"),
  overlayEyebrow: document.getElementById("overlay-eyebrow"),
  overlayTitle: document.getElementById("overlay-title"),
  overlayMessage: document.getElementById("overlay-message"),
  overlayRetryButton: document.getElementById("overlay-retry-button"),
  updateBanner: document.getElementById("update-banner"),
  updateTitle: document.getElementById("update-title"),
  updateMessage: document.getElementById("update-message"),
  updateActionButton: document.getElementById("update-action-button"),
  updateDismissButton: document.getElementById("update-dismiss-button"),
};

let activeConnection = null;
let frameLoadTimeoutId = 0;
let configuredAttemptQueue = [];
let configuredAttemptIndex = -1;
const platformId = detectPlatform();
const updatePlatform = normalizeUpdatePlatform(platformId);
let pendingUpdateRelease = null;
let lastUpdateCheckToken = "";

function detectPlatform() {
  const capacitorPlatform = window.Capacitor?.getPlatform?.();
  if (capacitorPlatform) {
    return capacitorPlatform;
  }

  const userAgent = navigator.userAgent || "";
  if (/iPhone|iPad|iPod/i.test(userAgent)) {
    return "ios";
  }
  if (/Android/i.test(userAgent)) {
    return "android";
  }
  if (/Windows/i.test(userAgent)) {
    return "windows";
  }
  if (/Macintosh|Mac OS X/i.test(userAgent)) {
    return "mac";
  }
  return "web";
}

function normalizeUpdatePlatform(value) {
  if (value === "windows" || value === "android") {
    return value;
  }
  return "";
}

function applyPlatformUi() {
  const isMobileShell = platformId === "ios" || platformId === "android";
  const labels = {
    ios: "iPhone / iPad",
    android: "Android-Zugang",
    windows: "Windows-Zugang",
    mac: "Mac-Zugang",
    web: "Desktop-Zugang",
  };

  document.body.classList.add(`platform-${platformId}`);
  elements.shellContextLabel.textContent = labels[platformId] || "Desktop-Zugang";
  elements.serverUrl.placeholder = isMobileShell ? "https://server.example" : "http://127.0.0.1:8010";
  elements.localButton.hidden = isMobileShell;
  elements.localTipCard.hidden = isMobileShell;
}

function normalizeUrl(value) {
  const trimmed = value.trim();
  if (!trimmed) {
    return "";
  }
  const withProtocol =
    trimmed.startsWith("http://") || trimmed.startsWith("https://") ? trimmed : `http://${trimmed}`;

  try {
    const url = new URL(withProtocol);
    url.pathname = url.pathname.replace(/\/+$/, "") || "/";
    return url.toString();
  } catch {
    return "";
  }
}

function parseVersionParts(value) {
  return String(value)
    .split(/[^0-9]+/)
    .filter(Boolean)
    .map((part) => Number(part) || 0);
}

function compareVersions(left, right) {
  const leftParts = parseVersionParts(left);
  const rightParts = parseVersionParts(right);
  const length = Math.max(leftParts.length, rightParts.length);

  for (let index = 0; index < length; index += 1) {
    const leftValue = leftParts[index] || 0;
    const rightValue = rightParts[index] || 0;
    if (leftValue !== rightValue) {
      return leftValue > rightValue ? 1 : -1;
    }
  }

  return 0;
}

function parseConnection(value) {
  const normalizedValue = normalizeUrl(value);
  if (!normalizedValue) {
    return { serverUrl: "", accessKey: "" };
  }

  try {
    const url = new URL(normalizedValue);
    const accessKey = url.searchParams.get(ACCESS_QUERY_PARAM) || "";
    url.searchParams.delete(ACCESS_QUERY_PARAM);
    return {
      serverUrl: normalizeUrl(url.toString()),
      accessKey,
    };
  } catch {
    return { serverUrl: "", accessKey: "" };
  }
}

function readConfiguredConnection(config) {
  const configured = parseConnection(config.defaultInviteUrl || "");
  return {
    serverUrl: normalizeUrl(config.defaultServerUrl || configured.serverUrl || ""),
    accessKey: (config.defaultAccessKey || configured.accessKey || "").trim(),
  };
}

function readConfiguredFallbackConnections(config) {
  const rawFallbacks = [];
  if (Array.isArray(config.fallbackServerUrls)) {
    rawFallbacks.push(...config.fallbackServerUrls);
  }
  if (typeof config.defaultFallbackServerUrl === "string" && config.defaultFallbackServerUrl.trim()) {
    rawFallbacks.push(config.defaultFallbackServerUrl);
  }
  if (typeof config.defaultCloudflareTunnelUrl === "string" && config.defaultCloudflareTunnelUrl.trim()) {
    rawFallbacks.push(config.defaultCloudflareTunnelUrl);
  }

  return rawFallbacks
    .map((value) => normalizeConnection({ serverUrl: value, accessKey: configuredAccessKey }))
    .filter((connection) => connection.serverUrl);
}

function sameOrigin(left, right) {
  try {
    return new URL(left).origin === new URL(right).origin;
  } catch {
    return false;
  }
}

function listConfiguredConnections() {
  const uniqueConnections = [];
  const seenOrigins = new Set();
  const candidates = [{ serverUrl: configuredServerUrl, accessKey: configuredAccessKey }, ...configuredFallbackConnections];

  candidates.forEach((candidate) => {
    const connection = normalizeConnection(candidate, configuredAccessKey);
    if (!connection.serverUrl) {
      return;
    }
    const origin = new URL(connection.serverUrl).origin;
    if (seenOrigins.has(origin)) {
      return;
    }
    seenOrigins.add(origin);
    uniqueConnections.push(connection);
  });

  return uniqueConnections;
}

function shouldUseConfiguredAccessKey(serverUrl) {
  if (!configuredAccessKey) {
    return false;
  }
  try {
    const url = new URL(serverUrl);
    if (localhostHosts.has(url.hostname)) {
      return true;
    }
    if (!configuredServerUrl) {
      return true;
    }
    return url.origin === new URL(configuredServerUrl).origin;
  } catch {
    return false;
  }
}

function normalizeConnection(value, fallbackAccessKey = "") {
  const parsed = typeof value === "string" ? parseConnection(value) : value || {};
  const serverUrl = normalizeUrl(parsed.serverUrl || "");
  const accessKey = (parsed.accessKey || fallbackAccessKey || "").trim();

  if (!serverUrl) {
    return { serverUrl: "", accessKey: "" };
  }

  return {
    serverUrl,
    accessKey: accessKey || (shouldUseConfiguredAccessKey(serverUrl) ? configuredAccessKey : ""),
  };
}

function connectionTarget(connection) {
  if (!connection.serverUrl) {
    return "";
  }
  const url = new URL(connection.serverUrl);
  if (connection.accessKey) {
    url.searchParams.set(ACCESS_QUERY_PARAM, connection.accessKey);
  }
  return url.toString();
}

function serializeConnection(connection) {
  return JSON.stringify({
    serverUrl: connection.serverUrl,
    accessKey: connection.accessKey,
  });
}

function readStoredConnection() {
  const raw = localStorage.getItem(storageKey);
  if (!raw) {
    return null;
  }

  try {
    const parsed = JSON.parse(raw);
    if (parsed && typeof parsed === "object") {
      return normalizeConnection(parsed);
    }
  } catch {
    return normalizeConnection(raw);
  }

  return null;
}

function redactUrl(urlValue) {
  try {
    const url = new URL(urlValue);
    if (url.searchParams.has(ACCESS_QUERY_PARAM)) {
      url.searchParams.set(ACCESS_QUERY_PARAM, "••••");
    }
    return url.toString();
  } catch {
    return urlValue;
  }
}

function displayUrl(urlValue) {
  try {
    const url = new URL(urlValue);
    url.searchParams.delete(ACCESS_QUERY_PARAM);
    return url.toString();
  } catch {
    return urlValue;
  }
}

function attachAccessKey(urlValue, accessKey = "") {
  if (!urlValue || !accessKey) {
    return urlValue;
  }

  try {
    const url = new URL(urlValue);
    url.searchParams.set(ACCESS_QUERY_PARAM, accessKey);
    return url.toString();
  } catch {
    return urlValue;
  }
}

function buildServerEndpoint(connection, path, params = {}) {
  const url = new URL(path, connection.serverUrl);

  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== "") {
      url.searchParams.set(key, String(value));
    }
  });

  if (connection.accessKey) {
    url.searchParams.set(ACCESS_QUERY_PARAM, connection.accessKey);
  }

  return url.toString();
}

function readDismissedUpdates() {
  try {
    const raw = localStorage.getItem(updateDismissStorageKey);
    const parsed = raw ? JSON.parse(raw) : {};
    return parsed && typeof parsed === "object" ? parsed : {};
  } catch {
    return {};
  }
}

function writeDismissedUpdates(value) {
  localStorage.setItem(updateDismissStorageKey, JSON.stringify(value));
}

function dismissUpdate(platform, version) {
  const dismissed = readDismissedUpdates();
  dismissed[platform] = version;
  writeDismissedUpdates(dismissed);
}

function isUpdateDismissed(platform, version) {
  const dismissed = readDismissedUpdates();
  return dismissed[platform] === version;
}

function hideUpdateBanner() {
  pendingUpdateRelease = null;
  elements.updateBanner.hidden = true;
  elements.updateBanner.classList.remove("is-visible");
}

function showUpdateBanner(release) {
  if (!release?.version || !release?.url) {
    hideUpdateBanner();
    return;
  }

  pendingUpdateRelease = release;
  const platformLabel = release.platform === "android" ? "Android" : "Windows";
  const actionLabel = release.platform === "android" ? "APK installieren" : "EXE herunterladen";

  elements.updateTitle.textContent = `${platformLabel} ${release.version} verfuegbar`;
  elements.updateMessage.textContent =
    `Installiert: ${currentAppVersion}. Neu: ${release.version}. ${release.notes || "Die neue Version steht direkt auf dem Server bereit."}`;
  elements.updateActionButton.textContent = actionLabel;
  elements.updateBanner.hidden = false;
  elements.updateBanner.classList.add("is-visible");
}

function isConfiguredConnection(serverUrl) {
  return configuredConnections.some((connection) => sameOrigin(connection.serverUrl, serverUrl));
}

function setStatus(message, variant = "") {
  elements.status.textContent = message;
  elements.status.classList.remove("connected", "error");
  if (variant) {
    elements.status.classList.add(variant);
  }
}

function showFrameOverlay({ eyebrow = "Verbindung", title = "Verbinde...", message = "", isError = false } = {}) {
  elements.overlayEyebrow.textContent = eyebrow;
  elements.overlayTitle.textContent = title;
  elements.overlayMessage.textContent = message;
  elements.frameOverlay.classList.add("is-visible");
  elements.frameOverlay.classList.toggle("is-error", isError);
}

function hideFrameOverlay() {
  elements.frameOverlay.classList.remove("is-visible", "is-error");
}

function clearFrameLoadTimeout() {
  if (frameLoadTimeoutId) {
    window.clearTimeout(frameLoadTimeoutId);
    frameLoadTimeoutId = 0;
  }
}

function resetConfiguredAttemptQueue() {
  configuredAttemptQueue = [];
  configuredAttemptIndex = -1;
}

function startConfiguredAttemptQueue(preferredConnection = null) {
  const queue = [];

  if (preferredConnection?.serverUrl) {
    queue.push(normalizeConnection(preferredConnection, preferredConnection.accessKey));
  }

  configuredConnections.forEach((connection) => {
    if (!queue.some((item) => sameOrigin(item.serverUrl, connection.serverUrl))) {
      queue.push(connection);
    }
  });

  configuredAttemptQueue = queue;
  configuredAttemptIndex = -1;
}

function attemptNextConfiguredConnection() {
  if (!configuredAttemptQueue.length || configuredAttemptIndex + 1 >= configuredAttemptQueue.length) {
    return false;
  }

  configuredAttemptIndex += 1;
  const connection = configuredAttemptQueue[configuredAttemptIndex];
  const targetUrl = connectionTarget(connection);
  const usedFallback = configuredAttemptIndex > 0;

  connect(
    connection,
    connection.accessKey,
    usedFallback
      ? `Vorheriger Server nicht erreichbar, naechster wird versucht: ${redactUrl(targetUrl)}`
      : `Verbunden mit ${redactUrl(targetUrl)}`,
    { keepConfiguredAttempts: true },
  );

  return true;
}

function scheduleFrameLoadGuard(connection) {
  clearFrameLoadTimeout();
  const targetUrl = connectionTarget(connection);

  frameLoadTimeoutId = window.setTimeout(() => {
    if (elements.frame.src !== targetUrl) {
      return;
    }

    if (isConfiguredConnection(connection.serverUrl) && attemptNextConfiguredConnection()) {
      return;
    }

    showFrameOverlay({
      eyebrow: "Server nicht erreichbar",
      title: "Seite konnte nicht geladen werden",
      message: `Von ${displayUrl(connection.serverUrl)} kam keine nutzbare Antwort. Bitte erneut versuchen.`,
      isError: true,
    });
    setStatus(`Seite konnte nicht geladen werden: ${redactUrl(targetUrl)}`, "error");
  }, frameLoadTimeoutMs);
}

function resolveFrameUrl(urlValue) {
  if (!urlValue) {
    return "";
  }

  try {
    const baseUrl =
      elements.frame.src && elements.frame.src !== "about:blank"
        ? elements.frame.src
        : configuredServerUrl || window.location.href;
    return new URL(urlValue, baseUrl).toString();
  } catch {
    return "";
  }
}

async function openDownloadUrl(urlValue, filename = "") {
  const options =
    typeof filename === "string"
      ? { filename }
      : filename && typeof filename === "object"
        ? filename
        : {};
  const resolvedUrl = resolveFrameUrl(urlValue);
  if (!resolvedUrl) {
    setStatus("Download-Link ungueltig.", "error");
    return;
  }

  const securedUrl = attachAccessKey(
    resolvedUrl,
    activeConnection?.accessKey || configuredAccessKey,
  );

  if (elements.frame.src && elements.frame.src !== "about:blank" && !sameOrigin(securedUrl, elements.frame.src)) {
    setStatus("Download-Link gehoert nicht zum aktiven Server.", "error");
    return;
  }

  try {
    const nativeDownloadPlugin = window.Capacitor?.Plugins?.CanteenDownload;
    if (nativeDownloadPlugin?.download) {
      await nativeDownloadPlugin.download({
        url: securedUrl,
        filename: options.filename || "",
        mimeType: options.mimeType || "",
        description: options.description || "",
      });
      setStatus(`Download gestartet: ${redactUrl(securedUrl)}`, "connected");
      return;
    }

    const browserPlugin = window.Capacitor?.Plugins?.Browser;
    if (browserPlugin?.open) {
      await browserPlugin.open({ url: securedUrl });
    } else {
      const popup = window.open(securedUrl, "_blank", "noopener,noreferrer");
      if (!popup) {
        window.location.href = securedUrl;
      }
    }
    setStatus(`Download wird geoeffnet: ${redactUrl(securedUrl)}`, "connected");
  } catch (error) {
    console.error(error);
    setStatus("Download konnte nicht geoeffnet werden.", "error");
  }
}

function handleFrameMessage(event) {
  if (event.source !== elements.frame.contentWindow) {
    return;
  }

  const message = event.data;
  if (!message || typeof message !== "object" || message.type !== downloadMessageType) {
    return;
  }

  openDownloadUrl(message.url, { filename: message.filename || "" }).catch((error) => {
    console.error(error);
    setStatus("Download konnte nicht geoeffnet werden.", "error");
  });
}

function focusActiveFrame() {
  if (!elements.frame.classList.contains("is-active")) {
    return;
  }
  elements.frame.focus?.();
  try {
    elements.frame.contentWindow?.focus?.();
  } catch {
    // Cross-origin frames may reject direct focus calls in some environments.
  }
}

function activateFrame(connection) {
  activeConnection = connection;
  const targetUrl = connectionTarget(connection);
  showFrameOverlay({
    eyebrow: "Verbindung",
    title: "Oeffne Produktionsliste...",
    message: `Server: ${displayUrl(connection.serverUrl)}`,
  });
  elements.frame.src = targetUrl;
  elements.frame.classList.add("is-active");
  elements.emptyState.style.display = "none";
  elements.activeServerLabel.textContent = displayUrl(connection.serverUrl);
  scheduleFrameLoadGuard(connection);
  window.setTimeout(focusActiveFrame, 120);
}

function disconnectFrame() {
  clearFrameLoadTimeout();
  resetConfiguredAttemptQueue();
  hideUpdateBanner();
  hideFrameOverlay();
  activeConnection = null;
  elements.frame.src = "about:blank";
  elements.frame.classList.remove("is-active");
  elements.emptyState.style.display = "grid";
  elements.activeServerLabel.textContent = "Kein aktiver Server";
  setStatus("Verbindung getrennt.");
}

function connect(urlValue, fallbackAccessKey = "", statusMessage = "", options = {}) {
  const connection = normalizeConnection(urlValue, fallbackAccessKey);
  if (!connection.serverUrl) {
    setStatus("Bitte eine gueltige Serveradresse eingeben.", "error");
    return;
  }

  if (!options.keepConfiguredAttempts) {
    resetConfiguredAttemptQueue();
  }

  const targetUrl = connectionTarget(connection);
  localStorage.setItem(storageKey, serializeConnection(connection));
  elements.serverUrl.value = displayUrl(connection.serverUrl);
  activateFrame(connection);
  setStatus(statusMessage || `Verbunden mit ${redactUrl(targetUrl)}`, "connected");
}

async function probeConnection(connection) {
  if (!connection?.serverUrl) {
    return false;
  }

  const controller = new AbortController();
  const timeoutId = window.setTimeout(() => controller.abort(), probeTimeoutMs);

  try {
    const healthUrl = new URL("/health", connection.serverUrl);
    healthUrl.searchParams.set("_shell_probe", String(Date.now()));
    await fetch(healthUrl.toString(), {
      method: "GET",
      mode: "no-cors",
      cache: "no-store",
      redirect: "follow",
      signal: controller.signal,
    });
    return true;
  } catch {
    return false;
  } finally {
    window.clearTimeout(timeoutId);
  }
}

async function resolveConfiguredConnection() {
  if (!configuredConnections.length) {
    return null;
  }

  for (const connection of configuredConnections) {
    if (await probeConnection(connection)) {
      return { connection, reachable: true };
    }
  }

  return { connection: configuredConnections[0], reachable: false };
}

async function connectConfiguredServer() {
  if (!configuredConnections.length) {
    setStatus("Kein Buero-Server konfiguriert.", "error");
    return;
  }

  const hasFallback = configuredConnections.length > 1;
  showFrameOverlay({
    eyebrow: "Verbindung",
    title: "Pruefe Server...",
    message: hasFallback
      ? "Funnel und Cloudflare-Fallback werden geprueft."
      : "Der konfigurierte Server wird geprueft.",
  });
  setStatus(
    hasFallback ? "Pruefe Funnel und Cloudflare-Fallback..." : "Pruefe Buero-Server...",
  );

  const resolved = await resolveConfiguredConnection();
  if (!resolved?.connection) {
    setStatus("Kein Buero-Server konfiguriert.", "error");
    return;
  }

  startConfiguredAttemptQueue(resolved.connection);
  attemptNextConfiguredConnection();
}

function retryActiveConnection() {
  if (activeConnection?.serverUrl) {
    if (isConfiguredConnection(activeConnection.serverUrl)) {
      connectConfiguredServer().catch(() => {
        setStatus("Buero-Server konnte nicht geprueft werden.", "error");
      });
      return;
    }

    connect(activeConnection, activeConnection.accessKey);
    return;
  }

  if (configuredConnections.length) {
    connectConfiguredServer().catch(() => {
      setStatus("Buero-Server konnte nicht geprueft werden.", "error");
    });
  }
}

function updateConfiguredServerUi() {
  if (!configuredServerUrl) {
    elements.officeButton.disabled = true;
    elements.officeServerHint.textContent = "Noch nicht konfiguriert";
    return;
  }

  elements.officeButton.textContent = configuredServerLabel;
  elements.officeButton.disabled = false;
  elements.officeServerHint.textContent = displayUrl(configuredServerUrl);
}

async function restoreLastUrl() {
  const saved = readStoredConnection();
  if (!saved?.serverUrl || isConfiguredConnection(saved.serverUrl)) {
    if (configuredConnections.length) {
      await connectConfiguredServer();
    }
    return;
  }

  connect(saved, saved.accessKey, `Automatisch verbunden: ${redactUrl(connectionTarget(saved))}`);
}

async function checkForUpdates(connection) {
  if (!autoCheckUpdates || !updatePlatform || !connection?.serverUrl) {
    hideUpdateBanner();
    return;
  }

  const checkToken = `${updatePlatform}:${currentAppVersion}:${new URL(connection.serverUrl).origin}`;
  if (checkToken === lastUpdateCheckToken && pendingUpdateRelease) {
    return;
  }

  try {
    const manifestUrl = buildServerEndpoint(connection, updateManifestPath, {
      channel: appChannel,
      platform: updatePlatform,
      current_version: currentAppVersion,
      _update_check: Date.now(),
    });

    const response = await fetch(manifestUrl, {
      method: "GET",
      mode: "cors",
      cache: "no-store",
    });

    if (!response.ok) {
      throw new Error(`Update request failed: ${response.status}`);
    }

    const payload = await response.json();
    const release = payload?.releases?.[updatePlatform];
    lastUpdateCheckToken = checkToken;

    if (
      !release ||
      !release.version ||
      compareVersions(release.version, currentAppVersion) <= 0 ||
      isUpdateDismissed(updatePlatform, release.version)
    ) {
      hideUpdateBanner();
      return;
    }

    showUpdateBanner({
      ...release,
      platform: updatePlatform,
      url: release.absolute_url || release.url || "",
    });
  } catch (error) {
    console.error(error);
    hideUpdateBanner();
  }
}

elements.connectButton.addEventListener("click", () => {
  connect(elements.serverUrl.value);
});

elements.officeButton.addEventListener("click", () => {
  connectConfiguredServer().catch(() => {
    setStatus("Buero-Server konnte nicht geprueft werden.", "error");
  });
});

elements.localButton.addEventListener("click", () => {
  elements.serverUrl.value = "http://127.0.0.1:8010";
  connect(elements.serverUrl.value);
});

elements.reloadButton.addEventListener("click", () => {
  if (elements.frame.src && elements.frame.src !== "about:blank") {
    showFrameOverlay({
      eyebrow: "Verbindung",
      title: "Lade Seite neu...",
      message: `Server: ${displayUrl(activeConnection?.serverUrl || elements.frame.src)}`,
    });
    scheduleFrameLoadGuard(activeConnection || normalizeConnection(elements.frame.src));
    elements.frame.contentWindow?.location.reload();
  }
});

elements.disconnectButton.addEventListener("click", () => {
  localStorage.removeItem(storageKey);
  disconnectFrame();
});

elements.serverUrl.addEventListener("keydown", (event) => {
  if (event.key === "Enter") {
    connect(elements.serverUrl.value);
  }
});

window.addEventListener("message", handleFrameMessage);
elements.overlayRetryButton.addEventListener("click", retryActiveConnection);
elements.updateActionButton.addEventListener("click", () => {
  if (!pendingUpdateRelease?.url) {
    return;
  }

  const downloadOptions =
    pendingUpdateRelease.platform === "android"
      ? {
          filename: pendingUpdateRelease.filename || "",
          mimeType: pendingUpdateRelease.mime_type || "application/vnd.android.package-archive",
          description:
            pendingUpdateRelease.description || "Android-Aktualisierung wird heruntergeladen",
        }
      : {
          filename: pendingUpdateRelease.filename || "",
          mimeType: pendingUpdateRelease.mime_type || "application/octet-stream",
          description:
            pendingUpdateRelease.description || "Windows-Aktualisierung wird heruntergeladen",
        };

  openDownloadUrl(pendingUpdateRelease.url, downloadOptions).catch((error) => {
    console.error(error);
    setStatus("Aktualisierung konnte nicht gestartet werden.", "error");
  });
});
elements.updateDismissButton.addEventListener("click", () => {
  if (pendingUpdateRelease?.platform && pendingUpdateRelease?.version) {
    dismissUpdate(pendingUpdateRelease.platform, pendingUpdateRelease.version);
  }
  hideUpdateBanner();
});
elements.frame.addEventListener("load", () => {
  clearFrameLoadTimeout();
  if (elements.frame.src && elements.frame.src !== "about:blank") {
    resetConfiguredAttemptQueue();
    hideFrameOverlay();
    focusActiveFrame();
    if (activeConnection?.serverUrl) {
      checkForUpdates(activeConnection).catch((error) => {
        console.error(error);
      });
    }
  }
});
elements.frame.addEventListener("mouseenter", focusActiveFrame);
elements.frame.addEventListener("mousedown", focusActiveFrame);
elements.frame.addEventListener("error", () => {
  clearFrameLoadTimeout();
  if (activeConnection?.serverUrl && isConfiguredConnection(activeConnection.serverUrl) && attemptNextConfiguredConnection()) {
    return;
  }
  showFrameOverlay({
    eyebrow: "Server nicht erreichbar",
    title: "Seite konnte nicht geladen werden",
    message: `Die Seite von ${displayUrl(activeConnection?.serverUrl || "")} konnte nicht geoeffnet werden.`,
    isError: true,
  });
});

window.addEventListener("DOMContentLoaded", () => {
  document.body.classList.toggle("immersive-shell", immersiveShell);
  applyPlatformUi();
  updateConfiguredServerUi();
  hideUpdateBanner();
  restoreLastUrl().catch(() => {
    setStatus("Automatische Verbindung fehlgeschlagen.", "error");
  });
});
