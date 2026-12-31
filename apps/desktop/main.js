const { app, BrowserWindow, Tray, Menu, nativeImage, ipcMain, shell, dialog } = require("electron");
const path = require("path");
const {
  ensureBackend,
  initializeBackend,
  stopBackend,
} = require("./backend-process");
const {
  ensureLocalAgent,
  getLocalAgentToken,
  initializeLocalAgent,
  stopLocalAgent,
} = require("./local-agent-process");

const MAX_FRONTEND_RELOAD_ATTEMPTS = 3;
const FRONTEND_RELOAD_DELAY_MS = 1500;

let mainWindow;
let tray;
let backendStatus = "starting";
let localAgentStatus = "starting";
let backendMonitor;
let frontendUrl;
let frontendReloadTimer;
let frontendReloadAttempts = 0;
let frontendReloadReason = "";
let frontendFailureDialogShown = false;
let frontendRecoveryExhausted = false;

function setBackendStatus(status) {
  backendStatus = status;
  if (tray && !tray.isDestroyed()) {
    tray.setContextMenu(buildTrayMenu());
    tray.setToolTip(`HP - API ${status}; agent ${localAgentStatus}`);
  }
}

function setLocalAgentStatus(status) {
  localAgentStatus = status;
  if (tray && !tray.isDestroyed()) {
    tray.setContextMenu(buildTrayMenu());
    tray.setToolTip(`HP - API ${backendStatus}; agent ${localAgentStatus}`);
  }
}

function buildTrayMenu() {
  return Menu.buildFromTemplate([
    { label: "Open HP", click: () => mainWindow?.show() },
    { label: `Local API: ${backendStatus}`, enabled: false },
    { label: `Local agent: ${localAgentStatus}`, enabled: false },
    {
      label: "Retry local API",
      click: () => ensureBackend().catch((error) => {
        console.error("Could not restart HP local API:", error);
        dialog.showErrorBox("HP local API is still offline", error.message);
      }),
    },
    { type: "separator" },
    { label: "Quit HP", click: () => { app.isQuitting = true; app.quit(); } },
  ]);
}

function safeFrontendLocation(value) {
  try {
    const url = new URL(value);
    return `${url.origin}${url.pathname}`;
  } catch {
    return "[invalid URL]";
  }
}

function isFrontendLocation(value) {
  try {
    return new URL(value).origin === new URL(frontendUrl).origin;
  } catch {
    return false;
  }
}

function frontendErrorCode(error) {
  const message = String(error?.message ?? error);
  return message.match(/ERR_[A-Z0-9_]+/)?.[0] ?? "unknown";
}

function clearFrontendReload() {
  if (frontendReloadTimer) {
    clearTimeout(frontendReloadTimer);
    frontendReloadTimer = undefined;
    frontendReloadReason = "";
  }
}

function showFrontendFailureDialog() {
  if (frontendFailureDialogShown || !mainWindow || mainWindow.isDestroyed()) return;
  frontendFailureDialogShown = true;
  dialog.showErrorBox(
    "HP web application is unavailable",
    "HP could not load or restore its web interface. Start the web app with `npm run dev:web`, or configure HP_WEB_URL to a reachable frontend, then retry HP.",
  );
}

function scheduleFrontendReload(reason, failedUrl = frontendUrl) {
  if (!mainWindow || mainWindow.isDestroyed()) return;
  if (frontendReloadTimer) return;
  if (frontendRecoveryExhausted) return;
  if (frontendReloadAttempts >= MAX_FRONTEND_RELOAD_ATTEMPTS) {
    frontendRecoveryExhausted = true;
    console.error("[HP frontend] Reload attempts exhausted.");
    showFrontendFailureDialog();
    return;
  }

  const targetUrl = isFrontendLocation(failedUrl) ? failedUrl : frontendUrl;
  frontendReloadAttempts += 1;
  frontendReloadReason = reason;
  console.error(
    `[HP frontend] Scheduling recovery ${frontendReloadAttempts}/${MAX_FRONTEND_RELOAD_ATTEMPTS} after ${reason} at ${safeFrontendLocation(targetUrl)}.`,
  );

  frontendReloadTimer = setTimeout(() => {
    frontendReloadTimer = undefined;
    frontendReloadReason = "";
    if (!mainWindow || mainWindow.isDestroyed() || mainWindow.webContents.isDestroyed()) return;
    mainWindow.webContents.loadURL(targetUrl).catch((error) => {
      console.error(`[HP frontend] Recovery navigation failed (${frontendErrorCode(error)}).`);
    });
  }, FRONTEND_RELOAD_DELAY_MS);
}

function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1440,
    height: 900,
    minWidth: 980,
    minHeight: 700,
    frame: false,
    titleBarStyle: "hidden",
    backgroundColor: "#080d20",
    webPreferences: {
      preload: path.join(__dirname, "preload.js"),
      contextIsolation: true,
      nodeIntegration: false,
    },
  });
  frontendUrl = process.env.HP_WEB_URL || "http://localhost:3000";
  const webContents = mainWindow.webContents;
  webContents.on("console-message", (_event, details) => {
    if (details.level !== "error") return;
    const safeMessage = String(details.message)
      .replace(/(bearer\s+)[\w+/.=-]+/gi, "$1[redacted]")
      .replace(/((?:access_token|refresh_token|id_token|client_secret|password|authorization|code)\s*[=:]\s*)[^\s&]+/gi, "$1[redacted]")
      .slice(0, 500);
    console.error(
      `[HP renderer] ${safeMessage} (${safeFrontendLocation(details.sourceId)}:${details.lineNumber}).`,
    );
  });
  webContents.on("did-fail-load", (_event, errorCode, errorDescription, failedUrl, isMainFrame) => {
    if (!isMainFrame || errorCode === -3) return;
    console.error(
      `[HP frontend] Main-frame load failed (${errorCode}: ${errorDescription}) at ${safeFrontendLocation(failedUrl)}.`,
    );
    if (isFrontendLocation(failedUrl)) {
      scheduleFrontendReload("main-frame load failed", failedUrl);
    }
  });
  webContents.on("did-navigate", (_event, navigatedUrl, responseCode) => {
    if (!isFrontendLocation(navigatedUrl) || responseCode < 200 || responseCode >= 400) return;
    clearFrontendReload();
    frontendReloadAttempts = 0;
    frontendRecoveryExhausted = false;
    frontendFailureDialogShown = false;
  });
  webContents.on("render-process-gone", (_event, details) => {
    console.error(
      `[HP renderer] Process exited (${details.reason}, code ${details.exitCode}).`,
    );
    const currentUrl = webContents.getURL();
    if (isFrontendLocation(currentUrl)) {
      scheduleFrontendReload("renderer process exited", currentUrl);
    }
  });
  webContents.on("unresponsive", () => {
    console.error("[HP renderer] Web contents became unresponsive.");
    const currentUrl = webContents.getURL();
    if (isFrontendLocation(currentUrl)) {
      scheduleFrontendReload("renderer became unresponsive", currentUrl);
    }
  });
  webContents.on("responsive", () => {
    console.error("[HP renderer] Web contents became responsive.");
    if (frontendReloadReason === "renderer became unresponsive") {
      clearFrontendReload();
      frontendReloadAttempts = Math.max(0, frontendReloadAttempts - 1);
    }
  });
  webContents.loadURL(frontendUrl).catch((error) => {
    console.error(`[HP frontend] Initial navigation failed (${frontendErrorCode(error)}).`);
  });
  mainWindow.on("close", (event) => {
    if (!app.isQuitting) {
      event.preventDefault();
      mainWindow.hide();
    }
  });
}

function createTray() {
  const icon = nativeImage.createEmpty();
  tray = new Tray(icon);
  tray.setToolTip(`HP - API ${backendStatus}`);
  tray.setContextMenu(buildTrayMenu());
  tray.on("click", () => mainWindow?.show());
}

app.whenReady().then(async () => {
  initializeLocalAgent({ userDataPath: app.getPath("userData"), onStatus: setLocalAgentStatus });
  createTray();
  const startupErrors = [];
  try {
    await ensureLocalAgent();
  } catch (error) {
    startupErrors.push(`Local agent: ${error.message}`);
    console.error("HP local agent failed to start:", error);
  }
  initializeBackend({
    userDataPath: app.getPath("userData"),
    onStatus: setBackendStatus,
    agentToken: getLocalAgentToken(),
  });
  try {
    await ensureBackend();
  } catch (error) {
    startupErrors.push(`Local API: ${error.message}`);
    console.error("HP local API failed to start:", error);
  }
  createWindow();
  if (startupErrors.length) {
    dialog.showErrorBox(
      "Some HP services are offline",
      `${startupErrors.join("\n")}\n\nThe desktop app will keep retrying. Check ${app.getPath("userData")} for backend.log and local-agent.log.`,
    );
  }
  backendMonitor = setInterval(() => {
    Promise.all([ensureLocalAgent(), ensureBackend()]).catch((error) => {
      console.error("HP local API retry failed:", error.message);
    });
  }, 10000);
});

app.on("activate", () => mainWindow?.show());
app.on("before-quit", () => {
  app.isQuitting = true;
  clearInterval(backendMonitor);
  clearFrontendReload();
  stopLocalAgent();
  stopBackend();
});

ipcMain.on("hp-window-minimize", () => mainWindow?.minimize());
ipcMain.on("hp-window-maximize", () => {
  if (mainWindow?.isMaximized()) mainWindow.unmaximize();
  else mainWindow?.maximize();
});
ipcMain.on("hp-window-close", () => mainWindow?.hide());
ipcMain.on("hp-open-external", (_event, url) => shell.openExternal(url));
