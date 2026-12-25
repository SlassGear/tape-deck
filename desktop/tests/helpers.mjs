import { expect, _electron as electron } from '@playwright/test';
import { mkdirSync, mkdtempSync, rmSync } from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

export const DESKTOP_DIR = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');

export function launchApp(userDataDir, extraEnv = {}) {
  const executablePath = process.env.TAPE_DECK_TEST_EXECUTABLE || undefined;
  const baseArgs = ['--no-sandbox', '--disable-gpu', `--user-data-dir=${userDataDir}`];
  if (process.platform === 'linux') {
    baseArgs.push('--ozone-platform=x11');
  }
  const args = executablePath ? baseArgs : [DESKTOP_DIR, ...baseArgs];
  const env = {
    ...process.env,
    TAPE_DECK_HOME: path.join(userDataDir, 'home'),
    ...extraEnv,
  };
  delete env.WAYLAND_DISPLAY;
  delete env.ELECTRON_RUN_AS_NODE;
  return electron.launch({ executablePath, args, env });
}

export function makeTempDir(prefix) {
  const root = mkdtempSync(path.join(os.tmpdir(), prefix));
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
