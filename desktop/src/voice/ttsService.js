const { spawn } = require("child_process");

class TextToSpeechService {
  constructor() {
    this.activeProcess = null;
    this.enabled = true;
  }

  setEnabled(enabled) {
    this.enabled = Boolean(enabled);
    if (!this.enabled) {
      this.stop();
    }
  }

  speak(text) {
    this.stop();
    if (!this.enabled || !text || !text.trim()) {
      return Promise.resolve({ spoken: false });
    }

    if (process.platform !== "win32") {
      return Promise.resolve({ spoken: false, reason: "Windows SAPI only" });
    }

    return new Promise((resolve) => {
      const script = [
        "Add-Type -AssemblyName System.Speech;",
        "$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer;",
        "$text = [Console]::In.ReadToEnd();",
        "if ($text) { $synth.Speak($text); }",
      ].join(" ");

      const child = spawn(
        "powershell.exe",
        ["-NoProfile", "-NonInteractive", "-Command", script],
        {
          windowsHide: true,
          stdio: ["pipe", "ignore", "ignore"],
        }
      );

      this.activeProcess = child;
      child.stdin.write(text);
      child.stdin.end();

      child.on("close", () => {
        if (this.activeProcess === child) {
          this.activeProcess = null;
        }
        resolve({ spoken: true });
      });

      child.on("error", () => {
        if (this.activeProcess === child) {
          this.activeProcess = null;
        }
        resolve({ spoken: false });
      });
    });
  }

  stop() {
    if (this.activeProcess) {
      try {
        this.activeProcess.kill();
      } catch {
        // Ignore already closed process
      }
      this.activeProcess = null;
    }
  }
}

module.exports = { TextToSpeechService };
