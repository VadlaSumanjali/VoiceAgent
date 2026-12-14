const { spawn } = require("child_process");
const path = require("path");
const electronPath = require("electron");

const env = { ...process.env };
// Unset ELECTRON_RUN_AS_NODE when launched from Electron-based IDE terminals.
delete env.ELECTRON_RUN_AS_NODE;

const args = [path.resolve(__dirname, ".."), ...process.argv.slice(2)];

const child = spawn(electronPath, args, {
  stdio: "inherit",
  env,
  windowsHide: false,
});

child.on("exit", (code, signal) => {
  if (signal) {
    process.kill(process.pid, signal);
    return;
  }
  process.exit(code ?? 0);
});
