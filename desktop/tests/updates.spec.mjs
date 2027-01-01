import { expect, test } from '@playwright/test';
import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { once } from 'node:events';
import { chmodSync, existsSync, mkdirSync, readdirSync, readFileSync, renameSync, writeFileSync } from 'node:fs';
import { createServer } from 'node:http';
import { createRequire } from 'node:module';
import path from 'node:path';
import { launchApp, makeTempDir, safeCleanup } from './helpers.mjs';

// The app inside an installer takes no other record than that of slassgear.com.
test.skip(Boolean(process.env.TAPE_DECK_TEST_EXECUTABLE), 'Only a checkout takes the record of a test');

const NEW_APP = 'Tape-Deck-99.0.0-linux-x86_64.AppImage';
let root, dir, app, page, server, site, routes, asked;

const json = value => response => response.end(JSON.stringify(value));

function record(files, extra = {}) {
  return {
    schema: 'slassgear.release', schema_version: 1, app: 'tape-deck', channel: 'site', version: '99.0.0',
    published_at: '2027-01-01T00:00:00Z', notes: { 'zh-CN': '修复了导出。', en: 'Export fixes.' }, notices: [], files, ...extra,
  };
}

function fileOf(name, content) {
  return { name, size: content.length, sha512: createHash('sha512').update(content).digest('base64'), urls: [`${site}/${name}`] };
}

const anyFiles = () => ({
  'windows-x64-nsis': fileOf('Tape-Deck-99.0.0-win-x64.exe', Buffer.from('MZ')),
  'linux-x64-appimage': fileOf(NEW_APP, Buffer.from('#!')),
});

async function start(config = {}, env = {}) {
  const file = path.join(root, 'update.json');
  writeFileSync(file, JSON.stringify({ records: [`${site}/release.json`], ...config }), 'utf8');
  writeFileSync(path.join(dir, 'preferences.json'), JSON.stringify({ locale: 'en' }), 'utf8');
  app = await launchApp(dir, {
    TAPE_DECK_TEST_MODE: 'fixture', SLASSGEAR_HOME: path.join(root, 'slassgear'), HOME: root, USERPROFILE: root,
    TAPE_DECK_UPDATE_CONFIG: file, ...env,
  });
  await app.evaluate(({ shell }) => {
    shell.openExternal = async url => { globalThis.opened = url; };
  });
  page = await app.firstWindow();
  await expect(page.getByTestId('nav-settings')).toBeVisible({ timeout: 25_000 });
}

async function openSettings() {
  await page.getByTestId('nav-settings').click();
  await page.getByTestId('settings-tab-general').click();
  return page.getByTestId('app-updates');
}

/** A request of the page that the worker answers only when `release` is called. */
async function task() {
  let release;
  const held = new Promise(resolve => { release = resolve; });
  routes['/v1/chat/completions'] = response => held.then(() => json({ choices: [{ message: { content: 'OK' } }] })(response));
  await page.evaluate(base => {
    window.runs = window.aceStudio
      .call('style.testProvider', { provider: 'openai-compatible', api_base: base, model: 'test', api_key: 'test', timeout: 60 })
      .then(() => 'done', error => error.message);
  }, `${site}/v1`);
  await expect.poll(() => asked.includes('/v1/chat/completions')).toBe(true);
  return release;
}

/** electron-updater does nothing in a checkout. The worker must start as one again, so only for the download. */
async function download(strip) {
  await app.evaluate(({ app: electron }) => Object.defineProperty(electron, 'isPackaged', { value: true, configurable: true }));
  await strip.getByRole('button', { name: /^Download/ }).click();
  await expect(strip).toContainText('99.0.0', { timeout: 20_000 });
  await expect(strip.getByRole('button', { name: /restart/i })).toBeVisible({ timeout: 20_000 });
  await app.evaluate(({ app: electron }) => Object.defineProperty(electron, 'isPackaged', { value: false, configurable: true }));
}

/** A program that only tells what runs when it is started as the new version. */
function installedApp() {
  const installed = path.join(root, 'apps', 'Tape Deck.AppImage');
  const started = path.join(root, 'started.txt');
  const next = Buffer.from(`#!/bin/sh\nps -eo args= > '${started}.part' && mv '${started}.part' '${started}'\n`);
  mkdirSync(path.dirname(installed));
  writeFileSync(installed, 'old');
  chmodSync(installed, 0o755);
  routes[`/${NEW_APP}`] = response => response.end(next);
  routes['/release.json'] = json(record({ 'linux-x64-appimage': fileOf(NEW_APP, next) }));
  return { installed, started, next };
}

const workers = () => execFileSync('ps', ['-eo', 'args='], { encoding: 'utf8' }).split('\n').filter(line => line.includes('tape_deck.worker') && line.includes(dir));

test.beforeEach(async () => {
  ({ root, dir } = makeTempDir('tape-deck-updates-'));
  routes = {};
  asked = [];
  server = createServer((request, response) => {
    asked.push(request.url);
    const answer = routes[request.url];
    if (answer) answer(response);
    else response.writeHead(404).end();
  }).listen(0, '127.0.0.1');
  await once(server, 'listening');
  site = `http://127.0.0.1:${server.address().port}`;
});

test.afterEach(async () => {
  await app?.close().catch(() => {});
  server.closeAllConnections();
  server.close();
  safeCleanup(root);
});

test('only a record of Tape Deck counts, and a copy that cannot replace itself opens the download page', async ({}, testInfo) => {
  routes['/release.json'] = json(record(anyFiles(), { app: 'rift-frame' }));
  await start();
  const banner = page.getByTestId('update-banner');
  await expect.poll(() => asked.length).toBe(1);
  const updates = await openSettings();
  await expect(updates.getByText('The update information is not valid and was not used.')).toBeVisible();
  await expect(banner).toBeHidden(); // A failed look at the start is no news.

  routes['/release.json'] = json(record(anyFiles()));
  await updates.getByRole('button', { name: 'Try again', exact: true }).click();
  await expect(updates).toContainText('Version 99.0.0 is available');
  await expect(banner).toContainText('Version 99.0.0 is available');
  await expect(page.getByRole('button', { name: /^Download \(/ })).toHaveCount(0);
  await page.screenshot({ path: testInfo.outputPath('update-en.png'), animations: 'disabled' });

  await banner.getByRole('button', { name: 'Open the download page', exact: true }).click();
  await expect.poll(() => app.evaluate(() => globalThis.opened)).toBe('https://slassgear.com/en/downloads/#ace-music-studio');
  await page.getByTestId('btn-toggle-locale').click();
  await expect(banner).toContainText('99.0.0');
  await updates.getByRole('button', { name: /下载页/ }).click();
  await expect.poll(() => app.evaluate(() => globalThis.opened)).toBe('https://slassgear.com/downloads/#ace-music-studio');
  await page.screenshot({ path: testInfo.outputPath('update-zh.png'), animations: 'disabled' });
  expect(new Set(asked)).toEqual(new Set(['/release.json']));
});

test('nothing is asked at the start when the user turned the check off', async () => {
  routes['/release.json'] = json(record(anyFiles()));
  mkdirSync(path.join(dir, 'home'));
  writeFileSync(path.join(dir, 'home', 'studio_settings.json'), JSON.stringify({ check_updates: false }), 'utf8');
  await start();
  const updates = await openSettings();
  await page.waitForTimeout(1000);
  expect(asked).toEqual([]);
  await updates.getByRole('button', { name: 'Check for updates', exact: true }).click();
  await expect(updates).toContainText('Version 99.0.0 is available');
});

test('the portable Windows copy is told from the installed one', async () => {
  const require = createRequire(import.meta.url);
  const { updateTarget } = require('../updates.cjs');
  const program = path.join(dir, 'Tape Deck.exe');
  expect(updateTarget('windows-x64-nsis', program)).toBe('');
  writeFileSync(path.join(dir, 'Uninstall Tape Deck.exe'), '');
  expect(updateTarget('windows-x64-nsis', program)).toBe('windows-x64-nsis');
  expect(updateTarget('linux-x64-appimage', '/nowhere/tape-deck')).toBe('linux-x64-appimage');
  expect(updateTarget('', '/nowhere/tape-deck')).toBe('');
});

test.describe('an AppImage', () => {
  test.skip(process.platform !== 'linux', 'The installer of Windows needs an installed app');

  test('waits for a running task, can be told not to, and then restarts into the new version', async ({}, testInfo) => {
    const { installed, started, next } = installedApp();
    await start({ target: 'linux-x64-appimage' }, { APPIMAGE: installed });
    const banner = page.getByTestId('update-banner');
    await expect(banner).toContainText('Version 99.0.0 is available');
    expect(asked).toEqual(['/release.json']); // Nothing is downloaded before the click.
    await download(banner);

    const release = await task();
    const restart = banner.getByRole('button', { name: /restart/i });
    await restart.click();
    const cancel = banner.getByRole('button', { name: 'Cancel', exact: true });
    await expect(cancel).toBeVisible();
    await page.screenshot({ path: testInfo.outputPath('update-waiting.png'), animations: 'disabled' });
    await page.waitForTimeout(2500);
    expect(readFileSync(installed, 'utf8')).toBe('old');
    await cancel.click();
    await expect(restart).toBeVisible();
    release();
    expect(await page.evaluate(() => window.runs)).toBe('done');
    await page.waitForTimeout(1500);
    expect(readFileSync(installed, 'utf8')).toBe('old');
    await page.evaluate(() => window.aceStudio.call('setup.set', { port: 24001 })); // New work is taken again.

    expect(workers().length).toBeGreaterThan(0);
    const closed = app.waitForEvent('close');
    await restart.click();
    await closed;
    await expect.poll(() => existsSync(started), { timeout: 15_000 }).toBe(true);
    expect(readFileSync(installed)).toEqual(next);
    // The engine and the worker had ended before the new version came up.
    expect(readFileSync(started, 'utf8').split('\n').filter(line => line.includes('tape_deck.worker') && line.includes(dir))).toEqual([]);
    expect(JSON.parse(readFileSync(path.join(dir, 'home', 'studio_settings.json'), 'utf8')).port).toBe(24001);
  });

  test('works on after an installation that failed, which can be tried again', async () => {
    const { installed, started } = installedApp();
    // electron-updater has deleted the old program by the time `mv` runs.
    const full = path.join(root, 'disk is full');
    const bin = path.join(root, 'bin');
    mkdirSync(bin);
    writeFileSync(path.join(bin, 'mv'), `#!/bin/sh\nfor to; do :; done\n[ -e '${full}' ] && { echo half > "$to"; exit 1; }\nPATH=/usr/bin:/bin exec mv "$@"\n`);
    chmodSync(path.join(bin, 'mv'), 0o755);
    writeFileSync(full, '');
    await start({ target: 'linux-x64-appimage' }, { APPIMAGE: installed, PATH: `${bin}:${process.env.PATH}` });
    const banner = page.getByTestId('update-banner');
    await expect(banner).toContainText('Version 99.0.0 is available');
    await download(banner);
    await banner.getByRole('button', { name: /restart/i }).click();
    await expect(banner).toContainText('The update did not finish.', { timeout: 30_000 });
    expect(readFileSync(installed, 'utf8')).toBe('old');
    expect(readdirSync(path.dirname(installed))).toEqual(['Tape Deck.AppImage']);
    renameSync(full, `${full} no more`);
    await banner.getByRole('button', { name: 'Try again', exact: true }).click();
    await download(banner);

    renameSync(installed, `${installed}.away`);
    await banner.getByRole('button', { name: /restart/i }).click();
    await expect(banner).toContainText('The update did not finish.', { timeout: 30_000 });
    expect(existsSync(started)).toBe(false);
    await expect
      .poll(() => page.evaluate(() => window.aceStudio.call('setup.set', { port: 24002 }).then(next => next.settings.port, error => error.message)))
      .toBe(24002);

    renameSync(`${installed}.away`, installed);
    await banner.getByRole('button', { name: 'Try again', exact: true }).click();
    await expect(banner).toContainText('Version 99.0.0 is available');
    await download(banner);
    expect(readdirSync(path.dirname(installed))).toEqual(['Tape Deck.AppImage']);
    expect(asked.filter(url => url === `/${NEW_APP}`).length).toBe(1); // The one from before is still there.
    const closed = app.waitForEvent('close');
    await banner.getByRole('button', { name: /restart/i }).click();
    await closed;
    await expect.poll(() => existsSync(started), { timeout: 15_000 }).toBe(true);
  });

  test('a download can be stopped, and the version before can be taken back', async () => {
    const { installed, started, next } = installedApp();
    const old = Buffer.from(`${next}# 0.0.1\n`);
    routes['/Tape-Deck-0.0.1-linux-x86_64.AppImage'] = response => response.end(old);
    routes['/release.json'] = json(record({ 'linux-x64-appimage': fileOf(NEW_APP, next) }, {
      previous: { version: '0.0.1', files: { 'linux-x64-appimage': fileOf('Tape-Deck-0.0.1-linux-x86_64.AppImage', old) } },
    }));
    routes[`/${NEW_APP}`] = response => response.writeHead(200, { 'Content-Length': next.length }).write(next.subarray(0, 5));
    await start({ target: 'linux-x64-appimage' }, { APPIMAGE: installed });
    const updates = await openSettings();
    await expect(updates).toContainText('Version 99.0.0 is available');
    await app.evaluate(({ app: electron }) => Object.defineProperty(electron, 'isPackaged', { value: true, configurable: true }));
    await updates.getByRole('button', { name: /^Download/ }).click();
    await expect(updates).toContainText('Downloading 99.0.0');
    await expect.poll(() => asked.includes(`/${NEW_APP}`)).toBe(true);
    await updates.getByRole('button', { name: 'Cancel', exact: true }).click();
    await expect(updates).toContainText('Version 99.0.0 is available');

    await updates.getByRole('button', { name: 'Go back to 0.0.1', exact: true }).click();
    await expect(updates).toContainText('0.0.1 is ready', { timeout: 20_000 });
    const closed = app.waitForEvent('close');
    await updates.getByRole('button', { name: 'Restart and install', exact: true }).click();
    await closed;
    await expect.poll(() => existsSync(started), { timeout: 15_000 }).toBe(true);
    expect(readFileSync(installed)).toEqual(old);
  });

  test('closing the window while the update waits installs nothing', async () => {
    const { installed, started } = installedApp();
    await start({ target: 'linux-x64-appimage' }, { APPIMAGE: installed });
    const banner = page.getByTestId('update-banner');
    await expect(banner).toContainText('Version 99.0.0 is available');
    await download(banner);
    const release = await task();
    await banner.getByRole('button', { name: /restart/i }).click();
    await expect(banner.getByRole('button', { name: 'Cancel', exact: true })).toBeVisible();
    const closed = app.waitForEvent('close');
    await app.evaluate(({ app: electron }) => electron.quit());
    await closed;
    release();
    expect(readFileSync(installed, 'utf8')).toBe('old');
    expect(existsSync(started)).toBe(false);
  });
});
