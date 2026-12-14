const { app, BrowserWindow, Tray, Menu, nativeImage, ipcMain, shell } = require("electron");
const path = require("path");

let mainWindow;
let tray;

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
  mainWindow.loadURL(process.env.HP_WEB_URL || "http://127.0.0.1:3000");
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
  tray.setToolTip("HP - Your Personal AI Companion");
  tray.setContextMenu(Menu.buildFromTemplate([
    { label: "Open HP", click: () => mainWindow?.show() },
    { label: "Quit HP", click: () => { app.isQuitting = true; app.quit(); } },
  ]));
  tray.on("click", () => mainWindow?.show());
}

app.whenReady().then(() => {
  createWindow();
  createTray();
});

app.on("activate", () => mainWindow?.show());

ipcMain.on("hp-window-minimize", () => mainWindow?.minimize());
ipcMain.on("hp-window-maximize", () => {
  if (mainWindow?.isMaximized()) mainWindow.unmaximize();
  else mainWindow?.maximize();
});
ipcMain.on("hp-window-close", () => mainWindow?.hide());
ipcMain.on("hp-open-external", (_event, url) => shell.openExternal(url));
