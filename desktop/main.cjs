const { app, BrowserWindow, dialog, ipcMain, nativeTheme, protocol, shell } = require('electron');
const { spawn, spawnSync } = require('node:child_process');
const { createReadStream, createWriteStream, existsSync, mkdirSync, readdirSync, realpathSync, statSync } = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const readline = require('node:readline');
const { Readable } = require('node:stream');
const { preferences } = require('./preferences.cjs');

const ALLOWED_OPS = new Set([
  'state',
  'setup.check',
  'setup.auto',
  'setup.set',
  'setup.deploy',
  'setup.importOfflineBundle',
  'setup.serviceStart',
  'setup.serviceStop',
  'setup.logs',
  'library.refresh',
  'library.downloadAudio',
  'musician.compile',
  'musician.compileModular',
  'musician.savePreset',
  'musician.deletePreset',
  'style.reverse',
  'cover.status',
  'cover.transcribe',
  'track.generate',
  'track.retake',
  'track.favorite',
  'track.rename',
  'track.delete',
  'track.export',
  'job.cancel',
]);

const ALLOWED_AUDIO_EXTS = new Set(['.wav', '.mp3', '.mpga', '.flac', '.ogg', '.m4a', '.aac']);

protocol.registerSchemesAsPrivileged([
  {
    scheme: 'music-asset',
    privileges: { standard: true, secure: true, supportFetchAPI: true, stream: true },
  },
]);

app.setName('Tape Deck');

let win = null;
let worker = null;
let prefs = null;
let exitFlow = null;
let readyToQuit = false;
let homeDir = null;
let showcaseDir = null;
let nextId = 0;
const pending = new Map();
const MAX_REQUEST_BYTES = 4 * 1024 * 1024;

class StudioError extends Error {
  constructor(key, detail) {
    super(detail || key);
    this.issue = { key, detail };
  }
}

function forceTree() {
  if (!worker?.pid) return;
  if (process.platform === 'win32') {
    if (!alive()) return;
    try {
      const res = spawnSync('taskkill', ['/PID', String(worker.pid), '/T', '/F'], {
        windowsHide: true,
        timeout: 4000,
      });
      if (!res.error && res.status === 0) return;
    } catch {
      // Fall through to worker.kill()
    }
    try {
      worker.kill();
    } catch {
      // Already exited
    }
    return;
  }
  try {
    process.kill(-worker.pid, 'SIGKILL');
  } catch {
    // Already exited
  }
}

function alive() {
  return Boolean(worker?.pid && worker.exitCode === null && worker.signalCode === null);
}

function offline() {
  for (const waiter of pending.values()) {
    clearTimeout(waiter.timer);
    waiter.reject(new StudioError('error.offline', 'Worker process offline'));
  }
  pending.clear();
}

const HOME_STATE_MARKERS = [
  'studio_settings.json',
  'tracks_index.json',
  'custom_presets.json',
  'models',
  '.runtime',
  'bin',
  'outputs',
];

function dirHasStudioState(dir) {
  if (!dir || !existsSync(dir)) return false;
  for (const marker of HOME_STATE_MARKERS) {
    const candidate = path.join(dir, marker);
    if (!existsSync(candidate)) continue;
    try {
      const st = statSync(candidate);
      if (st.isFile()) return true;
      if (st.isDirectory() && readdirSync(candidate).length > 0) return true;
    } catch {
      // Ignore unreadable/broken entry
    }
  }
  return false;
}

function resolveDefaultHome(repo) {
  if (process.env.TAPE_DECK_HOME) {
    return path.resolve(process.env.TAPE_DECK_HOME);
  }
  if (process.env.ACE_MUSIC_STUDIO_HOME) {
    return path.resolve(process.env.ACE_MUSIC_STUDIO_HOME);
  }
  if (!app.isPackaged) {
    if (existsSync(path.join(repo, 'models')) && existsSync(path.join(repo, 'bin', process.platform === 'win32' ? 'acemusic.exe' : 'acemusic'))) {
      return repo;
    }
  }
  const newHome = path.join(os.homedir(), '.tape-deck');
  const legacyHome = path.join(os.homedir(), '.ace-music-studio');
  if (dirHasStudioState(newHome)) {
    return newHome;
  }
  if (dirHasStudioState(legacyHome)) {
    return legacyHome;
  }
  return newHome;
}

function launchWorker() {
  const repo = path.resolve(__dirname, '..');
  const bundle = path.join(process.resourcesPath, 'studio');
  const isWin = process.platform === 'win32';
  const bundledPython = isWin
    ? path.join(bundle, 'python', 'python.exe')
    : path.join(bundle, 'python', 'bin', 'python3');

  let pythonExe;
  if (app.isPackaged) {
    pythonExe = bundledPython;
  } else if (process.env.ACE_MUSIC_STUDIO_PYTHON) {
    pythonExe = process.env.ACE_MUSIC_STUDIO_PYTHON;
  } else if (existsSync(path.join(repo, '.venv', isWin ? 'Scripts' : 'bin', isWin ? 'python.exe' : 'python'))) {
    pythonExe = path.join(repo, '.venv', isWin ? 'Scripts' : 'bin', isWin ? 'python.exe' : 'python');
  } else {
    pythonExe = isWin ? 'python' : 'python3';
  }

  homeDir = resolveDefaultHome(repo);
  mkdirSync(homeDir, { recursive: true });
  showcaseDir = app.isPackaged
    ? path.join(bundle, 'showcase')
    : path.join(repo, 'examples', 'showcase');

  const args = ['-s', '-B', '-u', '-m', 'ace_music_studio.worker', '--owned-process-tree', '--home', homeDir];
  if (existsSync(path.join(showcaseDir, 'catalog.json'))) {
    args.push('--showcase', showcaseDir);
  }

  const env = {
    ...process.env,
    PYTHONPATH: app.isPackaged ? path.join(bundle, 'source') : path.join(repo, 'src'),
    PYTHONUTF8: '1',
    PYTHONNOUSERSITE: '1',
    PYTHONIOENCODING: 'utf-8',
    ACE_MUSIC_GUI_WORKER: '1',
  };
  for (const key of ['PYTHONHOME', 'PYTHONSTARTUP', 'VIRTUAL_ENV', 'CONDA_PREFIX']) delete env[key];

  worker = spawn(pythonExe, args, {
    cwd: homeDir,
    env,
    stdio: ['pipe', 'pipe', 'pipe'],
    detached: !isWin,
    windowsHide: true,
  });

  const log = createWriteStream(path.join(homeDir, 'worker.log'), { flags: 'a' });
  worker.stderr.pipe(log);
  log.on('error', () => {});
  worker.stdin.on('error', offline);
  worker.on('error', offline);
  worker.on('exit', () => {
    forceTree();
    offline();
  });

  readline.createInterface({ input: worker.stdout }).on('line', line => {
    try {
      const msg = JSON.parse(line);
      const waiter = pending.get(msg.id);
      if (!waiter) return;
      pending.delete(msg.id);
      clearTimeout(waiter.timer);
      if ('error' in msg) {
        waiter.reject(new StudioError('error.operation', msg.error));
      } else {
        waiter.resolve(msg.result);
      }
    } catch (error) {
      log.write(`Invalid worker response: ${error.message}\n`);
    }
  });
}

function callWorker(method, params = {}, controlTimeout = 0) {
  if (!alive() || !worker.stdin.writable) {
    return Promise.reject(new StudioError('error.offline', 'Worker offline'));
  }
  if (exitFlow && !controlTimeout) {
    return Promise.reject(new StudioError('exit.wait', 'Application is shutting down'));
  }
  const id = ++nextId;
  const wire = JSON.stringify({ id, method, params }) + '\n';
  if (Buffer.byteLength(wire) > MAX_REQUEST_BYTES) {
    return Promise.reject(new StudioError('error.requestTooLarge', 'Request payload too large'));
  }
  const timeout = controlTimeout || 120 * 1000;

  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => {
      pending.delete(id);
      reject(new StudioError('error.timeout', 'Operation timed out'));
    }, timeout);
    pending.set(id, { resolve, reject, timer });
    worker.stdin.write(wire, 'utf8', err => {
      if (!err) return;
      pending.delete(id);
      clearTimeout(timer);
      reject(new StudioError('error.offline', err.message));
    });
  });
}

function resolveAllowedAudioPath(candidate) {
  if (!candidate || typeof candidate !== 'string') return null;
  const ext = path.extname(candidate).toLowerCase();
  if (!ALLOWED_AUDIO_EXTS.has(ext)) return null;
  let realCandidate;
  try {
    realCandidate = realpathSync(candidate);
    if (!statSync(realCandidate).isFile()) return null;
  } catch {
    return null;
  }
  const roots = [homeDir, showcaseDir, showcaseDir ? path.resolve(showcaseDir, '..') : null]
    .filter(Boolean)
    .map(r => {
      try {
        return realpathSync(r);
      } catch {
        return null;
      }
    })
    .filter(Boolean);
  const allowed = roots.some(root => realCandidate === root || realCandidate.startsWith(root + path.sep));
  return allowed ? realCandidate : null;
}

function mimeFor(filePath) {
  const ext = path.extname(filePath).toLowerCase();
  if (ext === '.wav') return 'audio/wav';
  if (ext === '.mp3') return 'audio/mpeg';
  if (ext === '.ogg') return 'audio/ogg';
  if (ext === '.flac') return 'audio/flac';
  if (ext === '.m4a') return 'audio/mp4';
  if (ext === '.aac') return 'audio/aac';
  return 'application/octet-stream';
}

function parseByteRange(header, size) {
  const match = /^bytes=(\d*)-(\d*)$/.exec((header || '').trim());
  if (!match || (match[1] === '' && match[2] === '')) return null;
  if (size <= 0) return 'unsatisfiable';
  let start;
  let end;
  if (match[1] === '') {
    const suffix = Number(match[2]);
    if (!Number.isFinite(suffix) || suffix <= 0) return 'unsatisfiable';
    start = Math.max(0, size - suffix);
    end = size - 1;
  } else {
    start = Number(match[1]);
    end = match[2] === '' ? size - 1 : Math.min(Number(match[2]), size - 1);
  }
  if (!Number.isFinite(start) || !Number.isFinite(end) || start < 0 || start >= size || start > end) {
    return 'unsatisfiable';
  }
  return { start, end };
}

function registerAssetProtocol() {
  protocol.handle('music-asset', request => {
    try {
      const parsed = new URL(request.url);
      const safePath = resolveAllowedAudioPath(parsed.searchParams.get('path'));
      if (!safePath) {
        return new Response('Not found', { status: 404 });
      }
      const size = statSync(safePath).size;
      const contentType = mimeFor(safePath);
      const isHead = request.method === 'HEAD';
      const rangeHeader = request.headers.get('range');

      if (rangeHeader) {
        const range = parseByteRange(rangeHeader, size);
        if (range === 'unsatisfiable') {
          return new Response(null, { status: 416, headers: { 'Content-Range': `bytes */${size}` } });
        }
        if (range) {
          const headers = {
            'Content-Type': contentType,
            'Accept-Ranges': 'bytes',
            'Content-Length': String(range.end - range.start + 1),
            'Content-Range': `bytes ${range.start}-${range.end}/${size}`,
          };
          if (isHead) return new Response(null, { status: 206, headers });
          const stream = createReadStream(safePath, { start: range.start, end: range.end });
          stream.on('error', () => {});
          return new Response(Readable.toWeb(stream), { status: 206, headers });
        }
      }

      const headers = {
        'Content-Type': contentType,
        'Accept-Ranges': 'bytes',
        'Content-Length': String(size),
      };
      if (isHead) return new Response(null, { status: 200, headers });
      const stream = createReadStream(safePath);
      stream.on('error', () => {});
      return new Response(Readable.toWeb(stream), { status: 200, headers });
    } catch {
      return new Response('Bad request', { status: 400 });
    }
  });
}

async function waitWorkerExit(ms) {
  if (!alive()) return;
  await new Promise(resolve => {
    const timer = setTimeout(resolve, ms);
    worker.once('exit', () => {
      clearTimeout(timer);
      resolve();
    });
  });
}

async function shutdownWorker() {
  if (exitFlow) return exitFlow;
  exitFlow = (async () => {
    try {
      if (win && !win.isDestroyed()) {
        win.hide();
      }
      if (alive()) {
        // Allow up to 25s for worker.shutdown() to stop a managed GPU service (acemusic/vLLM).
        // When no service is owned (e.g., external service or fixture mode), this returns in <5ms.
        await callWorker('shutdown', {}, 25000).catch(() => {});
        if (alive()) {
          try {
            worker.stdin.end();
          } catch {
            // Stdin already closed
          }
        }
        await waitWorkerExit(5000);
      }
    } finally {
      forceTree();
      readyToQuit = true;
    }
  })();
  return exitFlow;
}

function createWindow() {
  const iconPath = path.join(__dirname, 'branding', 'icons', '256x256.png');
  win = new BrowserWindow({
    width: 1360,
    height: 880,
    minWidth: 1024,
    minHeight: 700,
    title: 'Tape Deck',
    icon: existsSync(iconPath) ? iconPath : undefined,
    backgroundColor: '#0b0e14',
    webPreferences: {
      preload: path.join(__dirname, 'preload.cjs'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: false,
    },
  });
  win.setMenuBarVisibility(false);

  const devUrl = process.env.VITE_DEV_SERVER_URL;
  if (devUrl) {
    win.loadURL(devUrl);
  } else {
    win.loadFile(path.join(__dirname, 'dist', 'index.html'));
  }

  win.on('closed', () => {
    win = null;
  });
}

function nativeThemeSource(theme) {
  return theme === 'slassgear' ? 'dark' : theme;
}

app.whenReady().then(() => {
  const userDataDir = app.getPath('userData');
  const userDataFile = path.join(userDataDir, 'preferences.json');
  const legacyPrefsFile = path.join(path.dirname(userDataDir), 'ACE Music Studio', 'preferences.json');
  prefs = preferences(userDataFile, app.getLocale(), legacyPrefsFile);
  nativeTheme.themeSource = nativeThemeSource(prefs.get().theme);

  registerAssetProtocol();
  launchWorker();

  ipcMain.handle('ace:call', async (_event, method, params = {}) => {
    if (!ALLOWED_OPS.has(method)) {
      return { ok: false, key: 'error.denied', error: `Operation not allowed: ${method}` };
    }
    try {
      const data = await callWorker(method, params);
      return { ok: true, data };
    } catch (err) {
      return {
        ok: false,
        key: err?.issue?.key || 'error.operation',
        error: err instanceof Error ? err.message : String(err),
      };
    }
  });

  ipcMain.handle('ace:preferences', (_event, change) => {
    if (!change) return prefs.get();
    const next = prefs.set(change);
    nativeTheme.themeSource = nativeThemeSource(next.theme);
    return next;
  });

  ipcMain.handle('ace:choose', async (_event, kind, opts = {}) => {
    if (!win) return null;
    if (kind === 'modelsDir') {
      const res = await dialog.showOpenDialog(win, {
        properties: ['openDirectory', 'createDirectory'],
      });
      return res.canceled ? null : res.filePaths[0] || null;
    }
    if (kind === 'offlineManifest') {
      const res = await dialog.showOpenDialog(win, {
        properties: ['openFile'],
        filters: [{ name: 'Offline Bundle Manifest (JSON)', extensions: ['json'] }],
      });
      return res.canceled ? null : res.filePaths[0] || null;
    }
    if (kind === 'audioFile') {
      const res = await dialog.showOpenDialog(win, {
        properties: ['openFile'],
        filters: [{ name: 'Audio Files', extensions: ['mp3', 'mpga', 'wav', 'flac', 'ogg', 'm4a', 'aac'] }],
      });
      return res.canceled ? null : res.filePaths[0] || null;
    }
    if (kind === 'sheetsage2Dir') {
      const res = await dialog.showOpenDialog(win, {
        properties: ['openDirectory'],
      });
      return res.canceled ? null : res.filePaths[0] || null;
    }
    if (kind === 'saveAudio') {
      const defaultName = opts.defaultName || 'track.mp3';
      const ext = path.extname(defaultName).replace(/^\./, '') || 'mp3';
      const res = await dialog.showSaveDialog(win, {
        defaultPath: defaultName,
        filters: [{ name: ext.toUpperCase(), extensions: [ext] }],
      });
      return res.canceled ? null : res.filePath || null;
    }
    return null;
  });

  ipcMain.handle('ace:reveal', (_event, target) => {
    if (typeof target !== 'string' || !existsSync(target)) return false;
    shell.showItemInFolder(target);
    return true;
  });

  ipcMain.handle('ace:openExternal', (_event, url) => {
    if (typeof url !== 'string' || !/^https?:\/\//i.test(url)) return false;
    shell.openExternal(url);
    return true;
  });

  createWindow();
});

app.on('window-all-closed', () => {
  app.quit();
});

app.on('before-quit', event => {
  if (readyToQuit) return;
  event.preventDefault();
  shutdownWorker().finally(() => app.quit());
});

let signalExiting = false;
for (const sig of ['SIGINT', 'SIGTERM', 'SIGBREAK']) {
  try {
    process.on(sig, () => {
      if (signalExiting) return;
      signalExiting = true;
      shutdownWorker().finally(() => app.exit(0));
    });
  } catch {
    // Signal unsupported on this platform
  }
}
