import { test, expect, _electron as electron } from '@playwright/test';
import { chmodSync, existsSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { spawn } from 'node:child_process';
import { createRequire } from 'node:module';
import http from 'node:http';
import os from 'node:os';
import path from 'node:path';
import preferencesModule from '../preferences.cjs';
import { DESKTOP_DIR, ensureZhLocale, lastGenerate, launchApp, makeTempDir, pickTheme, recordGenerate, safeCleanup } from './helpers.mjs';

const HOME_MOVE = path.join(DESKTOP_DIR, 'home-move.cjs');
const { moveOldFolder } = createRequire(import.meta.url)(HOME_MOVE);
const SCREENSHOT_DIR =
  process.env.TAPE_DECK_SCREENSHOT_DIR || path.join(DESKTOP_DIR, 'test-results', 'screenshots');

/** Drops files made in the page, as if dragged from the file manager. */
async function dropTextFile(page, testId, name, type, text) {
  const dataTransfer = await page.evaluateHandle(
    ([fileName, fileType, content]) => {
      const dt = new DataTransfer();
      dt.items.add(new File([content], fileName, { type: fileType }));
      return dt;
    },
    [name, type, text],
  );
  await page.getByTestId(testId).dispatchEvent('drop', { dataTransfer });
}

/** Pre-seeds localStorage so first-visit MusicianGuideModal does not intercept clicks on Musician Mode entry. */
async function suppressMusicianGuide(page) {
  await page.addInitScript(() => {
    window.localStorage.setItem('tape-deck:musician-guide-seen-v1', '1');
  });
  await page.evaluate(() => {
    window.localStorage.setItem('tape-deck:musician-guide-seen-v1', '1');
  });
}

/** Scrolls a popover trigger into view and lets any scroll/view-transition settle before opening a scroll-dismissed popover. */
async function clickPopoverTrigger(page, trigger, popover) {
  for (let attempt = 0; attempt < 3; attempt += 1) {
    try {
      await expect(trigger).toBeVisible();
      await trigger.scrollIntoViewIfNeeded();
      await page.evaluate(() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))));
      await trigger.click();
      await expect(popover).toBeVisible({ timeout: 2_000 });
      return;
    } catch (err) {
      if (attempt === 2) throw err;
    }
  }
}

/** Opens the unified TemplateBrowserModal via ComposerBox's preset popover. */
async function openTemplateBrowser(page, mode = 'musician') {
  const browseId = mode === 'quick' ? 'btn-quick-browse-templates' : 'btn-open-template-browser';
  const browseBtn = page.getByTestId(browseId);
  if (!(await browseBtn.isVisible())) {
    await clickPopoverTrigger(
      page,
      page.getByTestId('composer-preset-btn'),
      page.getByTestId('composer-preset-popover'),
    );
    await expect(browseBtn).toBeVisible();
  }
  await browseBtn.click();
  await expect(page.getByTestId('template-browser-modal')).toBeVisible();
}

/** Ensures Musician Mode's on-demand Right Drawer is open on the Output & Render tab. */
async function openOutputDrawer(page) {
  const outputTab = page.getByTestId('drawer-tab-output');
  if (await outputTab.isVisible()) {
    if ((await outputTab.getAttribute('aria-selected')) !== 'true') {
      await outputTab.click();
    }
  } else {
    await page.getByTestId('btn-open-output-drawer').click();
  }
  await expect(page.getByTestId('drawer-panel-output')).toBeVisible();
}

/** Selects creation mode via ComposerBox's dropdown popover (`composer-mode-btn` -> `simple-mode-*` or `btn-mode-*`). */
async function selectCreationMode(page, variant, mode) {
  await expect(page.getByTestId(variant === 'quick' ? 'simple-prompt-input' : 'studio-view')).toBeVisible();
  const popover = page.getByTestId('composer-mode-popover');
  if (!(await popover.isVisible())) {
    await clickPopoverTrigger(page, page.getByTestId('composer-mode-btn'), popover);
  }
  const itemId = variant === 'quick' ? `simple-mode-${mode}` : `btn-mode-${mode}`;
  await page.getByTestId(itemId).click();
  await expect(popover).toBeHidden();
}

/** Selects take count (1, 2, or 4) via TakeControls' dropdown (`composer-takes-btn` -> `studio-takes-${n}`). */
async function selectTakeCount(page, n) {
  const popover = page.getByTestId('composer-takes-popover');
  if (!(await popover.isVisible())) {
    await clickPopoverTrigger(page, page.getByTestId('composer-takes-btn'), popover);
  }
  await page.getByTestId(`studio-takes-${n}`).click();
  await expect(popover).toBeHidden();
}

/** Sets duration via ComposerBox's inline Duration popover and optionally handles DurationFormDialog. */
async function setComposerDuration(page, presetOrValue, dialogAction = null) {
  const popover = page.getByTestId('composer-duration-popover');
  if (!(await popover.isVisible())) {
    await clickPopoverTrigger(page, page.getByTestId('composer-duration-btn'), popover);
  }
  if (
    typeof presetOrValue === 'string' &&
    /^(?:simple-duration-|btn-(?:sfx-)?dur-)/.test(presetOrValue)
  ) {
    await page.getByTestId(presetOrValue).click();
  } else {
    const input = page.getByTestId('input-duration');
    await input.fill(String(presetOrValue));
    await input.press('Enter');
  }
  await expect(popover).toBeHidden();
  if (dialogAction === 'keep') {
    await expect(page.getByTestId('duration-form-dialog')).toBeVisible();
    await page.getByTestId('btn-duration-keep-form').click();
    await expect(page.getByTestId('duration-form-dialog')).toBeHidden();
  } else if (dialogAction === 'apply') {
    await expect(page.getByTestId('duration-form-dialog')).toBeVisible();
    await page.getByTestId('btn-duration-apply-form').click();
    await expect(page.getByTestId('duration-form-dialog')).toBeHidden();
  } else if (dialogAction === 'keep-if-shown') {
    const dlg = page.getByTestId('duration-form-dialog');
    if (await dlg.isVisible()) {
      await page.getByTestId('btn-duration-keep-form').click();
      await expect(dlg).toBeHidden();
    }
  } else if (dialogAction === 'apply-if-shown') {
    const dlg = page.getByTestId('duration-form-dialog');
    if (await dlg.isVisible()) {
      await page.getByTestId('btn-duration-apply-form').click();
      await expect(dlg).toBeHidden();
    }
  }
}

/** Clicks a module row in ModuleLibrary and picks its target lane from the add-target popover. */
async function addDockModuleTo(page, dockTestId, targetTestId = 'dock-add-target-global') {
  const trigger = page.getByTestId(dockTestId);
  const popover = page.getByTestId('dock-add-target-popover');
  await clickPopoverTrigger(page, trigger, popover);
  await page.getByTestId(targetTestId).click();
  await expect(popover).toBeHidden();
}

test('US-1 & US-2: Browse 8-genre A/B showcase offline, play + A/B swap, apply template & generate with ABC score', async () => {
  const { root, dir } = makeTempDir('tape-deck-e2e-flow-');
  mkdirSync(SCREENSHOT_DIR, { recursive: true });
  const exportPath = path.join(dir, 'exported-8bit.wav');
  const app = await launchApp(dir, { TAPE_DECK_TEST_MODE: 'fixture' });

  try {
    await app.evaluate(async ({ dialog }, targetFile) => {
      dialog.showSaveDialog = async () => ({ canceled: false, filePath: targetFile });
    }, exportPath);

    const page = await app.firstWindow();
    await page.setViewportSize({ width: 1360, height: 860 });
    // Default landing view is Beginner Simple Mode (Suno-style)
    await expect(page.getByTestId('simple-studio-view')).toBeVisible();

    // Ensure Simplified Chinese for zh screenshots & dismiss first-visit Musician guide
    await ensureZhLocale(page);
    await suppressMusicianGuide(page);

    // Open Templates & Showcase Library -> Online Presets tab (A/B Compare view)
    await page.getByTestId('nav-library').click();
    await expect(page.getByTestId('library-view')).toBeVisible();
    await page.getByTestId('template-tab-online').click();
    await page.getByTestId('btn-view-compare').click();
    await expect(page.getByTestId('library-card-01-8bit-bgm-generic')).toBeVisible();
    await expect(page.getByTestId('library-card-01-8bit-bgm-ambient')).toBeVisible();

    // Verify Film & Cinema SFX category in unified browser (6 pure film SFX samples) & screenshot
    await page.getByTestId('btn-view-all').click();
    await page.getByTestId('template-cat-sfx-cinema-film').click();
    await expect(page.getByTestId('library-card-37-sfx-cinema-boom-braam')).toBeVisible();
    if (!process.env.TAPE_DECK_TEST_EXECUTABLE) {
      await page.screenshot({ path: path.join(SCREENSHOT_DIR, '13-library-sfx-zh-dark.png') });
    }
    await page.getByTestId('template-cat-all').click();
    await page.getByTestId('btn-view-compare').click();

    // Audition real 8-bit showcase and test A/B instant swap
    await page.getByTestId('btn-play-lib-01-8bit-bgm-generic').click();
    await expect(page.getByTestId('player-title')).toContainText('8-bit');
    await expect(page.getByTestId('btn-dock-swap-ab')).toBeVisible();
    if (!process.env.TAPE_DECK_TEST_EXECUTABLE) {
      await page.screenshot({ path: path.join(SCREENSHOT_DIR, '02-library-zh-dark.png') });
    }

    await page.getByTestId('btn-dock-swap-ab').click();
    await expect(page.getByTestId('player-title')).toContainText('像素 RPG 小镇');

    // Apply 8-bit ambient template into Studio, switch to Pro Studio to enable ABC score & verify full flow
    await page.getByTestId('btn-use-template-01-8bit-bgm-ambient').click();
    await page.getByTestId('mode-switch-pro').click();
    await expect(page.getByTestId('studio-view')).toBeVisible();
    await expect(page.getByTestId('input-prompt')).toHaveValue(/pixel RPG/i);

    // Enable ABC score in Output & Render drawer (V8.8 defaults abc=false) and generate track (fixture mode)
    await openOutputDrawer(page);
    await page.getByTestId('setting-group-toggle-score').click();
    await page.getByTestId('advanced-toggle-abc').check();
    await page.getByTestId('btn-generate').click();
    await expect(page.getByTestId('track-card-0')).toBeVisible({ timeout: 25_000 });
    await page.getByTestId('btn-more-track-0').click();
    await expect(page.getByTestId('btn-score-track-0')).toBeVisible();
    await page.keyboard.press('Escape');

    // Favorite & Export generated track
    await page.getByTestId('btn-fav-track-0').click();
    await page.getByTestId('btn-export-track-0').click();
    await expect(page.getByTestId('banner-notice')).toContainText(/exported|已导出/i, { timeout: 15_000 });
    expect(existsSync(exportPath)).toBeTruthy();

    if (!process.env.TAPE_DECK_TEST_EXECUTABLE) {
      await page.screenshot({ path: path.join(SCREENSHOT_DIR, '01-studio-zh-dark.png') });
    }
  } finally {
    await app.close();
    safeCleanup(root);
  }
});

test('US-3 & US-4: Online library sync, Engine settings, bilingual zh-CN/en & light/dark switching', async () => {
  const { root, dir } = makeTempDir('tape-deck-e2e-online-');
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
    TAPE_DECK_TEST_MODE: 'fixture',
    TAPE_DECK_LIBRARY_ORIGIN: `http://127.0.0.1:${port}`,
  });

  try {
    const page = await app.firstWindow();
    await page.setViewportSize({ width: 1360, height: 860 });

    // Ensure Simplified Chinese first
    await ensureZhLocale(page);
    await suppressMusicianGuide(page);

    // Switch to Library -> Online Presets tab & trigger online refresh
    await page.getByTestId('nav-library').click();
    await page.getByTestId('template-tab-online').click();
    await page.getByTestId('btn-refresh-library').click();
    await page.getByTestId('btn-view-all').click();
    await expect(page.getByTestId('library-card-online-synced-cyber-rain')).toBeVisible({ timeout: 15_000 });

    // Open Engine & Settings view
    await page.getByTestId('nav-settings').click();
    await expect(page.getByTestId('settings-view')).toBeVisible();
    await page.waitForTimeout(180);
    if (!process.env.TAPE_DECK_TEST_EXECUTABLE) {
      await page.screenshot({ path: path.join(SCREENSHOT_DIR, '03-settings-zh-dark.png') });
    }

    // Switch language to English and theme to Light
    await page.getByTestId('btn-toggle-locale').click();
    await expect(page.getByTestId('mode-switch-simple')).toContainText('Quick create');
    await expect(page.getByTestId('nav-library')).toContainText('Templates & Showcase');

    await pickTheme(page, 'light');
    await page.waitForTimeout(180);
    if (!process.env.TAPE_DECK_TEST_EXECUTABLE) {
      await page.screenshot({ path: path.join(SCREENSHOT_DIR, '04-settings-en-light.png') });
    }

    // Switch back to Dark + English and capture Library & Studio in English
    await pickTheme(page, 'dark');
    await page.getByTestId('nav-library').click();
    await page.getByTestId('template-tab-online').click();
    await page.getByTestId('btn-view-compare').click();
    await page.waitForTimeout(180);
    if (!process.env.TAPE_DECK_TEST_EXECUTABLE) {
      await page.screenshot({ path: path.join(SCREENSHOT_DIR, '05-library-en-dark.png') });
    }

    await page.getByTestId('mode-switch-pro').click();
    await selectCreationMode(page, 'musician', 'vocal');
    await page.getByTestId('btn-skeleton-en').click();
    await expect(page.getByTestId('select-vocal-language')).toHaveValue('en');
    await expect(page.getByTestId('stage-header-2').locator('> span').first()).toHaveText('Pre-Chorus');
    await page.getByTestId('stage-header-1').click();
    await expect(page.getByTestId('input-lyrics')).toHaveValue(/City lights/);
    await openOutputDrawer(page);
    await page.getByTestId('compiled-preview-toggle').click();
    await expect(page.getByTestId('musician-compiled-lyrics')).toContainText(/\[Chorus/i, { timeout: 10_000 });
    await page.waitForTimeout(180);
    if (!process.env.TAPE_DECK_TEST_EXECUTABLE) {
      await page.screenshot({ path: path.join(SCREENSHOT_DIR, '06-studio-en-vocal.png') });
    }
  } finally {
    await app.close();
    server.close();
    safeCleanup(root);
  }
});

test('US-5: Unified Modular Drag-and-Drop Studio (36 presets, global & per-stage blocks, bypass, custom preset, compact dock, Suno x2)', async () => {
  const { root, dir } = makeTempDir('tape-deck-e2e-modular-');
  mkdirSync(SCREENSHOT_DIR, { recursive: true });
  const app = await launchApp(dir, { TAPE_DECK_TEST_MODE: 'fixture' });

  try {
    const page = await app.firstWindow();
    await page.setViewportSize({ width: 1360, height: 860 });

    // Ensure Simplified Chinese
    await ensureZhLocale(page);
    await suppressMusicianGuide(page);

    // Default launch is Simple Mode; switch to Pro DAW Studio to verify modular workflow
    await expect(page.getByTestId('simple-studio-view')).toBeVisible();
    await page.getByTestId('mode-switch-pro').click();

    // V9.1+: On roomy viewports (>=900px), left module dock, right drawer, unified ComposerBox & Master-Detail stages are ready
    await expect(page.getByTestId('studio-view')).toBeVisible();
    await expect(page.getByTestId('module-dock')).toBeVisible();
    await expect(page.getByTestId('inspector')).toBeVisible();
    await expect(page.getByTestId('composer-preset-btn')).toBeVisible();
    await expect(page.getByTestId('composer-duration-btn')).toContainText('60s');
    await expect(page.getByTestId('stage-row')).toBeVisible();
    await expect(page.getByTestId('active-stage-panel')).toBeVisible();

    await openOutputDrawer(page);
    await expect(page.getByTestId('select-advanced-sampler')).toBeHidden();
    await page.getByTestId('setting-group-toggle-prompt').click();
    await expect(page.getByTestId('chk-lock-plan-caption')).toBeVisible();
    await page.getByTestId('setting-group-toggle-render').click();
    await page.getByTestId('select-advanced-sampler').selectOption('ab3');
    await page.getByTestId('select-advanced-sampler').scrollIntoViewIfNeeded();
    await page.waitForTimeout(150);
    if (!process.env.TAPE_DECK_TEST_EXECUTABLE) {
      await page.screenshot({ path: path.join(SCREENSHOT_DIR, '17-pro-advanced-open-zh-dark.png') });
    }

    // A length the user picked survives a preset loaded from Template Browser Modal
    await setComposerDuration(page, 'btn-dur-120', 'keep-if-shown');
    await expect(page.getByTestId('composer-duration-btn')).toContainText('120s');
    await openTemplateBrowser(page, 'musician');
    await expect(page.getByTestId('musician-preset-01-8bit-virtuoso')).toBeVisible();
    await expect(page.getByTestId('musician-preset-37-sfx-cinema-boom-braam')).toBeVisible();
    await page.getByTestId('template-cat-orchestral-cinema').click();
    await page.getByTestId('btn-load-preset-13-orchestra-epic-symphony').click();
    await expect(page.getByTestId('template-browser-modal')).toBeHidden();
    await expect(page.getByTestId('composer-duration-btn')).toContainText('120s');
    await page.getByTestId('compiled-preview-toggle').click();
    await expect(page.getByTestId('musician-compiled-prompt')).toContainText(/symphony orchestra/i, { timeout: 10_000 });
    await page.getByTestId('btn-close-inspector').click();
    await expect(page.getByTestId('inspector')).toBeHidden();

    // Length and structure that do not fit: instrumental does not show bottom warning badge; vocal flags warning and fixes with one click
    await setComposerDuration(page, 'btn-dur-auto');
    await expect(page.getByTestId('composer-duration-btn')).toContainText('自动');
    await setComposerDuration(page, '300', 'keep-if-shown');
    await expect(page.getByTestId('status-warnings-btn')).toBeHidden();
    await selectCreationMode(page, 'musician', 'vocal');
    await expect(page.getByTestId('structure-health-bar')).toBeVisible({ timeout: 10_000 });
    await expect(page.getByTestId('structure-health-bar')).toHaveAttribute('data-severity', 'warning');
    await expect(page.getByTestId('status-warnings-btn')).toBeVisible();
    await page.getByTestId('btn-apply-suggested-blueprint').click();
    if (await page.getByTestId('duration-form-dialog').isVisible()) {
      await page.getByTestId('btn-duration-apply-form').click();
      await expect(page.getByTestId('duration-form-dialog')).toBeHidden();
    }
    await expect(page.getByTestId('structure-health-bar')).toBeHidden({ timeout: 10_000 });
    await selectCreationMode(page, 'musician', 'instrumental');
    await setComposerDuration(page, 'btn-dur-90', 'keep-if-shown');
    await expect(page.getByTestId('composer-duration-btn')).toContainText('90s');
    await page.waitForTimeout(200);
    if (!process.env.TAPE_DECK_TEST_EXECUTABLE) {
      await page.screenshot({ path: path.join(SCREENSHOT_DIR, '07-modular-studio-zh-dark.png') });
    }

    // Sounds: verify module dock family filter, then add ensemble & lead instrument via add-target popover
    await expect(page.getByTestId('module-dock')).toBeVisible();
    await page.getByTestId('dock-tab-sound').click();
    await expect(page.getByTestId('dock-family-filter')).toBeVisible();
    await page.getByTestId('dock-family-select').selectOption('sfx-foley');
    await expect(page.getByTestId('dock-inst-lead-0')).toBeVisible();
    await page.getByTestId('dock-family-select').selectOption('all');
    await page.getByTestId('dock-sound-toggle-ensembles').click();
    await addDockModuleTo(page, 'dock-ens-nes-2a03-chip', 'dock-add-target-global');
    await expect(page.getByTestId('global-drop-zone')).toContainText(/8-Bit|NES/i);

    // With a section selected in instrumental mode, inspector says it is a hint and adding to stage 0 populates active-stage-panel
    await page.getByTestId('stage-header-0').click();
    await expect(page.getByTestId('inspector-scope')).toContainText('走向提示');
    await page.getByTestId('dock-sound-toggle-lead').click();
    await addDockModuleTo(page, 'dock-inst-lead-0', 'dock-add-target-stage-0');
    await expect(page.getByTestId('active-stage-panel').locator('[data-block]')).toHaveCount(1);
    await expect(page.getByTestId('stage-block-count-0')).toHaveText('1');

    // Switching a module off keeps it in place
    const firstBlock = page.getByTestId('global-drop-zone').locator('[data-block]').first();
    await firstBlock.click();
    await page.locator('[data-testid^="block-bypass-"]').click();
    await expect(firstBlock).toHaveClass(/daw-block-muted/);

    // Description, a full form and a variation
    await page.getByTestId('select-song').click();
    await page.getByTestId('input-prompt').fill('雪夜古堡告别，开头孤独钢琴独奏，副歌转为史诗交响');
    await page.getByTestId('dock-tab-form').click();
    await expect(page.getByTestId('dock-blueprints-section')).toBeVisible();
    await page.getByTestId('btn-blueprint-modern-pop-full').click();
    if (await page.getByTestId('duration-form-dialog').isVisible()) {
      await page.getByTestId('btn-duration-apply-form').click();
      await expect(page.getByTestId('duration-form-dialog')).toBeHidden();
    }
    await expect(page.getByTestId('composer-duration-btn')).toContainText('135s');
    await expect(page.getByTestId('stage-row')).toContainText('桥段');
    await expect(page.getByTestId('stage-row')).toContainText('最终副歌');
    await page.getByTestId('dock-tab-color').click();
    await page.getByTestId('musician-macro-epic-cinema').click();
    await page.getByTestId('dock-color-toggle-modes').click();
    await addDockModuleTo(page, 'dock-mode-dorian', 'dock-add-target-global');
    await page.waitForTimeout(200);
    if (!process.env.TAPE_DECK_TEST_EXECUTABLE) {
      await page.screenshot({ path: path.join(SCREENSHOT_DIR, '08-modular-stage-blocks-zh-dark.png') });
    }
    await openOutputDrawer(page);
    await page.getByTestId('musician-lang-zh').click();
    await expect(page.getByTestId('musician-compiled-prompt')).toContainText('雪夜古堡告别', { timeout: 10_000 });

    // Save as Custom Preset ("我的 8-Bit 交响") and verify it appears under Template Browser Modal -> Mine
    await page.getByTestId('btn-studio-more').click();
    await page.getByTestId('btn-save-custom-preset').click();
    await expect(page.getByTestId('save-preset-modal')).toBeVisible();
    await page.getByTestId('input-custom-preset-name').fill('我的 8-Bit 交响');
    await page.getByTestId('btn-confirm-save-preset').click();
    await expect(page.getByTestId('save-preset-modal')).toBeHidden();
    await openTemplateBrowser(page, 'musician');
    await page.getByTestId('template-source-mine').click();
    await expect(page.locator('[data-testid^="custom-preset-"]').first()).toContainText('我的 8-Bit 交响', {
      timeout: 10_000,
    });

    // Test Film & Cinema SFX Mode: load Hollywood Trailer Boom SFX preset (auto switches to SFX mode, 4s, x4 takes!)
    await page.getByTestId('template-tab-builtin').click();
    await page.getByTestId('template-cat-sfx-cinema-film').click();
    await expect(page.getByTestId('musician-preset-37-sfx-cinema-boom-braam')).toBeVisible();
    await page.getByTestId('btn-load-preset-37-sfx-cinema-boom-braam').click();
    await expect(page.getByTestId('template-browser-modal')).toBeHidden();
    await expect(page.getByTestId('composer-mode-btn')).toContainText('音效');
    await expect(page.getByTestId('composer-duration-btn')).toContainText('4s');
    await expect(page.getByTestId('composer-bpm-btn')).toBeHidden();
    await expect(page.getByTestId('setting-group-score')).toBeHidden();
    await setComposerDuration(page, 'btn-sfx-dur-2');
    await expect(page.getByTestId('composer-duration-btn')).toContainText('2s');
    await page.waitForTimeout(200);
    if (!process.env.TAPE_DECK_TEST_EXECUTABLE) {
      await page.screenshot({ path: path.join(SCREENSHOT_DIR, '12-modular-sfx-mode-zh-dark.png') });
    }

    // Switch back to Music preset, test EN view & compact dock & Suno x2 generation
    await openTemplateBrowser(page, 'musician');
    await page.getByTestId('template-cat-all').click();
    await page.getByTestId('btn-load-preset-13-orchestra-epic-symphony').click();
    await expect(page.getByTestId('template-browser-modal')).toBeHidden();
    await page.getByTestId('btn-toggle-locale').click();
    await openOutputDrawer(page);
    await page.getByTestId('musician-lang-en').click();
    await expect(page.getByTestId('musician-compiled-prompt')).toContainText(/symphony orchestra/i, { timeout: 10_000 });
    await page.waitForTimeout(200);
    if (!process.env.TAPE_DECK_TEST_EXECUTABLE) {
      await page.screenshot({ path: path.join(SCREENSHOT_DIR, '09-modular-custom-preset-en-dark.png') });
    }

    // Switch back to Simplified Chinese, collapse Dock for minimalist Studio view screenshot, then re-expand
    await page.getByTestId('btn-toggle-locale').click();
    await page.getByTestId('btn-toggle-dock').click();
    await expect(page.getByTestId('module-dock')).toBeHidden();
    await page.waitForTimeout(200);
    if (!process.env.TAPE_DECK_TEST_EXECUTABLE) {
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
    if (!process.env.TAPE_DECK_TEST_EXECUTABLE) {
      await page.screenshot({ path: path.join(SCREENSHOT_DIR, '11-studio-dual-take-zh.png') });
    }
  } finally {
    await app.close();
    safeCleanup(root);
  }
});

/**
 * Drags with the real mouse. `at` is a point inside the target as fractions of its size; `during`
 * runs while the thing is held over the target. The target may appear only once the drag has begun.
 */
async function dragWithMouse(page, from, to, { at = [0.5, 0.5], key, during } = {}) {
  await from.scrollIntoViewIfNeeded();
  const a = await from.boundingBox();
  const start = [a.x + Math.min(30, a.width / 2), a.y + a.height / 2];
  await page.mouse.move(...start);
  await page.mouse.down();
  await page.mouse.move(start[0] + 12, start[1] + 6, { steps: 3 });
  // The page picks the drag up just after `dragstart`; moves sent before that would be lost.
  await expect(page.getByTestId('musician-timeline')).toHaveAttribute('data-dragging', /./);
  const b = await to.boundingBox();
  const end = [b.x + b.width * at[0], b.y + b.height * at[1]];
  if (key) await page.keyboard.down(key);
  // Entering an element only sends `dragenter`; `dragover` takes a second move on that element.
  // A held mouse keeps sending it by itself, Playwright does not.
  await page.mouse.move(...end, { steps: 4 });
  await page.mouse.move(...end);
  if (during) await during();
  await page.mouse.up();
  if (key) await page.keyboard.up(key);
}

test('Musician: every drag has a result, a keyboard way and an undo', async () => {
  const { root, dir } = makeTempDir('tape-deck-e2e-drag-');
  const audio = path.resolve(DESKTOP_DIR, '..', 'examples', 'showcase', 'audio', '01_8bit-bgm_ambient.mp3');
  const app = await launchApp(dir, { TAPE_DECK_TEST_MODE: 'fixture' });
  try {
    const page = await app.firstWindow();
    await page.setViewportSize({ width: 1360, height: 860 });
    await ensureZhLocale(page);
    await suppressMusicianGuide(page);
    await page.getByTestId('mode-switch-pro').click();
    await expect(page.getByTestId('module-dock')).toBeVisible();
    await page.getByTestId('dock-tab-sound').click();
    await page.getByTestId('dock-sound-toggle-lead').click();

    const song = page.getByTestId('global-drop-zone');
    const stageTab = i => page.getByTestId(`stage-drop-zone-${i}`);
    const activePanel = page.getByTestId('active-stage-panel');
    const inst = i => page.getByTestId(`dock-inst-lead-${i}`);
    const names = lane => lane.locator('[data-block]').allInnerTexts();
    const sections = () => page.locator('[data-testid^="stage-header-"] > span:first-child').allInnerTexts();
    const undo = () => page.getByTestId('btn-undo').click();
    const [n0, n1] = [(await inst(0).innerText()).split('\n')[0], (await inst(1).innerText()).split('\n')[0]];

    // Library -> whole song, library -> active stage detail panel (verifies drop hint)
    await dragWithMouse(page, inst(0), song);
    await expect.poll(() => names(song)).toEqual([n0]);
    await expect(page.getByTestId('inspector-title')).toHaveText(n0);
    await page.getByTestId('stage-header-1').click();
    await dragWithMouse(page, inst(0), activePanel, {
      during: () => expect(activePanel).toContainText('松开：加入这里'),
    });
    await expect.poll(() => names(activePanel)).toEqual([n0]);
    await expect(page.getByTestId('stage-block-count-1')).toHaveText('1');

    // A place that already has the module says so and takes nothing
    await dragWithMouse(page, inst(0), song, { during: () => expect(song).toContainText('这里已有这个模块') });
    await expect.poll(() => names(song)).toEqual([n0]);

    // The marker shows where it goes: before the first module, not at the end
    await dragWithMouse(page, inst(1), song.locator('[data-block]').first(), {
      at: [0.1, 0.5],
      during: () => expect(song.getByTestId('insert-marker')).toBeVisible(),
    });
    await expect.poll(() => names(song)).toEqual([n1, n0]);

    // Reorder within a lane, move to another stage tab, copy with Alt to another stage tab, take each step back
    const first = song.locator('[data-block]').first();
    await dragWithMouse(page, first, song.locator('[data-block]').nth(1), { at: [0.9, 0.5] });
    await expect.poll(() => names(song)).toEqual([n0, n1]);
    await dragWithMouse(page, song.locator('[data-block]').nth(1), stageTab(0), {
      during: () => expect(stageTab(0)).toHaveClass(/daw-drop-active/),
    });
    await expect.poll(() => names(song)).toEqual([n0]);
    await expect.poll(() => names(activePanel)).toEqual([n1]);
    await dragWithMouse(page, activePanel.locator('[data-block]'), stageTab(2), { key: 'Alt' });
    await expect.poll(() => names(activePanel)).toEqual([n1]);
    await expect(page.getByTestId('stage-block-count-2')).toHaveText('1');
    await expect(page.getByTestId('stage-block-count-0')).toHaveText('1');
    await undo();
    await expect(page.getByTestId('stage-block-count-2')).toHaveText('0');
    await page.getByTestId('stage-header-0').click();
    await expect.poll(() => names(activePanel)).toEqual([n1]);

    // Remove by dragging
    await dragWithMouse(page, activePanel.locator('[data-block]'), page.locator('body'), {
      during: async () => {
        const trash = await page.getByTestId('block-trash-zone').boundingBox();
        await page.mouse.move(trash.x + 20, trash.y + 20, { steps: 4 });
        await page.mouse.move(trash.x + 20, trash.y + 20);
      },
    });
    await expect.poll(() => names(activePanel)).toEqual([]);
    await expect(page.getByTestId('block-trash-zone')).toBeHidden();
    await undo();
    await expect.poll(() => names(activePanel)).toEqual([n1]);

    // The same by keyboard, with the focus following the module across lanes & Master-Detail stages
    await activePanel.locator('[data-block]').click();
    await page.keyboard.press('Alt+ArrowUp');
    await expect.poll(() => names(song)).toEqual([n0, n1]);
    await page.keyboard.press('Alt+ArrowLeft');
    await expect.poll(() => names(song)).toEqual([n1, n0]);
    await page.keyboard.press('Alt+ArrowDown');
    await expect.poll(() => names(activePanel)).toEqual([n1]);
    await page.keyboard.press('Alt+ArrowRight');
    await expect.poll(() => names(activePanel)).toEqual([n0, n1]);
    await page.keyboard.press('Delete');
    await expect.poll(() => names(activePanel)).toEqual([n0]);
    await page.keyboard.press('Control+z');
    await expect.poll(() => names(activePanel)).toEqual([n0, n1]);
    await inst(1).focus();
    await page.keyboard.press('Enter');
    await expect(page.getByTestId('dock-add-target-popover')).toBeVisible();
    await page.getByTestId('dock-add-target-stage-3').click();
    await page.getByTestId('stage-header-3').click();
    await expect.poll(() => names(activePanel)).toEqual([n1]);

    // Sections: reorder, insert from the library, keyboard, delete
    expect(await sections()).toEqual(['前奏', '主题 A', '主题 B', '桥段', '主题 A 再现', '尾奏']);
    await dragWithMouse(page, page.getByTestId('stage-header-0'), stageTab(2), { at: [0.9, 0.5] });
    await expect.poll(sections).toEqual(['主题 A', '主题 B', '前奏', '桥段', '主题 A 再现', '尾奏']);
    await undo();
    await page.getByTestId('dock-tab-form').click();
    await dragWithMouse(page, page.getByTestId('dock-section-solo'), stageTab(0), { at: [0.1, 0.5] });
    await expect.poll(sections).toEqual(['独奏', '前奏', '主题 A', '主题 B', '桥段', '主题 A 再现', '尾奏']);
    await page.getByTestId('stage-header-0').focus();
    await page.keyboard.press('Alt+ArrowRight');
    await expect.poll(async () => (await sections()).slice(0, 2)).toEqual(['前奏', '独奏']);
    await page.keyboard.press('Delete');
    await expect.poll(async () => (await sections()).length).toBe(6);
    await page.getByTestId('btn-notice-undo').click();
    await expect.poll(async () => (await sections()).slice(0, 2)).toEqual(['前奏', '独奏']);

    // Template Browser Modal: "+ Mix" merges preset modules without overriding structure/BPM; "Use as base" replaces them
    await openTemplateBrowser(page, 'musician');
    await page.getByTestId('btn-mashup-preset-13-orchestra-epic-symphony').click();
    await expect(page.getByTestId('template-browser-modal')).toBeHidden();
    await expect.poll(async () => (await names(song)).length).toBeGreaterThan(3);
    expect(await sections()).toHaveLength(7);
    await expect(page.getByTestId('composer-bpm-btn')).toContainText('自动');
    await openTemplateBrowser(page, 'musician');
    await page.getByTestId('btn-load-preset-13-orchestra-epic-symphony').click();
    await expect(page.getByTestId('template-browser-modal')).toBeHidden();
    await expect(page.getByTestId('composer-bpm-btn')).toContainText('86 BPM');
    expect(await sections()).toHaveLength(6);

    // The undo of a notice goes away with the next edit, or it would take back that one
    await expect(page.getByTestId('btn-notice-undo')).toBeVisible();
    await page.getByTestId('stage-header-0').press('Alt+ArrowRight');
    await expect(page.getByTestId('btn-notice-undo')).toBeHidden();

    // Files: lyrics, a score, audio, and one that fits nowhere
    await dropTextFile(page, 'studio-view', 'notes.pdf', 'application/pdf', 'x');
    await expect(page.getByTestId('banner-notice')).toContainText('只支持');
    await dropTextFile(page, 'studio-view', 'song.lrc', '', '[00:01.00][Verse 1]\n[00:02.00]窗外的雨');
    await expect(page.getByTestId('composer-mode-btn')).toContainText('歌曲');
    await page.getByTestId('stage-header-0').click();
    await expect(activePanel).toContainText('窗外的雨');
    await dropTextFile(page, 'studio-view', 'tune.abc', '', 'X:1\nK:C\nCDEF|');
    await expect(page.getByTestId('input-abc-score')).toHaveValue(/K:C/);
    await expect(page.getByTestId('input-abc-score')).toBeFocused();
    await page.evaluate(() => {
      const input = document.body.appendChild(document.createElement('input'));
      input.type = 'file';
      input.id = 'picked-audio';
    });
    await page.locator('#picked-audio').setInputFiles(audio);
    const files = await page.evaluateHandle(() => {
      const dt = new DataTransfer();
      dt.items.add(document.querySelector('#picked-audio').files[0]);
      return dt;
    });
    await page.getByTestId('studio-view').dispatchEvent('dragover', { dataTransfer: files });
    await expect(page.getByTestId('drop-files')).toBeVisible();
    await page.getByTestId('studio-view').dispatchEvent('drop', { dataTransfer: files });
    await expect(page.getByTestId('reverse-step-1')).toBeVisible();
    await expect(page.getByTestId('btn-reverse-generate')).toBeEnabled({ timeout: 25_000 });
  } finally {
    await app.close();
    safeCleanup(root);
  }
});

test('Musician: top DAW spec bar stays live alongside properties, and changed settings can be taken back', async () => {
  const { root, dir } = makeTempDir('tape-deck-e2e-inspector-');
  const app = await launchApp(dir, { TAPE_DECK_TEST_MODE: 'fixture' });
  try {
    const page = await app.firstWindow();
    // Compact desktop window: everything stays reachable alongside the Properties/Output drawer.
    await page.setViewportSize({ width: 1024, height: 700 });
    await ensureZhLocale(page);
    await suppressMusicianGuide(page);
    await recordGenerate(app);
    await page.getByTestId('mode-switch-pro').click();
    await expect(page.getByTestId('studio-view')).toBeVisible();
    // Keep the left library out of the way on the compact 1024x700 window so ComposerBox & stages share the viewport cleanly.
    await expect(page.getByTestId('module-dock')).toBeVisible();
    await page.getByTestId('btn-toggle-dock').click();
    await expect(page.getByTestId('module-dock')).toBeHidden();
    await openTemplateBrowser(page, 'musician');
    await page.getByTestId('btn-load-preset-01-8bit-virtuoso').click();
    await expect(page.getByTestId('template-browser-modal')).toBeHidden();
    await expect(page.getByTestId('module-dock')).toBeHidden();
    await expect(page.getByTestId('btn-generate')).toBeInViewport();
    // ACE Music attribution lives in Settings -> Engine rather than crowding PlayerDock.
    await expect(page.getByTestId('player-dock').getByTestId('link-ace-music')).toHaveCount(0);

    // Selecting a section opens Properties drawer while ComposerBox spec bar pills stay live alongside it
    await page.getByTestId('stage-header-0').click();
    await expect(page.getByTestId('inspector-scope')).toContainText('走向提示');
    await page.getByTestId('composer-bpm-btn').scrollIntoViewIfNeeded();
    for (const pill of ['composer-bpm-btn', 'composer-key-btn', 'composer-duration-btn']) {
      await expect(page.getByTestId(pill)).toBeVisible();
      await expect(page.getByTestId(pill)).toBeInViewport();
    }
    await expect(page.getByTestId('inspector-scope')).toContainText('走向提示');

    // A number is held until it is in range and stays reflected directly in the ComposerBox spec bar with red *
    await clickPopoverTrigger(page, page.getByTestId('composer-bpm-btn'), page.getByTestId('composer-bpm-popover'));
    await page.getByTestId('input-bpm').fill('9');
    await expect(page.getByTestId('input-bpm')).toHaveValue('9');
    await page.getByTestId('input-bpm').press('Tab');
    await expect(page.getByTestId('input-bpm')).toHaveValue('40');
    await page.getByTestId('input-bpm').fill('96');
    await page.getByTestId('input-bpm').blur();
    await page.keyboard.press('Escape');
    await expect(page.getByTestId('composer-bpm-popover')).toBeHidden();
    await expect(page.getByTestId('composer-bpm-btn')).toContainText('96 BPM');
    await expect(page.getByTestId('modified-mark-bpm')).toBeVisible();

    // Every Output & Render setting is there once (format at top + 4 QuietDisclosure groups)
    await expect(page.getByTestId('drawer-output-changed-badge')).toBeHidden();
    await openOutputDrawer(page);
    await expect(page.getByTestId('select-advanced-format')).toHaveCount(1);
    for (const grp of ['takes', 'score', 'render', 'prompt']) {
      await page.getByTestId(`setting-group-toggle-${grp}`).click();
    }
    for (const key of [
      'takeStrategy', 'musicTemperature', 'seed', 'loopPenalty', 'sampler', 'steps', 'cfgScale',
      'abc', 'score', 'scoreSemitones', 'scoreOctaves', 'lockPlanCaption', 'promptLang',
    ]) {
      await expect(page.getByTestId(`setting-${key}`)).toHaveCount(1);
    }

    // A setting without effect says why, and how to get it back
    await expect(page.getByTestId('input-musicTemperature')).toBeDisabled();
    await page.getByTestId('btn-twin-for-musicTemperature').click();
    await expect(page.getByTestId('input-musicTemperature')).toBeEnabled();
    await page.getByTestId('input-advanced-steps').fill('24');
    await expect(page.getByTestId('modified-mark-steps')).toBeVisible();
    await page.getByTestId('select-advanced-format').selectOption('flac');
    await expect(page.getByTestId('modified-mark-format')).toBeVisible();
    await selectTakeCount(page, 4);

    // Status bar & Output tab flag modified settings; clicking status indicator leads straight back to Output & single reset works
    await page.getByTestId('stage-header-0').click();
    await expect(page.getByTestId('drawer-output-changed-badge')).toBeVisible();
    await expect(page.getByTestId('status-modified-indicator')).toBeVisible();
    await page.getByTestId('status-modified-indicator').click();
    const modPopover = page.getByTestId('status-modified-indicator-popover');
    await expect(modPopover).toBeVisible();
    await modPopover.locator('button').click();
    await expect(page.getByTestId('drawer-panel-output')).toBeVisible();
    await page.getByTestId('reset-steps').click();
    await expect(page.getByTestId('input-advanced-steps')).toHaveValue('16');
    await expect(page.getByTestId('modified-mark-steps')).toBeHidden();
    await page.getByTestId('btn-generate').click();
    await expect(page.getByTestId('track-card-3')).toBeVisible({ timeout: 25_000 });
    const sent = await lastGenerate(app);
    expect(sent).toMatchObject({ bpm: 96, steps: 16, format: 'flac', take_count: 4, take_strategy: 'twin-seeds' });

    await openOutputDrawer(page);
    await page.getByTestId('btn-reset-advanced').click();
    await expect(page.getByTestId('drawer-output-changed-badge')).toBeHidden();
    await expect(page.getByTestId('select-advanced-format')).toHaveValue('mp3');
    await expect(page.getByTestId('composer-strategy-btn')).toContainText('稳健 + 灵感');
    await expect(page.getByTestId('composer-bpm-btn')).toContainText('96 BPM');

    // Verify ACE Music attribution is cleanly visible inside Settings -> Engine subtab
    await page.getByTestId('nav-settings').click();
    await page.getByTestId('settings-tab-engine').click();
    await expect(page.getByTestId('link-ace-music')).toBeInViewport({ ratio: 1 });
    await expect(page.getByTestId('link-ace-music')).toHaveText('ACE Music');
  } finally {
    await app.close();
    safeCleanup(root);
  }
});

test('US-6: Beginner Simple Mode (Suno-style default), DND showcase & vibe drops, Online Manual & Light theme', async () => {
  const { root, dir } = makeTempDir('tape-deck-e2e-simple-');
  mkdirSync(SCREENSHOT_DIR, { recursive: true });
  const app = await launchApp(dir, { TAPE_DECK_TEST_MODE: 'fixture' });

  try {
    const page = await app.firstWindow();
    await page.setViewportSize({ width: 1360, height: 860 });

    // Ensure Simplified Chinese
    await ensureZhLocale(page);

    // 1. Opens directly in Simple Mode with zero Pro/ML clutter
    await expect(page.getByTestId('simple-studio-view')).toBeVisible();
    await expect(page.getByTestId('module-dock')).toBeHidden();
    await expect(page.getByTestId('simple-drop-zone')).toBeVisible();

    // 2. DND: Drag a Vibe chip from ComposerBox preset popover into Simple Drop Zone
    await clickPopoverTrigger(
      page,
      page.getByTestId('composer-preset-btn'),
      page.getByTestId('composer-preset-popover'),
    );
    const dropZone = page.getByTestId('simple-prompt-input');
    await page.getByTestId('simple-vibe-08-lofi-tokyo-rain').dragTo(dropZone);
    const dropFeedback = page.getByTestId('banner-notice');
    await expect(dropFeedback).toBeVisible({ timeout: 5_000 });
    await expect(dropFeedback).toContainText(/Lofi|Lo-Fi|东京雨窗/i, { timeout: 5_000 });
    const vibeFeedbackText = await dropFeedback.innerText();

    await expect(page.getByTestId('quick-style-summary')).toContainText(/BPM/);
    await openTemplateBrowser(page, 'quick');
    await page.getByTestId('template-tab-online').click();

    // 3. Apply an offline Showcase example from the unified Template Browser Modal (Online Presets tab)
    const firstShowcase = page.locator('[data-testid^="library-card-"]').first();
    await expect(firstShowcase).toBeVisible();
    await firstShowcase.locator('[data-testid^="btn-use-template-"]').click();
    await expect(page.getByTestId('template-browser-modal')).toBeHidden();
    await expect(dropFeedback).toBeVisible({ timeout: 5_000 });
    await expect(dropFeedback).not.toHaveText(vibeFeedbackText, { timeout: 5_000 });
    await expect(dropFeedback).toContainText(/8-bit|像素|RPG/i, { timeout: 5_000 });

    // 4. Switch to Vocal mode -> lyrics box appears -> insert template -> generate 2 takes
    await selectCreationMode(page, 'quick', 'vocal');
    await expect(page.getByTestId('simple-lyrics-panel')).toBeVisible();
    await page.getByTestId('btn-simple-lyrics-template').click();
    await expect(page.getByTestId('simple-lyrics-input')).toHaveValue(/\[Chorus/i);
    await page.getByTestId('simple-prompt-input').fill('温暖治愈的夏日海边流行歌');
    await page.getByTestId('btn-simple-generate').click();
    await expect(page.getByTestId('track-card-0')).toBeVisible({ timeout: 25_000 });
    await expect(page.getByTestId('track-card-1')).toBeVisible({ timeout: 25_000 });

    await page.getByTestId('simple-studio-view').evaluate(el => {
      el.scrollTop = 0;
    });
    await page.waitForTimeout(200);
    if (!process.env.TAPE_DECK_TEST_EXECUTABLE) {
      await page.screenshot({ path: path.join(SCREENSHOT_DIR, '14-simple-studio-zh-dark.png') });
    }

    // 5. Capture Simple Mode in Light theme + English
    await page.getByTestId('btn-toggle-locale').click();
    await pickTheme(page, 'light');
    await page.getByTestId('simple-studio-view').evaluate(el => {
      el.scrollTop = 0;
    });
    await page.waitForTimeout(200);
    if (!process.env.TAPE_DECK_TEST_EXECUTABLE) {
      await page.screenshot({ path: path.join(SCREENSHOT_DIR, '15-simple-studio-en-light.png') });
    }
    await pickTheme(page, 'dark');
    await page.getByTestId('btn-toggle-locale').click();

    // 6. Verify V9.2 contextual online manual link (in-app KnowledgeView removed)
    await app.evaluate(({ ipcMain }) => {
      globalThis.us6ExternalUrls = [];
      ipcMain.removeHandler('ace:openExternal');
      ipcMain.handle('ace:openExternal', (_event, url) => {
        globalThis.us6ExternalUrls.push(url);
        return true;
      });
    });
    await expect(page.getByTestId('knowledge-view')).toHaveCount(0);
    await page.getByTestId('nav-knowledge').click();
    await expect(page.getByTestId('knowledge-view')).toHaveCount(0);
    await page.evaluate(() => window.localStorage.setItem('tape-deck:musician-guide-seen-v1', '1'));
    await page.getByTestId('mode-switch-pro').click();
    await expect(page.getByTestId('studio-view')).toBeVisible();
    await page.getByTestId('nav-knowledge').click();
    expect(await app.evaluate(() => globalThis.us6ExternalUrls)).toEqual([
      'https://slassgear.com/tools/tape-deck/manual/#quick',
      'https://slassgear.com/tools/tape-deck/manual/#musician',
    ]);
  } finally {
    await app.close();
    safeCleanup(root);
  }
});

test('Tracks appear although every state answer is slower than the polling', async () => {
  const { root, dir } = makeTempDir('tape-deck-e2e-slow-state-');
  const app = await launchApp(dir, { TAPE_DECK_TEST_MODE: 'fixture' });
  try {
    const page = await app.firstWindow();
    await ensureZhLocale(page);
    await app.evaluate(({ ipcMain }) => {
      const original = ipcMain._invokeHandlers.get('ace:call');
      ipcMain.removeHandler('ace:call');
      ipcMain.handle('ace:call', async (event, method, params) => {
        const result = await original(event, method, params);
        if (method === 'state') await new Promise(resolve => setTimeout(resolve, 1500));
        return result;
      });
    });
    await page.getByTestId('simple-prompt-input').fill('雨夜 lofi');
    await page.getByTestId('btn-simple-generate').click();
    await expect(page.getByTestId('track-card-1')).toBeVisible({ timeout: 10_000 });
  } finally {
    await app.close();
    safeCleanup(root);
  }
});

test('A damaged song list and a song whose disk is away are named, and nothing is lost', async () => {
  const { root, dir } = makeTempDir('tape-deck-damaged-');
  const home = path.join(dir, 'home');
  mkdirSync(path.join(home, 'outputs', 'tracks'), { recursive: true });
  const song = path.join(home, 'outputs', 'tracks', 'away.wav');
  const text = JSON.stringify([5, { id: 'away', title: 'Away', audio_path: song, created_at: '2026-01-01T00:00:00' }]);
  writeFileSync(path.join(home, 'tracks_index.json'), text);
  const app = await launchApp(dir, { TAPE_DECK_TEST_MODE: 'fixture' });
  try {
    const page = await app.firstWindow();
    await ensureZhLocale(page);
    await expect(page.getByTestId('set-aside')).toContainText('tracks_index.json.old');
    expect(readFileSync(path.join(home, 'tracks_index.json.old'), 'utf8')).toBe(text);
    await page.getByTestId('set-aside').getByRole('button').click();
    await expect(page.getByTestId('set-aside')).toBeHidden();
    await page.getByTestId('nav-works').click();
    await expect(page.getByTestId('missing-track-0')).toBeVisible();
    await expect(page.getByTestId('btn-play-track-0')).toBeDisabled();
    writeFileSync(song, 'back');
    await expect(page.getByTestId('missing-track-0')).toBeHidden({ timeout: 45_000 }); // Looked for every 30 s.
    await page.getByTestId('btn-more-track-0').click();
    await page.getByTestId('btn-delete-track-0').click();
    await expect(page.getByRole('alertdialog')).toContainText('分离出的音轨');
  } finally {
    await app.close();
  }
  // The notice was closed, so the next start does not show it again; another damaged file it does.
  for (const damaged of [false, true]) {
    if (damaged) writeFileSync(path.join(home, 'custom_presets.json'), '[{');
    const next = await launchApp(dir, { TAPE_DECK_TEST_MODE: 'fixture' });
    try {
      const page = await next.firstWindow();
      await expect(page.getByTestId('nav-works')).toBeVisible();
      if (damaged) await expect(page.getByTestId('set-aside')).toContainText('custom_presets.json.old');
      await expect(page.getByTestId('set-aside')).toHaveCount(damaged ? 1 : 0);
      await expect(page.getByTestId('set-aside').getByText('tracks_index')).toHaveCount(0);
    } finally {
      await next.close();
    }
  }
  safeCleanup(root);
});

const { preferences } = preferencesModule;

test('A damaged preferences file is renamed, not replaced', async () => {
  const { root, dir } = makeTempDir('tape-deck-preferences-');
  const file = path.join(dir, 'preferences.json');
  const warn = console.warn;
  console.warn = () => {};
  try {
    for (const [damaged, kept] of [['{"theme": "light"', 'preferences.json.old'], ['[]', 'preferences.json.old-2']]) {
      writeFileSync(file, damaged);
      preferences(file, 'en').set({ zoom: 1.1 });
      expect(readFileSync(path.join(dir, kept), 'utf8')).toBe(damaged);
      expect(readJson(file).zoom).toBe(1.1);
    }
    writeFileSync(file, '\uFEFF{"theme":"light"}');
    expect(preferences(file, 'en').get().theme).toBe('light');
  } finally {
    console.warn = warn;
    safeCleanup(root);
  }
});

test('Quick create starts empty, and a track brings its whole recipe back', async () => {
  const { root, dir } = makeTempDir('tape-deck-e2e-recipe-');
  const app = await launchApp(dir, { TAPE_DECK_TEST_MODE: 'fixture' });
  try {
    const page = await app.firstWindow();
    await page.setViewportSize({ width: 1360, height: 860 });
    await ensureZhLocale(page);
    await suppressMusicianGuide(page);
    await recordGenerate(app);

    // Nothing is chosen for the user, and the length shown is the length in use.
    await expect(page.getByTestId('composer-preset-btn')).toBeVisible();
    await expect(page.getByTestId('quick-style-summary')).toBeHidden();
    await expect(page.getByTestId('btn-simple-generate')).toHaveAttribute('aria-disabled', 'true');
    await expect(page.getByTestId('btn-simple-generate')).toBeInViewport();
    await expect(page.getByTestId('composer-duration-btn')).toContainText('60s');
    await clickPopoverTrigger(
      page,
      page.getByTestId('composer-duration-btn'),
      page.getByTestId('composer-duration-popover'),
    );
    await expect(page.getByTestId('simple-duration-60')).toHaveAttribute('aria-pressed', 'true');
    await page.keyboard.press('Escape');
    await expect(page.getByTestId('composer-duration-popover')).toBeHidden();

    // One sentence alone: no preset leaks into the request.
    await page.getByTestId('simple-prompt-input').fill('雨夜 lofi');
    await page.getByTestId('btn-simple-generate').click();
    await expect(page.getByTestId('track-card-1')).toBeVisible({ timeout: 25_000 });
    const plain = await lastGenerate(app);
    expect(plain.prompt).toBe('雨夜 lofi');
    expect(plain.template_id).toBeNull();
    expect(plain.recipe.composition.globalBlocks).toEqual([]);

    // A song with a style, modules and lyrics.
    await clickPopoverTrigger(
      page,
      page.getByTestId('composer-preset-btn'),
      page.getByTestId('composer-preset-popover'),
    );
    await page.getByTestId('simple-vibe-08-lofi-tokyo-rain').click();
    await expect(page.getByTestId('simple-prompt-input')).toHaveValue('雨夜 lofi');
    await selectCreationMode(page, 'quick', 'vocal');
    await dropTextFile(page, 'simple-drop-zone', 'song.txt', 'text/plain', '[Verse 1]\n窗外的雨\n\n[Chorus]\n一直下');
    await expect(page.getByTestId('simple-lyrics-input')).toHaveValue(/窗外的雨/);
    await expect(page.getByTestId('btn-simple-generate')).not.toHaveAttribute('aria-disabled', 'true', { timeout: 25_000 });
    await page.getByTestId('btn-simple-generate').click();
    await expect(page.getByTestId('track-card-3')).toBeVisible({ timeout: 25_000 });
    const song = await lastGenerate(app);
    expect(song.creation_mode).toBe('vocal');
    expect(song.prompt).not.toMatch(/instrumental/i);
    const saved = song.recipe.composition;
    expect(saved.globalBlocks.length).toBeGreaterThan(0);
    expect(saved.stages.map(s => s.tag)).toEqual(['Verse 1', 'Chorus']);

    // State is polled all the time and must not carry recipes.
    const polled = await page.evaluate(() => window.aceStudio.call('state'));
    expect(polled.tracks[0].has_recipe).toBe(true);
    expect(JSON.stringify(polled)).not.toContain('globalBlocks":[{"uid":"' + saved.globalBlocks[0].uid);

    // Clear everything, see what differs, then bring it back.
    await page.getByTestId('btn-simple-clear-style').click();
    await selectCreationMode(page, 'quick', 'instrumental');
    await page.getByTestId('simple-prompt-input').fill('别的');
    await page.getByTestId('btn-details-track-0').click();
    await page.getByTestId('track-details-tech-toggle').click();
    await expect(page.getByTestId('track-recipe-diff')).toContainText('描述');
    await page.getByTestId('btn-continue-track-0').click();
    await expect(page.getByTestId('banner-notice')).toContainText('完整配方');
    await expect(page.getByTestId('simple-lyrics-input')).toHaveValue(/窗外的雨/);
    await expect(page.getByTestId('track-details')).toContainText('和当前编辑内容一致');
    await expect(page.getByTestId('btn-simple-generate')).not.toHaveAttribute('aria-disabled', 'true', { timeout: 25_000 });
    await page.getByTestId('btn-simple-generate').click();
    await expect(page.getByTestId('track-card-5')).toBeVisible({ timeout: 25_000 });
    expect((await lastGenerate(app)).recipe.composition).toEqual(saved);

    // Undo takes back a replacement in one step; text fields keep their own undo.
    await page.getByTestId('btn-simple-clear-style').click();
    await expect(page.getByTestId('quick-style-summary')).toBeHidden();
    await page.getByTestId('btn-notice-undo').click();
    await expect(page.getByTestId('quick-style-summary')).toBeVisible();

    // Deleting asks first.
    await page.getByTestId('btn-more-track-0').click();
    await page.getByTestId('btn-delete-track-0').click();
    await expect(page.getByTestId('track-card-5')).toBeVisible();
    await page.getByTestId('btn-confirm-delete').click();
    await expect(page.getByTestId('track-card-5')).toBeHidden();
  } finally {
    await app.close();
    safeCleanup(root);
  }
});

test('Song reverse: what is switched off stays out, and the result goes on unchanged', async () => {
  const { root, dir } = makeTempDir('tape-deck-e2e-reverse-');
  const audio = path.resolve(DESKTOP_DIR, '..', 'examples', 'showcase', 'audio', '01_8bit-bgm_ambient.mp3');
  const app = await launchApp(dir, { TAPE_DECK_TEST_MODE: 'fixture' });

  try {
    await app.evaluate(async ({ dialog }, audioPath) => {
      dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [audioPath] });
    }, audio);
    const page = await app.firstWindow();
    await page.setViewportSize({ width: 1360, height: 860 });
    await ensureZhLocale(page);
    await suppressMusicianGuide(page);
    await recordGenerate(app);
    const generate = page.getByTestId('btn-reverse-generate');
    const summary = page.getByTestId('reverse-summary');

    await page.getByTestId('mode-switch-reverse').click();
    await expect(page.getByTestId('reverse-step-1')).toBeVisible();
    await expect(page.getByTestId('reverse-actions')).toBeHidden();
    await page.getByTestId('btn-reverse-choose-file').click();
    await expect(generate).toBeEnabled({ timeout: 25_000 });

    // Everything kept: both takes come from one recipe.
    await expect(summary).toContainText(/\d+ BPM/);
    await generate.click();
    await expect(page.getByTestId('track-card-1')).toBeVisible({ timeout: 25_000 });
    const kept = await lastGenerate(app);
    expect(kept.take_strategy).toBe('twin-seeds');
    expect(kept.take_count).toBe(2);
    expect(kept.bpm).toBeGreaterThan(0);
    expect(kept.prompt).toContain('BPM');
    expect(kept.recipe.reference.filename).toBe('01_8bit-bgm_ambient.mp3');
    expect(kept.recipe.reference.result).toBeUndefined();

    // Tempo, key and instruments off: gone from the fields, the modules and the text alike.
    const instruments = await page.getByTestId('reverse-detected-instruments').locator('button').allInnerTexts();
    for (const key of ['bpm', 'key', 'instruments']) await page.getByTestId(`reverse-keep-${key}`).uncheck();
    await expect(summary).not.toContainText(/BPM|大调|小调/);
    await expect(generate).toBeEnabled({ timeout: 25_000 });
    await generate.click();
    await expect(page.getByTestId('track-card-3')).toBeVisible({ timeout: 25_000 });
    const free = await lastGenerate(app);
    expect(free.bpm).toBeNull();
    expect(free.keyscale).toBeNull();
    const sent = `${free.prompt}\n${free.lyrics}\n${free.user_direction}`;
    expect(sent).not.toMatch(/\d+\s*BPM|\bin [A-G][#♭]? (?:major|minor)|调性/i);
    for (const name of instruments) expect(sent.toLowerCase()).not.toContain(name.toLowerCase());
    expect(free.recipe.composition.globalBlocks.map(b => b.kind)).not.toContain('instrument');
    expect(free.recipe.composition.stages.map(s => s.tag)).toEqual(kept.recipe.composition.stages.map(s => s.tag));

    // Sent to Musician it is the same composition; the reference bar leads back with the choices intact.
    await page.getByTestId('btn-reverse-mode-fresh-twist').click();
    await expect(page.getByTestId('btn-apply-reverse-style')).toBeEnabled();
    const shown = await summary.innerText();
    await page.getByTestId('btn-apply-reverse-style').click();
    await page.getByTestId('mode-switch-simple').click();
    await expect(page.getByTestId('quick-style-summary')).toContainText(shown);
    await page.getByTestId('btn-ref-pill-reopen').click();
    await expect(page.getByTestId('btn-reverse-mode-fresh-twist')).toHaveAttribute('aria-pressed', 'true');
    await expect(page.getByTestId('reverse-keep-bpm')).not.toBeChecked();

    // Editing a track leaves the reverse page and brings its reference back.
    await page.getByTestId('btn-continue-track-3').click();
    await expect(page.getByTestId('simple-studio-view')).toBeVisible();
    await expect(page.getByTestId('reference-tape-pill')).toBeVisible();

    // A style picked afterwards replaces the description the reverse page wrote, not one the user wrote.
    const description = page.getByTestId('simple-prompt-input');
    await expect(description).not.toHaveValue('');
    await openTemplateBrowser(page, 'quick');
    await page.getByTestId('simple-vibe-08-lofi-tokyo-rain').click();
    await expect(page.getByTestId('template-browser-modal')).toBeHidden();
    await expect(description).toHaveValue('');
    await description.fill('雨夜便利店');
    await openTemplateBrowser(page, 'quick');
    await page.getByTestId('simple-vibe-01-8bit-virtuoso').click();
    await expect(page.getByTestId('template-browser-modal')).toBeHidden();
    await expect(description).toHaveValue('雨夜便利店');
  } finally {
    await app.close();
    rmSync(root, { recursive: true, force: true });
  }
});

test('US-7: Audio-Driven Workflow (Contextual Online Manual, Style Reverse, Retake Dialog & SheetSage2 Cover)', async () => {
  const { root, dir } = makeTempDir('tape-deck-e2e-us7-');
  mkdirSync(SCREENSHOT_DIR, { recursive: true });
  const sampleAudioPath = path.resolve(
    DESKTOP_DIR,
    '..',
    'examples',
    'showcase',
    'audio',
    '01_8bit-bgm_ambient.mp3',
  );
  expect(existsSync(sampleAudioPath)).toBeTruthy();

  const app = await launchApp(dir, { TAPE_DECK_TEST_MODE: 'fixture' });

  try {
    // Stub Electron native file picker to return the real bundled showcase MP3
    await app.evaluate(async ({ dialog }, audioPath) => {
      dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [audioPath] });
    }, sampleAudioPath);

    const page = await app.firstWindow();
    await page.setViewportSize({ width: 1360, height: 860 });
    await ensureZhLocale(page);
    await suppressMusicianGuide(page);

    // 1. Verify V9.2 desktop IPC no longer ships knowledge payload & nav-knowledge opens contextual manual externally
    const stateHasKnowledge = await page.evaluate(async () => {
      const state = await window.aceStudio.call('state');
      return Object.prototype.hasOwnProperty.call(state || {}, 'knowledge');
    });
    expect(stateHasKnowledge).toBe(false);
    await expect(page.getByTestId('knowledge-view')).toHaveCount(0);

    await app.evaluate(({ ipcMain }) => {
      globalThis.us7ExternalUrls = [];
      ipcMain.removeHandler('ace:openExternal');
      ipcMain.handle('ace:openExternal', (_event, url) => {
        globalThis.us7ExternalUrls.push(url);
        return true;
      });
    });

    await page.getByTestId('mode-switch-reverse').click();
    await expect(page.getByTestId('reverse-view')).toBeVisible();
    await page.getByTestId('nav-knowledge').click();
    await expect(page.getByTestId('knowledge-view')).toHaveCount(0);
    expect(await app.evaluate(() => globalThis.us7ExternalUrls)).toEqual([
      'https://slassgear.com/tools/tape-deck/manual/#reverse',
    ]);

    // Return to Beginner Simple Studio
    await page.getByTestId('mode-switch-simple').click();
    await expect(page.getByTestId('simple-studio-view')).toBeVisible();

    // 2. Quick create -> choose('audioFile') -> style.reverse -> the reverse page shows what was found
    await page.getByTestId('btn-simple-reverse-audio').click();
    const reverseView = page.getByTestId('reverse-view');
    await expect(reverseView).toBeVisible();
    const findings = page.getByTestId('reverse-findings');
    await expect(findings).toBeVisible({ timeout: 25_000 });
    await expect(findings).toContainText(/\d+\s*BPM/i);
    await expect(findings).toContainText(/大调|小调/);

    // 2a. The default direction stays close to the reference; presets with a match are under fine-tune
    const faithfulBtn = page.getByTestId('btn-reverse-mode-faithful');
    await expect(faithfulBtn).toHaveAttribute('aria-pressed', 'true');
    await expect(page.getByTestId('reverse-preset-pills')).toBeHidden();
    await page.getByTestId('btn-reverse-tune').click();
    const presetPills = page.getByTestId('reverse-preset-pills').locator('button[aria-pressed]');
    const presetCount = await presetPills.count();
    expect(presetCount).toBeGreaterThanOrEqual(1);
    expect(presetCount).toBeLessThanOrEqual(3);
    await expect(presetPills.first()).toContainText(/%/);
    await page.getByTestId('btn-reverse-tune').click();

    // 2b. Toggle an interactive instrument pill off and back on
    const instPills = page.getByTestId('reverse-detected-instruments').locator('button[aria-pressed]');
    const instCount = await instPills.count();
    if (instCount >= 2) {
      const secondInst = page.getByTestId('btn-reverse-inst-1');
      await expect(secondInst).toHaveAttribute('aria-pressed', 'true');
      await secondInst.click();
      await expect(secondInst).toHaveAttribute('aria-pressed', 'false');
      await secondInst.click();
      await expect(secondInst).toHaveAttribute('aria-pressed', 'true');
    }

    // 2c. Switch to 'fresh-twist' (Bridge Solo picker) and 'mashup' (Target Ensemble picker)
    await page.getByTestId('btn-reverse-mode-fresh-twist').click();
    await expect(page.getByTestId('btn-reverse-mode-fresh-twist')).toHaveAttribute('aria-pressed', 'true');
    await expect(page.getByTestId('reverse-bridge-solo-picker')).toBeVisible();
    await page.getByTestId('btn-bridge-solo-alto-sax').click();
    await expect(page.getByTestId('btn-bridge-solo-alto-sax')).toHaveAttribute('aria-pressed', 'true');

    await page.getByTestId('btn-reverse-mode-mashup').click();
    await expect(page.getByTestId('btn-reverse-mode-mashup')).toHaveAttribute('aria-pressed', 'true');
    const mashupPicker = page.getByTestId('reverse-mashup-ensemble-picker');
    await expect(mashupPicker).toBeVisible();
    const firstMashupEns = mashupPicker.locator('[data-testid^="btn-mashup-ensemble-"]').first();
    await firstMashupEns.click();
    await expect(firstMashupEns).toHaveAttribute('aria-pressed', 'true');
    await expect(page.getByTestId('reverse-keep-instruments')).toBeDisabled();

    // Switch back to the default for the screenshot
    await faithfulBtn.click();
    await expect(faithfulBtn).toHaveAttribute('aria-pressed', 'true');

    await page.waitForTimeout(180);
    if (!process.env.TAPE_DECK_TEST_EXECUTABLE) {
      await page.screenshot({ path: path.join(SCREENSHOT_DIR, '18-style-reverse-zh-dark.png') });
    }

    // 3. Send to Musician: the reference bar appears and the instruments are real modules
    await page.getByTestId('btn-apply-reverse-style').click();
    await expect(page.getByTestId('banner-notice')).toBeVisible({ timeout: 5_000 });
    await expect(page.getByTestId('studio-view')).toBeVisible();
    await expect(page.getByTestId('reference-tape-pill')).toBeVisible();
    const globalBlocks = page.getByTestId('global-drop-zone').locator('[data-testid^="canvas-block-"]');
    expect(await globalBlocks.count()).toBeGreaterThanOrEqual(1);

    // Return to Simple Studio -> Generate tracks in fixture mode
    await page.getByTestId('mode-switch-simple').click();
    await expect(page.getByTestId('simple-studio-view')).toBeVisible();
    await page.getByTestId('btn-simple-generate').click();
    await expect(page.getByTestId('track-card-0')).toBeVisible({ timeout: 25_000 });

    // 4. Click Retake button on generated track card -> open RetakeDialog -> adjust cut slider -> confirm Retake
    await page.getByTestId('btn-more-track-0').click();
    const retakeBtn = page.locator('[data-testid^="btn-retake-track-"]').first();
    await expect(retakeBtn).toBeVisible({ timeout: 10_000 });
    await retakeBtn.click();

    const retakeDialog = page.getByTestId('retake-dialog');
    await expect(retakeDialog).toBeVisible({ timeout: 5_000 });
    const cutSlider = page.getByTestId('retake-cut-slider');
    await expect(cutSlider).toBeVisible();

    await page.waitForTimeout(180);
    if (!process.env.TAPE_DECK_TEST_EXECUTABLE) {
      await page.screenshot({ path: path.join(SCREENSHOT_DIR, '19-retake-dialog-zh-dark.png') });
    }

    const sliderMin = Number((await cutSlider.getAttribute('min')) || '2');
    const sliderMax = Number((await cutSlider.getAttribute('max')) || '4');
    const targetCut =
      sliderMax >= 20 ? 18 : sliderMax >= 6 ? Math.floor((sliderMin + sliderMax) / 2) : sliderMin;
    await cutSlider.fill(String(targetCut));
    await page.getByTestId('btn-confirm-retake').click();
    await expect(retakeDialog).toBeHidden({ timeout: 10_000 });

    // Verify new Retake track card appears with Retake @... badge
    const retakeBadge = page.locator('[data-testid^="badge-retake-"]').first();
    await expect(retakeBadge).toBeVisible({ timeout: 25_000 });
    await expect(retakeBadge).toContainText(/Retake\s*@/i);

    // 5. One-click "Use as Style Ref" from Library (Online Presets tab) triggers Style Reverse seamlessly
    await page.getByTestId('nav-library').click();
    await expect(page.getByTestId('library-view')).toBeVisible();
    await page.getByTestId('template-tab-online').click();
    const libStyleRefBtn = page.locator('[data-testid^="btn-library-style-ref-"]').first();
    await expect(libStyleRefBtn).toBeVisible();
    await libStyleRefBtn.click();
    await expect(reverseView).toBeVisible();
    await expect(findings).toBeVisible({ timeout: 25_000 });
    await expect(page.getByTestId('btn-reverse-mode-faithful')).toHaveAttribute('aria-pressed', 'true');

    // 6. Trigger SheetSage2 Cover Transcription -> switches to Pro Studio & populates ABC score
    const transcribeBtn = page.getByTestId('btn-reverse-transcribe-cover');
    await expect(transcribeBtn).toBeEnabled({ timeout: 10_000 });
    await transcribeBtn.click();
    await expect(page.getByTestId('studio-view')).toBeVisible({ timeout: 15_000 });
    const abcScoreInput = page.getByTestId('input-abc-score');
    await expect(abcScoreInput).toBeVisible({ timeout: 15_000 });
    await expect(abcScoreInput).toHaveValue(/X:1/i, { timeout: 15_000 });
    await expect(page.getByTestId('advanced-toggle-abc')).toBeChecked();

    // 7. Verify Settings -> Style Reverse subtab: Drag-and-Drop Priority Pipeline Rack, Toggles, 4 API Presets & Persistence
    await page.getByTestId('nav-settings').click();
    await expect(page.getByTestId('settings-view')).toBeVisible();
    await page.getByTestId('settings-tab-reverse').click();
    await expect(page.getByTestId('settings-extensions-panel')).toBeVisible();
    await expect(page.getByTestId('settings-tab-dot-reverse')).toBeHidden();

    const priorityList = page.getByTestId('reverse-priority-list');
    await expect(priorityList).toBeVisible();

    // Verify default order: #1 local-tagger (ON, always on), #2 local-cli (OFF), #3 openai-compatible (OFF)
    await expect(page.getByTestId('reverse-engine-rank-local-tagger')).toContainText('#1');
    await expect(page.getByTestId('reverse-engine-rank-local-cli')).toContainText('#2');
    await expect(page.getByTestId('reverse-engine-rank-openai-compatible')).toContainText('#3');

    await expect(page.getByTestId('toggle-reverse-engine-local-tagger')).toBeChecked();
    await expect(page.getByTestId('toggle-reverse-engine-local-tagger')).toBeDisabled();
    await expect(page.getByTestId('toggle-reverse-engine-local-cli')).not.toBeChecked();
    await expect(page.getByTestId('toggle-reverse-engine-openai-compatible')).not.toBeChecked();
    await expect(page.getByTestId('settings-tagger-panel')).toBeVisible();
    await expect(page.getByTestId('settings-cli-panel')).toBeHidden();
    await expect(page.getByTestId('settings-api-panel')).toBeHidden();

    // Toggle ON Local AI CLI & Custom Audio LLM API
    await page.getByTestId('toggle-reverse-engine-local-cli').click();
    await expect(page.getByTestId('toggle-reverse-engine-local-cli')).toBeChecked();
    await expect(page.getByTestId('settings-cli-panel')).toBeVisible();
    await expect(page.getByTestId('settings-tab-dot-reverse')).toBeVisible();

    await page.getByTestId('toggle-reverse-engine-openai-compatible').click();
    await expect(page.getByTestId('toggle-reverse-engine-openai-compatible')).toBeChecked();
    await expect(page.getByTestId('settings-api-panel')).toBeVisible();
    await expect(page.getByTestId('reverse-api-presets')).toBeVisible();
    await expect(page.getByTestId('btn-test-reverse-provider')).toBeVisible();

    // Verify 4 1-click API gateway presets auto-fill endpoint & model
    await page.getByTestId('btn-api-preset-gemini').click();
    await expect(page.getByTestId('input-reverse-api-base')).toHaveValue(
      'https://generativelanguage.googleapis.com/v1beta/openai',
    );
    await expect(page.getByTestId('input-reverse-model')).toHaveValue('gemini-2.5-flash');

    await page.getByTestId('btn-api-preset-dashscope').click();
    await expect(page.getByTestId('input-reverse-api-base')).toHaveValue(
      'https://dashscope.aliyuncs.com/compatible-mode/v1',
    );
    await expect(page.getByTestId('input-reverse-model')).toHaveValue('qwen-omni-turbo');

    await page.getByTestId('btn-api-preset-openai').click();
    await expect(page.getByTestId('input-reverse-api-base')).toHaveValue(
      'https://api.openai.com/v1',
    );
    await expect(page.getByTestId('input-reverse-model')).toHaveValue('gpt-4o-audio-preview');

    await page.getByTestId('btn-api-preset-local-vllm').click();
    await expect(page.getByTestId('input-reverse-api-base')).toHaveValue(
      'http://127.0.0.1:8000/v1',
    );
    await expect(page.getByTestId('input-reverse-model')).toHaveValue('Qwen/Qwen2.5-Omni-7B');

    // Drag-and-drop local-cli onto local-tagger -> local-cli becomes rank #1!
    // By its number: the middle of the card may be the list of CLIs, which cannot be dragged.
    const taggerItem = page.getByTestId('reverse-engine-item-local-tagger');
    await page.getByTestId('reverse-engine-rank-local-cli').dragTo(taggerItem);
    await expect(page.getByTestId('reverse-engine-rank-local-cli')).toContainText('#1');
    await expect(page.getByTestId('reverse-engine-rank-local-tagger')).toContainText('#2');
    await expect(page.getByTestId('reverse-engine-rank-openai-compatible')).toContainText('#3');

    // Save settings via Reverse tab save button -> dirty dot clears & priority order/toggles persist across navigation
    const saveBtn = page.getByTestId('btn-save-reverse');
    await saveBtn.scrollIntoViewIfNeeded();
    await saveBtn.click();
    await expect(page.getByTestId('banner-notice')).toBeVisible({ timeout: 10_000 });
    await expect(page.getByTestId('settings-tab-dot-reverse')).toBeHidden();

    await page.getByTestId('mode-switch-simple').click();
    await page.getByTestId('nav-settings').click();
    // localStorage remembers 'reverse' as the last chosen subtab
    await expect(page.getByTestId('settings-tab-reverse')).toHaveAttribute('aria-selected', 'true');
    await expect(page.getByTestId('reverse-priority-list')).toBeVisible();
    await expect(page.getByTestId('reverse-engine-rank-local-cli')).toContainText('#1');
    await expect(page.getByTestId('reverse-engine-rank-local-tagger')).toContainText('#2');
    await expect(page.getByTestId('toggle-reverse-engine-local-cli')).toBeChecked();
    await expect(page.getByTestId('toggle-reverse-engine-openai-compatible')).toBeChecked();
  } finally {
    await app.close();
    safeCleanup(root);
  }
});

test('US-8: SG-03 Tape Deck VI lockup, About nameplate modal, optional SlassGear dark theme & Seed Lock', async () => {
  const { root, dir } = makeTempDir('tape-deck-e2e-slassgear-');
  mkdirSync(SCREENSHOT_DIR, { recursive: true });
  const app = await launchApp(dir, { TAPE_DECK_TEST_MODE: 'fixture' });

  try {
    const page = await app.firstWindow();
    await page.setViewportSize({ width: 1360, height: 860 });
    await ensureZhLocale(page);
    await suppressMusicianGuide(page);

    // 1. Verify window title, dynamic micro-cartridge wordmark & clickable [SG-03] badge
    expect(await page.title()).toBe('Tape Deck');
    await expect(page.getByRole('img', { name: 'Tape Deck', exact: true })).toBeVisible();
    await expect(page.getByTestId('btn-about-sg03')).toBeVisible();

    // 2. Click [SG-03] badge -> About Unit Nameplate Modal
    await page.getByTestId('btn-about-sg03').click();
    const aboutModal = page.getByTestId('about-nameplate-modal');
    await expect(aboutModal).toBeVisible();
    await expect(aboutModal).toContainText('SG-03 Tape Deck');
    await expect(aboutModal).toContainText('Powered by ACE-Music-V1-Flash');
    await expect(aboutModal).toContainText('FSL-1.1-MIT');
    await expect(page.getByTestId('about-unit-plate').locator('.sg-mech path').first()).toBeAttached();
    await expect(page.getByTestId('about-unit-sg-00')).toBeVisible();
    await expect(page.getByTestId('about-unit-sg-01')).toBeVisible();
    await expect(page.getByTestId('about-unit-sg-02')).toBeVisible();
    await expect(page.getByTestId('about-unit-sg-03')).toBeVisible();
    await expect(page.getByTestId('about-unit-sg-06')).toBeVisible();
    await page.waitForTimeout(1500); // the nameplate's one-time entrance
    if (!process.env.TAPE_DECK_TEST_EXECUTABLE) {
      await page.screenshot({ path: path.join(SCREENSHOT_DIR, '20-about-nameplate-zh-dark.png') });
    }
    await page.getByTestId('btn-close-about').click();
    await expect(aboutModal).toBeHidden();

    // 3. Switch to optional SlassGear Tactical Dark theme (#12151B + #232833 + #4ADE80)
    await page.getByTestId('nav-settings').click();
    await expect(page.getByTestId('settings-view')).toBeVisible();
    await page.getByTestId('settings-tab-general').click();
    await page.getByTestId('select-theme').selectOption('slassgear');
    await expect
      .poll(() =>
        page.evaluate(() => ({
          themeAttr: document.documentElement.getAttribute('data-theme'),
          bg: getComputedStyle(document.body).backgroundColor,
        })),
      )
      .toEqual({ themeAttr: 'slassgear', bg: 'rgb(18, 21, 27)' });

    // 4. Generate A/B takes in Simple Studio under SlassGear theme & test oscilloscope-green Seed Lock
    await page.getByTestId('mode-switch-simple').click();
    await expect(page.getByTestId('simple-studio-view')).toBeVisible();
    await page.getByTestId('simple-prompt-input').fill('深夜霓虹像素城市合成器旋律');
    await page.getByTestId('btn-simple-generate').click();
    await expect(page.getByTestId('track-card-0')).toBeVisible({ timeout: 25_000 });
    await expect(page.getByTestId('track-card-1')).toBeVisible({ timeout: 25_000 });

    await page.getByTestId('btn-more-track-0').click();
    const lockBtn = page.locator('[data-testid^="btn-lock-seed-"]').first();
    await expect(lockBtn).toBeVisible();
    await lockBtn.click();
    await expect(page.getByTestId('simple-locked-seed-badge')).toBeVisible();

    await page.waitForTimeout(180);
    if (!process.env.TAPE_DECK_TEST_EXECUTABLE) {
      await page.screenshot({ path: path.join(SCREENSHOT_DIR, '21-slassgear-theme-simple-zh.png') });
    }

    // 5. Switch to Pro DAW Studio under SlassGear theme & verify screenshot
    await page.getByTestId('mode-switch-pro').click();
    await expect(page.getByTestId('studio-view')).toBeVisible();
    await page.waitForTimeout(180);
    if (!process.env.TAPE_DECK_TEST_EXECUTABLE) {
      await page.screenshot({ path: path.join(SCREENSHOT_DIR, '22-slassgear-theme-pro-zh.png') });
    }
  } finally {
    await app.close();
    safeCleanup(root);
  }
});

// The folders ACE Music Studio 0.1.0 used move once to Tape Deck's. Electron resolves appData from
// HOME / XDG_CONFIG_HOME only on Linux; elsewhere this would touch the real profile folder.
function launchWithFakeHome(fakeHome) {
  const executablePath = process.env.TAPE_DECK_TEST_EXECUTABLE || undefined;
  const baseArgs = ['--no-sandbox', '--disable-gpu', '--ozone-platform=x11'];
  const args = executablePath ? baseArgs : [DESKTOP_DIR, ...baseArgs];
  const env = {
    ...process.env,
    HOME: fakeHome,
    XDG_CONFIG_HOME: path.join(fakeHome, '.config'),
    TAPE_DECK_TEST_MODE: 'fixture',
    TAPE_DECK_NO_AUTOSTART: '1',
    TAPE_DECK_IGNORE_CHECKOUT_HOME: '1',
  };
  delete env.TAPE_DECK_HOME;
  delete env.WAYLAND_DISPLAY;
  delete env.ELECTRON_RUN_AS_NODE;
  return electron.launch({ executablePath, args, env });
}

function writeJson(file, data) {
  mkdirSync(path.dirname(file), { recursive: true });
  writeFileSync(file, JSON.stringify(data));
}

function readJson(file) {
  return JSON.parse(readFileSync(file, 'utf8'));
}

test.describe('Folders from ACE Music Studio', () => {
  test.skip(process.platform !== 'linux', 'appData follows a fake HOME only on Linux');

  test('are moved once and the paths inside are rewritten', async () => {
    const fakeHome = mkdtempSync(path.join(os.tmpdir(), 'tape-deck-e2e-move-'));
    const oldHome = path.join(fakeHome, '.ace-music-studio');
    const newHome = path.join(fakeHome, '.tape-deck');
    writeJson(path.join(oldHome, 'studio_settings.json'), { models_dir: path.join(oldHome, 'models') });
    writeJson(path.join(fakeHome, '.config', 'ACE Music Studio', 'preferences.json'), {
      theme: 'light',
      locale: 'en',
      studioMode: 'pro',
    });
    const app = await launchWithFakeHome(fakeHome);
    try {
      const page = await app.firstWindow();
      // Preferences came along with the Electron profile: Pro studio instead of the default Simple one.
      await expect(page.getByTestId('studio-view')).toBeVisible();
      expect(existsSync(oldHome)).toBeFalsy();
      expect(existsSync(path.join(fakeHome, '.config', 'ACE Music Studio'))).toBeFalsy();
      expect(readJson(path.join(fakeHome, '.config', 'Tape Deck', 'preferences.json')).theme).toBe('light');
      await expect
        .poll(() => readJson(path.join(newHome, 'studio_settings.json')).models_dir)
        .toBe(path.join(newHome, 'models'));
      await expect.poll(() => existsSync(path.join(newHome, '.moved-from.json'))).toBeFalsy();
    } finally {
      await app.close();
      safeCleanup(fakeHome);
    }
  });

  test('are left alone when Tape Deck already has its own', async () => {
    const fakeHome = mkdtempSync(path.join(os.tmpdir(), 'tape-deck-e2e-keep-'));
    const oldHome = path.join(fakeHome, '.ace-music-studio');
    const newHome = path.join(fakeHome, '.tape-deck');
    const oldPrefs = path.join(fakeHome, '.config', 'ACE Music Studio', 'preferences.json');
    writeJson(path.join(oldHome, 'studio_settings.json'), { models_dir: path.join(oldHome, 'models') });
    writeJson(path.join(newHome, 'studio_settings.json'), {});
    writeJson(oldPrefs, { theme: 'light', locale: 'en', studioMode: 'pro' });
    writeJson(path.join(fakeHome, '.config', 'Tape Deck', 'preferences.json'), { theme: 'dark', locale: 'en', studioMode: 'simple' });
    const app = await launchWithFakeHome(fakeHome);
    try {
      const page = await app.firstWindow();
      await expect(page.getByTestId('simple-studio-view')).toBeVisible();
      expect(readJson(path.join(oldHome, 'studio_settings.json')).models_dir).toBe(path.join(oldHome, 'models'));
      expect(readJson(oldPrefs).studioMode).toBe('pro');
      const log = readFileSync(path.join(newHome, 'worker.log'), 'utf8');
      expect(log).toContain(`Not moved (kept-both): ${oldHome} -> ${newHome}`);
      expect(log).toContain(`Not moved (kept-both): ${path.dirname(oldPrefs)} -> ${path.join(fakeHome, '.config', 'Tape Deck')}`);
    } finally {
      await app.close();
      safeCleanup(fakeHome);
    }
  });

  test('make Tape Deck quit without touching them when the profile cannot move', async () => {
    const fakeHome = mkdtempSync(path.join(os.tmpdir(), 'tape-deck-e2e-profile-fail-'));
    const config = path.join(fakeHome, '.config');
    const oldPrefs = path.join(config, 'ACE Music Studio', 'preferences.json');
    writeJson(oldPrefs, { theme: 'light', locale: 'en', studioMode: 'pro' });
    writeJson(path.join(fakeHome, '.ace-music-studio', 'studio_settings.json'), {});
    // Electron has created the empty "Tape Deck" profile, but it cannot be replaced.
    mkdirSync(path.join(config, 'Tape Deck'));
    chmodSync(config, 0o555);
    const app = await launchWithFakeHome(fakeHome);
    try {
      // It explains the failure in a dialog, then quits; nothing is written beside the old folders.
      await expect
        .poll(() => app.evaluate(({ app: electronApp }) => electronApp.getPath('userData')))
        .toContain(`${path.sep}tape-deck-profile-`);
      await new Promise(resolve => setTimeout(resolve, 2000));
      expect(app.windows()).toHaveLength(0);
      expect(readdirSync(config).sort()).toEqual(['ACE Music Studio', 'Tape Deck']);
      expect(readdirSync(path.join(config, 'Tape Deck'))).toEqual([]);
      expect(readJson(oldPrefs).studioMode).toBe('pro');
      expect(existsSync(path.join(fakeHome, '.tape-deck'))).toBeFalsy();
      expect(existsSync(path.join(fakeHome, '.ace-music-studio', 'studio_settings.json'))).toBeTruthy();
    } finally {
      app.process().kill('SIGKILL');
      chmodSync(config, 0o755);
      safeCleanup(fakeHome);
    }
  });

  test('stay as they were when the move fails', async () => {
    const parent = mkdtempSync(path.join(os.tmpdir(), 'tape-deck-e2e-fail-'));
    const oldHome = path.join(parent, '.ace-music-studio');
    const newHome = path.join(parent, '.tape-deck');
    writeJson(path.join(oldHome, 'studio_settings.json'), { models_dir: path.join(oldHome, 'models') });
    // A folder that cannot be renamed: its parent is read-only.
    chmodSync(parent, 0o555);
    try {
      const res = moveOldFolder(oldHome, newHome, { marker: true });
      expect(res.status).toBe('failed');
      expect(readdirSync(oldHome)).toEqual(['studio_settings.json']);
      expect(existsSync(newHome)).toBeFalsy();
    } finally {
      chmodSync(parent, 0o755);
      safeCleanup(parent);
    }
  });
});

function runNode(script, args) {
  return new Promise((resolve, reject) => {
    const child = spawn(process.execPath, ['-e', script, ...args], { stdio: ['ignore', 'pipe', 'inherit'] });
    let out = '';
    child.stdout.on('data', chunk => {
      out += chunk;
    });
    child.on('error', reject);
    child.on('exit', code => (code === 0 ? resolve(out.trim()) : reject(new Error(`exit ${code}`))));
  });
}

test('concurrent starts move the data folder once', async () => {
  for (let round = 0; round < 3; round++) {
    const parent = mkdtempSync(path.join(os.tmpdir(), 'tape-deck-e2e-race-'));
    const oldHome = path.join(parent, '.ace-music-studio');
    const newHome = path.join(parent, '.tape-deck');
    try {
      writeJson(path.join(oldHome, 'studio_settings.json'), { models_dir: path.join(oldHome, 'models') });
      const startAt = Date.now() + 1500;
      const script = `const { moveOldFolder } = require(${JSON.stringify(HOME_MOVE)});
        while (Date.now() < ${startAt});
        console.log(moveOldFolder(process.argv[1], process.argv[2], { marker: true }).status);`;
      const statuses = await Promise.all(Array.from({ length: 6 }, () => runNode(script, [oldHome, newHome])));
      expect(statuses.filter(status => status !== 'moved' && status !== 'none')).toEqual([]);
      // Windows renames through a handle, so a start that opened the folder just before another
      // moved it "renames" it again to its new name and reports moved as well.
      if (process.platform !== 'win32') expect(statuses.filter(status => status === 'moved')).toHaveLength(1);
      expect(existsSync(oldHome)).toBeFalsy();
      // The marker came along for the worker, whichever start wrote it last.
      expect(readJson(path.join(newHome, '.moved-from.json')).from).toContain(oldHome);
    } finally {
      safeCleanup(parent);
    }
  }
});

test('a second start hands over to the running one', async () => {
  const root = mkdtempSync(path.join(os.tmpdir(), 'tape-deck-e2e-single-'));
  const userDataDir = path.join(root, 'profile');
  const app = await launchApp(userDataDir, { TAPE_DECK_TEST_MODE: 'fixture', TAPE_DECK_NO_AUTOSTART: '1' });
  try {
    const page = await app.firstWindow();
    await expect(page.locator('body')).toBeVisible();
    const executable = process.env.TAPE_DECK_TEST_EXECUTABLE || createRequire(import.meta.url)('electron');
    const args = ['--no-sandbox', '--disable-gpu', `--user-data-dir=${userDataDir}`];
    if (process.platform === 'linux') args.push('--ozone-platform=x11');
    const env = { ...process.env, TAPE_DECK_HOME: path.join(root, 'other-home') };
    delete env.WAYLAND_DISPLAY;
    delete env.ELECTRON_RUN_AS_NODE;
    const second = spawn(executable, process.env.TAPE_DECK_TEST_EXECUTABLE ? args : [DESKTOP_DIR, ...args], { env, stdio: 'ignore' });
    const code = await new Promise((resolve, reject) => {
      const timer = setTimeout(() => reject(new Error('second start did not exit')), 30000);
      second.on('exit', exitCode => {
        clearTimeout(timer);
        resolve(exitCode);
      });
    });
    expect(code).toBe(0);
    expect(app.windows()).toHaveLength(1);
    expect(existsSync(path.join(root, 'other-home'))).toBeFalsy();
  } finally {
    await app.close();
    safeCleanup(root);
  }
});
