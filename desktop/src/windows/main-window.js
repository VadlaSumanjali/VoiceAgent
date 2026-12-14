const { BrowserWindow, shell } = require("electron");
const fs = require("fs");
const path = require("path");

function createMainWindow({ isDev, iconPath, isQuittingRef, onReadyToShow }) {
  const win = new BrowserWindow({
    width: 1240,
    height: 800,
    minWidth: 860,
    minHeight: 580,
    show: false,
    frame: false,
    titleBarStyle: "hidden",
    title: "Voxa",
    icon: fs.existsSync(iconPath) ? iconPath : undefined,
    backgroundColor: "#F8F9FC",
    autoHideMenuBar: true,
    webPreferences: {
      preload: path.resolve(__dirname, "../../preload.js"),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
      devTools: isDev,
    },
  });

  win.once("ready-to-show", () => {
    win.show();
    if (typeof onReadyToShow === "function") {
      onReadyToShow(win);
    }
  });

  win.on("maximize", () => {
    if (!win.isDestroyed()) {
      win.webContents.send("window:maximized-changed", true);
    }
  });

  win.on("unmaximize", () => {
    if (!win.isDestroyed()) {
      win.webContents.send("window:maximized-changed", false);
    }
  });

  // Hide to system tray instead of terminating the app when closed by the user.
  win.on("close", (event) => {
    if (!isQuittingRef.current) {
      event.preventDefault();
      win.hide();
    }
  });

  // Block untrusted popups or external in-window navigations.
  win.webContents.setWindowOpenHandler(({ url }) => {
    if (url.startsWith("https://")) {
      shell.openExternal(url);
    }
    return { action: "deny" };
  });

  win.webContents.on("will-navigate", (event, targetUrl) => {
    const isAllowedDev =
      isDev && targetUrl.startsWith("http://127.0.0.1:5173");
    const isAllowedProd =
      !isDev && targetUrl.startsWith("app://voxa");
    if (!isAllowedDev && !isAllowedProd) {
      event.preventDefault();
    }
  });

  if (isDev) {
    win.loadURL("http://127.0.0.1:5173");
  } else {
    win.loadURL("app://voxa/index.html");
  }

  return win;
}

module.exports = { createMainWindow };
