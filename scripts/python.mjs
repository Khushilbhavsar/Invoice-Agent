// Runs the backend's own Python (backend/.venv) with the given arguments.
// Windows and macOS/Linux keep it in different folders, so npm scripts call this file instead.
import { spawn } from "node:child_process";
import { existsSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const backend = join(dirname(fileURLToPath(import.meta.url)), "..", "backend");
const python =
  process.platform === "win32"
    ? join(backend, ".venv", "Scripts", "python.exe")
    : join(backend, ".venv", "bin", "python");

if (!existsSync(python)) {
  console.error("backend/.venv is missing. Follow the setup steps in README.md first.");
  process.exit(1);
}

const child = spawn(python, process.argv.slice(2), { cwd: backend, stdio: "inherit" });
child.on("exit", (code) => process.exit(code ?? 1));
for (const signal of ["SIGINT", "SIGTERM"]) process.on(signal, () => child.kill(signal));
