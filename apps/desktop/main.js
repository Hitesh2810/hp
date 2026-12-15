const { app, BrowserWindow, Tray, Menu, nativeImage, ipcMain, shell, dialog } = require("electron");
const path = require("path");
const {
  ensureBackend,
  initializeBackend,
  stopBackend,
} = require("./backend-process");

let mainWindow;
let tray;
let backendStatus = "starting";
let backendMonitor;
let windowHasLoaded = false;

function setBackendStatus(status) {
  const becameOnline = backendStatus !== "online" && status === "online";
  backendStatus = status;
  if (tray && !tray.isDestroyed()) {
    tray.setContextMenu(buildTrayMenu());
    tray.setToolTip(`HP - API ${status}`);
  }
  if (becameOnline && windowHasLoaded && mainWindow && !mainWindow.isDestroyed()) {
    mainWindow.webContents.reload();
  }
}

function buildTrayMenu() {
  return Menu.buildFromTemplate([
    { label: "Open HP", click: () => mainWindow?.show() },
    { label: `Local API: ${backendStatus}`, enabled: false },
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
  mainWindow.loadURL(process.env.HP_WEB_URL || "http://127.0.0.1:3000")
    .catch((error) => {
      console.error("Could not load the HP web application:", error);
      dialog.showErrorBox(
        "HP web application is unavailable",
        "The local API has its own startup process, but the web interface is not running. Start the web app with `npm run dev:web`, or set HP_WEB_URL to a running HP web application.",
      );
    });
  mainWindow.webContents.once("did-finish-load", () => {
    windowHasLoaded = true;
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
  initializeBackend({
    userDataPath: app.getPath("userData"),
    onStatus: setBackendStatus,
  });
  createTray();
  let startupError;
  try {
    await ensureBackend();
  } catch (error) {
    startupError = error;
    console.error("HP local API failed to start:", error);
  }
  createWindow();
  if (startupError) {
    dialog.showErrorBox(
      "HP local API is offline",
      `${startupError.message}\n\nThe desktop app will keep retrying. Check ${path.join(app.getPath("userData"), "backend.log")} for startup details.`,
    );
  }
  backendMonitor = setInterval(() => {
    ensureBackend().catch((error) => {
      console.error("HP local API retry failed:", error.message);
    });
  }, 10000);
});

app.on("activate", () => mainWindow?.show());
app.on("before-quit", () => {
  app.isQuitting = true;
  clearInterval(backendMonitor);
  stopBackend();
});

ipcMain.on("hp-window-minimize", () => mainWindow?.minimize());
ipcMain.on("hp-window-maximize", () => {
  if (mainWindow?.isMaximized()) mainWindow.unmaximize();
  else mainWindow?.maximize();
});
ipcMain.on("hp-window-close", () => mainWindow?.hide());
ipcMain.on("hp-open-external", (_event, url) => shell.openExternal(url));
