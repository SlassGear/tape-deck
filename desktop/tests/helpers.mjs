import { expect, _electron as electron } from '@playwright/test';
import { copyFileSync, existsSync, linkSync, mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync } from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

export const DESKTOP_DIR = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const REPO_SHOWCASE_DIR = path.resolve(DESKTOP_DIR, '..', 'examples', 'showcase');

/**
 * Scheme A packaged installers ship 0 MB of audio (online-first + SHA-256 cached).
 * When running offline packaged E2E tests (`TAPE_DECK_TEST_EXECUTABLE`), pre-seed the test's
 * isolated `TAPE_DECK_HOME/music-library/audio/` cache from the repo checkout's showcase audio
 * so offline CI tests stay 100% deterministic without external network dependency.
 */
function seedPackagedTestAudioCache(homeDir) {
  const catPath = path.join(REPO_SHOWCASE_DIR, 'catalog.json');
  const audioDir = path.join(REPO_SHOWCASE_DIR, 'audio');
  if (!existsSync(catPath) || !existsSync(audioDir)) return;
  const cacheDir = path.join(homeDir, 'music-library', 'audio');
  mkdirSync(cacheDir, { recursive: true });
  try {
    const catalog = JSON.parse(readFileSync(catPath, 'utf8'));
    for (const entry of catalog.entries || []) {
      const a = entry?.audio;
      if (!a?.sha256 || !a?.filename) continue;
      const src = path.join(audioDir, a.filename);
      if (!existsSync(src)) continue;
      const dst = path.join(cacheDir, `${a.sha256}.${a.format || 'mp3'}`);
      if (existsSync(dst)) continue;
      try {
        linkSync(src, dst);
      } catch {
        copyFileSync(src, dst);
      }
    }
  } catch {
    // Best-effort offline test seeding
  }
}

export function launchApp(userDataDir, extraEnv = {}) {
  const executablePath = process.env.TAPE_DECK_TEST_EXECUTABLE || undefined;
  const homeDir = extraEnv.TAPE_DECK_HOME || path.join(userDataDir, 'home');
  if (executablePath && extraEnv.TAPE_DECK_TEST_MODE === 'fixture') {
    seedPackagedTestAudioCache(homeDir);
  }
  const baseArgs = ['--no-sandbox', '--disable-gpu', `--user-data-dir=${userDataDir}`];
  if (process.platform === 'linux') {
    baseArgs.push('--ozone-platform=x11');
  }
  const args = executablePath ? baseArgs : [DESKTOP_DIR, ...baseArgs];
  const env = {
    ...process.env,
    TAPE_DECK_HOME: homeDir,
    ...extraEnv,
  };
  delete env.WAYLAND_DISPLAY;
  delete env.ELECTRON_RUN_AS_NODE;
  if (process.platform === 'win32') {
    // Every real profile has these, and Electron does not start without them.
    for (const name of ['Roaming', 'Local']) mkdirSync(path.join(env.USERPROFILE, 'AppData', name), { recursive: true });
  }
  return electron.launch({ executablePath, args, env });
}

export function makeTempDir(prefix) {
  // Windows may name the temporary folder in its short form; the app shows the long one.
  const root = realpathSync.native(mkdtempSync(path.join(os.tmpdir(), prefix)));
  const dir = path.join(root, 'studio-workspace');
  mkdirSync(dir, { recursive: true });
  return { root, dir };
}

export function safeCleanup(root) {
  try {
    rmSync(root, { recursive: true, force: true, maxRetries: 15, retryDelay: 250 });
  } catch {
    // Ignore transient Windows Chromium Crashpad locks after test completion
  }
}

export async function ensureZhLocale(page) {
  const locBtn = page.getByTestId('btn-toggle-locale');
  await expect(locBtn).toBeVisible({ timeout: 25_000 });
  const locBtnText = await locBtn.innerText();
  if (locBtnText.includes('中文')) {
    await locBtn.click();
  }
  await expect(locBtn).toContainText('EN', { timeout: 10_000 });
}

/** Records the payload of every generation request; read it with lastGenerate(). */
export async function recordGenerate(app) {
  await app.evaluate(({ ipcMain }) => {
    const original = ipcMain._invokeHandlers.get('ace:call');
    globalThis.generateCalls = [];
    ipcMain.removeHandler('ace:call');
    ipcMain.handle('ace:call', (event, method, params) => {
      if (method === 'track.generate') globalThis.generateCalls.push(params);
      return original(event, method, params);
    });
  });
}

export function lastGenerate(app) {
  return app.evaluate(() => globalThis.generateCalls.at(-1) ?? null);
}

/** Pick a theme from the menu in the top bar. */
export async function pickTheme(page, theme) {
  await page.getByTestId('btn-toggle-theme').click();
  await page.getByTestId(`theme-option-${theme}`).click();
}
