const { spawn } = require("child_process");

class WakeWordService {
  constructor({ wakePhrase = "Hey Voxa", onWakeDetected, onError } = {}) {
    this.wakePhrase = wakePhrase;
    this.onWakeDetected = onWakeDetected;
    this.onError = onError;
    this.enabled = false;
    this.paused = false;
    this.provider = "unconfigured";
    this.porcupine = null;
    this.winSpeechProcess = null;
    this.lastDetectedAt = null;
    this.lastError = null;
  }

  getStatus() {
    return {
      enabled: this.enabled,
      paused: this.paused,
      wakePhrase: this.wakePhrase,
      provider: this.provider,
      lastDetectedAt: this.lastDetectedAt,
      lastError: this.lastError,
    };
  }

  _tryInitPorcupine() {
    const accessKey = process.env.PORCUPINE_ACCESS_KEY;
    if (!accessKey) return false;
    try {
      const { Porcupine, BuiltinKeyword } = require("@picovoice/porcupine-node");
      this.porcupine = new Porcupine(
        accessKey,
        [BuiltinKeyword.HEY_SIRI || BuiltinKeyword.PORCUPINE],
        [0.55]
      );
      this.provider = "porcupine";
      this.lastError = null;
      return true;
    } catch (err) {
      this.lastError = `Porcupine unavailable: ${err.message}`;
      return false;
    }
  }

  _startWindowsLocalSpeech() {
    if (process.platform !== "win32") {
      this.provider = "unconfigured";
      this.lastError = "Windows Speech Recognition is only available on Windows.";
      return false;
    }

    if (this.winSpeechProcess) return true;

    const escapedPhrase = this.wakePhrase.replace(/'/g, "''");
    const psScript = `
      try {
        Add-Type -AssemblyName System.Speech
        $rec = New-Object System.Speech.Recognition.SpeechRecognitionEngine
        $choices = New-Object System.Speech.Recognition.Choices @('${escapedPhrase}')
        $gb = New-Object System.Speech.Recognition.GrammarBuilder
        $gb.Append($choices)
        $grammar = New-Object System.Speech.Recognition.Grammar($gb)
        $rec.LoadGrammar($grammar)
        $rec.SetInputToDefaultAudioDevice()
        $rec.RecognizeAsync([System.Speech.Recognition.RecognizeMode]::Multiple)
        Register-ObjectEvent -InputObject $rec -EventName SpeechRecognized -Action {
          if ($Event.SourceEventArgs.Result.Confidence -ge 0.65) {
            [Console]::Out.WriteLine("WAKE_DETECTED")
            [Console]::Out.Flush()
          }
        } | Out-Null
        [Console]::Out.WriteLine("WAKE_READY")
        [Console]::Out.Flush()
        while ($true) { Start-Sleep -Milliseconds 300 }
      } catch {
        [Console]::Error.WriteLine($_.Exception.Message)
        exit 1
      }
    `;

    const child = spawn(
      "powershell.exe",
      ["-NoProfile", "-NonInteractive", "-Command", psScript],
      {
        windowsHide: true,
        stdio: ["ignore", "pipe", "pipe"],
      }
    );

    this.winSpeechProcess = child;
    this.provider = "windows_speech";
    this.lastError = null;

    child.stdout.on("data", (chunk) => {
      const text = chunk.toString();
      if (text.includes("WAKE_DETECTED") && this.enabled && !this.paused) {
        this.lastDetectedAt = new Date().toISOString();
        this.onWakeDetected?.({
          phrase: this.wakePhrase,
          provider: this.provider,
          detectedAt: this.lastDetectedAt,
        });
      }
    });

    child.stderr.on("data", (chunk) => {
      const msg = chunk.toString().trim();
      if (msg) {
        this.lastError = msg;
        this.onError?.(msg);
      }
    });

    child.on("exit", () => {
      if (this.winSpeechProcess === child) {
        this.winSpeechProcess = null;
      }
    });

    return true;
  }

  start({ wakePhrase } = {}) {
    if (wakePhrase) {
      this.wakePhrase = wakePhrase;
    }
    this.enabled = true;
    this.paused = false;

    if (this._tryInitPorcupine()) {
      return { started: true, requiresAudioFrames: true, status: this.getStatus() };
    }
    const winOk = this._startWindowsLocalSpeech();
    return { started: winOk, requiresAudioFrames: false, status: this.getStatus() };
  }

  processPcmFrame(pcmBuffer) {
    if (!this.enabled || this.paused || !this.porcupine) return;
    const int16 = new Int16Array(
      pcmBuffer.buffer,
      pcmBuffer.byteOffset,
      Math.floor(pcmBuffer.byteLength / 2)
    );
    const frameLength = this.porcupine.frameLength;
    for (let i = 0; i + frameLength <= int16.length; i += frameLength) {
      const frame = int16.subarray(i, i + frameLength);
      const idx = this.porcupine.process(frame);
      if (idx >= 0) {
        this.lastDetectedAt = new Date().toISOString();
        this.onWakeDetected?.({
          phrase: this.wakePhrase,
          provider: "porcupine",
          detectedAt: this.lastDetectedAt,
        });
      }
    }
  }

  pause() {
    this.paused = true;
    return this.getStatus();
  }

  resume() {
    this.paused = false;
    return this.getStatus();
  }

  stop() {
    this.enabled = false;
    this.paused = false;
    if (this.porcupine) {
      try {
        this.porcupine.release();
      } catch {
        // Ignore
      }
      this.porcupine = null;
    }
    if (this.winSpeechProcess) {
      try {
        this.winSpeechProcess.kill();
      } catch {
        // Ignore
      }
      this.winSpeechProcess = null;
    }
    this.provider = "unconfigured";
    return this.getStatus();
  }
}

module.exports = { WakeWordService };
