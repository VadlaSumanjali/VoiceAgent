class VoiceApiClient {
  constructor({
    baseUrl = "http://127.0.0.1:8000",
    getAccessToken = null,
    onAuthRefresh = null,
  } = {}) {
    this.baseUrl = baseUrl;
    this.getAccessToken = getAccessToken;
    this.onAuthRefresh = onAuthRefresh;
  }

  async _buildAuthHeaders(extra = {}) {
    const headers = { ...extra };
    if (typeof this.getAccessToken === "function") {
      try {
        const token = await this.getAccessToken();
        if (token) {
          headers.Authorization = `Bearer ${token}`;
        }
      } catch {
        // Proceed cleanly without token if Main has no active session
      }
    }
    return headers;
  }

  async getVoiceBackendStatus() {
    const controller = new AbortController();
    const timeoutId = setTimeout(() => controller.abort(), 3000);
    try {
      const headers = await this._buildAuthHeaders();
      let res = await fetch(`${this.baseUrl}/api/voice/status`, {
        method: "GET",
        headers,
        signal: controller.signal,
      });
      if (res.status === 401 && typeof this.onAuthRefresh === "function") {
        await this.onAuthRefresh().catch(() => null);
        const retryHeaders = await this._buildAuthHeaders();
        res = await fetch(`${this.baseUrl}/api/voice/status`, {
          method: "GET",
          headers: retryHeaders,
          signal: controller.signal,
        });
      }
      if (!res.ok) {
        return { reachable: false, stt_configured: false };
      }
      const data = await res.json();
      return { reachable: true, ...data };
    } catch {
      return { reachable: false, stt_configured: false };
    } finally {
      clearTimeout(timeoutId);
    }
  }

  async _fetchWithAuthAndRetry(url, buildOptions) {
    let refreshed = false;
    while (true) {
      const authHeaders = await this._buildAuthHeaders();
      const response = await this._fetchWithConnectionRetry(url, () => {
        const opts = buildOptions();
        return {
          ...opts,
          headers: {
            ...(opts.headers || {}),
            ...authHeaders,
          },
        };
      });
      if (
        response.status === 401 &&
        !refreshed &&
        typeof this.onAuthRefresh === "function"
      ) {
        refreshed = true;
        const ok = await this.onAuthRefresh().catch(() => null);
        if (ok?.access_token) {
          continue;
        }
      }
      return response;
    }
  }

  async _fetchWithConnectionRetry(url, buildOptions) {
    let lastErr;
    for (let attempt = 0; attempt < 2; attempt += 1) {
      try {
        return await fetch(url, buildOptions());
      } catch (err) {
        lastErr = err;
        const causeCode = err?.cause?.code || "";
        const isTransientSocket =
          causeCode === "UND_ERR_SOCKET" ||
          causeCode === "ECONNRESET" ||
          err?.cause?.message?.includes("other side closed");
        if (isTransientSocket && attempt === 0) {
          console.warn("[voice-api] Transient socket reset; retrying once:", causeCode || err.message);
          continue;
        }
        throw err;
      }
    }
    throw lastErr;
  }

  _formatNetworkError(err, timeoutMessage) {
    if (err?.name === "AbortError") {
      return new Error(timeoutMessage);
    }
    const causeCode = err?.cause?.code || "";
    const detail = err?.cause?.message || err?.message || "Unknown network error";
    if (
      causeCode === "ECONNREFUSED" ||
      causeCode === "ENOTFOUND" ||
      causeCode === "EAI_AGAIN"
    ) {
      return new Error(
        `Cannot reach Voxa backend at ${this.baseUrl} (${causeCode}). Ensure FastAPI is running.`
      );
    }
    if (err?.message?.includes("fetch failed")) {
      return new Error(
        `Backend request failed at ${this.baseUrl}: ${causeCode || detail}`
      );
    }
    return err instanceof Error ? err : new Error(String(err));
  }

  async transcribeAudio(wavBuffer) {
    if (!wavBuffer || wavBuffer.length <= 44) {
      throw new Error(
        "Recorded audio is empty. Check microphone input and speak briefly before stopping."
      );
    }

    const controller = new AbortController();
    const timeoutId = setTimeout(() => controller.abort(), 30000);

    try {
      const response = await this._fetchWithAuthAndRetry(
        `${this.baseUrl}/api/voice/transcribe`,
        () => {
          const form = new FormData();
          const blob = new Blob([wavBuffer], { type: "audio/wav" });
          form.append("audio", blob, "command.wav");
          return {
            method: "POST",
            body: form,
            signal: controller.signal,
            headers: { Connection: "close" },
          };
        }
      );
      const payload = await response.json().catch(() => null);
      if (!response.ok) {
        const msg =
          payload?.error?.message ||
          payload?.detail ||
          `Speech-to-text failed with status ${response.status}`;
        throw new Error(msg);
      }
      return payload;
    } catch (err) {
      throw this._formatNetworkError(err, "Speech-to-text request timed out.");
    } finally {
      clearTimeout(timeoutId);
    }
  }

  async sendTextCommand(
    transcript,
    { conversationId = null, idempotencyKey = null } = {}
  ) {
    const controller = new AbortController();
    const timeoutId = setTimeout(() => controller.abort(), 35000);

    try {
      const response = await this._fetchWithAuthAndRetry(
        `${this.baseUrl}/api/assistant/chat`,
        () => ({
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            Connection: "close",
          },
          body: JSON.stringify({
            message: transcript,
            conversation_id: conversationId,
            source: "voice",
            idempotency_key: idempotencyKey,
          }),
          signal: controller.signal,
        })
      );
      const payload = await response.json().catch(() => null);
      if (!response.ok) {
        const msg =
          payload?.error?.message ||
          payload?.detail ||
          `Command execution failed with status ${response.status}`;
        const err = new Error(msg);
        err.status = response.status;
        throw err;
      }
      return { ...payload, transcript };
    } catch (err) {
      throw this._formatNetworkError(err, "Voice command execution timed out.");
    } finally {
      clearTimeout(timeoutId);
    }
  }
}

module.exports = { VoiceApiClient };
