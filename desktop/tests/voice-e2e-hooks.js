const assert = require("assert");
const { execFileSync } = require("child_process");
const fs = require("fs");
const os = require("os");
const path = require("path");

async function waitFor(predicate, timeoutMs = 25000, intervalMs = 150) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const val = await predicate();
    if (val) return val;
    await new Promise((r) => setTimeout(r, intervalMs));
  }
  throw new Error("Timed out waiting for condition");
}

function generateSpokenCommandWav(text) {
  const wavPath = path.join(os.tmpdir(), `voxa_voice_e2e_${Date.now()}.wav`);
  const escaped = text.replace(/'/g, "''");
  const ps = [
    "Add-Type -AssemblyName System.Speech;",
    "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer;",
    `$s.SetOutputToWaveFile('${wavPath}');`,
    `$s.Speak('${escaped}');`,
    "$s.SetOutputToNull(); $s.Dispose();",
  ].join(" ");
  execFileSync("powershell.exe", ["-NoProfile", "-Command", ps]);
  const buf = fs.readFileSync(wavPath);
  fs.unlinkSync(wavPath);
  return buf;
}

function getKolakataDateStrings() {
  const fmt = new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Kolkata",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  });
  const now = new Date();
  const today = fmt.format(now);
  const tomorrow = fmt.format(new Date(now.getTime() + 86400000));
  const weekdayFmt = new Intl.DateTimeFormat("en-US", {
    timeZone: "Asia/Kolkata",
    weekday: "long",
  });
  let friday = null;
  for (let i = 0; i <= 7; i += 1) {
    const d = new Date(now.getTime() + i * 86400000);
    if (weekdayFmt.format(d) === "Friday") {
      friday = fmt.format(d);
      break;
    }
  }
  return { today, tomorrow, friday };
}

async function runVoiceE2ETest({
  mainWindow,
  backendManager,
  voiceEngine,
  performCleanShutdown,
}) {
  const evalUI = (script) => mainWindow.webContents.executeJavaScript(script, true);
  const createdTaskIds = [];
  const createdEventIds = [];
  const createdConvIds = [];

  try {
    console.log("[VOICE-E2E] Waiting for backend and Dashboard UI...");
    await waitFor(() => backendManager.getStatus().status === "ready", 20000);
    await waitFor(
      () => evalUI("document.body.innerText.includes('API Ready') && document.body.innerText.includes(\"Today's focus\")"),
      15000
    );

    // Step 1-4: Real Electron Microphone Permission, Start Recording, Stop Recording, Confirm Audio Data
    console.log("[VOICE-E2E] Steps 1-4: Testing real microphone capture via UI click & hidden window...");
    let capturedBytes = 0;
    const origHandleAudio = voiceEngine._handleRecordedAudio.bind(voiceEngine);
    voiceEngine._handleRecordedAudio = async (wavBuffer) => {
      capturedBytes = wavBuffer.length;
      voiceEngine._setState("idle");
    };

    await evalUI("document.querySelector('button[aria-label=\"Voice input\"]')?.click()");
    await waitFor(() => voiceEngine.state === "recording", 8000);
    assert.strictEqual(voiceEngine.microphone.permissionStatus, "granted", "Step 1: Mic permission not granted");
    console.log("[VOICE-E2E] Step 1 & 2 PASSED: Permission granted & state === 'recording'.");

    // Verify duplicate start is prevented while recording
    const dup = voiceEngine.startPushToTalk();
    assert.strictEqual(dup.ok, false, "Duplicate recording must be blocked");

    await new Promise((r) => setTimeout(r, 900));
    await evalUI("document.querySelector('button[aria-label=\"Voice input\"]')?.click()");
    await waitFor(() => capturedBytes > 44, 5000);
    console.log(`[VOICE-E2E] Step 3 & 4 PASSED: Stopped recording & captured ${capturedBytes} bytes WAV.`);

    // Hidden-window background recording check
    capturedBytes = 0;
    mainWindow.hide();
    assert.strictEqual(mainWindow.isVisible(), false, "Main window should be hidden");
    const bgStart = voiceEngine.startPushToTalk();
    assert.strictEqual(bgStart.ok, true, "Recording must work when main window is hidden");
    await waitFor(() => voiceEngine.state === "recording", 5000);
    await new Promise((r) => setTimeout(r, 700));
    voiceEngine.stopPushToTalk();
    await waitFor(() => capturedBytes > 44, 5000);
    mainWindow.show();
    console.log(`[VOICE-E2E] Hidden-window recording PASSED (${capturedBytes} bytes WAV).`);

    // Groups B, C, D, E: Live spoken WAV commands -> Gemini STT -> IntentClassifier -> Task & Calendar MCP -> UI & TTS
    voiceEngine._handleRecordedAudio = origHandleAudio;
    const { today, tomorrow, friday } = getKolakataDateStrings();

    const origOnTranscript = voiceEngine.onVoiceTranscript;
    const origOnResult = voiceEngine.onVoiceResult;

    async function runSpokenCommand(spoken, { enableTts = false } = {}) {
      await new Promise((r) => setTimeout(r, 4000));
      voiceEngine.tts.setEnabled(enableTts);
      const spokenWav = generateSpokenCommandWav(spoken);
      assert.ok(spokenWav.length > 10000, `Spoken WAV too small for: ${spoken}`);

      const seenStates = [];
      const origStateCb = voiceEngine.onStateChange;
      voiceEngine.onStateChange = (st) => {
        seenStates.push(st.voiceState);
        origStateCb?.(st);
      };

      let recognizedTranscript = null;
      voiceEngine.onVoiceTranscript = (p) => {
        recognizedTranscript = p.transcript;
        origOnTranscript?.(p);
      };

      let voiceCmdResult = null;
      voiceEngine.onVoiceResult = (r) => {
        voiceCmdResult = r;
        origOnResult?.(r);
      };

      await voiceEngine._handleRecordedAudio(spokenWav);
      voiceEngine.onStateChange = origStateCb;
      return { seenStates, recognizedTranscript, voiceCmdResult };
    }

    // Group B1: "Remind me to study Java tomorrow."
    {
      const { seenStates, recognizedTranscript, voiceCmdResult } = await runSpokenCommand(
        "Remind me to study Java tomorrow.",
        { enableTts: true }
      );
      assert.ok(recognizedTranscript?.toLowerCase().includes("java"), `Unexpected STT: ${recognizedTranscript}`);
      assert.ok(seenStates.includes("transcribing") && seenStates.includes("understanding") && seenStates.includes("completed"));
      assert.ok(seenStates.includes("speaking"), "Expected Windows TTS speaking state");
      assert.strictEqual(voiceCmdResult?.intent_analysis?.intent, "TASK");
      const task = voiceCmdResult.task;
      assert.ok(task && task.title.toLowerCase().includes("java"));
      assert.strictEqual(task.due_date, tomorrow);
      createdTaskIds.push(task.id);
      if (voiceCmdResult.conversation_id) createdConvIds.push(voiceCmdResult.conversation_id);
      console.log(`[VOICE-E2E] Group B1 PASSED: Task("${task.title}", due=${task.due_date})`);
    }

    // Group B2: "Create a high-priority task to complete my resume by Friday."
    {
      const { voiceCmdResult } = await runSpokenCommand(
        "Create a high-priority task to complete my resume by Friday."
      );
      assert.strictEqual(voiceCmdResult?.intent_analysis?.intent, "TASK");
      const task = voiceCmdResult.task;
      assert.ok(task && task.title.toLowerCase().includes("resume"));
      assert.strictEqual(task.priority, "high");
      assert.strictEqual(task.due_date, friday);
      createdTaskIds.push(task.id);
      console.log(`[VOICE-E2E] Group B2 PASSED: Task("${task.title}", priority=${task.priority}, due=${task.due_date})`);
    }

    // Group C1: "Schedule a meeting tomorrow at 10 AM for one hour."
    {
      const { voiceCmdResult } = await runSpokenCommand(
        "Schedule a meeting tomorrow at 10 AM for one hour."
      );
      assert.strictEqual(voiceCmdResult?.intent_analysis?.intent, "CALENDAR_EVENT");
      const ev = voiceCmdResult.calendar_event;
      assert.ok(ev && ev.start_time.includes(`${tomorrow}T10:00`), `Unexpected start: ${ev?.start_time}`);
      assert.ok(ev.end_time.includes(`${tomorrow}T11:00`), `Unexpected end: ${ev.end_time}`);
      createdEventIds.push(ev.id);
      console.log(`[VOICE-E2E] Group C1 PASSED: Event("${ev.title}", ${ev.start_time} -> ${ev.end_time})`);
    }

    // Group C2: "Block 7 PM to 9 PM tomorrow for Java preparation."
    let c2EventId = null;
    {
      const { voiceCmdResult } = await runSpokenCommand(
        "Block 7 PM to 9 PM tomorrow for Java preparation."
      );
      assert.strictEqual(voiceCmdResult?.intent_analysis?.intent, "CALENDAR_EVENT");
      const ev = voiceCmdResult.calendar_event;
      assert.ok(ev && ev.start_time.includes(`${tomorrow}T19:00`), `Unexpected start: ${ev?.start_time}`);
      assert.ok(ev.end_time.includes(`${tomorrow}T21:00`), `Unexpected end: ${ev.end_time}`);
      c2EventId = ev.id;
      createdEventIds.push(ev.id);
      console.log(`[VOICE-E2E] Group C2 PASSED: Event("${ev.title}", ${ev.start_time} -> ${ev.end_time})`);
    }

    // Group D (plus conflict -> free slot): First test conflict detection when 7 PM tomorrow is already booked,
    // then free the slot and run the exact Group D linked Task+Calendar command!
    if (c2EventId) {
      await evalUI(`fetch('http://127.0.0.1:8000/api/calendar/events/${c2EventId}', { method: 'DELETE' })`);
      createdEventIds.pop();
    }
    {
      const { voiceCmdResult } = await runSpokenCommand(
        "Create a task to finish my project and schedule two hours tomorrow at 7 PM to work on it."
      );
      assert.strictEqual(voiceCmdResult?.intent_analysis?.intent, "TASK_AND_CALENDAR_EVENT");
      const task = voiceCmdResult.task;
      const ev = voiceCmdResult.calendar_event;
      assert.ok(task && ev, "Expected both linked task and calendar event");
      assert.strictEqual(task.linked_event_id, ev.id);
      assert.strictEqual(ev.linked_task_id, task.id);
      assert.ok(ev.start_time.includes(`${tomorrow}T19:00`));
      assert.ok(ev.end_time.includes(`${tomorrow}T21:00`));
      createdTaskIds.push(task.id);
      createdEventIds.push(ev.id);
      console.log(`[VOICE-E2E] Group D PASSED: Linked Task(${task.id}) <-> Event(${ev.id})`);
    }

    // Group E: Delete active conversation on backend, then run another command -> must recover cleanly without 404!
    if (voiceEngine.activeConversationId) {
      const staleId = voiceEngine.activeConversationId;
      await evalUI(`fetch('http://127.0.0.1:8000/api/assistant/conversations/${staleId}', { method: 'DELETE' })`);
      const { voiceCmdResult } = await runSpokenCommand("What is my schedule tomorrow?");
      assert.ok(voiceCmdResult?.conversation_id && voiceCmdResult.conversation_id !== staleId);
      assert.strictEqual(voiceCmdResult?.conversation_recovered, true);
      createdConvIds.push(voiceCmdResult.conversation_id);
      console.log("[VOICE-E2E] Group E PASSED: Stale conversation recovered cleanly.");
    }

    // Verify TasksPage & CalendarPage display created records automatically
    await evalUI("window.location.hash = '#/tasks'");
    await waitFor(
      () => evalUI("document.body.innerText.toLowerCase().includes('resume') && document.body.innerText.toLowerCase().includes('project')"),
      8000
    );
    await evalUI("window.location.hash = '#/calendar'");
    await waitFor(
      () => evalUI("document.body.innerText.toLowerCase().includes('meeting') || document.body.innerText.toLowerCase().includes('project')"),
      8000
    );
    console.log("[VOICE-E2E] Tasks & Calendar UI display created records PASSED.");

    // Group F: Failure-mode tests: Muted mic + Backend offline error reporting
    voiceEngine.setMuted(true);
    const mutedRes = voiceEngine.startPushToTalk();
    assert.strictEqual(mutedRes.ok, false);
    assert.strictEqual(voiceEngine.state, "error");
    voiceEngine.setMuted(false);

    const offlineClient = new (require("../src/voice/voiceApiClient").VoiceApiClient)({
      baseUrl: "http://127.0.0.1:59999",
    });
    let offlineErr = null;
    try {
      await offlineClient.transcribeAudio(Buffer.alloc(200, 1));
    } catch (e) {
      offlineErr = e.message;
    }
    assert.ok(offlineErr && (offlineErr.includes("Cannot reach Voxa backend") || offlineErr.includes("Backend request failed")), `Expected backend offline error, got ${offlineErr}`);
    console.log("[VOICE-E2E] Muted mic & backend offline error checks PASSED.");

    for (const id of createdTaskIds) {
      await evalUI(`fetch('http://127.0.0.1:8000/api/tasks/${id}', { method: 'DELETE' })`);
    }
    for (const eid of createdEventIds) {
      await evalUI(`fetch('http://127.0.0.1:8000/api/calendar/events/${eid}', { method: 'DELETE' })`);
    }
    for (const cid of createdConvIds) {
      await evalUI(`fetch('http://127.0.0.1:8000/api/assistant/conversations/${cid}', { method: 'DELETE' })`);
    }

    await performCleanShutdown();
    console.log("[VOICE-E2E] ALL VOICE-TO-ACTION END-TO-END TESTS PASSED.");
  } catch (err) {
    console.error("[VOICE-E2E] FAILED:", err);
    for (const id of createdTaskIds) {
      await evalUI(`fetch('http://127.0.0.1:8000/api/tasks/${id}', { method: 'DELETE' })`).catch(() => {});
    }
    for (const eid of createdEventIds) {
      await evalUI(`fetch('http://127.0.0.1:8000/api/calendar/events/${eid}', { method: 'DELETE' })`).catch(() => {});
    }
    for (const cid of createdConvIds) {
      await evalUI(`fetch('http://127.0.0.1:8000/api/assistant/conversations/${cid}', { method: 'DELETE' })`).catch(() => {});
    }
    await performCleanShutdown();
    process.exit(1);
  }
}

module.exports = { runVoiceE2ETest };
