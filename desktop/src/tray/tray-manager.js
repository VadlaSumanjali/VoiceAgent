const { Menu, Tray, nativeImage } = require("electron");
const fs = require("fs");

class TrayManager {
  constructor({
    iconPath,
    getAssistantState,
    onOpenAssistant,
    onStartListening,
    onPauseListening,
    onOpenSettings,
    onExitApp,
  }) {
    this.iconPath = iconPath;
    this.getAssistantState = getAssistantState;
    this.onOpenAssistant = onOpenAssistant;
    this.onStartListening = onStartListening;
    this.onPauseListening = onPauseListening;
    this.onOpenSettings = onOpenSettings;
    this.onExitApp = onExitApp;
    this.tray = null;
  }

  init() {
    let icon = nativeImage.createEmpty();
    if (this.iconPath && fs.existsSync(this.iconPath)) {
      icon = nativeImage.createFromPath(this.iconPath).resize({
        width: 32,
        height: 32,
      });
    }

    this.tray = new Tray(icon);
    this.tray.setToolTip("Voxa");
    this.tray.on("click", () => {
      if (typeof this.onOpenAssistant === "function") {
        this.onOpenAssistant();
      }
    });
    this.tray.on("double-click", () => {
      if (typeof this.onOpenAssistant === "function") {
        this.onOpenAssistant();
      }
    });

    this.refreshMenu();
    return true;
  }

  refreshMenu() {
    if (!this.tray) return;
    const state = this.getAssistantState();

    const template = [
      {
        label: "Open Voxa",
        click: () => this.onOpenAssistant?.(),
      },
      { type: "separator" },
      {
        label: "Start Listening",
        type: "radio",
        checked: state === "listening",
        click: () => this.onStartListening?.(),
      },
      {
        label: "Pause Listening",
        type: "radio",
        checked: state === "paused",
        click: () => this.onPauseListening?.(),
      },
      { type: "separator" },
      {
        label: "Settings",
        click: () => this.onOpenSettings?.(),
      },
      { type: "separator" },
      {
        label: "Exit Application",
        click: () => this.onExitApp?.(),
      },
    ];

    const menu = Menu.buildFromTemplate(template);
    this.tray.setContextMenu(menu);
    this.tray.setToolTip(`Voxa (${state})`);
  }

  destroy() {
    if (this.tray) {
      this.tray.destroy();
      this.tray = null;
    }
  }
}

module.exports = { TrayManager };
