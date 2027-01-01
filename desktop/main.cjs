const { app, BrowserWindow, dialog, ipcMain, nativeTheme, protocol, shell } = require('electron');
const { spawn, spawnSync } = require('node:child_process');
const { createReadStream, createWriteStream, existsSync, mkdirSync, mkdtempSync, realpathSync, rmSync, statSync } = require('node:fs');
const { dataFolder } = require('./data-folder.cjs');
const { moveOldFolder } = require('./home-move.cjs');
const os = require('node:os');
const path = require('node:path');
const readline = require('node:readline');
const { Readable } = require('node:stream');
const { preferences, stepZoom } = require('./preferences.cjs');
const { appUpdates } = require('./updates.cjs');

const ALLOWED_OPS = new Set([
  'state',
  'setup.check',
  'setup.auto',
  'setup.set',
  'setup.deploy',
  'setup.runtime',
  'setup.importOfflineBundle',
  'setup.serviceStart',
  'setup.serviceStop',
  'setup.logs',
  'library.refresh',
  'library.downloadAudio',
  'musician.downloadSample',
  'musician.compile',
  'musician.compileModular',
  'musician.generateAbcSkeleton',
  'musician.savePreset',
  'musician.deletePreset',
  'score.toInstrumental',
  'style.reverse',
  'style.buildVariation',
  'style.capabilities',
  'style.installTagger',
  'style.testProvider',
  'cover.status',
  'cover.transcribe',
  'engine.upgrade',
  'engine.installAudioEncoder',
  'track.generate',
  'track.retake',
  'track.replaceSection',
  'track.rerender',
  'track.encodeUpload',
  'track.exportVideo',
  'track.recipe',
  'track.evaluateQa',
  'track.renderNesHardware',
  'files.setAsideSeen',
  'track.favorite',
  'track.rename',
  'track.delete',
  'track.export',
  'track.favoriteMany',
  'track.deleteMany',
  'track.exportMany',
  'stems.status',
  'stems.installModel',
  'stems.separate',
  'stems.saveMix',
  'job.cancel',
  'data.get',
  'data.move',
]);

/** What the environment page may ask of kakunouko; src/tape_deck/kit_service.py has the same list and release.check. */
const KIT_OPS = new Set([
  'status',
  'install',
  'repair',
  'model.choose',
  'mirrors.get',
  'mirrors.set',
  'locations.get',
  'locations.check',
  'locations.set',
  'locations.move',
  'bundle.inspect',
  'bundle.import',
  'bundle.create',
  'usage',
  'clean',
  'checkup',
  'diagnostics',
]);

const ALLOWED_AUDIO_EXTS = new Set(['.wav', '.mp3', '.mpga', '.flac', '.ogg', '.m4a', '.aac']);
const allowedExternalAudio = new Set();

function allowExternalAudioPath(candidate) {
  if (!candidate || typeof candidate !== 'string') return;
  try {
    const real = realpathSync(candidate);
    const ext = path.extname(real).toLowerCase();
    if (!ALLOWED_AUDIO_EXTS.has(ext)) return;
    if (statSync(real).isFile()) allowedExternalAudio.add(real);
  } catch {
    // Ignore missing or unreadable paths
  }
}

protocol.registerSchemesAsPrivileged([
  {
    scheme: 'music-asset',
    privileges: { standard: true, secure: true, supportFetchAPI: true, stream: true, corsEnabled: true },
  },
]);

// A terminal or launcher that is an AppImage itself leaves its own name here, and an update would replace that file.
if (process.env.APPIMAGE && app.isPackaged && !(process.env.APPDIR && existsSync(process.env.APPDIR) &&
  process.execPath.startsWith(realpathSync(process.env.APPDIR) + path.sep))) delete process.env.APPIMAGE;
app.setName('Tape Deck');

// Tape Deck 0.1.0 shipped as "ACE Music Studio". Its Electron profile and its data folder
// (~/.ace-music-studio) are moved once to the new names; the old names are not read after that.
// Electron has already created an empty userData folder here, which moveOldFolder replaces.
// If either move fails, Tape Deck explains why and quits, so the next start retries it.
const moveNotices = [];
let scratchProfile = null;
if (app.getPath('userData') === path.join(app.getPath('appData'), 'Tape Deck')) {
  const oldUserData = path.join(app.getPath('appData'), 'ACE Music Studio');
  const newUserData = app.getPath('userData');
  const res = moveOldFolder(oldUserData, newUserData);
  if (res.status === 'kept-both' || res.status === 'failed') moveNotices.push({ ...res, from: oldUserData, to: newUserData });
  if (res.status === 'failed') {
    // Chromium would otherwise fill the empty "Tape Deck" profile, and the next start would find
    // two folders and never retry the move.
    scratchProfile = mkdtempSync(path.join(os.tmpdir(), 'tape-deck-profile-'));
    app.setPath('userData', scratchProfile);
  }
}

// One start at a time past this point, so only one of them moves ~/.ace-music-studio. The lock
// lives in userData, which is why it is taken only after that folder has moved.
const primaryInstance = app.requestSingleInstanceLock();
if (!primaryInstance) app.quit();
app.on('second-instance', () => {
  if (!win || win.isDestroyed()) return;
  if (win.isMinimized()) win.restore();
  win.show();
  win.focus();
});

let win = null;
let worker = null;
let launchedAt = 0;
let fatal = null; // Why the worker did not start.
let prefs = null;
let exitFlow = null;
let readyToQuit = false;
let quitting = false;
// The home folder, and where the songs and settings are: the same unless the user moved them.
let baseDir = null;
let homeDir = null;
let movingData = false;
let changingWorker = false; // From the start of a data move until the next worker runs.
let updates = null;
let checkedAtStart = false;
let installing = false;
let showcaseDir = null;
let nextId = 0;
const pending = new Map();
/** Copying many files or downloading/separating models can take a while. */
const SLOW_METHODS = new Map([
  ['track.exportMany', 6 * 60 * 60 * 1000],
  ['data.move', 24 * 60 * 60 * 1000],
  ['setup.importOfflineBundle', 6 * 60 * 60 * 1000],
  // Downloads take as long as they take; the page can stop them.
  ['kit.call', 7 * 24 * 60 * 60 * 1000],
  ['engine.upgrade', 20 * 60 * 1000],
  ['engine.installAudioEncoder', 20 * 60 * 1000],
  ['stems.installModel', 20 * 60 * 1000],
  ['stems.separate', 15 * 60 * 1000],
  ['stems.saveMix', 10 * 60 * 1000],
  ['track.exportVideo', 15 * 60 * 1000],
  ['track.encodeUpload', 10 * 60 * 1000],
]);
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
    waiter.reject(fatal || new StudioError('error.offline', 'Worker process offline'));
  }
  pending.clear();
}

function resolveDefaultHome(repo) {
  if (process.env.TAPE_DECK_HOME) {
    return path.resolve(process.env.TAPE_DECK_HOME);
  }
  if (!app.isPackaged && !process.env.TAPE_DECK_IGNORE_CHECKOUT_HOME) {
    if (existsSync(path.join(repo, 'data-folder.json')) || existsSync(path.join(repo, 'tape-deck-being-moved'))
      || (existsSync(path.join(repo, 'models')) && existsSync(path.join(repo, 'bin', process.platform === 'win32' ? 'acemusic.exe' : 'acemusic')))) {
      return repo;
    }
  }
  const newHome = path.join(os.homedir(), '.tape-deck');
  const oldHome = path.join(os.homedir(), '.ace-music-studio');
  // The worker rewrites the paths stored inside the moved folder (src/tape_deck/home_move.py).
  const res = moveOldFolder(oldHome, newHome, { marker: true });
  if (res.status === 'kept-both' || res.status === 'failed') moveNotices.push({ ...res, from: oldHome, to: newHome, home: true });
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
  } else if (process.env.TAPE_DECK_PYTHON) {
    pythonExe = process.env.TAPE_DECK_PYTHON;
  } else if (existsSync(path.join(repo, '.venv', isWin ? 'Scripts' : 'bin', isWin ? 'python.exe' : 'python'))) {
    pythonExe = path.join(repo, '.venv', isWin ? 'Scripts' : 'bin', isWin ? 'python.exe' : 'python');
  } else {
    pythonExe = isWin ? 'python' : 'python3';
  }

  mkdirSync(baseDir, { recursive: true });
  homeDir = dataFolder(baseDir);
  showcaseDir = app.isPackaged
    ? path.join(bundle, 'showcase')
    : path.join(repo, 'examples', 'showcase');

  const args = ['-s', '-B', '-u', '-m', 'tape_deck.worker', '--owned-process-tree', '--home', baseDir];
  if (existsSync(path.join(showcaseDir, 'catalog.json'))) {
    args.push('--showcase', showcaseDir);
  }

  const env = {
    ...process.env,
    PYTHONPATH: app.isPackaged ? path.join(bundle, 'source') : path.join(repo, 'src'),
    PYTHONUTF8: '1',
    PYTHONNOUSERSITE: '1',
    PYTHONIOENCODING: 'utf-8',
    TAPE_DECK_GUI_WORKER: '1',
    // kakunouko tells the launcher which app is installed where.
    TAPE_DECK_APP: app.isPackaged ? process.env.APPIMAGE || process.execPath : '',
  };
  for (const key of ['PYTHONHOME', 'PYTHONSTARTUP', 'VIRTUAL_ENV', 'CONDA_PREFIX']) delete env[key];

  const child = spawn(pythonExe, args, {
    cwd: homeDir,
    env,
    stdio: ['pipe', 'pipe', 'pipe'],
    detached: !isWin,
    windowsHide: true,
  });
  worker = child;
  fatal = null;
  launchedAt = Date.now();

  const log = createWriteStream(path.join(homeDir, 'worker.log'), { flags: 'a' });
  for (const notice of moveNotices) {
    log.write(`[tape-deck] Not moved (${notice.status}): ${notice.from} -> ${notice.to}${notice.error ? ` (${notice.error})` : ''}\n`);
  }
  worker.stderr.pipe(log);
  log.on('error', () => {});
  worker.stdin.on('error', offline);
  worker.on('error', offline);
  worker.on('exit', () => {
    if (worker !== child) return;
    forceTree();
    // Its last line, which may say why it ended, can still be on the way.
    const ended = () => worker === child && offline();
    child.once('close', ended);
    setTimeout(ended, 1000);
  });

  readline.createInterface({ input: worker.stdout }).on('line', line => {
    try {
      const msg = JSON.parse(line);
      if (msg.fatal) {
        fatal = new StudioError(msg.fatal.key, translated(msg.fatal.key, msg.fatal.values) ?? msg.fatal.error);
        return;
      }
      const waiter = pending.get(msg.id);
      if (!waiter) return;
      if (msg.progress) {
        waiter.progress?.(msg.progress);
        return;
      }
      pending.delete(msg.id);
      clearTimeout(waiter.timer);
      if ('error' in msg) {
        const error = new StudioError(msg.key || 'error.operation', translated(msg.key, msg.values) ?? msg.error);
        waiter.reject(Object.assign(error, { ended: Boolean(msg.ended) }));
      } else {
        waiter.resolve(msg.result);
      }
    } catch (error) {
      log.write(`Invalid worker response: ${error.message}\n`);
    }
  });
}

/** Starts a worker again. When that fails, `fatal` says why to every call, and the page can try again. */
function relaunchWorker() {
  try {
    launchWorker();
  } catch (error) {
    launchedAt = Date.now();
    fatal = new StudioError('error.offline', folderProblem(error) ?? error.message);
    throw fatal;
  }
}

/** What dataFolder() threw, in the language of the app. */
function folderProblem(error) {
  if (!error.folder) return null;
  return error.folder === error.note
    ? translated('data.error.unreadable', { file: error.note })
    : translated('data.error.offline', { path: error.folder });
}

/** Errors with a key have a text in the catalogs, except those of kakunouko. */
function translated(key, values) {
  const text = key && prefs.text(key);
  if (!text || text === key) return null;
  return Object.entries(values || {}).reduce((filled, [name, value]) => filled.replaceAll(`{${name}}`, value), text);
}

function callWorker(method, params = {}, controlTimeout = 0, progress = undefined, started = undefined) {
  if (fatal && method === 'state' && !alive() && !exitFlow && Date.now() - launchedAt > 3000) {
    try {
      relaunchWorker(); // The user tries again.
    } catch (error) {
      return Promise.reject(error);
    }
  }
  if (!alive() || !worker.stdin.writable) {
    return Promise.reject(fatal || new StudioError('error.offline', 'Worker offline'));
  }
  if (exitFlow && !controlTimeout) {
    return Promise.reject(new StudioError('exit.wait', 'Application is shutting down'));
  }
  const id = ++nextId;
  const wire = JSON.stringify({ id, method, params }) + '\n';
  if (Buffer.byteLength(wire) > MAX_REQUEST_BYTES) {
    return Promise.reject(new StudioError('error.requestTooLarge', 'Request payload too large'));
  }
  const timeout = controlTimeout || SLOW_METHODS.get(method) || 120 * 1000;

  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => {
      pending.delete(id);
      reject(new StudioError('error.timeout', 'Operation timed out'));
    }, timeout);
    pending.set(id, { resolve, reject, timer, progress });
    started?.(id);
    worker.stdin.write(wire, 'utf8', err => {
      if (!err) return;
      pending.delete(id);
      clearTimeout(timer);
      reject(new StudioError('error.offline', err.message));
    });
  });
}

/** Call of the environment page -> request of the worker that carries it. */
const kitCalls = new Map();

/** One call to kakunouko; what it answers as a problem is thrown. */
async function kitResult(method, params = {}, progress = undefined, started = undefined) {
  const { result, problem } = await callWorker('kit.call', { method, params }, 0, progress, started);
  if (!problem) return result;
  // The page has no texts for the problems of Tape Deck itself, and shows the detail.
  const detail = translated(problem.key, problem.values) ?? problem.detail;
  throw Object.assign(new Error(detail || problem.key), { key: problem.key, values: problem.values, problem: { ...problem, detail } });
}

/** Answers { result } or { problem }: an Error would lose its fields on the way to the page. */
async function kitCall(sender, call, method, params) {
  if (!KIT_OPS.has(method)) return { problem: { key: 'app.failed', detail: `Not allowed: ${method}` } };
  const progress = step => sender.isDestroyed() || sender.send('ace:kitProgress', call, step);
  try {
    return { result: await kitResult(method, params, progress, id => kitCalls.set(call, id)) };
  } catch (error) {
    return { problem: error.problem ?? { key: 'app.failed', detail: error.message } };
  } finally {
    kitCalls.delete(call);
  }
}

/** Moves songs, settings, runtime and weights, then starts the worker again where they are now. */
async function moveData(params) {
  changingWorker = true;
  try {
    return await moveAndRelaunch(params);
  } finally {
    changingWorker = false;
  }
}

async function moveAndRelaunch(params) {
  movingData = true;
  let result;
  let problem = null;
  try {
    result = await callWorker('data.move', params);
  } catch (error) {
    if (!error.ended) throw error; // Nothing has changed.
    problem = error;
  } finally {
    movingData = false;
  }
  await stopWorker();
  if (exitFlow) return result; // The window may have been closed just as the move ended.
  if (process.env.TAPE_DECK_TEST_MODE === 'fixture') {
    await globalThis.__tapeDeckBeforeMoveRelaunch?.();
  }
  try {
    relaunchWorker();
    await callWorker('state');
  } catch (error) {
    problem = error;
  }
  if (problem) {
    // The page shows songs of a folder that is not in use any more. Loaded again it shows what is, or why nothing is.
    win?.webContents.reload();
    throw problem;
  }
  return result;
}

function resolveAllowedAudioPath(candidate) {
  if (!candidate || typeof candidate !== 'string') return null;
  let realCandidate;
  try {
    realCandidate = realpathSync(candidate);
    const ext = path.extname(realCandidate).toLowerCase();
    if (!ALLOWED_AUDIO_EXTS.has(ext)) return null;
    if (!statSync(realCandidate).isFile()) return null;
  } catch {
    return null;
  }
  if (allowedExternalAudio.has(realCandidate)) return realCandidate;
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
  if (ext === '.mp3' || ext === '.mpga') return 'audio/mpeg';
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
            'Access-Control-Allow-Origin': '*',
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
        // The page is a file, so its own request for the samples counts as cross-origin.
        'Access-Control-Allow-Origin': '*',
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

async function stopWorker() {
  if (alive()) {
    // Allow up to 25s for worker.shutdown() to stop a managed GPU service (acemusic/vLLM).
    // When no service is owned (e.g., external service or fixture mode), this returns in <5ms.
    // A move of the data folder is taken back first, which includes what the disk still has to write.
    await callWorker('shutdown', {}, movingData ? 10 * 60 * 1000 : 25000).catch(() => {});
    if (alive()) {
      try {
        worker.stdin.end();
      } catch {
        // Stdin already closed
      }
    }
    await waitWorkerExit(5000);
  }
  forceTree();
}

async function shutdownWorker() {
  if (exitFlow) return exitFlow;
  exitFlow = (async () => {
    try {
      if (win && !win.isDestroyed()) {
        win.hide();
      }
      await stopWorker();
    } finally {
      readyToQuit = true;
    }
  })();
  return exitFlow;
}

/** Why the update has to wait. Once it need not, the worker takes no new task until update.resume. */
async function busyWork() {
  if (exitFlow || changingWorker) return 'task';
  if (!alive()) return null; // Nothing runs that could be lost.
  const { busy } = await callWorker('update.prepare', {}, 30_000);
  return busy ? 'task' : null;
}

/** Ends the worker and the engine it started: the installer cannot replace a program that runs. */
async function stopForUpdate() {
  if (exitFlow) throw new Error('Tape Deck is closing'); // The user closed the window meanwhile, which installs nothing.
  exitFlow = (async () => {
    try {
      await stopWorker();
      await waitWorkerExit(4000);
    } finally {
      readyToQuit = true; // before-quit would stop the restart into the new version otherwise.
    }
  })();
  await exitFlow;
  if (alive()) throw new Error('The worker did not stop');
}

/** Restarts into the update once no task runs. Whatever keeps it from that, the app works on as before. */
async function installUpdate() {
  if (installing) return;
  installing = true;
  let problem = null;
  try {
    await updates.installAndRestart();
    if (exitFlow && updates.state === 'installing') {
      // The app quits by itself as soon as the installer has started.
      await new Promise(resolve => setTimeout(resolve, 5000));
      if (!quitting) problem = new Error('The installer did not start');
    }
  } catch (error) {
    problem = error;
  }
  installing = false;
  if (quitting) return;
  exitFlow = null;
  readyToQuit = false;
  if (alive()) {
    await callWorker('update.resume').catch(() => {});
  } else {
    try {
      relaunchWorker();
    } catch (error) {
      console.error('[tape-deck] Worker not started again:', error);
    }
  }
  if (problem) updates.failed(problem);
  else updateChanged(); // What kakunouko was asked meanwhile was refused.
}

function updateChanged() {
  if (win && !win.isDestroyed()) win.webContents.send('ace:updateChanged');
}

/** Once, when the page has its first state: the worker has read the settings by then. */
function checkForUpdate({ settings, setup }) {
  if (!updates || checkedAtStart) return;
  checkedAtStart = true;
  if (settings.check_updates === false || (setup.fixture_mode && !updates.test)) return;
  void updates.check(6 * 3600);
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

  // Chromium forgets the zoom of a page when it loads again.
  win.webContents.on('did-finish-load', () => win?.webContents.setZoomFactor(prefs.get().zoom));
  // Handled here, not by the default menu: its zoom has other steps and would not be remembered.
  win.webContents.on('before-input-event', (event, input) => {
    if (input.type !== 'keyDown' || !(input.control || input.meta) || input.alt) return;
    const step = { '+': 1, '=': 1, '-': -1, _: -1, 0: 0 }[input.key];
    if (step === undefined) return;
    event.preventDefault();
    const { zoom } = prefs.get();
    const next = stepZoom(zoom, step);
    if (input.isAutoRepeat || next === zoom) return;
    try {
      win.webContents.send('ace:preferencesChanged', applyPreference({ zoom: next }));
    } catch (error) {
      // Not saved, but still what was asked for.
      console.error('[tape-deck] Zoom not saved:', error);
      win.webContents.setZoomFactor(next);
    }
  });

  win.on('closed', () => {
    win = null;
  });
}

function applyPreference(change) {
  const next = prefs.set(change);
  nativeTheme.themeSource = nativeThemeSource(next.theme);
  if ('zoom' in change) win?.webContents.setZoomFactor(next.zoom);
  return next;
}

function nativeThemeSource(theme) {
  return theme === 'slassgear' ? 'dark' : theme;
}

app.whenReady().then(async () => {
  if (!primaryInstance) return;
  prefs = preferences(path.join(app.getPath('userData'), 'preferences.json'), app.getLocale());
  nativeTheme.themeSource = nativeThemeSource(prefs.get().theme);

  if (!scratchProfile) baseDir = resolveDefaultHome(path.resolve(__dirname, '..'));
  const moveFailed = moveNotices.find(notice => notice.status === 'failed');
  if (moveFailed) {
    // Starting would create fresh folders beside the old ones and stop the move from being retried.
    await showMoveNotice(moveFailed);
    app.quit();
    return;
  }

  registerAssetProtocol();
  try {
    launchWorker();
  } catch (error) {
    if (!error.folder) throw error;
    // Starting with an empty folder instead would look as if all songs were lost.
    const fill = key => prefs.text(key).replaceAll('{path}', error.folder).replaceAll('{note}', error.note);
    await dialog.showMessageBox({ type: 'error', title: prefs.text('app.title'), message: fill('data.offline.title'), detail: error.folder === error.note ? folderProblem(error) : fill('data.offline.detail') });
    app.quit();
    return;
  }

  ipcMain.handle('ace:call', async (event, method, params = {}) => {
    if (!ALLOWED_OPS.has(method)) {
      return { ok: false, key: 'error.denied', error: `Operation not allowed: ${method}` };
    }
    try {
      const requestId = method === 'style.reverse' ? params?.request_id : undefined;
      const progress =
        method === 'style.reverse'
          ? step => {
              if (!event.sender.isDestroyed()) {
                event.sender.send('ace:reverseProgress', { ...step, requestId });
              }
            }
          : undefined;
      const data =
        method === 'data.move'
          ? await moveData(params)
          : await callWorker(method, params, 0, progress);
      if (method === 'state') checkForUpdate(data);
      if (method === 'style.reverse') {
        allowExternalAudioPath(data?.source_path);
      } else if (method === 'track.recipe') {
        const ref = data?.recipe?.reference;
        if (ref?.sourcePath) allowExternalAudioPath(ref.sourcePath);
        if (ref?.result?.source_path) allowExternalAudioPath(ref.result.source_path);
      }
      return { ok: true, data };
    } catch (err) {
      return {
        ok: false,
        key: err?.issue?.key || 'error.operation',
        error: err instanceof Error ? err.message : String(err),
      };
    }
  });

  ipcMain.handle('ace:kit', (event, call, method, params) => kitCall(event.sender, call, method, params || {}));
  ipcMain.on('ace:kitCancel', (_event, call) => {
    if (kitCalls.has(call) && alive()) {
      worker.stdin.write(JSON.stringify({ method: 'kit.cancel', params: { id: kitCalls.get(call) } }) + '\n');
    }
  });

  updates = appUpdates({
    kitCall: kitResult,
    busy: busyWork,
    shutdown: stopForUpdate,
    changed: updateChanged,
  });
  ipcMain.handle('ace:update', async (_event, action) => {
    if (!updates) return null;
    if (action === 'get') return updates.get();
    if (exitFlow) return undefined;
    return action === 'installAndRestart' ? installUpdate() : updates.run(action);
  });

  ipcMain.handle('ace:preferences', (_event, change) => {
    if (!change) return prefs.get();
    return applyPreference(change);
  });

  ipcMain.handle('ace:choose', async (_event, kind, opts = {}) => {
    if (!win) return null;
    if (kind === 'file') {
      const res = await dialog.showOpenDialog(win, { properties: ['openFile'] });
      return res.canceled ? null : res.filePaths[0] || null;
    }
    if (kind === 'saveFile') {
      const res = await dialog.showSaveDialog(win, { defaultPath: opts.defaultName });
      return res.canceled ? null : res.filePath || null;
    }
    if (kind === 'modelsDir' || kind === 'folder') {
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
      const picked = res.canceled ? null : res.filePaths[0] || null;
      if (picked) allowExternalAudioPath(picked);
      return picked;
    }
    if (kind === 'exportDir') {
      const res = await dialog.showOpenDialog(win, {
        properties: ['openDirectory', 'createDirectory'],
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
    if (kind === 'saveVideo') {
      const defaultName = opts.defaultName || 'track.mp4';
      const res = await dialog.showSaveDialog(win, {
        defaultPath: defaultName,
        filters: [{ name: 'MP4 Video', extensions: ['mp4'] }],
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
  for (const notice of moveNotices) {
    if (notice.status === 'kept-both') showMoveNotice(notice, win);
  }
});

function showMoveNotice(notice, parent) {
  const fill = text => text.replaceAll('{from}', notice.from).replaceAll('{to}', notice.to).replaceAll('{error}', notice.error || '');
  const key = notice.status === 'failed' ? 'move.failed' : 'move.keptBoth';
  const options = {
    type: notice.status === 'failed' ? 'error' : 'info',
    title: prefs.text('app.title'),
    message: fill(prefs.text(`${key}.title`)),
    detail: fill(prefs.text(`${key}.detail`)),
  };
  return (parent ? dialog.showMessageBox(parent, options) : dialog.showMessageBox(options)).catch(() => {});
}

app.on('window-all-closed', () => {
  app.quit();
});

app.on('quit', () => {
  if (!scratchProfile) return;
  try {
    rmSync(scratchProfile, { recursive: true, force: true, maxRetries: 3 });
  } catch {
    // Still in use; it is in the temp folder anyway
  }
});

app.on('before-quit', event => {
  quitting = true;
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
