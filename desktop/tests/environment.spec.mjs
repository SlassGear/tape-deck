import { expect, test } from '@playwright/test';
import { spawn } from 'node:child_process';
import { createHash } from 'node:crypto';
import { existsSync, mkdirSync, readFileSync, renameSync, writeFileSync } from 'node:fs';
import path from 'node:path';
import { ensureZhLocale, launchApp, makeTempDir, safeCleanup } from './helpers.mjs';

let root, dir, app, page;

/** Windows renames a folder only when nothing in it is open any more, which may be a moment after the app has ended. */
const unplug = disk => expect(() => renameSync(disk, `${disk} unplugged`)).toPass({ timeout: 10_000 });

/** The next folder dialogs answer these paths. */
async function answerDialogs(...paths) {
  await app.evaluate(({ dialog }, answers) => {
    dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [answers.shift()] });
  }, paths);
}

async function launch() {
  app = await launchApp(dir, { TAPE_DECK_TEST_MODE: 'fixture', SLASSGEAR_HOME: path.join(root, 'slassgear'), HOME: root, USERPROFILE: root });
  page = await app.firstWindow();
}

async function start() {
  await launch();
  await ensureZhLocale(page);
}

async function openTab() {
  await page.getByTestId('nav-settings').click();
  await page.getByTestId('settings-tab-environment').click();
  await expect(page.getByTestId('environment-page')).toContainText('6 轨分轨', { timeout: 20_000 });
}

function writeBundle(folder) {
  const models = ['lm-int8', 'dit', 'decoder'].map(part => {
    const file = `models/${part}/model.safetensors`;
    mkdirSync(path.join(folder, 'models', part), { recursive: true });
    writeFileSync(path.join(folder, file), part);
    return { path: file, size: part.length, sha256: createHash('sha256').update(part).digest('hex') };
  });
  const list = { schema: 'tape-deck-offline-bundle', schema_version: 1, release: 'v0.3.2', models_dir: 'models', models };
  writeFileSync(path.join(folder, 'tape-deck-offline-v0.3.2-linux-x64.json'), JSON.stringify(list));
}

test.beforeEach(async () => {
  ({ root, dir } = makeTempDir('tape-deck-env-'));
  await start();
});

test.afterEach(async () => {
  await app?.close().catch(() => {});
  safeCleanup(root);
});

test('the environment page shows components and imports an old offline bundle', async () => {
  // EngineTab's "Import offline bundle" navigates straight into the kakunouko Environment tab.
  await page.getByTestId('nav-settings').click();
  await page.getByTestId('settings-tab-engine').click();
  const engineImportBtn = page.getByTestId('btn-import-offline');
  if (!(await engineImportBtn.isVisible())) {
    await page.getByTestId('settings-engine-maintenance-disclosure').click();
    await expect(engineImportBtn).toBeVisible();
  }
  await engineImportBtn.click();
  await expect(page.getByTestId('settings-tab-environment')).toHaveAttribute('aria-selected', 'true');
  const tab = page.getByTestId('environment-page');
  await expect(tab).toContainText('6 轨分轨', { timeout: 20_000 });
  for (const text of ['音乐引擎程序', 'ACE-Music-V1-Flash 模型权重', '4 轨分轨', '风格反推', '离线包', '数据位置']) {
    await expect(tab).toContainText(text);
  }

  const bundle = path.join(root, 'bundle');
  writeBundle(bundle);
  await answerDialogs(bundle);
  await tab.getByRole('button', { name: '导入离线包' }).click();
  await expect(tab).toContainText('离线包里的音乐模型');
  await tab.getByText('直接使用离线包里的模型').click();
  await tab.getByRole('button', { name: '安装', exact: true }).last().click();
  const settings = path.join(dir, 'home', 'studio_settings.json');
  await expect.poll(() => existsSync(settings) && JSON.parse(readFileSync(settings, 'utf8')).models_dir).toBe(path.join(bundle, 'models'));
  expect(await page.evaluate(() => window.aceStudio.kit(1, 'model.fetch', {}, () => {}))).toMatchObject({ problem: { key: 'app.failed' } });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
});

test('the GPU environment is installed or repaired on its own, and says what went wrong', async () => {
  await openTab();
  const card = page.getByTestId('gpu-environment');
  const button = page.getByTestId('btn-gpu-environment');
  // The fixture's engine runs all the time.
  await expect(card).toContainText('请先停止引擎');
  await expect(button).toBeDisabled();
  await app.evaluate(({ ipcMain }) => {
    const original = ipcMain._invokeHandlers.get('ace:call');
    ipcMain.removeHandler('ace:call');
    ipcMain.handle('ace:call', async (event, method, params) => {
      if (method === 'setup.runtime' && globalThis.noGraphicsCard) return { ok: false, error: 'no graphics card' };
      const answer = await original(event, method, params);
      if (answer.data?.setup) answer.data.setup.service_readiness = 'stopped';
      return answer;
    });
  });
  await page.reload();
  await openTab();
  await button.click();
  const runtime = () => page.evaluate(async () => (await window.aceStudio.call('state')).jobs.find(job => job.kind === 'runtime')?.status);
  await expect.poll(runtime).toBe('complete');
  await expect(button).toBeEnabled();
  await expect(card.getByRole('alert')).toHaveCount(0);

  await app.evaluate(() => { globalThis.noGraphicsCard = true; });
  await button.click();
  await expect(card.getByRole('alert')).toContainText('no graphics card');
});

test('the data folder moves with the songs, and a missing disk is explained', async () => {
  const home = path.join(dir, 'home');
  const song = path.join(home, 'outputs', 'library', 'moved.wav');
  mkdirSync(path.dirname(song), { recursive: true });
  writeFileSync(song, 'RIFF');
  await app.close();
  writeFileSync(path.join(home, 'tracks_index.json'), JSON.stringify([{ id: 't1', title: 'Moved', audio_path: song }]));
  await start();
  await openTab();

  // Errors of the worker come in the language of the app.
  writeFileSync(path.join(root, 'in the way.txt'), '');
  mkdirSync(path.join(root, 'tape-deck', 'photos'), { recursive: true });
  await answerDialogs(root);
  await page.getByTestId('btn-data-move').click();
  await page.getByTestId('btn-data-confirm').click();
  await expect(page.getByTestId('data-folder').getByRole('alert')).toContainText('并且不是空的', { timeout: 20_000 });
  await page.getByTestId('data-folder').getByRole('button', { name: '取消' }).click();

  const disk = path.join(root, 'big disk');
  mkdirSync(disk);
  await answerDialogs(disk);
  await page.getByTestId('btn-data-move').click();
  await page.getByTestId('btn-data-confirm').click();
  await expect(page.getByTestId('data-folder-path')).toHaveText(disk, { timeout: 20_000 });
  expect(existsSync(song)).toBe(false);
  const state = await page.evaluate(() => window.aceStudio.call('state'));
  expect(state.home_dir).toBe(disk);
  const moved = path.join(disk, 'outputs', 'library', 'moved.wav');
  expect(state.tracks.map(t => t.audio_path)).toEqual([moved]);
  // The player may read it there, and still nothing outside.
  const status = file => page.evaluate(async f => (await fetch(window.aceStudio.assetUrl(f))).status, file);
  expect(await status(moved)).toBe(200);
  await expect(page.getByTestId('environment-page')).toContainText('6 轨分轨');
  await app.close();

  await unplug(disk);
  app = await launchApp(dir, { TAPE_DECK_TEST_MODE: 'fixture', HOME: root, USERPROFILE: root, SLASSGEAR_HOME: path.join(root, 'slassgear') });
  // The message is open now, and no window came up behind it.
  await page.waitForTimeout(2000).catch(() => new Promise(resolve => setTimeout(resolve, 2000)));
  expect(app.windows().length).toBe(0);
  expect(existsSync(disk)).toBe(false);
  expect(existsSync(path.join(home, 'studio_settings.json'))).toBe(false);
  app.process().kill('SIGKILL');
});

test('a start during a move from the command line says why, and works afterwards', async () => {
  await app.close();
  const src = path.resolve(import.meta.dirname, '../../src');
  const mover = spawn(process.env.TAPE_DECK_PYTHON || 'python3', ['-c', `
import sys
from pathlib import Path
from tape_deck.data_folder import InUse
with InUse(Path(sys.argv[1])).alone():
    print("ready", flush=True)
    sys.stdin.read()
`, path.join(dir, 'home')], { env: { ...process.env, PYTHONPATH: src } });
  try {
    await new Promise((resolve, reject) => {
      mover.stdout.once('data', resolve);
      mover.once('exit', reject);
    });
    await launch();
    await expect(page.getByText(/正在搬移数据|data folder is being moved/).first()).toBeVisible({ timeout: 20_000 });
  } finally {
    mover.stdin.end();
  }
  await expect(async () => {
    await page.getByRole('button', { name: /重新接入|Reconnect/ }).click({ timeout: 1000 }).catch(() => {});
    await expect(page.getByTestId('nav-settings')).toBeVisible({ timeout: 4000 });
  }).toPass({ timeout: 40_000 });
});

test('a disk that goes away right after a move is explained, and the app works when it is back', async () => {
  const home = path.join(dir, 'home');
  const song = path.join(home, 'outputs', 'library', 'moved.wav');
  mkdirSync(path.dirname(song), { recursive: true });
  writeFileSync(song, 'RIFF');
  const disk = path.join(root, 'big disk');
  mkdirSync(disk);
  await openTab();
  await answerDialogs(disk);
  await page.getByTestId('btn-data-move').click();
  // Unplug deterministically after data.move & stopWorker() finish and before relaunchWorker()
  // locks `disk` (cwd + worker.log), eliminating Windows fs.watch / 15.6ms timer EPERM races.
  await app.evaluate((_, target) => {
    const { renameSync } = process.getBuiltinModule('node:fs');
    let resolveUnplug;
    let rejectUnplug;
    globalThis.__tapeDeckUnplugPromise = new Promise((resolve, reject) => {
      resolveUnplug = resolve;
      rejectUnplug = reject;
    });
    globalThis.__tapeDeckUnplugPromise.catch(() => {});
    globalThis.__tapeDeckBeforeMoveRelaunch = async () => {
      delete globalThis.__tapeDeckBeforeMoveRelaunch;
      const deadline = Date.now() + 10_000;
      while (true) {
        try {
          renameSync(target, `${target} unplugged`);
          resolveUnplug();
          return;
        } catch (err) {
          if (Date.now() >= deadline) {
            rejectUnplug(err);
            throw err;
          }
          await new Promise(resolve => setTimeout(resolve, 25));
        }
      }
    };
  }, disk);
  await page.getByTestId('btn-data-confirm').click();
  await app.evaluate(() => globalThis.__tapeDeckUnplugPromise);
  await expect(page.getByTestId('boot-loading-screen')).toContainText(/现在找不到|cannot be found/, { timeout: 30_000 });
  expect(existsSync(path.join(home, 'studio_settings.json'))).toBe(false);

  renameSync(`${disk} unplugged`, disk);
  await expect(async () => {
    await page.getByRole('button', { name: /重新接入|Reconnect/ }).click({ timeout: 1000 }).catch(() => {});
    await expect(page.getByTestId('nav-settings')).toBeVisible({ timeout: 4000 });
  }).toPass({ timeout: 40_000 });
  expect(await page.evaluate(async () => (await window.aceStudio.call('data.get')).path)).toBe(disk);
  expect(existsSync(path.join(disk, 'outputs', 'library', 'moved.wav'))).toBe(true);
});

test('models on a disk that is not connected are named, and are not offered for download', async () => {
  const disk = path.join(root, 'model disk');
  mkdirSync(disk);
  const kit = (method, params) => page.evaluate(([m, p]) => window.aceStudio.kit(1, m, p, () => {}), [method, params]);
  const folder = path.join(disk, 'models');
  expect(await kit('locations.set', { kind: 'models', path: folder, keep: false })).not.toHaveProperty('problem');
  await app.close();
  await unplug(disk);
  await start(); // The app starts all the same.
  await openTab();
  const tab = page.getByTestId('environment-page');
  await expect(tab.getByRole('group', { name: /模型/ })).toContainText('磁盘未连接');
  const row = tab.locator('div.flex.items-start').filter({ has: page.getByText('风格反推', { exact: true }) });
  await expect(row).toContainText('磁盘未连接');
  await expect(row.getByRole('button')).toHaveCount(0);
  expect(await kit('install', { feature: 'tagger' })).toMatchObject({ problem: { key: 'location.offline', values: { folder } } });
  expect(existsSync(disk)).toBe(false);
  await page.screenshot({ path: test.info().outputPath('offline.png') });
});
