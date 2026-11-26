// Comet desktop shell.
//
// Starts the Python web UI (webui.py) on a free loopback port, waits for it
// to say it is listening, and shows it in an Electron window. Closing the
// window stops the server and everything it started.
//
// The Python interpreter is python\python.exe beside the exe when there is
// one (the standalone installer), else `python` on Windows and `python3`
// elsewhere; set COMET_PYTHON to use another one.
//
// Packaged (Comet.exe), the Python code is not inside the app: the exe
// lives in desktop/dist/ and finds the Comet folder by looking upward
// for webui.py. Installed (installer.nsi), a root.txt beside the exe names
// the folder instead. The Linux, Raspberry Pi and Mac builds (scripts/make-unix.js)
// carry the code in resources/comet and run it from a copy in the user's
// data folder, where sessions and settings stay across updates.
// COMET_ROOT overrides all of these.
//
// Updates (installed copies only): a newer dist/Comet-Setup-<version>.exe in the Comet
// folder (npm run release) is found at start and every 10 minutes; the page then shows "Relaunch
// to update", which runs that installer silently and opens the new version.

const { app, BrowserWindow, shell, dialog, ipcMain } = require("electron");
const { spawn, execFile } = require("child_process");
const fs = require("fs");
const net = require("net");
const path = require("path");

// CREATE_NO_WINDOW flag for Windows (hides console window)
const CREATE_NO_WINDOW = process.platform === "win32" ? 0x08000000 : 0;

// The code a Linux/Mac build carries, copied to <user data>/app when it is new or changed. Only
// the code is replaced: agent-workspace (sessions, settings, memory), mcp.json and .env stay.
function unpackBundledCode() {
  const bundled = path.join(process.resourcesPath || "", "comet");
  if (process.platform === "win32" || !fs.existsSync(path.join(bundled, "webui.py"))) return null;
  const dest = path.join(app.getPath("userData"), "app");
  const stamp = (dir) => { try { return fs.readFileSync(path.join(dir, ".bundle-version"), "utf8"); } catch (_) { return ""; } };
  if (!fs.existsSync(path.join(dest, "webui.py")) || stamp(dest) !== stamp(bundled)) {
    const KEEP = new Set(["agent-workspace", "mcp.json", ".env"]);
    fs.mkdirSync(dest, { recursive: true });
    for (const name of fs.readdirSync(dest)) {
      if (!KEEP.has(name)) fs.rmSync(path.join(dest, name), { recursive: true, force: true });
    }
    fs.cpSync(bundled, dest, { recursive: true });
  }
  return dest;
}

function findRoot() {
  if (process.env.COMET_ROOT) return path.resolve(process.env.COMET_ROOT);
  const unpacked = unpackBundledCode();
  if (unpacked) return unpacked;
  try {
    const named = fs.readFileSync(path.join(path.dirname(process.execPath), "root.txt"), "utf8").trim();
    if (named && fs.existsSync(path.join(named, "webui.py"))) return named;
  } catch (e) { /* not installed: look upward */ }
  for (const start of [path.dirname(process.execPath), __dirname]) {
    let dir = start;
    for (;;) {
      if (fs.existsSync(path.join(dir, "webui.py"))) return dir;
      const up = path.dirname(dir);
      if (up === dir) break;
      dir = up;
    }
  }
  return path.resolve(__dirname, "..");
}

const ROOT = findRoot();
const ICON = path.join(__dirname, "build", "icon.png");

// Detect bundled dependencies
// the standalone installer (scripts/make-standalone.js) puts its own Python beside the exe
const BUNDLED_PYTHON = path.join(path.dirname(process.execPath), "python", "python.exe");
const BUNDLED_NODE = path.join(path.dirname(process.execPath), "node", "node.exe");
const BUNDLED_LLAMA_SERVER = path.join(path.dirname(process.execPath), "llama-server", "llama-server.exe");

const HAS_BUNDLED_PYTHON = fs.existsSync(BUNDLED_PYTHON);
const HAS_BUNDLED_NODE = fs.existsSync(BUNDLED_NODE);
const HAS_BUNDLED_LLAMA_SERVER = fs.existsSync(BUNDLED_LLAMA_SERVER);
const HAS_BUNDLED = HAS_BUNDLED_PYTHON || HAS_BUNDLED_NODE || HAS_BUNDLED_LLAMA_SERVER || ROOT.startsWith(app.getPath("userData"));   // a standalone or Linux/Mac build
const SHIPPED = HAS_BUNDLED;

// Opened from the Finder or a desktop menu, the app gets a short PATH (/usr/bin:/bin on a Mac), so
// the usual homes of Python, git and node are added: Homebrew, python.org, ~/.local/bin.
const EXTRA_PATH = process.platform === "win32" ? [] : ["/opt/homebrew/bin", "/usr/local/bin",
  "/Library/Frameworks/Python.framework/Versions/Current/bin", path.join(require("os").homedir(), ".local", "bin")]
  .filter((dir) => fs.existsSync(dir) && !(process.env.PATH || "").split(":").includes(dir));
const UNIX_PATH = [...EXTRA_PATH, process.env.PATH || "/usr/bin:/bin"].join(":");

function unixPython() {   // the first python3 on that PATH; a Mac's /usr/bin/python3 is last (it may be the Xcode stub)
  for (const dir of UNIX_PATH.split(":")) {
    if (dir === "/usr/bin" && process.platform === "darwin") continue;
    if (fs.existsSync(path.join(dir, "python3"))) return path.join(dir, "python3");
  }
  return "python3";
}

// Bundled Node.js for freellmapi
function findBundledNode() {
  if (HAS_BUNDLED_NODE) return BUNDLED_NODE;
  if (process.platform === "win32") {
    for (const dir of [
      path.join(process.env.LOCALAPPDATA || "", "Programs", "node", "node.exe"),
      path.join(process.env.PROGRAMFILES || "", "nodejs", "node.exe"),
    ]) {
      if (fs.existsSync(dir)) return dir;
    }
  }
  return "node";
}

const NODE = process.env.COMET_NODE || findBundledNode();
const PYTHON = process.env.COMET_PYTHON || (HAS_BUNDLED_PYTHON ? BUNDLED_PYTHON
  : (process.platform === "win32" ? "python" : unixPython()));

const START_TIMEOUT_MS = 60000;
const SERVICE_START_TIMEOUT_MS = 120000;  // For local model runners

let server = null;
let serverLog = "";
let win = null;
let quitting = false;
let serverUrl = null;   // set once the server answers; until then the window shows SPLASH
let pendingUpdate = null;   // { version, file } of a newer installer, once one is found

// Service processes
let freellmapiProcess = null;
let ollamaProcess = null;
let lmstudioProcess = null;
let llamaServerProcess = null;
let freellmapiUrl = null;
let ollamaUrl = null;
let lmstudioUrl = null;
let llamaServerUrl = null;
let serviceStartTimes = {};  // Track start times for timeout

const INSTALLED = fs.existsSync(path.join(path.dirname(process.execPath), "root.txt"));
const UPDATE_EVERY_MS = 10 * 60 * 1000;

// Service configuration
const SERVICE_PORTS = {
  freellmapi: 3000,
  ollama: 11434,
  lmstudio: 1234,
  llamaServer: 8090,
};

function newer(a, b) {   // is version a newer than b ("1.2.3")
  const x = a.split(".").map(Number), y = b.split(".").map(Number);
  for (let i = 0; i < 3; i++) if ((x[i] || 0) !== (y[i] || 0)) return (x[i] || 0) > (y[i] || 0);
  return false;
}

function findUpdate() {
  const dir = path.join(ROOT, "desktop", "dist");
  let best = null;
  try {
    for (const name of fs.readdirSync(dir)) {
      const m = /^Comet-Setup-(\d+\.\d+\.\d+)\.exe$/.exec(name);
      if (m && newer(m[1], best ? best.version : app.getVersion())) best = { version: m[1], file: path.join(dir, name) };
    }
  } catch (_) { /* no builds yet */ }
  return best;
}

function checkForUpdate() {
  if (!INSTALLED) return;   // a copy run from the folder itself is updated by building it
  const found = findUpdate();
  if (!found || (pendingUpdate && pendingUpdate.version === found.version)) return;
  pendingUpdate = found;
  if (win && serverUrl) win.webContents.send("update-ready", found.version);
}

// Choose a folder with the system's own folder picker (the page's chooser is the fallback in a browser).
ipcMain.handle("pick-folder", async (_event, start) => {
  const result = await dialog.showOpenDialog(win, {
    title: "Choose the folder to work in",
    buttonLabel: "Work in this folder",
    defaultPath: typeof start === "string" && start ? start : app.getPath("documents"),
    properties: ["openDirectory", "createDirectory"],
  });
  return result.canceled || !result.filePaths.length ? "" : result.filePaths[0];
});

ipcMain.on("install-update", () => {
  if (!pendingUpdate || !fs.existsSync(pendingUpdate.file)) return;
  // the installer waits for this app to close, replaces it, and opens the new one
  spawn(pendingUpdate.file, ["/S", "/RELAUNCH", `/D=${path.dirname(process.execPath)}`],
    { detached: true, stdio: "ignore", windowsHide: true }).unref();
  quitting = true;
  stopServer();
  app.quit();
});

// Splash screen with service startup progress
function createSplashHtml(message = "Starting Comet…", services = []) {
  const serviceHtml = services.map(s => {
    const statusColor = s.status === "running" ? "#4ec9b0" :
                        s.status === "starting" ? "#d26a43" :
                        s.status === "error" ? "#f44747" : "#6a6a6a";
    return `<div style="display:flex;align-items:center;gap:8px;width:100%;max-width:300px;">
      <span style="width:12px;height:12px;border-radius:50%;background:${statusColor};flex-shrink:0"></span>
      <span style="font-size:12px;color:#9b9384;">${s.name}</span>
    </div>`;
  }).join("");

  return "data:text/html;charset=utf-8," + encodeURIComponent(`<!doctype html><html><head>
<meta charset="utf-8"><title>Comet</title><style>
html,body{height:100%;margin:0;background:#15130f;color:#9b9384;font:14px system-ui,sans-serif}
body{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:18px}
svg{width:72px;height:72px}
p{margin:0;letter-spacing:.02em;animation:pulse 1.6s ease-in-out infinite}
.services{display:flex;flex-direction:column;gap:6px;margin-top:16px;padding:0 20px}
@keyframes pulse{50%{opacity:.45}}</style></head><body>
<svg viewBox="0 0 32 32"><rect width="32" height="32" rx="8" fill="#1f1c17"/><path d="M11 11l-5 5 5 5M21 11l5 5-5 5"
fill="none" stroke="#d26a43" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/></svg>
<p>${message}</p>
<div class="services">${serviceHtml}</div></body></html>`);
}

function updateSplash(message, services) {
  if (win && !serverUrl) {
    win.loadURL(createSplashHtml(message, services));
  }
}

// Initial splash screen (data URL)
const SPLASH = createSplashHtml("Starting Comet…", [
  { name: "Python", status: "waiting" },
  { name: "Node.js", status: "waiting" },
  { name: "llama-server", status: "waiting" },
  { name: "freellmapi", status: "waiting" },
  { name: "Ollama", status: "waiting" },
  { name: "LM Studio", status: "waiting" },
  { name: "llama-server", status: "waiting" },
]);

// The same port every launch when it is free: the page's address stays the same, so its cache
// (fonts, scripts) and what it keeps in browser storage carry over from one launch to the next.
const PREFERRED_PORT = 47811;

function freePort(port = PREFERRED_PORT) {
  return new Promise((resolve, reject) => {
    const probe = net.createServer();
    probe.unref();
    probe.on("error", (err) => (port ? freePort(0).then(resolve, reject) : reject(err)));
    probe.listen(port, "127.0.0.1", () => {
      const { port } = probe.address();
      probe.close(() => resolve(port));
    });
  });
}

function waitForPort(host, port, timeoutMs = 30000) {
  const start = Date.now();
  return new Promise((resolve, reject) => {
    const tryConnect = () => {
      const socket = net.createConnection({ host, port }, () => {
        socket.destroy();
        resolve(true);
      });
      socket.on("error", () => {
        if (Date.now() - start > timeoutMs) {
          reject(new Error(`Timeout waiting for ${host}:${port}`));
        } else {
          setTimeout(tryConnect, 500);
        }
      });
    };
    tryConnect();
  });
}

async function startFreellmapi() {
  const port = SERVICE_PORTS.freellmapi;
  freellmapiUrl = `http://127.0.0.1:${port}`;

  // Check if already running
  try {
    await waitForPort("127.0.0.1", port, 2000);
    return { state: "running", url: freellmapiUrl, pid: "existing" };
  } catch (_) {
    // Not running, start it
  }

  const freellmapiDir = path.join(ROOT, "freellmapi");
  const serverJs = path.join(freellmapiDir, "server.js");

  if (!fs.existsSync(serverJs)) {
    return { state: "not_found", message: "freellmapi not installed" };
  }

  // Check if node_modules exists
  if (!fs.existsSync(path.join(freellmapiDir, "node_modules"))) {
    return { state: "not_installed", message: "freellmapi dependencies not installed" };
  }

  const env = { ...process.env, NODE_ENV: "production", PORT: String(port) };
  if (HAS_BUNDLED_PYTHON) {
    env.PATH = `${path.dirname(BUNDLED_PYTHON)};${env.PATH || ""}`;
  }
  if (process.platform !== "win32") {
    env.PATH = UNIX_PATH;
  }

  return new Promise((resolve) => {
    freellmapiProcess = spawn(NODE, [serverJs], {
      cwd: freellmapiDir,
      env,
      windowsHide: true,
      detached: process.platform !== "win32",
      stdio: ["ignore", "pipe", "pipe"],
    });

    serviceStartTimes.freellmapi = Date.now();
    let output = "";

    const onData = (chunk) => {
      output += chunk.toString();
    };

    freellmapiProcess.stdout.on("data", onData);
    freellmapiProcess.stderr.on("data", onData);

    freellmapiProcess.on("error", (err) => {
      resolve({ state: "error", error: err.message });
    });

    freellmapiProcess.on("exit", (code) => {
      freellmapiProcess = null;
      if (!quitting) {
        resolve({ state: "exited", exit: code, output: output.slice(-2000) });
      }
    });

    // Wait for health check
    const checkHealth = async () => {
      const startTime = Date.now();
      while (Date.now() - startTime < 30000) {
        try {
          await waitForPort("127.0.0.1", port, 2000);
          resolve({ state: "running", url: freellmapiUrl, pid: freellmapiProcess.pid });
          return;
        } catch (_) {
          if (freellmapiProcess === null || Date.now() - serviceStartTimes.freellmapi > SERVICE_START_TIMEOUT_MS) {
            resolve({ state: "timeout", output: output.slice(-2000) });
            return;
          }
          await new Promise(r => setTimeout(r, 500));
        }
      }
      resolve({ state: "timeout", output: output.slice(-2000) });
    };

    checkHealth();
  });
}

async function startOllama() {
  const port = SERVICE_PORTS.ollama;
  ollamaUrl = `http://127.0.0.1:${port}`;

  // Check if already running
  try {
    await waitForPort("127.0.0.1", port, 2000);
    return { state: "running", url: ollamaUrl, pid: "existing" };
  } catch (_) {
    // Not running, try to start
  }

  let binary = "ollama";
  if (process.platform === "win32") {
    binary = "ollama.exe";
    for (const dir of [
      path.join(process.env.LOCALAPPDATA || "", "Programs", "Ollama", "ollama.exe"),
      path.join(process.env.PROGRAMFILES || "", "Ollama", "ollama.exe"),
    ]) {
      if (fs.existsSync(dir)) {
        binary = dir;
        break;
      }
    }
  } else {
    binary = "ollama";
  }

  const env = { ...process.env };
  if (HAS_BUNDLED_PYTHON) {
    env.PATH = `${path.dirname(BUNDLED_PYTHON)};${env.PATH || ""}`;
  }
  if (process.platform !== "win32") {
    env.PATH = UNIX_PATH;
  }

  return new Promise((resolve) => {
    const flags = process.platform === "win32" ? CREATE_NO_WINDOW : 0;
    ollamaProcess = spawn(binary, ["serve"], {
      env,
      windowsHide: true,
      detached: process.platform !== "win32",
      stdio: ["ignore", "pipe", "pipe"],
    });

    serviceStartTimes.ollama = Date.now();
    let output = "";

    const onData = (chunk) => {
      output += chunk.toString();
    };

    ollamaProcess.stdout.on("data", onData);
    ollamaProcess.stderr.on("data", onData);

    ollamaProcess.on("error", (err) => {
      resolve({ state: "error", error: err.message });
    });

    ollamaProcess.on("exit", (code) => {
      ollamaProcess = null;
      if (!quitting) {
        resolve({ state: "exited", exit: code, output: output.slice(-2000) });
      }
    });

    // Wait for health check
    const checkHealth = async () => {
      const startTime = Date.now();
      while (Date.now() - startTime < 60000) {
        try {
          await waitForPort("127.0.0.1", port, 2000);
          resolve({ state: "running", url: ollamaUrl, pid: ollamaProcess.pid });
          return;
        } catch (_) {
          if (ollamaProcess === null || Date.now() - serviceStartTimes.ollama > SERVICE_START_TIMEOUT_MS) {
            resolve({ state: "timeout", output: output.slice(-2000) });
            return;
          }
          await new Promise(r => setTimeout(r, 500));
        }
      }
      resolve({ state: "timeout", output: output.slice(-2000) });
    };

    checkHealth();
  });
}

async function startLMStudio() {
  const port = SERVICE_PORTS.lmstudio;
  lmstudioUrl = `http://127.0.0.1:${port}`;

  // LM Studio runs as a GUI app with local server - check if running
  try {
    await waitForPort("127.0.0.1", port, 2000);
    return { state: "running", url: lmstudioUrl, pid: "existing", message: "LM Studio server is running" };
  } catch (_) {
    return { state: "not_started", message: "Start LM Studio app and enable 'Local Server' in settings" };
  }
}

async function startLlamaServer() {
  const port = SERVICE_PORTS.llamaServer;
  llamaServerUrl = `http://127.0.0.1:${port}`;

  // Check if already running
  try {
    await waitForPort("127.0.0.1", port, 2000);
    return { state: "running", url: llamaServerUrl, pid: "existing" };
  } catch (_) {
    // Not running, we don't auto-start llama-server since it needs a model
    return { state: "not_started", message: "llama-server starts per-model via Models class" };
  }
}

async function startAllServices() {
  const services = [
    { name: "freellmapi", start: startFreellmapi },
    { name: "ollama", start: startOllama },
    { name: "lmstudio", start: startLMStudio },
    { name: "llama-server", start: startLlamaServer },
  ];

  const results = {};
  const serviceStatus = [];

  // Initial splash
  updateSplash("Starting services…", services.map(s => ({ name: s.name, status: "waiting" })));

  for (const svc of services) {
    // Update splash to show this service starting
    const statusCopy = serviceStatus.map(s => ({ ...s }));
    const idx = statusCopy.findIndex(s => s.name === svc.name);
    if (idx >= 0) statusCopy[idx].status = "starting";
    else statusCopy.push({ name: svc.name, status: "starting" });
    updateSplash(`Starting ${svc.name}…`, statusCopy);

    try {
      const result = await svc.start();
      results[svc.name] = result;

      // Update status
      const statusIdx = statusCopy.findIndex(s => s.name === svc.name);
      if (statusIdx >= 0) {
        statusCopy[statusIdx].status = result.state === "running" ? "running" : "error";
      }
      updateSplash(`Starting ${svc.name}…`, statusCopy);

      // Small delay between services
      await new Promise(r => setTimeout(r, 200));
    } catch (err) {
      results[svc.name] = { state: "error", error: err.message };
      const statusIdx = statusCopy.findIndex(s => s.name === svc.name);
      if (statusIdx >= 0) statusCopy[statusIdx].status = "error";
      updateSplash(`Starting ${svc.name}…`, statusCopy);
    }
  }

  return results;
}

function startServer(port) {
  return new Promise((resolve, reject) => {
    // a copy given to someone else starts new sessions in their home folder, not in Comet's own code
    const project = SHIPPED ? ["--project", require("os").homedir()] : [];
    server = spawn(PYTHON, ["-u", "webui.py", "--port", String(port), ...project], {
      cwd: ROOT,
      // with a bundled Python, `python` in the agent's shell commands is that one too
      env: { ...process.env, PYTHONIOENCODING: "utf-8",
        ...(HAS_BUNDLED_PYTHON && !process.env.COMET_PYTHON
          ? { PATH: `${path.dirname(BUNDLED_PYTHON)};${process.env.PATH || ""}` } : {}),
        ...(process.platform === "win32" ? {} : { PATH: UNIX_PATH }) },
      windowsHide: true,
      detached: process.platform !== "win32",   // its own process group, so stopServer can end all of it
    });
    if (!fs.existsSync(path.join(ROOT, "webui.py"))) {
      reject(new Error(`Comet's files were not found (looked for webui.py above ${path.dirname(process.execPath)}).\n` +
        "Keep Comet.exe inside the Comet folder, or set COMET_ROOT."));
      return;
    }
    const timer = setTimeout(() => reject(new Error("The server did not start within 60 seconds.")), START_TIMEOUT_MS);
    const onData = (chunk) => {
      const text = chunk.toString();
      serverLog = (serverLog + text).slice(-8000);
      process.stdout.write(text);
      if (/Web UI: http:\/\//.test(serverLog)) {
        clearTimeout(timer);
        resolve(`http://127.0.0.1:${port}/`);
      }
    };
    server.stdout.on("data", onData);
    server.stderr.on("data", onData);
    server.on("error", (err) => {
      clearTimeout(timer);
      reject(new Error(process.platform === "win32" || err.code !== "ENOENT"
        ? `Could not run "${PYTHON}": ${err.message}`
        : "Comet needs Python 3.10 or newer, and none was found.\n\n" + (process.platform === "darwin"
          ? "Install it from python.org (or: brew install python), then open Comet again."
          : "Install it (sudo apt install python3), then open Comet again.")));
    });
    server.on("exit", (code) => {
      clearTimeout(timer);
      server = null;
      if (!quitting) {
        reject(new Error(`The server stopped (exit code ${code}).`));
        if (win && serverUrl) restartServer(code);   // it was running: start it again, the page comes back as it was
      }
    });
  });
}

/* The server stopped while the window was open (it crashed, or was ended from outside): start it again
   on the same address and reload the page, which reopens the session, draft and panes it had. Three
   times in two minutes is a real problem, said as before. */
let restarts = [];
async function restartServer(code) {
  const now = Date.now();
  restarts = restarts.filter((t) => now - t < 120000);
  if (restarts.length >= 3) {
    dialog.showErrorBox("Comet stopped", `The server stopped (exit code ${code}) and would not stay running.\n\n${serverLog.slice(-2000)}`);
    quitting = true;
    app.quit();
    return;
  }
  restarts.push(now);
  const port = Number(new URL(serverUrl).port);
  try {
    const url = await startServer(port);
    serverUrl = url;
    if (win) win.loadURL(url);
  } catch (err) {
    if (!quitting && !server) {
      dialog.showErrorBox("Comet stopped", `The server stopped and could not start again: ${err.message}\n\n${serverLog.slice(-2000)}`);
      quitting = true;
      app.quit();
    }
  }
}

function stopServer() {
  if (!server) return;
  const pid = server.pid;
  server = null;
  if (process.platform === "win32") {
    // Stop the whole tree: the server starts model runners, shells and jobs.
    execFile("taskkill", ["/pid", String(pid), "/T", "/F"], () => {});
  } else {
    try { process.kill(-pid, "SIGTERM"); } catch (_) {   // the group: model runners, shells, jobs
      try { process.kill(pid, "SIGTERM"); } catch (_) {}
    }
  }
}

function stopService(processRef, name) {
  if (!processRef) return;
  const pid = processRef.pid;
  processRef = null;
  if (process.platform === "win32") {
    execFile("taskkill", ["/pid", String(pid), "/T", "/F"], () => {});
  } else {
    try { process.kill(-pid, "SIGTERM"); } catch (_) {
      try { process.kill(pid, "SIGTERM"); } catch (_) {}
    }
  }
}

function stopAllServices() {
  stopService(freellmapiProcess, "freellmapi");
  freellmapiProcess = null;
  stopService(ollamaProcess, "ollama");
  ollamaProcess = null;
  stopService(lmstudioProcess, "lmstudio");
  lmstudioProcess = null;
  stopService(llamaServerProcess, "llama-server");
  llamaServerProcess = null;
}

/* The window's size and place, kept for the next start (and after a crash). */
const WINDOW_FILE = () => path.join(app.getPath("userData"), "window.json");
function savedBounds() {
  try {
    const b = JSON.parse(fs.readFileSync(WINDOW_FILE(), "utf8"));
    const { screen } = require("electron");
    // only where a screen still is (a monitor may have been unplugged)
    const seen = b.width && screen.getAllDisplays().some((d) => {
      const a = d.workArea;
      return b.x < a.x + a.width - 100 && b.x + b.width > a.x + 100 && b.y >= a.y - 10 && b.y < a.y + a.height - 100;
    });
    return seen && b.width >= 720 && b.height >= 480 ? b : { maximized: !!b.maximized };
  } catch (_) {
    return {};
  }
}
function keepBounds() {
  if (!win || win.isMinimized()) return;
  try {
    // maximized: keep the size it comes back to, and that it was maximized
    const b = { ...win.getNormalBounds(), maximized: win.isMaximized() };
    fs.writeFileSync(WINDOW_FILE(), JSON.stringify(b));
  } catch (_) {}
}

function createWindow() {
  const saved = savedBounds();
  win = new BrowserWindow({
    width: saved.width || 1400,
    height: saved.height || 900,
    ...(saved.x !== undefined ? { x: saved.x, y: saved.y } : {}),
    minWidth: 720,
    minHeight: 480,
    title: "Comet",
    backgroundColor: "#15130f",
    icon: fs.existsSync(ICON) ? ICON : undefined,
    autoHideMenuBar: true,
    show: false,
    webPreferences: { contextIsolation: true, nodeIntegration: false, sandbox: true,
      preload: path.join(__dirname, "preload.js") },
  });
  win.removeMenu();
  win.once("ready-to-show", () => { if (saved.maximized) win.maximize(); win.show(); });
  let boundsTimer = null;
  const keepSoon = () => { clearTimeout(boundsTimer); boundsTimer = setTimeout(keepBounds, 500); };
  win.on("resize", keepSoon);
  win.on("move", keepSoon);
  win.on("maximize", keepBounds);
  win.on("unmaximize", keepBounds);
  win.on("close", keepBounds);
  // the page itself crashed: load it again (it reopens what was open)
  win.webContents.on("render-process-gone", (_e, details) => {
    if (details.reason !== "clean-exit" && win && serverUrl) setTimeout(() => win && win.loadURL(serverUrl), 500);
  });

  // Pages on the server stay in the window; anything else opens in the browser.
  const isLocal = (target) => serverUrl !== null && target.startsWith(serverUrl);
  win.webContents.setWindowOpenHandler(({ url: target }) => {
    // a session or pane opened in a window of its own looks like this one
    if (isLocal(target)) return { action: "allow", overrideBrowserWindowOptions: {
      autoHideMenuBar: true, backgroundColor: "#15130f", icon: fs.existsSync(ICON) ? ICON : undefined,
      webPreferences: { contextIsolation: true, nodeIntegration: false, sandbox: true } } };
    shell.openExternal(target);
    return { action: "deny" };
  });
  win.webContents.on("will-navigate", (event, target) => {
    if (!isLocal(target)) {
      event.preventDefault();
      shell.openExternal(target);
    }
  });
  win.webContents.on("before-input-event", (_event, input) => {
    if (input.type === "keyDown" && input.key === "F12") win.webContents.toggleDevTools();
    if (input.type === "keyDown" && input.control && input.key.toLowerCase() === "r") win.webContents.reload();
  });
  win.webContents.on("did-finish-load", () => {   // a reloaded page is told again
    if (pendingUpdate && serverUrl) win.webContents.send("update-ready", pendingUpdate.version);
  });
  win.on("closed", () => { win = null; });
  win.loadURL(SPLASH);
}

if (!app.requestSingleInstanceLock()) {
  app.quit();
} else {
  app.on("second-instance", () => {
    if (win) {
      if (win.isMinimized()) win.restore();
      win.focus();
    }
  });

  app.whenReady().then(async () => {
    createWindow();
    updateSplash("Detecting bundled dependencies…", [
      { name: "Python", status: HAS_BUNDLED_PYTHON ? "running" : "waiting" },
      { name: "Node.js", status: HAS_BUNDLED_NODE ? "running" : "waiting" },
      { name: "llama-server", status: HAS_BUNDLED_LLAMA_SERVER ? "running" : "waiting" },
      { name: "freellmapi", status: "waiting" },
      { name: "Ollama", status: "waiting" },
      { name: "LM Studio", status: "waiting" },
      { name: "llama-server", status: "waiting" },
    ]);

    // Brief pause to show detection
    await new Promise(r => setTimeout(r, 500));

    try {
      // Start all local services
      const serviceResults = await startAllServices();

      // Start the Python server
      updateSplash("Starting Python server…", [
        { name: "Python", status: "starting" },
        { name: "freellmapi", status: serviceResults.freellmapi?.state === "running" ? "running" : "error" },
        { name: "Ollama", status: serviceResults.ollama?.state === "running" ? "running" : "error" },
        { name: "LM Studio", status: serviceResults.lmstudio?.state === "running" ? "running" : "error" },
        { name: "llama-server", status: serviceResults["llama-server"]?.state === "running" ? "running" : "error" },
      ]);

      const url = await startServer(await freePort());
      serverUrl = url;
      checkForUpdate();
      setInterval(checkForUpdate, UPDATE_EVERY_MS).unref();
      if (win) win.loadURL(url);
      else { quitting = true; stopServer(); stopAllServices(); app.quit(); }   // closed while it was starting
    } catch (err) {
      dialog.showErrorBox("Comet could not start", `${err.message}\n\n${serverLog.slice(-2000)}`);
      quitting = true;
      stopServer();
      stopAllServices();
      app.quit();
    }
  });

  app.on("window-all-closed", () => app.quit());
  app.on("before-quit", () => { quitting = true; stopServer(); stopAllServices(); });
  // Ended from outside (logging out, kill): the server is in its own process group, so it must be stopped too.
  for (const signal of ["SIGTERM", "SIGINT", "SIGHUP"]) {
    process.on(signal, () => { quitting = true; stopServer(); stopAllServices(); app.quit(); });
  }
}