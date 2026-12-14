const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("hpDesktop", {
  minimize: () => ipcRenderer.send("hp-window-minimize"),
  maximize: () => ipcRenderer.send("hp-window-maximize"),
  close: () => ipcRenderer.send("hp-window-close"),
  openExternal: (url) => ipcRenderer.send("hp-open-external", url),
});
