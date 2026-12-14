const { spawn, execFile } = require("child_process");
const fs = require("fs");
const http = require("http");
const path = require("path");

class BackendManager {
  constructor({ host = "127.0.0.1", port = 8000, onStatusChange }) {
    this.host = host;
    this.port = port;
    this.onStatusChange = onStatusChange;
    this.process = null;
    this.isStopping = false;
    this.restartAttempts = 0;
    this.maxRestartAttempts = 3;
    this.state = {
      status: "stopped",
      managedByDesktop: false,
      pid: null,
      lastError: null,
    };
  }

  get healthUrl() {
    return `http://${this.host}:${this.port}/api/health`;
  }

  getStatus() {
    return { ...this.state };
  }

  _updateState(patch) {
    this.state = { ...this.state, ...patch };
    if (typeof this.onStatusChange === "function") {
      this.onStatusChange(this.getStatus());
    }
  }

  _resolveBackendDir() {
    const devPath = path.resolve(__dirname, "../../..", "backend");
    if (fs.existsSync(devPath)) {
      return devPath;
    }
    if (process.resourcesPath) {
      const packagedPath = path.join(process.resourcesPath, "backend");
      if (fs.existsSync(packagedPath)) {
        return packagedPath;
      }
    }
    return devPath;
  }

  _resolvePythonCommand(backendDir) {
    const winVenvPython = path.join(backendDir, ".venv", "Scripts", "python.exe");
    if (fs.existsSync(winVenvPython)) {
      return { command: winVenvPython, prefixArgs: [] };
    }
    const posixVenvPython = path.join(backendDir, ".venv", "bin", "python");
    if (fs.existsSync(posixVenvPython)) {
      return { command: posixVenvPython, prefixArgs: [] };
    }
    if (process.platform === "win32") {
      return { command: "py", prefixArgs: [] };
    }
    return { command: "python3", prefixArgs: [] };
  }

  checkHealthOnce(timeoutMs = 1500) {
    return new Promise((resolve) => {
      const req = http.get(this.healthUrl, { timeout: timeoutMs }, (res) => {
        res.resume();
        resolve(res.statusCode === 200);
      });
      req.on("timeout", () => {
        req.destroy();
        resolve(false);
      });
      req.on("error", () => resolve(false));
    });
  }

  async waitForReady(maxWaitMs = 20000, intervalMs = 400) {
    const deadline = Date.now() + maxWaitMs;
    while (Date.now() < deadline) {
      if (this.isStopping) return false;
      if (this.state.status === "error" && !this.process) {
        return false;
      }
      const ok = await this.checkHealthOnce(1500);
      if (ok) return true;
      await new Promise((r) => setTimeout(r, intervalMs));
    }
    return false;
  }

  _resolveLaunchSpec(backendDir) {
    if (process.resourcesPath) {
      const packagedExe = path.join(
        process.resourcesPath,
        "backend",
        "assistant-backend.exe"
      );
      if (fs.existsSync(packagedExe)) {
        return {
          command: packagedExe,
          args: [],
          cwd: path.dirname(packagedExe),
        };
      }
    }

    const { command, prefixArgs } = this._resolvePythonCommand(backendDir);
    return {
      command,
      args: [
        ...prefixArgs,
        "-m",
        "uvicorn",
        "app.main:app",
        "--host",
        this.host,
        "--port",
        String(this.port),
      ],
      cwd: backendDir,
    };
  }

  async start() {
    this.isStopping = false;

    // If a separate dev backend is already healthy, attach without spawning a duplicate.
    const alreadyRunning = await this.checkHealthOnce(1000);
    if (alreadyRunning) {
      this._updateState({
        status: "ready",
        managedByDesktop: false,
        pid: null,
        lastError: null,
      });
      return true;
    }

    const backendDir = this._resolveBackendDir();
    const { command, args, cwd } = this._resolveLaunchSpec(backendDir);
    if (!fs.existsSync(cwd)) {
      this._updateState({
        status: "error",
        managedByDesktop: false,
        pid: null,
        lastError: `Backend directory not found: ${cwd}`,
      });
      return false;
    }

    this._updateState({
      status: "starting",
      managedByDesktop: true,
      pid: null,
      lastError: null,
    });

    const child = spawn(command, args, {
      cwd,
      windowsHide: true,
      stdio: ["ignore", "pipe", "pipe"],
      env: {
        ...process.env,
        PYTHONUNBUFFERED: "1",
      },
    });

    this.process = child;
    this._updateState({ pid: child.pid || null });
    const stderrTail = [];

    child.stdout.on("data", (chunk) => {
      const line = chunk.toString().trim();
      if (line) {
        console.log(`[backend] ${line}`);
      }
    });

    child.stderr.on("data", (chunk) => {
      const line = chunk.toString().trim();
      if (line) {
        stderrTail.push(line);
        if (stderrTail.length > 8) stderrTail.shift();
        console.error(`[backend] ${line}`);
      }
    });

    child.on("error", (err) => {
      console.error("[backend-manager] Failed to launch backend:", err.message);
      this.process = null;
      this._updateState({
        status: "error",
        pid: null,
        lastError: err.message,
      });
    });

    child.on("exit", (code, signal) => {
      const expected = this.isStopping;
      this.process = null;
      if (expected) {
        this._updateState({
          status: "stopped",
          pid: null,
        });
        return;
      }

      const detail = stderrTail.length > 0 ? `: ${stderrTail[stderrTail.length - 1]}` : "";
      const reason = `Backend exited unexpectedly (code=${code}, signal=${signal})${detail}`;
      console.error(`[backend-manager] ${reason}`);
      this._updateState({
        status: "error",
        pid: null,
        lastError: reason,
      });

      if (this.restartAttempts < this.maxRestartAttempts) {
        this.restartAttempts += 1;
        const delayMs = 1500 * this.restartAttempts;
        console.log(
          `[backend-manager] Scheduling backend restart attempt ${this.restartAttempts}/${this.maxRestartAttempts} in ${delayMs}ms`
        );
        setTimeout(() => {
          if (!this.isStopping) {
            this.start();
          }
        }, delayMs);
      }
    });

    const ready = await this.waitForReady();
    if (ready) {
      this.restartAttempts = 0;
      this._updateState({
        status: "ready",
        lastError: null,
      });
      return true;
    }

    if (this.state.status !== "error" || !this.state.lastError) {
      this._updateState({
        status: "error",
        lastError: "Backend did not pass /api/health within 20s timeout.",
      });
    }
    return false;
  }

  async stop() {
    this.isStopping = true;
    const child = this.process;
    if (!child || !child.pid) {
      this.process = null;
      if (this.state.managedByDesktop) {
        this._updateState({ status: "stopped", pid: null });
      }
      return;
    }

    const pid = child.pid;
    this.process = null;

    await new Promise((resolve) => {
      if (process.platform === "win32") {
        execFile("taskkill", ["/PID", String(pid), "/T", "/F"], () => {
          resolve();
        });
      } else {
        try {
          child.kill("SIGTERM");
        } catch {
          // Ignore already exited child
        }
        setTimeout(() => {
          try {
            child.kill("SIGKILL");
          } catch {
            // Ignore
          }
          resolve();
        }, 1200);
      }
    });

    this._updateState({ status: "stopped", pid: null });
  }

  async restart() {
    await this.stop();
    this.restartAttempts = 0;
    return this.start();
  }
}

module.exports = { BackendManager };
