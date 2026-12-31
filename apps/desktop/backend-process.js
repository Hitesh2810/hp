const { spawn } = require("node:child_process");
const fs = require("node:fs");
const path = require("node:path");

const API_URL = "http://127.0.0.1:8000/api/v1/health";
const STARTUP_ATTEMPTS = 30;
const STARTUP_DELAY_MS = 500;

let backendProcess;
let startupPromise;
let logStream;
let lastBackendError = "";
let onStatusChange = () => {};
let stopping = false;
let userDataDirectory;
let localAgentToken = "";

function getBackendDirectory() {
  const candidates = [
    process.env.HP_BACKEND_PATH,
    appResourcePath(),
    path.resolve(__dirname, "..", "..", "backend"),
  ].filter(Boolean);

  return candidates.find((candidate) =>
    fs.existsSync(path.join(candidate, "app", "main.py")),
  );
}

function appResourcePath() {
  return process.resourcesPath
    ? path.join(process.resourcesPath, "backend")
    : undefined;
}

function getPythonCommand() {
  if (process.env.HP_PYTHON_EXECUTABLE) {
    return { command: process.env.HP_PYTHON_EXECUTABLE, prefix: [] };
  }
  if (process.platform === "win32") {
    return { command: "py", prefix: ["-3"] };
  }
  return { command: "python3", prefix: [] };
}

function setStatus(status) {
  onStatusChange(status);
}

async function isApiReady() {
  try {
    const response = await fetch(API_URL, { signal: AbortSignal.timeout(1200) });
    if (!response.ok) return false;
    const data = await response.json();
    return data.status === "ok";
  } catch {
    return false;
  }
}

function writeLog(message) {
  const line = `[${new Date().toISOString()}] ${message}\n`;
  console.error(line.trimEnd());
  logStream?.write(line);
}

function startProcess(backendDirectory, userDataPath) {
  const python = getPythonCommand();
  const databasePath = path.join(userDataPath, "hp.db").replace(/\\/g, "/");
  const child = spawn(
    python.command,
    [
      ...python.prefix,
      "-m",
      "uvicorn",
      "app.main:app",
      "--host",
      "127.0.0.1",
      "--port",
      "8000",
    ],
    {
      cwd: backendDirectory,
      env: {
        ...process.env,
        ...(localAgentToken ? { HP_LOCAL_AGENT_TOKEN: localAgentToken } : {}),
        HP_DATABASE_URL: process.env.HP_DATABASE_URL || `sqlite+aiosqlite:///${databasePath}`,
        PYTHONUNBUFFERED: "1",
      },
      windowsHide: true,
      stdio: ["ignore", "pipe", "pipe"],
    },
  );

  backendProcess = child;
  child.stdout.on("data", (chunk) => writeLog(chunk.toString().trimEnd()));
  child.stderr.on("data", (chunk) => writeLog(chunk.toString().trimEnd()));
  child.on("error", (error) => {
    lastBackendError = error.message;
    writeLog(`Could not start the local API: ${error.message}`);
    if (backendProcess === child) backendProcess = undefined;
    setStatus("offline");
  });
  child.on("close", (code, signal) => {
    writeLog(`Local API exited (code=${code}, signal=${signal}).`);
    if (code !== 0 && !stopping) {
      lastBackendError = `The Python API exited with code ${code}. Check the backend log for details.`;
    }
    if (backendProcess === child) backendProcess = undefined;
    if (!stopping) setStatus("offline");
  });

  return child;
}

async function waitForApi(child) {
  for (let attempt = 0; attempt < STARTUP_ATTEMPTS; attempt += 1) {
    if (await isApiReady()) return;
    if (lastBackendError) throw new Error(lastBackendError);
    if (child.exitCode !== null || child.signalCode !== null) {
      throw new Error(
        lastBackendError ||
          "The Python API exited during startup. Check Python and backend dependencies.",
      );
    }
    await new Promise((resolve) => setTimeout(resolve, STARTUP_DELAY_MS));
  }
  throw new Error("The local API did not become ready within 15 seconds.");
}

async function startBackend() {
  if (await isApiReady()) {
    setStatus("online");
    return;
  }

  if (backendProcess && backendProcess.exitCode === null) {
    setStatus("starting");
    await waitForApi(backendProcess);
    setStatus("online");
    return;
  }

  const backendDirectory = getBackendDirectory();
  if (!backendDirectory) {
    throw new Error(
      "Could not find backend/app/main.py. Set HP_BACKEND_PATH to the backend folder.",
    );
  }

  const python = getPythonCommand();
  lastBackendError = "";
  setStatus("starting");
  writeLog(`Starting API from ${backendDirectory} using ${python.command}.`);
  const child = startProcess(backendDirectory, userDataDirectory);
  await waitForApi(child);
  setStatus("online");
  writeLog("Local API is ready.");
}

function ensureBackend() {
  if (!startupPromise) {
    startupPromise = startBackend()
      .catch((error) => {
        setStatus("offline");
        writeLog(error.message);
        throw error;
      })
      .finally(() => {
        startupPromise = undefined;
      });
  }
  return startupPromise;
}

function initializeBackend({ userDataPath, onStatus, agentToken }) {
  stopping = false;
  onStatusChange = onStatus;
  userDataDirectory = userDataPath;
  localAgentToken = agentToken || "";
  fs.mkdirSync(userDataPath, { recursive: true });
  logStream = fs.createWriteStream(path.join(userDataPath, "backend.log"), {
    flags: "a",
  });
}

function stopBackend() {
  stopping = true;
  if (backendProcess && backendProcess.exitCode === null) {
    writeLog("Stopping local API.");
    backendProcess.kill();
  }
  backendProcess = undefined;
  logStream?.end();
  logStream = undefined;
}

module.exports = {
  ensureBackend,
  initializeBackend,
  isApiReady,
  stopBackend,
};
