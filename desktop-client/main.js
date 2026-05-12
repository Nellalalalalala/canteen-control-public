const { app, BrowserWindow, Menu, shell } = require("electron");
const path = require("path");
const isMac = process.platform === "darwin";
const isWindows = process.platform === "win32";

function resolveShellPath() {
  if (app.isPackaged) {
    return path.join(process.resourcesPath, "native-shell", "index.html");
  }
  return path.join(__dirname, "..", "native-shell", "index.html");
}

function createWindow() {
  const window = new BrowserWindow({
    width: 1520,
    height: 980,
    minWidth: 960,
    minHeight: 680,
    backgroundColor: "#eff1f5",
    autoHideMenuBar: isWindows,
    titleBarStyle: isMac ? "hiddenInset" : "default",
    webPreferences: {
      contextIsolation: true,
      sandbox: true
    }
  });

  window.loadFile(resolveShellPath());
  window.webContents.setWindowOpenHandler(({ url }) => {
    shell.openExternal(url).catch(() => {});
    return { action: "deny" };
  });
  window.webContents.on("will-navigate", (event, url) => {
    if (url.startsWith("file://")) {
      return;
    }
    event.preventDefault();
    shell.openExternal(url).catch(() => {});
  });

  const menu = Menu.buildFromTemplate([
    {
      label: "Anwendung",
      submenu: [
        {
          label: "Neu laden",
          click: () => window.webContents.reload()
        },
        {
          label: "Entwicklertools oeffnen",
          click: () => window.webContents.openDevTools({ mode: "detach" })
        },
        { type: "separator" },
        {
          label: "Beenden",
          role: "quit"
        }
      ]
    },
    {
      label: "Hilfe",
      submenu: [
        {
          label: "Projektordner",
          click: async () => {
            await shell.openPath(path.join(__dirname, ".."));
          }
        }
      ]
    }
  ]);
  Menu.setApplicationMenu(menu);

  if (isWindows) {
    window.setMenuBarVisibility(false);
  }
}

app.whenReady().then(() => {
  createWindow();

  app.on("activate", () => {
    if (BrowserWindow.getAllWindows().length === 0) {
      createWindow();
    }
  });
});

app.on("window-all-closed", () => {
  if (!isMac) {
    app.quit();
  }
});
