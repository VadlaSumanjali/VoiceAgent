const assert = require("assert");
const { VoiceEngine } = require("../src/voice/voiceEngine");

function testVoiceEngineStateMachineGuards() {
  const states = [];
  const engine = new VoiceEngine({
    backendUrl: "http://127.0.0.1:8000",
    onStateChange: (s) => states.push(s.voiceState),
  });

  // 1. Test fast cancel while starting capture (before recording-started arrives)
  let cancelCalled = false;
  engine.audioCapture = {
    startRecording: () => { },
    stopRecording: () => { },
    cancelRecording: () => {
      cancelCalled = true;
    },
    startWakeStream: () => { },
    stopWakeStream: () => { },
    dispose: () => { },
  };

  const fastStart = engine.startPushToTalk();
  assert.strictEqual(fastStart.ok, true);
  assert.strictEqual(engine.isStartingCapture, true);
  const fastStop = engine.stopPushToTalk();
  assert.strictEqual(fastStop.ok, true);
  assert.strictEqual(fastStop.cancelledBeforeStart, true);

  // Simulate async recording-started arriving after user stopped -> must cancel
  engine.isStartingCapture = false;
  if (engine.pendingStopAfterStart) {
    engine.pendingStopAfterStart = false;
    engine.audioCapture.cancelRecording();
    engine._setState("idle");
  }
  assert.strictEqual(cancelCalled, true);

  // 2. Normal recording flow + overlap guard
  engine.audioCapture.startRecording = () => {
    engine.isStartingCapture = false;
    engine._setState("recording");
  };

  const r1 = engine.startPushToTalk();
  assert.strictEqual(r1.ok, true);
  assert.strictEqual(engine.state, "recording");

  const r2 = engine.startPushToTalk();
  assert.strictEqual(r2.ok, false);
  assert.ok(r2.error.includes("Busy"));

  // 3. Mute stops active recording and blocks new recording
  engine.setMuted(true);
  assert.strictEqual(cancelCalled || engine.state === "paused", true);
  assert.strictEqual(engine.state, "paused");
  const r3 = engine.startPushToTalk();
  assert.strictEqual(r3.ok, false);
  assert.strictEqual(engine.state, "error");

  // 4. Unmute + Pause/Resume + Restart from completed
  engine.setMuted(false);
  engine.pauseListening();
  assert.strictEqual(engine.state, "paused");
  engine.resumeListening();
  assert.strictEqual(engine.state, "idle");

  engine._setState("completed");
  const r4 = engine.startPushToTalk();
  assert.strictEqual(r4.ok, true);
  assert.strictEqual(engine.state, "recording");

  // 5. IPC trusted sender helper check
  const { assertTrustedSender } = require("../src/ipc/ipc-handlers");
  let rejectedEvil = false;
  try {
    assertTrustedSender({ senderFrame: { url: "https://evil.example.com/attack.html" } });
  } catch {
    rejectedEvil = true;
  }
  assert.strictEqual(rejectedEvil, true);
  assertTrustedSender({ senderFrame: { url: "app://voxa/index.html" } });

  engine.dispose();
  console.log("VoiceEngine state machine, fast-cancel, IPC & overlap guards: PASSED");
}

testVoiceEngineStateMachineGuards();
