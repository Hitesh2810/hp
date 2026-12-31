const { spawn } = require("node:child_process");
const fs = require("node:fs");
const path = require("node:path");
const crypto = require("node:crypto");

const HEALTH_URL = "http://127.0.0.1:8765/health";
let childProcess;
let startupPromise;
let localAgentToken;
let onStatusChange = () => {};
let logStream;
let stopping = false;

function getAgentDirectory() {
  const candidates = [
    process.env.HP_LOCAL_AGENT_PATH,
    process.resourcesPath
      ? path.join(process.resourcesPath, "local-agent")
      : undefined,
    path.resolve(__dirname, "..", "..", "local-agent"),
  ].filter(Boolean);
  return candidates.find((candidate) => fs.existsSync(path.join(candidate, "main.py")));
}

function getPythonCommand() {
  if (process.env.HP_PYTHON_EXECUTABLE) {
    return { command: process.env.HP_PYTHON_EXECUTABLE, prefix: [] };
  }
  return process.platform === "win32"
    ? { command: "py", prefix: ["-3"] }
    : { command: "python3", prefix: [] };
}

function writeLog(message) {
  const line = `[${new Date().toISOString()}] ${message}\n`;
  console.error(line.trimEnd());
  logStream?.write(line);
}

async function isAgentReady() {
  try {
    const response = await fetch(HEALTH_URL, { signal: AbortSignal.timeout(1000) });
    if (!response.ok) return false;
    const data = await response.json();
    if (data.status !== "ok" || data.authentication_configured !== true || !localAgentToken) return false;
    const authenticated = await fetch("http://127.0.0.1:8765/apps/search", {
      headers: { Authorization: `Bearer ${localAgentToken}` },
      signal: AbortSignal.timeout(1000),
    });
    return authenticated.status === 200 || authenticated.status === 409;
  } catch {
    return false;
  }
}

async function waitForAgent(child) {
  for (let attempt = 0; attempt < 30; attempt += 1) {
    if (await isAgentReady()) return;
    if (child.exitCode !== null || child.signalCode !== null) {
      throw new Error("The HP local agent exited during startup. Check local-agent.log.");
    }
    await new Promise((resolve) => setTimeout(resolve, 500));
  }
  throw new Error("The HP local agent did not become ready within 15 seconds.");
}

async function startAgent() {
  if (await isAgentReady()) return;
  if (childProcess && childProcess.exitCode === null) {
    await waitForAgent(childProcess);
    return;
  }

  const directory = getAgentDirectory();
  if (!directory) {
    throw new Error("Could not find local-agent/main.py. Set HP_LOCAL_AGENT_PATH to that folder.");
  }

  const python = getPythonCommand();
  localAgentToken = process.env.HP_LOCAL_AGENT_TOKEN || crypto.randomBytes(32).toString("hex");
  const child = spawn(
    python.command,
    [...python.prefix, "-m", "uvicorn", "main:app", "--app-dir", directory, "--host", "127.0.0.1", "--port", "8765"],
    {
      cwd: directory,
      env: { ...process.env, HP_LOCAL_AGENT_TOKEN: localAgentToken, PYTHONUNBUFFERED: "1" },
      windowsHide: true,
      stdio: ["ignore", "pipe", "pipe"],
    },
  );
  childProcess = child;
  child.stdout.on("data", (chunk) => writeLog(chunk.toString().trimEnd()));
  child.stderr.on("data", (chunk) => writeLog(chunk.toString().trimEnd()));
  child.on("error", (error) => {
    writeLog(`Could not start local agent: ${error.message}`);
    if (childProcess === child) childProcess = undefined;
    onStatusChange("offline");
  });
  child.on("close", (code, signal) => {
    writeLog(`Local agent exited (code=${code}, signal=${signal}).`);
    if (childProcess === child) childProcess = undefined;
    if (!stopping) onStatusChange("offline");
  });

  onStatusChange("starting");
  await waitForAgent(child);
  onStatusChange("online");
  writeLog("HP local agent is ready.");
}

function ensureLocalAgent() {
  if (!startupPromise) {
    startupPromise = startAgent()
      .catch((error) => {
        onStatusChange("offline");
        writeLog(error.message);
        throw error;
      })
      .finally(() => {
        startupPromise = undefined;
      });
  }
  return startupPromise;
}

function initializeLocalAgent({ userDataPath, onStatus }) {
  stopping = false;
  onStatusChange = onStatus;
  localAgentToken = process.env.HP_LOCAL_AGENT_TOKEN || crypto.randomBytes(32).toString("hex");
  fs.mkdirSync(userDataPath, { recursive: true });
  logStream = fs.createWriteStream(path.join(userDataPath, "local-agent.log"), { flags: "a" });
}

function getLocalAgentToken() {
  return localAgentToken || process.env.HP_LOCAL_AGENT_TOKEN || "";
}

function stopLocalAgent() {
  stopping = true;
  if (childProcess && childProcess.exitCode === null) {
    writeLog("Stopping local agent.");
    childProcess.kill();
  }
  childProcess = undefined;
  logStream?.end();
  logStream = undefined;
}

module.exports = {
  ensureLocalAgent,
  getLocalAgentToken,
  initializeLocalAgent,
  isAgentReady,
  stopLocalAgent,
};
