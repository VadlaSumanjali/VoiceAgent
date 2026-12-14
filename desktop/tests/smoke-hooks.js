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

async function waitFor(predicate, timeoutMs = 15000, intervalMs = 200) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const val = await predicate();
    if (val) return val;
    await new Promise((r) => setTimeout(r, intervalMs));
  }
  throw new Error("Timed out waiting for condition");
}

async function runPhase1SmokeTest({
  mainWindow,
  trayManager,
  shortcutManager,
  backendManager,
  performCleanShutdown,
}) {
  const consoleErrors = [];
  mainWindow.webContents.on("console-message", (_e, level, message) => {
    // level 3 = error in Electron console-message
    if (level >= 3) {
      consoleErrors.push(message);
    }
  });

  try {
    console.log("[SMOKE] 1. Waiting for backend ready...");
    await waitFor(() => backendManager.getStatus().status === "ready", 20000);
    const backendStatus = backendManager.getStatus();
    console.log("[SMOKE] Backend status:", JSON.stringify(backendStatus));
    assert.strictEqual(backendStatus.status, "ready");
    const backendPid = backendStatus.pid;

    console.log("[SMOKE] 2. Waiting for Dashboard + /api/health UI render...");
    const uiSnapshot = await waitFor(async () => {
      const text = await mainWindow.webContents.executeJavaScript(
        "document.body ? document.body.innerText : ''"
      );
      if (text.includes("API Ready") && text.includes("Today's focus")) {
        return text;
      }
      return null;
    }, 15000);
    assert.ok(uiSnapshot.includes("Today's focus"), "Dashboard did not render Today's focus");
    assert.ok(uiSnapshot.includes("API Ready"), "Dashboard did not render API Ready status");
    console.log("[SMOKE] Dashboard rendered and verified live /api/health & /api/dashboard/summary responses.");

    console.log("[SMOKE] 3. Checking global shortcut registration...");
    const shortcutStatus = shortcutManager.getStatus();
    console.log("[SMOKE] Shortcut status:", JSON.stringify(shortcutStatus));
    assert.strictEqual(
      shortcutStatus.registered,
      true,
      `Expected shortcut ${shortcutStatus.accelerator} to be registered: ${shortcutStatus.error}`
    );

    console.log("[SMOKE] 4. Testing hide-on-close behavior...");
    assert.strictEqual(mainWindow.isVisible(), true, "Window should initially be visible");
    mainWindow.close();
    await waitFor(() => mainWindow.isVisible() === false, 3000);
    assert.strictEqual(mainWindow.isVisible(), false, "Closing window should hide it to tray");
    console.log("[SMOKE] Hide-on-close verified (window hidden, process alive).");

    console.log("[SMOKE] 5. Testing Tray 'Open Assistant' reopens window...");
    trayManager.onOpenAssistant();
    await waitFor(() => mainWindow.isVisible() === true, 3000);
    assert.strictEqual(mainWindow.isVisible(), true, "Tray Open Assistant should show window");
    console.log("[SMOKE] Tray reopen verified.");

    console.log("[SMOKE] 6. Testing Tray listening state sync...");
    trayManager.onStartListening();
    await waitFor(async () => {
      const text = await mainWindow.webContents.executeJavaScript("document.body.innerText");
      return text.includes("Listening");
    }, 3000);
    trayManager.onPauseListening();
    await waitFor(async () => {
      const text = await mainWindow.webContents.executeJavaScript("document.body.innerText");
      return text.includes("Paused");
    }, 3000);
    console.log("[SMOKE] Tray listening state sync verified.");

    console.log("[SMOKE] 7. Checking for critical console errors...");
    assert.strictEqual(
      consoleErrors.length,
      0,
      `Console errors detected: ${consoleErrors.join(" | ")}`
    );
    console.log("[SMOKE] Zero renderer console errors.");

    console.log("[SMOKE] 8. Testing Exit Application cleanup...");
    await performCleanShutdown();
    if (backendPid) {
      await new Promise((r) => setTimeout(r, 500));
      assert.strictEqual(
        isPidAlive(backendPid),
        false,
        `Orphan backend process ${backendPid} is still alive!`
      );
      console.log(`[SMOKE] Verified backend PID ${backendPid} terminated cleanly.`);
    }
    console.log("[SMOKE] ALL PHASE 1 SMOKE CHECKS PASSED.");
  } catch (err) {
    console.error("[SMOKE] FAILED:", err);
    await performCleanShutdown();
    process.exit(1);
  }
}

module.exports = { runPhase1SmokeTest };
