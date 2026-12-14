const { globalShortcut } = require("electron");

class ShortcutManager {
  constructor({ defaultAccelerator = "CommandOrControl+Space", onTrigger }) {
    this.accelerator = defaultAccelerator;
    this.registered = false;
    this.lastTriggeredAt = null;
    this.error = null;
    this.onTrigger = onTrigger;
  }

  getStatus() {
    return {
      accelerator: this.accelerator,
      registered: this.registered,
      lastTriggeredAt: this.lastTriggeredAt,
      error: this.error,
    };
  }

  register(accelerator = this.accelerator) {
    if (!accelerator || typeof accelerator !== "string") {
      return {
        accelerator: this.accelerator,
        registered: false,
        error: "Invalid shortcut accelerator.",
      };
    }

    globalShortcut.unregisterAll();
    this.registered = false;
    this.error = null;

    try {
      const ok = globalShortcut.register(accelerator, () => {
        this.lastTriggeredAt = new Date().toISOString();
        if (typeof this.onTrigger === "function") {
          this.onTrigger({
            accelerator,
            triggeredAt: this.lastTriggeredAt,
          });
        }
      });

      this.accelerator = accelerator;
      this.registered = Boolean(ok);
      if (!ok) {
        this.error = `Shortcut ${accelerator} could not be registered (may be in use by another app).`;
      }
    } catch (err) {
      this.registered = false;
      this.error = err.message || "Failed to register global shortcut.";
    }

    return this.getStatus();
  }

  unregisterAll() {
    globalShortcut.unregisterAll();
    this.registered = false;
  }
}

module.exports = { ShortcutManager };
