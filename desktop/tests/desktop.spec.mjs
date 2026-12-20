import { test, expect, _electron as electron } from '@playwright/test';
import { existsSync, mkdirSync, mkdtempSync, rmSync } from 'node:fs';
import http from 'node:http';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const DESKTOP_DIR = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const SCREENSHOT_DIR =
  process.env.ACE_MUSIC_SCREENSHOT_DIR || path.join(DESKTOP_DIR, 'test-results', 'screenshots');

function launchApp(userDataDir, extraEnv = {}) {
  const executablePath = process.env.ACE_MUSIC_TEST_EXECUTABLE || undefined;
  const baseArgs = ['--no-sandbox', '--disable-gpu', `--user-data-dir=${userDataDir}`];
  if (process.platform === 'linux') {
    baseArgs.push('--ozone-platform=x11');
  }
  const args = executablePath ? baseArgs : [DESKTOP_DIR, ...baseArgs];
  const env = {
    ...process.env,
    ACE_MUSIC_STUDIO_HOME: path.join(userDataDir, 'home'),
    ...extraEnv,
  };
  delete env.WAYLAND_DISPLAY;
  delete env.ELECTRON_RUN_AS_NODE;
  return electron.launch({ executablePath, args, env });
}

function makeTempDir(prefix) {
  const root = mkdtempSync(path.join(os.tmpdir(), prefix));
  const dir = path.join(root, 'studio-workspace');
  mkdirSync(dir, { recursive: true });
  return { root, dir };
}

test('US-1 & US-2: Browse 8-genre A/B showcase offline, play + A/B swap, apply template & generate with ABC score', async () => {
  const { root, dir } = makeTempDir('ams-e2e-flow-');
  mkdirSync(SCREENSHOT_DIR, { recursive: true });
  const exportPath = path.join(dir, 'exported-8bit.wav');
  const app = await launchApp(dir, { ACE_MUSIC_TEST_MODE: 'fixture' });

  try {
    await app.evaluate(async ({ dialog }, targetFile) => {
      dialog.showSaveDialog = async () => ({ canceled: false, filePath: targetFile });
    }, exportPath);

    const page = await app.firstWindow();
    await page.setViewportSize({ width: 1360, height: 860 });
    await expect(page.getByTestId('studio-view')).toBeVisible();

    // Ensure Simplified Chinese for zh screenshots
    const locBtnText = await page.getByTestId('btn-toggle-locale').innerText();
    if (locBtnText.includes('中文')) {
      await page.getByTestId('btn-toggle-locale').click();
    }

    // Open Templates & Showcase Library
    await page.getByTestId('nav-library').click();
    await expect(page.getByTestId('library-view')).toBeVisible();
    await expect(page.getByTestId('library-card-01-8bit-bgm-generic')).toBeVisible();
    await expect(page.getByTestId('library-card-01-8bit-bgm-ambient')).toBeVisible();

    // Verify Film & Cinema SFX Showcase tab (6 pure film SFX samples) & screenshot
    await page.getByTestId('btn-view-sfx').click();
    await expect(page.getByTestId('library-sfx-grid')).toBeVisible();
    await expect(page.getByTestId('library-card-37-sfx-cinema-boom-braam')).toBeVisible();
    if (!process.env.ACE_MUSIC_TEST_EXECUTABLE) {
      await page.screenshot({ path: path.join(SCREENSHOT_DIR, '13-library-sfx-zh-dark.png') });
    }
    await page.getByTestId('btn-view-compare').click();

    // Audition real 8-bit showcase and test A/B instant swap
    await page.getByTestId('btn-play-lib-01-8bit-bgm-generic').click();
    await expect(page.getByTestId('player-title')).toContainText('8-bit');
    await expect(page.getByTestId('btn-dock-swap-ab')).toBeVisible();
    if (!process.env.ACE_MUSIC_TEST_EXECUTABLE) {
      await page.screenshot({ path: path.join(SCREENSHOT_DIR, '02-library-zh-dark.png') });
    }

    await page.getByTestId('btn-dock-swap-ab').click();
    await expect(page.getByTestId('player-title')).toContainText('8-bit');

    // Apply 8-bit ambient template into Studio
    await page.getByTestId('btn-use-template-01-8bit-bgm-ambient').click();
    await expect(page.getByTestId('studio-view')).toBeVisible();
    await expect(page.getByTestId('input-prompt')).toHaveValue(/pixel RPG/i);

    // Enable ABC score and generate track (fixture mode)
    await page.getByTestId('toggle-abc').check();
    await page.getByTestId('btn-generate').click();
    await expect(page.getByTestId('track-card-0')).toBeVisible({ timeout: 25_000 });

    // Favorite & Export generated track
    await page.getByTestId('btn-fav-track-0').click();
    await page.getByTestId('btn-export-track-0').click();
    await expect(page.getByTestId('banner-notice')).toContainText(/exported|已导出/i, { timeout: 15_000 });
    expect(existsSync(exportPath)).toBeTruthy();

    if (!process.env.ACE_MUSIC_TEST_EXECUTABLE) {
      await page.screenshot({ path: path.join(SCREENSHOT_DIR, '01-studio-zh-dark.png') });
    }
  } finally {
    await app.close();
    rmSync(root, { recursive: true, force: true, maxRetries: 10, retryDelay: 200 });
  }
});

test('US-3 & US-4: Online library sync, Engine settings, bilingual zh-CN/en & light/dark switching', async () => {
  const { root, dir } = makeTempDir('ams-e2e-online-');
  mkdirSync(SCREENSHOT_DIR, { recursive: true });

  // Local mock server serving /music/library/index.json
  const mockIndex = {
    schema: 'acemusic.template-library',
    version: 1,
    entries: [
      {
        id: 'online-synced-cyber-rain',
        revision: 1,
        kind: 'template',
        genre_index: 3,
        genre_key: 'cyberpunk-synthwave',
        genre: { 'zh-CN': '赛博朋克合成器波', en: 'Cyberpunk Synthwave' },
        title: { 'zh-CN': '在线同步 · 霓虹夜雨合成器', en: 'Online Sync · Neon Rain Synth' },
        summary: { 'zh-CN': '从在线案例库实时同步的模板', en: 'Synced live from online library' },
        accent: '#ec4899',
        variant: 'custom',
        tags: ['Online', 'Cyberpunk'],
        prompt: 'Atmospheric neon rain cyberpunk synthwave with deep analog pads, instrumental.',
        lyrics: '',
        instrumental: true,
        duration: 30,
        bpm: 96,
        keyscale: 'D minor',
      },
    ],
  };

  const server = http.createServer((req, res) => {
    if (req.url === '/music/library/index.json') {
      res.writeHead(200, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify(mockIndex));
      return;
    }
    res.writeHead(404);
    res.end('Not found');
  });

  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  const port = server.address().port;

  const app = await launchApp(dir, {
    ACE_MUSIC_TEST_MODE: 'fixture',
    ACE_MUSIC_LIBRARY_ORIGIN: `http://127.0.0.1:${port}`,
  });

  try {
    const page = await app.firstWindow();
    await page.setViewportSize({ width: 1360, height: 860 });

    // Ensure Simplified Chinese first
    const locBtnText = await page.getByTestId('btn-toggle-locale').innerText();
    if (locBtnText.includes('中文')) {
      await page.getByTestId('btn-toggle-locale').click();
    }

    // Switch to Library & trigger online refresh
    await page.getByTestId('nav-library').click();
    await page.getByTestId('btn-refresh-library').click();
    await page.getByTestId('btn-view-all').click();
    await expect(page.getByTestId('library-card-online-synced-cyber-rain')).toBeVisible({ timeout: 15_000 });

    // Open Engine & Settings view
    await page.getByTestId('nav-settings').click();
    await expect(page.getByTestId('settings-view')).toBeVisible();
    await page.waitForTimeout(180);
    if (!process.env.ACE_MUSIC_TEST_EXECUTABLE) {
      await page.screenshot({ path: path.join(SCREENSHOT_DIR, '03-settings-zh-dark.png') });
    }

    // Switch language to English and theme to Light
    await page.getByTestId('btn-toggle-locale').click();
    await expect(page.getByTestId('nav-studio')).toContainText('Studio');
    await expect(page.getByTestId('nav-library')).toContainText('Templates & Showcase');

    await page.getByTestId('btn-toggle-theme').click();
    await page.waitForTimeout(180);
    if (!process.env.ACE_MUSIC_TEST_EXECUTABLE) {
      await page.screenshot({ path: path.join(SCREENSHOT_DIR, '04-settings-en-light.png') });
    }

    // Switch back to Dark + English and capture Library & Studio in English
    await page.getByTestId('btn-toggle-theme').click();
    await page.getByTestId('nav-library').click();
    await page.getByTestId('btn-view-compare').click();
    await page.waitForTimeout(180);
    if (!process.env.ACE_MUSIC_TEST_EXECUTABLE) {
      await page.screenshot({ path: path.join(SCREENSHOT_DIR, '05-library-en-dark.png') });
    }

    await page.getByTestId('nav-studio').click();
    await page.getByTestId('btn-mode-vocal').click();
    await page.getByTestId('btn-skeleton-en').click();
    await expect(page.getByTestId('select-vocal-language')).toHaveValue('en');
    await expect(page.getByTestId('input-lyrics')).toBeVisible();
    await expect(page.getByTestId('musician-compiled-lyrics')).toContainText(/\[Chorus/i, { timeout: 10_000 });
    await page.waitForTimeout(180);
    if (!process.env.ACE_MUSIC_TEST_EXECUTABLE) {
      await page.screenshot({ path: path.join(SCREENSHOT_DIR, '06-studio-en-vocal.png') });
    }
  } finally {
    await app.close();
    server.close();
    rmSync(root, { recursive: true, force: true, maxRetries: 10, retryDelay: 200 });
  }
});

test('US-5: Unified Modular Drag-and-Drop Studio (36 presets, global & per-stage blocks, bypass, custom preset, compact dock, Suno x2)', async () => {
  const { root, dir } = makeTempDir('ams-e2e-modular-');
  mkdirSync(SCREENSHOT_DIR, { recursive: true });
  const app = await launchApp(dir, { ACE_MUSIC_TEST_MODE: 'fixture' });

  try {
    const page = await app.firstWindow();
    await page.setViewportSize({ width: 1360, height: 860 });

    // Ensure Simplified Chinese
    const locBtnText = await page.getByTestId('btn-toggle-locale').innerText();
    if (locBtnText.includes('中文')) {
      await page.getByTestId('btn-toggle-locale').click();
    }

    // Unified Studio is the landing view with Module Dock open and authentic 75s game-BGM duration
    await expect(page.getByTestId('studio-view')).toBeVisible();
    await expect(page.getByTestId('module-dock')).toBeVisible();
    await expect(page.getByTestId('lcd-duration')).toHaveText('75s');
    await expect(page.getByTestId('musician-preset-01-8bit-virtuoso')).toBeVisible();
    await expect(page.getByTestId('musician-preset-37-sfx-cinema-boom-braam')).toBeVisible();

    // Test quick duration pills (120s, Auto, 90s) & lock-duration preservation across music preset switch
    await page.getByTestId('btn-dur-120').click();
    await expect(page.getByTestId('lcd-duration')).toHaveText('120s');

    // Filter category -> Orchestral & Load preset onto canvas (duration stays 120s when locked!)
    await page.getByTestId('musician-cat-orchestral-cinema').click();
    await expect(page.getByTestId('musician-preset-13-orchestra-epic-symphony')).toBeVisible();
    await page.getByTestId('btn-load-preset-13-orchestra-epic-symphony').click();
    await expect(page.getByTestId('lcd-duration')).toHaveText('120s');
    await expect(page.getByTestId('musician-compiled-prompt')).toContainText(/symphony orchestra/i, { timeout: 10_000 });
    await expect(page.getByTestId('musician-timeline-bar')).toBeVisible();

    // Verify Auto duration pill toggles LCD to AUTO, then 300s triggers Structure-Duration Health Bar!
    await page.getByTestId('btn-dur-auto').click();
    await expect(page.getByTestId('lcd-duration')).toHaveText('AUTO');
    await page.getByTestId('btn-dur-300').click();
    await expect(page.getByTestId('structure-health-bar')).toBeVisible({ timeout: 10_000 });
    // One-click apply suggested Form Blueprint resolves mismatch
    await page.getByTestId('btn-apply-suggested-blueprint').click();
    await expect(page.getByTestId('structure-health-bar')).toBeHidden({ timeout: 10_000 });
    await page.getByTestId('btn-dur-90').click();
    await expect(page.getByTestId('lcd-duration')).toHaveText('90s');
    await page.waitForTimeout(200);
    if (!process.env.ACE_MUSIC_TEST_EXECUTABLE) {
      await page.screenshot({ path: path.join(SCREENSHOT_DIR, '07-modular-studio-zh-dark.png') });
    }

    // Switch Dock to Ensembles & Instruments: verify 7 Sound Families filter + mashup NES 8-bit Chip
    await page.getByTestId('dock-tab-instruments').click();
    await expect(page.getByTestId('dock-family-filter')).toBeVisible();
    await page.getByTestId('dock-family-sfx-foley').click();
    await expect(page.getByTestId('dock-inst-lead-0')).toBeVisible();
    await page.getByTestId('dock-family-all').click();
    await page.getByTestId('dock-ens-nes-2a03-chip-add-global').click();
    await expect(page.getByTestId('global-drop-zone')).toContainText(/8-Bit|NES/i, { timeout: 10_000 });

    // Select Stage 0 (Intro) and add a lead instrument directly into Stage 0 + drag-and-drop into Stage 1
    await page.getByTestId('stage-drop-zone-0').click();
    await page.getByTestId('dock-inst-lead-0-add-stage').click();
    await expect(page.getByTestId('musician-compiled-lyrics')).toContainText(/\[Atmospheric Intro -/i, { timeout: 10_000 });
    await page.getByTestId('dock-inst-lead-1').dragTo(page.getByTestId('stage-drop-zone-1'));
    await page.waitForTimeout(180);

    // Toggle Bypass on the first global block and verify muted styling applies
    const firstBypassBtn = page.locator('[data-testid^="block-bypass-"]').first();
    await firstBypassBtn.click();
    await expect(page.locator('.daw-block-muted').first()).toBeVisible();

    // Add free-form custom direction + switch to Theory/Blueprints tab -> apply Modern Pop 2x Chorus + Bridge blueprint
    await page.getByTestId('input-prompt').fill('雪夜古堡告别，开头孤独钢琴独奏，副歌转为史诗交响');
    await page.getByTestId('dock-tab-theory').click();
    await expect(page.getByTestId('dock-blueprints-section')).toBeVisible();
    await page.getByTestId('btn-blueprint-modern-pop-full').click();
    await expect(page.getByTestId('lcd-duration')).toHaveText('135s');
    await expect(page.getByTestId('musician-timeline-bar')).toContainText('Bridge');
    await expect(page.getByTestId('musician-timeline-bar')).toContainText('Final Chorus');
    await page.getByTestId('musician-macro-epic-cinema').click();
    await page.getByTestId('dock-mode-dorian-add-global').click();
    await page.getByTestId('musician-lang-zh').click();
    await expect(page.getByTestId('musician-compiled-prompt')).toContainText('雪夜古堡告别', { timeout: 10_000 });
    await page.waitForTimeout(200);
    if (!process.env.ACE_MUSIC_TEST_EXECUTABLE) {
      await page.screenshot({ path: path.join(SCREENSHOT_DIR, '08-modular-stage-blocks-zh-dark.png') });
    }

    // Save as Custom Preset ("我的 8-Bit 交响") and verify it appears under Presets tab
    await page.getByTestId('btn-save-custom-preset').click();
    await expect(page.getByTestId('save-preset-modal')).toBeVisible();
    await page.getByTestId('input-custom-preset-name').fill('我的 8-Bit 交响');
    await page.getByTestId('btn-confirm-save-preset').click();
    await page.getByTestId('dock-tab-presets').click();
    await expect(page.locator('[data-testid^="custom-preset-"]').first()).toContainText('我的 8-Bit 交响', {
      timeout: 10_000,
    });

    // Test Film & Cinema SFX Mode: load Hollywood Trailer Boom SFX preset (auto switches to SFX mode, 4s, x4 takes!)
    await page.getByTestId('musician-cat-sfx-cinema-film').click();
    await expect(page.getByTestId('musician-preset-37-sfx-cinema-boom-braam')).toBeVisible();
    await page.getByTestId('btn-load-preset-37-sfx-cinema-boom-braam').click();
    await expect(page.getByTestId('sfx-mode-banner')).toBeVisible();
    await expect(page.getByTestId('lcd-duration')).toHaveText('4s');
    await page.getByTestId('btn-sfx-dur-2').click();
    await expect(page.getByTestId('lcd-duration')).toHaveText('2s');
    await page.waitForTimeout(200);
    if (!process.env.ACE_MUSIC_TEST_EXECUTABLE) {
      await page.screenshot({ path: path.join(SCREENSHOT_DIR, '12-modular-sfx-mode-zh-dark.png') });
    }

    // Switch back to Music preset, test EN view & compact dock & Suno x2 generation
    await page.getByTestId('musician-cat-all').click();
    await page.getByTestId('btn-load-preset-13-orchestra-epic-symphony').click();
    await page.getByTestId('btn-toggle-locale').click();
    await page.getByTestId('musician-lang-en').click();
    await expect(page.getByTestId('musician-compiled-prompt')).toContainText(/symphony orchestra/i, { timeout: 10_000 });
    await page.waitForTimeout(200);
    if (!process.env.ACE_MUSIC_TEST_EXECUTABLE) {
      await page.screenshot({ path: path.join(SCREENSHOT_DIR, '09-modular-custom-preset-en-dark.png') });
    }

    // Switch back to Simplified Chinese, collapse Dock for minimalist Studio view screenshot, then re-expand
    await page.getByTestId('btn-toggle-locale').click();
    await page.getByTestId('btn-toggle-dock').click();
    await expect(page.getByTestId('module-dock')).toBeHidden();
    await page.waitForTimeout(200);
    if (!process.env.ACE_MUSIC_TEST_EXECUTABLE) {
      await page.screenshot({ path: path.join(SCREENSHOT_DIR, '10-modular-compact-zh-dark.png') });
    }
    await page.getByTestId('btn-toggle-dock').click();
    await expect(page.getByTestId('module-dock')).toBeVisible();

    // Trigger default Suno-style x2 generation -> auto switches right panel to My Tracks with A/B swap
    await page.getByTestId('btn-generate').click();
    await expect(page.getByTestId('track-card-0')).toBeVisible({ timeout: 25_000 });
    await expect(page.getByTestId('track-card-1')).toBeVisible({ timeout: 25_000 });
    await expect(page.getByTestId('btn-batch-swap-ab')).toBeVisible();
    await page.getByTestId('btn-play-track-0').click();
    await page.getByTestId('btn-batch-swap-ab').click();
    await page.waitForTimeout(200);
    if (!process.env.ACE_MUSIC_TEST_EXECUTABLE) {
      await page.screenshot({ path: path.join(SCREENSHOT_DIR, '11-studio-dual-take-zh.png') });
    }
  } finally {
    await app.close();
    rmSync(root, { recursive: true, force: true, maxRetries: 10, retryDelay: 200 });
  }
});
