const { app, safeStorage } = require("electron");
const fs = require("fs");
const path = require("path");

class CredentialVault {
  constructor(filePath = null) {
    this.filePath =
      filePath || path.join(app.getPath("userData"), "secure-vault.json");
  }

  isEncryptionAvailable() {
    return safeStorage.isEncryptionAvailable();
  }

  _readStore() {
    if (!fs.existsSync(this.filePath)) return {};
    try {
      return JSON.parse(fs.readFileSync(this.filePath, "utf8"));
    } catch {
      return {};
    }
  }

  _writeStore(obj) {
    fs.mkdirSync(path.dirname(this.filePath), { recursive: true });
    fs.writeFileSync(this.filePath, JSON.stringify(obj, null, 2), "utf8");
  }

  setSecret(key, value) {
    if (!this.isEncryptionAvailable()) {
      throw new Error("OS credential encryption (DPAPI) is unavailable.");
    }
    const store = this._readStore();
    const encrypted = safeStorage.encryptString(String(value));
    store[key] = encrypted.toString("base64");
    this._writeStore(store);
  }

  getSecret(key) {
    if (!this.isEncryptionAvailable()) return null;
    const store = this._readStore();
    const b64 = store[key];
    if (!b64) return null;
    return safeStorage.decryptString(Buffer.from(b64, "base64"));
  }

  deleteSecret(key) {
    const store = this._readStore();
    if (key in store) {
      delete store[key];
      this._writeStore(store);
    }
  }
}

module.exports = { CredentialVault };
