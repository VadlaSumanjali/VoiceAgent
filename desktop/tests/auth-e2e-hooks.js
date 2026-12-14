const assert = require("assert");

async function waitFor(predicate, timeoutMs = 20000, intervalMs = 150) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const val = await predicate();
    if (val) return val;
    await new Promise((r) => setTimeout(r, intervalMs));
  }
  throw new Error("Timed out waiting for condition");
}

function setReactInputScript(selector, value) {
  return `
    (() => {
      const el = document.querySelector(${JSON.stringify(selector)});
      if (!el) return false;
      const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
      setter.call(el, ${JSON.stringify(value)});
      el.dispatchEvent(new Event('input', { bubbles: true }));
      el.dispatchEvent(new Event('change', { bubbles: true }));
      return true;
    })()
  `;
}

async function runAuthE2ETest({
  mainWindow,
  backendManager,
  authService,
  performCleanShutdown,
}) {
  const consoleErrors = [];
  mainWindow.webContents.on("console-message", (_e, level, message) => {
    if (level >= 3 && !message.includes("401") && !message.includes("403")) {
      consoleErrors.push(message);
    }
  });

  const evalUI = (script) => mainWindow.webContents.executeJavaScript(script, true);

  try {
    console.log("[AUTH-E2E] 1. Waiting for backend sidecar ready...");
    await waitFor(() => backendManager.getStatus().status === "ready", 25000);

    // Clear any leftover session so test verifies clean unauthenticated launch
    await authService.logout().catch(() => {});
    await evalUI("window.location.reload()");

    console.log("[AUTH-E2E] 2. Verifying AuthScreen appears on launch when unauthenticated...");
    await waitFor(
      () => evalUI("document.body.innerText.includes('Sign in to Voxa') && Boolean(document.querySelector('#auth-email'))"),
      15000
    );
    console.log("[AUTH-E2E] AuthScreen rendered cleanly (did not bypass to Dashboard).");

    // 3. Show/Hide password toggle check
    assert.strictEqual(await evalUI("document.querySelector('#auth-password').type"), "password");
    await evalUI("document.querySelector('button[aria-label=\"Show password\"]').click()");
    assert.strictEqual(await evalUI("document.querySelector('#auth-password').type"), "text");
    await evalUI("document.querySelector('button[aria-label=\"Hide password\"]').click()");
    assert.strictEqual(await evalUI("document.querySelector('#auth-password').type"), "password");
    console.log("[AUTH-E2E] Show/Hide password toggle verified.");

    // 4. Client form validation check on Create Account
    await evalUI("Array.from(document.querySelectorAll('button')).find(b => b.textContent.trim() === 'Create Account')?.click()");
    await waitFor(() => evalUI("Boolean(document.querySelector('#auth-full-name'))"), 3000);
    await evalUI(setReactInputScript("#auth-full-name", "A"));
    await evalUI(setReactInputScript("#auth-email", "not-an-email"));
    await evalUI(setReactInputScript("#auth-password", "123"));
    await evalUI("document.querySelector('button[type=\"submit\"]').click()");
    await waitFor(
      () => evalUI("document.querySelector('[role=\"alert\"]')?.innerText.includes('full name')"),
      3000
    );
    console.log("[AUTH-E2E] Form validation verified.");

    // 5. Real Supabase invalid credentials check (Sign In mode)
    await evalUI("Array.from(document.querySelectorAll('button')).find(b => b.textContent.trim() === 'Sign In')?.click()");
    await waitFor(() => evalUI("!document.querySelector('#auth-full-name')"), 3000);
    await evalUI(setReactInputScript("#auth-email", "nonexistent-voxa-user@example.com"));
    await evalUI(setReactInputScript("#auth-password", "WrongPass123!"));
    await evalUI("document.querySelector('button[type=\"submit\"]').click()");
    await waitFor(
      () => evalUI("Boolean(document.querySelector('[role=\"alert\"]')?.innerText.trim())"),
      15000
    );
    const invalidMsg = await evalUI("document.querySelector('[role=\"alert\"]').innerText");
    console.log("[AUTH-E2E] Real Supabase invalid-credentials error verified:", invalidMsg);

    // 6. Optional live signup / confirmed login + session persistence + logout test
    const loginEmail = process.env.TEST_AUTH_EMAIL || "";
    const loginPassword = process.env.TEST_AUTH_PASSWORD || "";
    const testSignupEmail = process.env.TEST_AUTH_SIGNUP_EMAIL || "";

    if (testSignupEmail) {
      await evalUI("Array.from(document.querySelectorAll('button')).find(b => b.textContent.trim() === 'Create Account')?.click()");
      await waitFor(() => evalUI("Boolean(document.querySelector('#auth-full-name'))"), 3000);
      await evalUI(setReactInputScript("#auth-full-name", "Voxa QA Tester"));
      await evalUI(setReactInputScript("#auth-email", testSignupEmail));
      await evalUI(setReactInputScript("#auth-password", "VoxaStage1Test!2026"));
      await evalUI("document.querySelector('button[type=\"submit\"]').click()");
      await waitFor(
        () =>
          evalUI(
            "Boolean(document.querySelector('[role=\"status\"]')) || document.body.innerText.includes(\"Today's focus\") || Boolean(document.querySelector('[role=\"alert\"]'))"
          ),
        20000
      );
      const signupStatus = await evalUI(
        "document.querySelector('[role=\"status\"]')?.innerText || document.querySelector('[role=\"alert\"]')?.innerText || 'AUTHENTICATED_DASHBOARD'"
      );
      console.log("[AUTH-E2E] Real Supabase signup outcome:", signupStatus);
    }

    if (loginEmail && loginPassword) {
      // Ensure Sign In tab if still on AuthScreen
      const onAuthScreen = await evalUI("Boolean(document.querySelector('#auth-email'))");
      if (onAuthScreen) {
        await evalUI("Array.from(document.querySelectorAll('button')).find(b => b.textContent.trim() === 'Sign In')?.click()");
        await waitFor(() => evalUI("!document.querySelector('#auth-full-name')"), 3000);
        await evalUI(setReactInputScript("#auth-email", loginEmail));
        await evalUI(setReactInputScript("#auth-password", loginPassword));
        await evalUI("document.querySelector('button[type=\"submit\"]').click()");
      }

      await waitFor(
        () => evalUI("document.body.innerText.includes(\"Today's focus\")"),
        20000
      );
      console.log("[AUTH-E2E] Authenticated Dashboard opened.");

      // Verify DPAPI vault persisted session & restores across window reload
      const restored = await authService.restoreSession();
      assert.strictEqual(restored.authenticated, true);
      assert.strictEqual("refresh_token" in restored, false);
      await evalUI("window.location.reload()");
      await waitFor(
        () => evalUI("document.body.innerText.includes(\"Today's focus\")"),
        15000
      );
      console.log("[AUTH-E2E] Session restoration across reload verified.");

      // Verify Logout returns cleanly to AuthScreen
      await authService.logout();
      await waitFor(
        () => evalUI("document.body.innerText.includes('Sign in to Voxa') && Boolean(document.querySelector('#auth-email'))"),
        10000
      );
      console.log("[AUTH-E2E] Logout returned cleanly to AuthScreen.");
    }

    assert.strictEqual(
      consoleErrors.length,
      0,
      `Unexpected renderer console errors: ${consoleErrors.join(" | ")}`
    );

    await performCleanShutdown();
    console.log("[AUTH-E2E] Electron Auth UI checks PASSED.");
  } catch (err) {
    console.error("[AUTH-E2E] FAILED:", err);
    await performCleanShutdown();
    process.exit(1);
  }
}

module.exports = { runAuthE2ETest };
