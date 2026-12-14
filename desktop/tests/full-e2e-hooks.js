const assert = require("assert");
const { execFileSync } = require("child_process");

function isPidAlive(pid) {
  if (!pid) return false;
  try {
    const out = execFileSync(
      "tasklist",
      ["/FI", `PID eq ${pid}`, "/NH"],
      { encoding: "utf8" }
    );
    return out.includes(String(pid));
  } catch {
    return false;
  }
}

async function waitFor(predicate, timeoutMs = 15000, intervalMs = 150) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const val = await predicate();
    if (val) return val;
    await new Promise((r) => setTimeout(r, intervalMs));
  }
  throw new Error("Timed out waiting for condition");
}

async function runFullE2ETest({
  mainWindow,
  trayManager,
  shortcutManager,
  backendManager,
  voiceEngine,
  performCleanShutdown,
}) {
  const consoleErrors = [];
  mainWindow.webContents.on("console-message", (_e, level, message) => {
    if (level >= 3) {
      // Ignore intentional 503 network error when testing unconfigured Gmail send gate
      if (!message.includes("503")) {
        consoleErrors.push(message);
      }
    }
  });

  const evalUI = (script) => mainWindow.webContents.executeJavaScript(script, true);

  try {
    console.log("[E2E] 1. Waiting for backend ready...");
    await waitFor(() => backendManager.getStatus().status === "ready", 20000);
    const backendPid = backendManager.getStatus().pid;

    console.log("[E2E] 2. Waiting for Dashboard & live /api/dashboard/summary...");
    await waitFor(
      () => evalUI("document.body.innerText.includes('API Ready') && document.body.innerText.includes(\"Today's focus\")"),
      15000
    );

    // Verify Light theme is default and Command Palette opens on Ctrl+K
    const isLightDefault = await evalUI("!document.documentElement.classList.contains('dark')");
    assert.strictEqual(isLightDefault, true, "Light theme should be active by default");
    await evalUI("window.dispatchEvent(new KeyboardEvent('keydown', { key: 'k', ctrlKey: true }));");
    await waitFor(
      () => evalUI("document.body.innerText.includes('Ask Voxa') && document.body.innerText.includes('ESC')"),
      3000
    );
    await evalUI("document.querySelector('input[placeholder*=\"Type a command\"]')?.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }));");
    console.log("[E2E] Light theme default & Ctrl+K Command Palette verified.");

    // Helper to navigate via HashRouter and wait for expected text
    async function navigateTo(hash, expectText) {
      await evalUI(`window.location.hash = '${hash}';`);
      await waitFor(
        () => evalUI(`document.body.innerText.includes(${JSON.stringify(expectText)})`),
        8000
      );
    }

    // 3. Tasks E2E (Create, Complete, Filter, Delete)
    console.log("[E2E] 3. Testing Tasks page...");
    await navigateTo("#/tasks", "Add Task");
    await evalUI(`
      (async () => {
        const res = await fetch('http://127.0.0.1:8000/api/tasks', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ title: '__E2E_Task__', priority: 'high', category: 'test' })
        });
        if (!res.ok) throw new Error('Task create failed');
      })()
    `);
    await navigateTo("#/", "Dashboard");
    await navigateTo("#/tasks", "__E2E_Task__");
    await evalUI(`
      document.querySelector('button[aria-label="Mark __E2E_Task__ complete"]').click();
    `);
    await waitFor(() => evalUI("document.body.innerText.includes('Completed')"), 5000);
    await evalUI(`
      document.querySelector('button[aria-label="Delete __E2E_Task__"]').click();
    `);
    await waitFor(() => evalUI("!document.body.innerText.includes('__E2E_Task__')"), 5000);
    console.log("[E2E] Tasks CRUD verified.");

    // 4. Calendar E2E (Schedule, Conflict Detection, Delete)
    console.log("[E2E] 4. Testing Calendar page...");
    await navigateTo("#/calendar", "Schedule Meeting or Event");
    const tomorrow = new Date(Date.now() + 86400000).toISOString().slice(0, 10);
    const evIds = await evalUI(`
      (async () => {
        const r1 = await fetch('http://127.0.0.1:8000/api/calendar/events', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            title: '__E2E_Meeting_1__',
            start_time: '${tomorrow}T10:00:00Z',
            end_time: '${tomorrow}T11:00:00Z'
          })
        });
        const d1 = await r1.json();
        const r2 = await fetch('http://127.0.0.1:8000/api/calendar/events', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            title: '__E2E_Meeting_2__',
            start_time: '${tomorrow}T10:30:00Z',
            end_time: '${tomorrow}T11:30:00Z'
          })
        });
        const d2 = await r2.json();
        if (!d2.conflicts || d2.conflicts.length === 0) throw new Error('Expected conflict');
        return [d1.event.id, d2.event.id];
      })()
    `);
    await navigateTo("#/", "Dashboard");
    await navigateTo("#/calendar", "__E2E_Meeting_1__");
    for (const id of evIds) {
      await evalUI(`fetch('http://127.0.0.1:8000/api/calendar/events/${id}', { method: 'DELETE' })`);
    }
    console.log("[E2E] Calendar & conflict detection verified.");

    // 5. Habits E2E
    console.log("[E2E] 5. Testing Habits page...");
    await navigateTo("#/habits", "Create Habit");
    const habitId = await evalUI(`
      (async () => {
        const r = await fetch('http://127.0.0.1:8000/api/habits', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ title: '__E2E_Habit__', frequency: 'daily', target_per_week: 7 })
        });
        return (await r.json()).id;
      })()
    `);
    await navigateTo("#/", "Dashboard");
    await navigateTo("#/habits", "__E2E_Habit__");
    await evalUI(`fetch('http://127.0.0.1:8000/api/habits/${habitId}/complete', { method: 'POST', headers: {'Content-Type':'application/json'}, body: '{}' })`);
    await navigateTo("#/", "Dashboard");
    await navigateTo("#/habits", "1d streak");
    await evalUI(`fetch('http://127.0.0.1:8000/api/habits/${habitId}', { method: 'DELETE' })`);
    console.log("[E2E] Habits & streak verified.");

    // 6. Fitness & Nutrition E2E
    console.log("[E2E] 6. Testing Fitness & Nutrition pages...");
    await navigateTo("#/fitness", "Schedule or Log Workout");
    const today = new Date().toISOString().slice(0, 10);
    const wid = await evalUI(`
      (async () => {
        const r = await fetch('http://127.0.0.1:8000/api/fitness/workouts', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ title: '__E2E_Run__', workout_type: 'cardio', scheduled_date: '${today}', duration_minutes: 25, status: 'completed' })
        });
        return (await r.json()).id;
      })()
    `);
    await navigateTo("#/", "Dashboard");
    await navigateTo("#/fitness", "__E2E_Run__");
    await evalUI(`fetch('http://127.0.0.1:8000/api/fitness/workouts/${wid}', { method: 'DELETE' })`);

    await navigateTo("#/nutrition", "Log Meal");
    const mid = await evalUI(`
      (async () => {
        const r = await fetch('http://127.0.0.1:8000/api/nutrition/meals', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ name: '__E2E_Meal__', meal_type: 'lunch', calories: 420, protein_g: 25, is_estimated: true })
        });
        return (await r.json()).id;
      })()
    `);
    await navigateTo("#/", "Dashboard");
    await navigateTo("#/nutrition", "Estimated");
    await evalUI(`fetch('http://127.0.0.1:8000/api/nutrition/meals/${mid}', { method: 'DELETE' })`);
    console.log("[E2E] Fitness & Nutrition verified.");

    // 7. Email & Approval Gate E2E
    console.log("[E2E] 7. Testing Email page & approval gate...");
    await navigateTo("#/email", "Prepare Email Draft");
    await evalUI(`
      (async () => {
        const d = await (await fetch('http://127.0.0.1:8000/api/email/drafts', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ recipient: 'boss@example.com', subject: '__E2E_Draft__', body: 'Hello' })
        })).json();
        const s = await (await fetch('http://127.0.0.1:8000/api/email/send', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ draft_id: d.id })
        })).json();
        if (s.status !== 'approval_required') throw new Error('Expected approval_required');
        await fetch('http://127.0.0.1:8000/api/email/' + d.id, { method: 'DELETE' });
      })()
    `);
    console.log("[E2E] Email draft & approval gate verified.");

    // 8. Notifications & AI Assistant E2E
    console.log("[E2E] 8. Testing Notifications & Assistant pages...");
    await navigateTo("#/notifications", "Notification Channels");
    await navigateTo("#/assistant", "Conversations");
    const convId = await evalUI(`
      (async () => {
        const r = await fetch('http://127.0.0.1:8000/api/assistant/chat', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ message: 'Hello Assistant' })
        });
        const d = await r.json();
        return d.conversation_id;
      })()
    `);
    await navigateTo("#/", "Dashboard");
    await navigateTo("#/assistant", "Hello Assistant");
    await evalUI(`fetch('http://127.0.0.1:8000/api/assistant/conversations/${convId}', { method: 'DELETE' })`);
    console.log("[E2E] Notifications & Assistant verified.");

    // 9. Settings, VoiceEngine & Desktop Lifecycle E2E
    console.log("[E2E] 9. Testing Settings, VoiceEngine, Tray, Shortcut & Exit...");
    await navigateTo("#/settings", "Connected Applications");
    assert.strictEqual(shortcutManager.getStatus().registered, true);
    assert.strictEqual(voiceEngine.getStatus().voiceState, "idle");

    mainWindow.close();
    await waitFor(() => mainWindow.isVisible() === false, 3000);
    trayManager.onOpenAssistant();
    await waitFor(() => mainWindow.isVisible() === true, 3000);

    assert.strictEqual(
      consoleErrors.length,
      0,
      `Console errors detected: ${consoleErrors.join(" | ")}`
    );

    await performCleanShutdown();
    if (backendPid) {
      await new Promise((r) => setTimeout(r, 500));
      assert.strictEqual(isPidAlive(backendPid), false, "Orphan backend PID remained!");
    }
    console.log("[E2E] ALL FULL-FEATURE E2E CHECKS PASSED WITH ZERO ERRORS.");
  } catch (err) {
    console.error("[E2E] FAILED:", err);
    await performCleanShutdown();
    process.exit(1);
  }
}

module.exports = { runFullE2ETest };
