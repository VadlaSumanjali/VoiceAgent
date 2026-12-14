class MicrophoneService {
  constructor() {
    this.muted = false;
    this.permissionStatus = "unknown";
    this.deviceAvailable = true;
    this.lastError = null;
  }

  getStatus() {
    return {
      muted: this.muted,
      permissionStatus: this.permissionStatus,
      deviceAvailable: this.deviceAvailable,
      lastError: this.lastError,
    };
  }

  setMuted(muted) {
    this.muted = Boolean(muted);
    return this.getStatus();
  }

  updateHardwareStatus({ permissionStatus, deviceAvailable, error }) {
    if (permissionStatus) this.permissionStatus = permissionStatus;
    if (typeof deviceAvailable === "boolean") {
      this.deviceAvailable = deviceAvailable;
    }
    this.lastError = error || null;
    return this.getStatus();
  }
}

module.exports = { MicrophoneService };
