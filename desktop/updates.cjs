// Updates of the app itself, through the release record of slassgear.com. kakunouko reads the record, and only a file
// with the SHA-512 in it is installed. Nothing is downloaded or installed before the user clicks.
const { constants, copyFileSync, existsSync, linkSync, readdirSync, readFileSync, renameSync, rmSync } = require('node:fs');
const path = require('node:path');
const { app, autoUpdater } = require('electron');

const CLIENT = path.join(__dirname, 'dist', 'libkakunouko-electron.cjs');
const ACTIONS = ['check', 'download', 'cancel', 'prepareGoBack'];

function settings() {
  // Only a checkout may take another record, for its tests.
  const other = !app.isPackaged && process.env.TAPE_DECK_UPDATE_CONFIG;
  return other ? { ...JSON.parse(readFileSync(other, 'utf8')), test: true } : require('./update.json');
}

/** The files of the portable zip are the same as the installed ones, except for the uninstaller. */
function hasUninstaller(program) {
  return readdirSync(path.dirname(program)).some(name => /^uninstall .+\.exe$/i.test(name));
}

/** What createUpdater may replace; '' only offers the download page. Running the installer for a portable copy would put a second one elsewhere. */
function updateTarget(installed, program) {
  return installed === 'windows-x64-nsis' && !hasUninstaller(program) ? '' : installed;
}

/**
 * electron-updater deletes the AppImage before it moves the new one there, so a full or lost disk would leave none.
 * Until it has started the new one, the old one has a second name beside it. Returns what puts it back.
 */
function keepProgram(program) {
  if (!program) return () => {};
  let second = `${program}.before-update`;
  // A file of that name may be the user's, or the only program left by an update that lost its power.
  for (let number = 2; existsSync(second); number++) second = `${program}.before-update-${number}`;
  try {
    try {
      linkSync(program, second);
    } catch {
      copyFileSync(program, second, constants.COPYFILE_EXCL);
    }
  } catch (error) {
    // In a folder that takes no new file, the old one cannot be deleted either. Otherwise better no update.
    if (['EACCES', 'EROFS'].includes(error.code)) return () => {};
    throw error;
  }
  let kept = true;
  const end = restore => {
    if (!kept) return;
    kept = false;
    try {
      if (restore) renameSync(second, program);
      rmSync(second, { force: true }); // Two names of the same file are both still there after the rename.
    } catch (error) {
      console.error('The program before the update is still at', second, error.code);
    }
  };
  autoUpdater.once('before-quit-for-update', () => end(false));
  app.once('quit', () => end(true));
  return () => end(true);
}

/**
 * `kitCall` asks the worker's kakunouko and throws its problems; `busy` and `shutdown` are those of createUpdater.
 * Null in a checkout whose page was not built.
 */
function appUpdates({ kitCall, busy, shutdown, changed }) {
  if (!app.isPackaged && !existsSync(CLIENT)) return null;
  const { createUpdater, installTarget } = require(CLIENT);
  const { records, target = updateTarget(installTarget(), app.getPath('exe')), test = false } = settings();
  // The worker holds the only connection to kakunouko, and ends it when it stops.
  const kit = { info: { app: 'tape-deck' }, call: kitCall, close: async () => {} };
  const still = new Set(['idle', 'latest', 'available', 'failed']);
  let updater;
  let failure = null;
  let cancelled = false;
  let putBack = () => {};

  /** createUpdater does not see a cancel that comes while it asks, and would install. */
  async function wait() {
    const reason = await busy();
    if (!cancelled) return reason;
    setImmediate(() => updater.cancel());
    return reason ?? 'task';
  }

  async function end() {
    await shutdown();
    putBack = keepProgram(target === 'linux-x64-appimage' && process.env.APPIMAGE);
  }

  function start() {
    const mine = createUpdater({ kit, channel: 'site', releaseUrls: records, target, busy: wait, shutdown: end });
    mine.onChange(() => {
      if (mine !== updater) return;
      failure = null;
      changed();
    });
    updater = mine;
  }
  start();

  return {
    test,
    async get() {
      const state = failure ?? updater.state;
      const previous = still.has(state.state) ? await updater.previous().catch(() => null) : null;
      return { state, notices: updater.notices, previous };
    },
    get state() { return (failure ?? updater.state).state; },
    async run(action) {
      if (action === 'cancel') cancelled = true;
      if (ACTIONS.includes(action)) await updater[action]();
    },
    check: maxAgeSeconds => updater.check({ maxAgeSeconds }),
    installAndRestart() {
      cancelled = false;
      return updater.installAndRestart();
    },
    /** After an installer that did not start: createUpdater would stay at "installing" for good. */
    failed(error) {
      putBack();
      start();
      failure = { state: 'failed', key: 'update.failed', detail: error.message };
      changed();
    },
  };
}

module.exports = { appUpdates, keepProgram, updateTarget };
