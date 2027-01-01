import { test, expect } from '@playwright/test';
import { existsSync, mkdirSync, readFileSync, readdirSync, rmSync, writeFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { ensureZhLocale, lastGenerate, launchApp, makeTempDir, pickTheme, recordGenerate, safeCleanup } from './helpers.mjs';
import { WHOLE, addNote, readAbc, playedAt, playedLength, removeNote, setLength, setPitch, sliceAbcPrefixBeforeSection, writtenAt } from '../ui/studio/score/abcRoll.ts';

const FIXTURE = { TAPE_DECK_TEST_MODE: 'fixture' };

/** Opens Quick Create's nested Engine Params section and returns a cleanup function that restores its previous state. */
async function openQuickEngineParams(page) {
  const moreBtn = page.getByTestId('btn-quick-more');
  const wasMoreOpen = (await moreBtn.getAttribute('aria-expanded')) === 'true';
  if (!wasMoreOpen) await moreBtn.click();
  const paramsToggle = page.getByTestId('quick-engine-params-toggle');
  const wasParamsOpen = (await paramsToggle.getAttribute('aria-expanded')) === 'true';
  if (!wasParamsOpen) await paramsToggle.click();
  return async () => {
    if (!wasMoreOpen && (await moreBtn.getAttribute('aria-expanded')) === 'true') {
      await moreBtn.click();
    }
  };
}

/** Toggles Quick Create's default-ON ABC score checkbox inside More Settings -> Engine Params cleanly. */
async function setQuickAbc(page, checked) {
  const restore = await openQuickEngineParams(page);
  const abc = page.getByTestId('advanced-toggle-abc');
  if (checked) await abc.check();
  else await abc.uncheck();
  await restore();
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
}

/** Asserts Musician Mode's unified Sections Card with drag handles and permanent count pills. */
async function expectUnifiedSectionsCard(page) {
  const card = page.getByTestId('sections-card');
  await expect(card).toBeVisible();
  await expect(card.getByTestId('stage-row')).toBeVisible();
  await expect(card.getByTestId('active-stage-panel')).toBeVisible();
  await expect(page.getByTestId('strategy-tab-organic')).toHaveAttribute('title', /.+/);
  await expect(page.getByTestId('strategy-tab-transfer')).toHaveAttribute('title', /.+/);
  const strategyInfoBtn = page.getByTestId('info-instrumental-strategy');
  await expect(strategyInfoBtn).toBeVisible();
  await strategyInfoBtn.click();
  const strategyPopover = page.getByTestId('info-instrumental-strategy-content');
  await expect(strategyPopover).toBeVisible();
  await expect(strategyPopover).toContainText(/方式 ①|Method 1/);
  await expect(strategyPopover).toContainText(/方式 ②|Method 2/);
  await page.keyboard.press('Escape');
  await expect(strategyPopover).toBeHidden();
  await expect(page.getByTestId('stage-drag-handle-0')).toBeVisible();
  await expect(page.getByTestId('stage-block-count-0')).toHaveText('0');
  await expect(page.getByTestId('stage-block-count-0')).toHaveAttribute('aria-label', /\b0\b|0\s*积木/);
  await expect(page.getByTestId('stage-block-count-1')).toHaveText('0');
}

/** Opens the unified TemplateBrowserModal via ComposerBox's preset popover. */
async function openTemplateBrowser(page, mode = 'musician') {
  const browseId = mode === 'quick' ? 'btn-quick-browse-templates' : 'btn-open-template-browser';
  const browseBtn = page.getByTestId(browseId);
  if (!(await browseBtn.isVisible())) {
    await page.getByTestId('composer-preset-btn').click();
    await expect(browseBtn).toBeVisible();
  }
  await browseBtn.click();
  await expect(page.getByTestId('template-browser-modal')).toBeVisible();
}

/** Sets BPM via ComposerBox's inline BPM popover and closes it cleanly. */
async function setComposerBpm(page, value) {
  const bpmInput = page.getByTestId('input-bpm');
  if (!(await bpmInput.isVisible())) {
    await page.getByTestId('composer-bpm-btn').click();
    await expect(bpmInput).toBeVisible();
  }
  await bpmInput.fill(String(value));
  await bpmInput.blur();
  await page.keyboard.press('Escape');
  await expect(page.getByTestId('composer-bpm-popover')).toBeHidden();
}

/** Sets duration via ComposerBox's inline Duration popover and optionally handles DurationFormDialog. */
async function setComposerDuration(page, presetOrValue, dialogAction = null) {
  const popover = page.getByTestId('composer-duration-popover');
  if (!(await popover.isVisible())) {
    const durBtn = page.getByTestId('composer-duration-btn');
    await durBtn.evaluate(el => el.scrollIntoView({ block: 'center' }));
    await page.evaluate(() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))));
    await durBtn.click();
    await expect(popover).toBeVisible();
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
  }
}

/** Deep-links to Settings → Engine via the bottom StatusBar Engine popover. */
async function openStatusEngineSettings(page) {
  await page.getByTestId('status-engine-btn').click();
  const pop = page.getByTestId('status-engine-btn-popover');
  await expect(pop).toBeVisible();
  await pop.locator('button').last().click();
  await expect(pop).toBeHidden();
}

/** Opens Musician Mode's unified TemplateBrowserModal, searches for a preset by id, optionally selects a variant pill, and loads it (auto-closing the modal). */
async function loadMusicianPreset(page, id, variantId = null) {
  await openTemplateBrowser(page, 'musician');
  const modal = page.getByTestId('template-browser-modal');
  const search = modal.getByTestId('template-modal-search');
  await search.fill(id);
  await expect(search).toHaveValue(id);
  if (variantId) {
    const pill = modal.getByTestId(`preset-variant-pill-${id}-${variantId}`);
    await pill.click();
    await expect(pill).toHaveAttribute('aria-pressed', 'true');
  }
  const loadBtn = modal.getByTestId(`btn-load-preset-${id}`);
  await expect(loadBtn).toBeVisible();
  await loadBtn.click();
  await expect(modal).toBeHidden();
}

const MODE_LABEL_ZH = {
  instrumental: '纯音乐',
  vocal: '歌曲',
  sfx: '音效',
};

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

/** Asserts the active creation mode on ComposerBox's dropdown button. */
async function expectCreationMode(page, mode) {
  await expect(page.getByTestId('composer-mode-btn')).toContainText(MODE_LABEL_ZH[mode]);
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

/** Selects take strategy ('safe-vs-creative' | 'twin-seeds') via TakeControls' dropdown (`composer-strategy-btn` -> `takes-strategy-*`). */
async function selectTakeStrategy(page, strategy) {
  const popover = page.getByTestId('composer-strategy-popover');
  if (!(await popover.isVisible())) {
    await clickPopoverTrigger(page, page.getByTestId('composer-strategy-btn'), popover);
  }
  await page.getByTestId(`takes-strategy-${strategy}`).click();
  await expect(popover).toBeHidden();
}

/** Opens the app in its own folders, runs `body`, and cleans up. */
async function withApp(
  name,
  body,
  size = { width: 1360, height: 860 },
  env = {},
  { showMusicianGuide = false } = {},
) {
  const { root, dir } = makeTempDir(`tape-deck-e2e-${name}-`);
  let app = await launchApp(dir, { ...FIXTURE, ...env });
  const open = async () => {
    const page = await app.firstWindow();
    // The window itself, not Playwright's viewport: that one does not go with the zoom.
    await app.evaluate(({ BrowserWindow }, { width, height }) => {
      const win = BrowserWindow.getAllWindows()[0];
      win.setContentSize(width, height);
    }, size);
    await ensureZhLocale(page);
    if (!showMusicianGuide) {
      await page.addInitScript(() => {
        window.localStorage.setItem('tape-deck:musician-guide-seen-v1', '1');
      });
      await page.evaluate(() => {
        window.localStorage.setItem('tape-deck:musician-guide-seen-v1', '1');
      });
    }
    return page;
  };
  const restart = async () => {
    await app.close();
    app = await launchApp(dir, { ...FIXTURE, ...env });
    return open();
  };
  try {
    await body({ page: await open(), app: () => app, restart, root });
  } finally {
    await app.close();
    safeCleanup(root);
  }
}

test('Quick create reaches every style and keeps the choices next to it', async () => {
  await withApp('styles', async ({ page, app }) => {
    await recordGenerate(app());
    const generate = page.getByTestId('btn-simple-generate');

    // Nothing to make yet: the button says so and leads to the description.
    await expect(generate).toHaveAttribute('aria-disabled', 'true');
    await generate.click({ force: true });
    await expect(page.getByTestId('simple-prompt-input')).toBeFocused();
    await expect(page.getByTestId('banner-notice')).toContainText('先写一句描述');

    // Choices made before a style survive it.
    await setQuickAbc(page, true);
    await selectTakeCount(page, 4);
    await selectTakeStrategy(page, 'twin-seeds');

    // A style that is not one of the picks, by search and by group.
    // V9.0: Unified TemplateBrowserModal opens via ComposerBox preset popover -> btn-quick-browse-templates.
    await expect(page.getByTestId('simple-vibe-03-8bit-boss-battle')).toBeHidden();
    await openTemplateBrowser(page, 'quick');
    await page.getByTestId('template-modal-search').fill('boss');
    const boss = page.getByTestId('simple-vibe-03-8bit-boss-battle');
    await boss.click();
    await expect(page.getByTestId('template-browser-modal')).toBeHidden();
    await expect(page.getByTestId('quick-style-summary')).toContainText('154 BPM');
    await expect(page.getByTestId('quick-style-picker')).toHaveCount(0);
    await openTemplateBrowser(page, 'quick');
    await page.getByTestId('template-modal-search').fill('boss');
    await expect(boss).toHaveAttribute('aria-pressed', 'true');
    await boss.click();
    await expect(page.getByTestId('template-browser-modal')).toBeHidden();
    await expect(page.getByTestId('quick-style-summary')).toBeHidden();
    await openTemplateBrowser(page, 'quick');
    await expect(page.getByTestId('template-tab-builtin')).toHaveAttribute('aria-selected', 'true');
    await page.getByTestId('template-source-presets').click();
    const cards = page.getByTestId('template-modal-grid').locator('[data-testid^="simple-vibe-"]');
    expect(await cards.count()).toBe(await page.evaluate(async () => (await window.aceStudio.call('state')).musician.presets.length));
    await cards.nth(2).click();
    await expect(page.getByTestId('template-browser-modal')).toBeHidden();
    await expect(page.getByTestId('quick-style-summary')).toBeVisible();
    await openTemplateBrowser(page, 'quick');
    await page.getByTestId('template-source-presets').click();
    await expect(cards.nth(2)).toHaveAttribute('aria-pressed', 'true');
    await page.keyboard.press('Escape');
    await expect(page.getByTestId('template-browser-modal')).toBeHidden();

    await expect(page.getByTestId('composer-strategy-btn')).toContainText('多种子抽卡');

    // Tempo and the rest are one click away, without leaving the page.
    await setComposerBpm(page, '99');
    await expect(page.getByTestId('modified-mark-bpm')).toBeVisible();
    await openQuickEngineParams(page);
    await expect(page.getByTestId('advanced-toggle-abc')).toBeChecked();
    await page.getByTestId('select-advanced-format').selectOption('flac');
    await expect(page.getByTestId('composer-more-modified')).toBeVisible();
    await expect(page.getByTestId('modified-mark-format')).toBeVisible();
    await expect(page.getByTestId('status-modified-indicator')).toBeVisible();
    await generate.click();
    await expect(page.getByTestId('track-card-3')).toBeVisible({ timeout: 25_000 });
    expect(await lastGenerate(app())).toMatchObject({
      abc: true,
      bpm: 99,
      format: 'flac',
      take_count: 4,
      take_strategy: 'twin-seeds',
    });
    await selectTakeStrategy(page, 'safe-vs-creative');
    await generate.click();
    await expect(page.getByTestId('track-card-7')).toBeVisible({ timeout: 25_000 });
    expect((await lastGenerate(app())).take_strategy).toBe('safe-vs-creative');

    // The user's own presets are there too.
    await page.getByTestId('mode-switch-pro').click();
    await page.getByTestId('btn-studio-more').click();
    await page.getByTestId('btn-save-custom-preset').click();
    await page.getByTestId('input-custom-preset-name').fill('我的夜行');
    await page.getByTestId('btn-confirm-save-preset').click();
    await expect(page.getByTestId('save-preset-modal')).toBeHidden();
    await page.getByTestId('mode-switch-simple').click();
    await page.getByTestId('btn-simple-clear-style').click();
    // What was written and picked here stays, as with the built-in styles.
    await page.getByTestId('simple-prompt-input').fill('我自己写的描述');
    await selectTakeCount(page, 1);
    await openTemplateBrowser(page, 'quick');
    await page.getByTestId('template-source-mine').click();
    await page.locator('[data-testid^="simple-custom-"]').click();
    await expect(page.getByTestId('template-browser-modal')).toBeHidden();
    await expect(page.getByTestId('banner-notice')).toContainText('我的夜行');
    await expect(page.getByTestId('quick-style-summary')).toContainText('99 BPM');
    await expect(page.getByTestId('simple-prompt-input')).toHaveValue('我自己写的描述');
    await expect(page.getByTestId('composer-takes-btn')).toContainText('×1');
    const restoreAbc = await openQuickEngineParams(page);
    await expect(page.getByTestId('advanced-toggle-abc')).toBeChecked();
    await restoreAbc();
  });
});

test('A written score can be seen, heard, edited and rendered again', async () => {
  await withApp('score', async ({ page, app }) => {
    await recordGenerate(app());
    // V8.8 default: ABC score is off out of the box inside Engine Params (no-score flow works directly).
    const restoreScoreAbc = await openQuickEngineParams(page);
    await expect(page.getByTestId('advanced-toggle-abc')).not.toBeChecked();
    await restoreScoreAbc();
    await page.getByTestId('simple-prompt-input').fill('雨夜钢琴');
    await page.getByTestId('btn-simple-generate').click();
    await expect(page.getByTestId('track-card-1')).toBeVisible({ timeout: 25_000 });
    // Without a score there is nothing to go on from.
    await page.getByTestId('btn-more-track-0').click();
    await expect(page.getByTestId('btn-delete-track-0')).toBeVisible();
    await expect(page.getByTestId('btn-continue-score-0')).toBeHidden();
    await page.keyboard.press('Escape');

    await setQuickAbc(page, true);
    await page.getByTestId('btn-simple-generate').click();
    await expect(page.getByTestId('job-stages')).toContainText('写谱');
    await expect(page.getByTestId('track-card-3')).toBeVisible({ timeout: 25_000 });
    await page.getByTestId('simple-prompt-input').fill('别的');

    // The score of a track is only looked at.
    await page.getByTestId('btn-more-track-0').click();
    await page.getByTestId('btn-score-track-0').click();
    await expect(page.getByTestId('score-sheet').locator('.abcjs-note').first()).toBeVisible({ timeout: 10_000 });
    await expect(page.getByTestId('score-problems')).toBeHidden();
    await page.getByTestId('score-view-abc').click();
    await expect(page.getByTestId('score-abc')).toHaveAttribute('readonly', '');
    await page.getByTestId('btn-score-play').click();
    await expect(page.getByTestId('btn-score-play')).toContainText('暂停');
    await page.getByTestId('btn-score-play').click();
    await expect(page.getByTestId('btn-score-play')).toContainText('试听');

    await page.getByTestId('btn-score-continue').click();
    await expect(page.getByTestId('studio-view')).toBeVisible();
    await expect(page.getByTestId('input-prompt')).toHaveValue('雨夜钢琴');
    const score = page.getByTestId('input-abc-score');
    await expect(score).toBeFocused();
    const original = await score.inputValue();
    expect(original).toContain('c4e4g4');

    // One undo brings back what was being edited.
    await page.getByTestId('btn-notice-undo').click();
    await expect(page.getByTestId('input-prompt')).toHaveValue('别的');
    await expect(score).toHaveValue('');
    await page.getByTestId('btn-redo').click();
    await expect(score).toHaveValue(original);

    // Piano roll: by keyboard, by mouse, and back.
    await page.getByTestId('btn-open-score').click();
    await page.getByTestId('score-view-roll').click();
    const notes = page.getByTestId('roll-note');
    await notes.first().locator('rect').first().click();
    await expect(page.getByTestId('roll-chosen')).toContainText('C5 · 1 拍');
    await page.keyboard.press('ArrowUp');
    await page.keyboard.press('ArrowUp');
    await expect(page.getByTestId('roll-chosen')).toContainText('D5');
    await expect(score).toHaveValue(original.replace("c4e4g4c'4", "d4e4g4=c'4"));
    await page.getByTestId('btn-score-undo').click();
    await expect(score).toHaveValue(original);
    await expect(page.getByTestId('btn-score-undo')).toBeHidden();
    // Undo by keyboard stops at the score this was opened with, too.
    await page.keyboard.press('Control+z');
    await page.keyboard.press('Control+z');
    await expect(score).toHaveValue(original);
    await expect(page.getByTestId('input-prompt')).toHaveValue('雨夜钢琴');

    // Shorter never makes a note longer, on a grid coarser than the note.
    await page.getByRole('button', { name: '1/4', exact: true }).click();
    await page.getByRole('button', { name: '1/8', exact: true }).click();
    await notes.first().locator('rect').first().click();
    for (let i = 0; i < 3; i += 1) await page.keyboard.press('Shift+ArrowLeft');
    await expect(score).toHaveValue(original.replace('c4e4g4', 'c2z2e4g4'));
    await page.getByRole('button', { name: '1/4', exact: true }).click();
    await page.keyboard.press('Shift+ArrowLeft');
    await expect(score).toHaveValue(original.replace('c4e4g4', 'c2z2e4g4'));
    // Both voices are close in number of notes: taking some out does not lead to the other one.
    const voice = await page.getByTestId('roll-voice').inputValue();
    for (let i = 0; i < 7; i += 1) {
      await notes.first().locator('rect').first().click();
      await page.keyboard.press('Delete');
    }
    await expect(page.getByTestId('roll-voice')).toHaveValue(voice);
    while (await page.getByTestId('btn-score-undo').isVisible()) await page.getByTestId('btn-score-undo').click();
    await expect(score).toHaveValue(original);
    const box = await notes.nth(1).locator('rect').first().boundingBox();
    await page.mouse.move(box.x + 8, box.y + 6);
    await page.mouse.down();
    await page.mouse.move(box.x + 8, box.y + 6 - 14, { steps: 4 });
    await page.mouse.up();
    await expect(score).toHaveValue(original.replace('c4e4g4', 'c4f4g4'));
    await page.keyboard.press('Escape');
    await expect(page.getByTestId('score-dialog')).toBeHidden();

    await page.getByTestId('btn-generate').click();
    await expect(page.getByTestId('track-card-5')).toBeVisible({ timeout: 25_000 });
    const sent = await lastGenerate(app());
    expect(sent.score).toContain('c4f4g4');
    expect(sent.score).toContain('"Am"A4c4e8');
    expect(sent.score_semitones || 0).toBe(0);

    // Quick create says that the score is still in use, and lets go of it.
    await page.getByTestId('mode-switch-simple').click();
    await expect(page.getByTestId('simple-using-score')).toBeVisible();
    // Another style plays the same score.
    await page.getByTestId('composer-preset-btn').click();
    const firstQuickVibe = page.getByTestId('composer-preset-popover').locator('[data-testid^="simple-vibe-"]').first();
    await firstQuickVibe.click();
    await expect(page.getByTestId('simple-using-score')).toBeVisible();
    await openTemplateBrowser(page, 'quick');
    await page.getByTestId('template-modal-grid').locator('[data-testid^="simple-vibe-"][aria-pressed="true"]').click();
    await expect(page.getByTestId('template-browser-modal')).toBeHidden();
    await expect(page.getByTestId('simple-using-score')).toBeVisible();
    await page.getByTestId('btn-simple-drop-score').click();
    await expect(page.getByTestId('simple-using-score')).toBeHidden();
    await page.getByTestId('btn-simple-generate').click();
    await expect.poll(async () => (await lastGenerate(app())).score || '').toBe('');
  });
});

test('Requests wait in line, and one of them can be taken out', async () => {
  await withApp('queue', async ({ page }) => {
    const names = ['第一首', '第二首', '第三首'];
    await selectTakeCount(page, 4);
    await setQuickAbc(page, true);
    for (const name of names) {
      await page.getByTestId('simple-prompt-input').fill(name);
      await page.getByTestId('btn-simple-generate').click();
      await expect(page.getByTestId('banner-notice')).toContainText(name);
    }
    await expect(page.getByTestId('btn-simple-generate')).toContainText('加入队列');
    await expect(page.getByTestId('job-queued-0')).toContainText('第二首');
    await expect(page.getByTestId('job-queued-1')).toContainText('第三首');
    await expect(page.getByTestId('banner-notice')).toContainText('已加入队列');
    // The header keeps its height while jobs are shown in it.
    expect(await page.locator('header').evaluate(h => h.offsetHeight)).toBeLessThan(70);
    await page.getByTestId('btn-cancel-queued-0').click();
    await expect(page.getByTestId('job-queued-0')).toContainText('第三首');
    await expect(page.getByTestId('track-card-7')).toBeVisible({ timeout: 40_000 });
    await expect(page.getByTestId('active-generation-card')).toBeHidden();
    const titles = await page.evaluate(async () => (await window.aceStudio.call('state')).tracks.map(tr => tr.base_title));
    expect(new Set(titles)).toEqual(new Set(['第一首', '第三首']));
  }, undefined, { TAPE_DECK_TEST_STEP: '0.8' }); // Or the first song ends before the last one is in line.
});

test('Works: find, sort, and handle many at once', async () => {
  await withApp('works', async ({ page, app, restart, root }) => {
    for (const [i, name] of ['海边', '山谷'].entries()) {
      await page.getByTestId('simple-prompt-input').fill(name);
      await page.getByTestId('btn-simple-generate').click();
      await expect(page.getByTestId(`track-card-${i * 2 + 1}`)).toBeVisible({ timeout: 25_000 });
    }
    await page.getByTestId('nav-works').click();
    const works = page.getByTestId('works-view');
    const rows = works.locator('[data-testid^="track-card-"]');
    await expect(rows).toHaveCount(4);
    await page.getByTestId('works-search').fill('海边');
    await expect(rows).toHaveCount(2);

    // Only what the search shows is touched.
    await page.getByTestId('works-select-all').check();
    await page.getByTestId('btn-works-favorite').click();
    await page.getByTestId('works-search').fill('');
    await page.getByTestId('works-favorites').click();
    await expect(rows).toHaveCount(2);
    await page.getByTestId('works-order').selectOption('oldest');

    const target = path.join(root, 'export');
    mkdirSync(target);
    await app().evaluate(({ dialog }, dir) => {
      dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [dir] });
    }, target);
    for (const files of [2, 4]) {
      await page.getByTestId('btn-works-export').click();
      await expect.poll(() => readdirSync(target).length).toBe(files);
    }

    // The filter is there again after a restart; the ticks are not.
    page = await restart();
    await page.getByTestId('nav-works').click();
    await expect(page.getByTestId('works-favorites')).toHaveAttribute('aria-pressed', 'true');
    await expect(page.getByTestId('works-order')).toHaveValue('oldest');
    const kept = page.getByTestId('works-view').locator('[data-testid^="track-card-"]');
    await expect(kept).toHaveCount(2);
    await expect(page.getByTestId('btn-works-delete')).toBeHidden();

    await page.getByTestId('works-select-all').check();
    await page.getByTestId('btn-works-delete').click();
    await expect(kept).toHaveCount(2);
    await page.getByTestId('btn-works-confirm-delete').click();
    await expect(kept).toHaveCount(0);
    await page.getByTestId('works-favorites').click();
    await expect(kept).toHaveCount(2);
    await kept.first().locator('[data-testid^="btn-continue-track-"]').click();
    await expect(page.getByTestId('simple-prompt-input')).toHaveValue('山谷');
  });
});

/** WCAG contrast of two colours given as [r, g, b]. */
function contrast(a, b) {
  const light = rgb => {
    const [r, g, bl] = rgb.map(v => (v / 255 <= 0.03928 ? v / 255 / 12.92 : ((v / 255 + 0.055) / 1.055) ** 2.4));
    return 0.2126 * r + 0.7152 * g + 0.0722 * bl;
  };
  const [hi, lo] = [light(a), light(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}

test('Four themes: readable text, and nothing important out of reach when small or enlarged', async () => {
  await withApp(
    'themes',
    async ({ page, app, restart, root }) => {
      const reachable = async () => {
        for (const [mode, button] of [['simple', 'btn-simple-generate'], ['pro', 'btn-generate']]) {
          await page.getByTestId(`mode-switch-${mode}`).click();
          await expect(page.getByTestId(button)).toBeInViewport({ ratio: 1 });
          await expect(page.getByTestId('player-dock').getByTestId('link-ace-music')).toHaveCount(0);
          await expect(page.getByTestId('btn-dock-play')).toBeInViewport({ ratio: 1 });
          await expect(page.getByTestId('player-seek')).toBeInViewport({ ratio: 1 });
        }
      };
      const pairs = [
        ['foreground', 'background'], ['foreground', 'card'], ['foreground', 'raised'],
        ['muted-foreground', 'background'], ['muted-foreground', 'card'], ['muted-foreground', 'muted'], ['muted-foreground', 'raised'],
        ['tertiary-foreground', 'background'], ['tertiary-foreground', 'card'],
        ['action-foreground', 'action'], ['action-text', 'background'], ['action-text', 'card'],
        ['selected-foreground', 'selected'], ['primary-foreground', 'primary'], ['secondary-foreground', 'secondary'],
        ['warning-foreground', 'background'], ['warning-foreground', 'card'], ['destructive', 'background'], ['destructive', 'card'], ['destructive-foreground', 'destructive'],
      ];
      for (const theme of ['light', 'slassgear', 'system', 'dark']) {
        await pickTheme(page, theme);
        const colors = await page.evaluate(names => {
          const css = getComputedStyle(document.documentElement);
          const ctx = document.createElement('canvas').getContext('2d', { willReadFrequently: true });
          return Object.fromEntries(
            names.map(n => {
              const color = css.getPropertyValue(`--${n}`).trim();
              if (!CSS.supports('color', color)) return [n, [NaN, NaN, NaN]];
              ctx.fillStyle = color;
              ctx.fillRect(0, 0, 1, 1);
              return [n, [...ctx.getImageData(0, 0, 1, 1).data].slice(0, 3)];
            }),
          );
        }, [...new Set(pairs.flat())]);
        const weak = pairs
          .map(([a, b]) => [`${a} on ${b}`, Number(contrast(colors[a], colors[b]).toFixed(2))])
          .filter(([, ratio]) => !(ratio >= 4.5));
        expect(weak, theme).toEqual([]);
        await reachable();
      }

      // Enlarged by keyboard to 150 %, the largest, and remembered.
      const zoom = () => app().evaluate(({ BrowserWindow }) => BrowserWindow.getAllWindows()[0].webContents.getZoomFactor());
      const press = keyCode =>
        app().evaluate(({ BrowserWindow }, key) => {
          const { webContents } = BrowserWindow.getAllWindows()[0];
          webContents.sendInputEvent({ type: 'keyDown', keyCode: key, modifiers: ['control'] });
        }, keyCode);
      for (const expected of [1.1, 1.25, 1.5, 1.5]) {
        await press('=');
        await expect.poll(async () => Number((await zoom()).toFixed(2))).toBe(expected);
      }
      page = await restart();
      await expect.poll(async () => Number((await zoom()).toFixed(2))).toBe(1.5);
      expect(await page.evaluate(() => innerWidth)).toBeLessThan(700);
      await reachable();
      // On narrow zoomed viewports (< 900px) the inspector drawer starts closed, opens on demand from the output pill, and closes cleanly.
      await expect(page.getByTestId('inspector')).toBeHidden();
      await expect(page.getByTestId('composer-bpm-btn')).toBeVisible();
      await page.getByTestId('btn-open-output-drawer').click();
      await expect(page.getByTestId('inspector')).toBeVisible();
      await expect(page.getByTestId('input-track-title')).toBeVisible();
      await page.getByTestId('btn-close-inspector').click();
      await expect(page.getByTestId('inspector')).toBeHidden();
      // A size that cannot be saved is still used, without an error window.
      const file = path.join(root, 'studio-workspace', 'preferences.json');
      rmSync(file);
      mkdirSync(path.join(file, 'in-the-way'), { recursive: true });
      await press('-');
      await expect.poll(async () => Number((await zoom()).toFixed(2))).toBe(1.25);
      rmSync(file, { recursive: true });
      await press('0');
      await expect.poll(async () => Number((await zoom()).toFixed(2))).toBe(1);
      await page.getByTestId('nav-settings').click();
      await page.getByTestId('settings-tab-general').click();
      await expect(page.getByTestId('select-zoom')).toHaveValue('1');
    },
    { width: 1024, height: 700 },
  );
});

test('The player shows the real shape of the audio, with a slider that works as before', async () => {
  await withApp('wave', async ({ page }) => {
    await page.getByTestId('nav-library').click();
    await page.getByTestId('template-tab-online').click();
    await page.getByTestId('btn-play-lib-01-8bit-bgm-generic').click();
    await expect(page.getByTestId('player-waveform')).toBeVisible({ timeout: 15_000 });
    await expect(page.getByTestId('player-section')).toHaveCount(0);
    await expect
      .poll(() =>
        page.getByTestId('player-spectrum').locator('span').evaluateAll(bars => bars.filter(b => !b.style.transform.includes('0.08')).length),
      )
      .toBeGreaterThan(3);
    const seek = page.getByTestId('player-seek');
    const at = async () => Number(await seek.inputValue());
    await expect.poll(at).toBeGreaterThan(0.5);
    await page.getByTestId('btn-dock-play').click();
    const box = await seek.boundingBox();
    await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
    await expect.poll(at).toBeGreaterThan(28);
    const before = await at();
    expect(before).toBeLessThan(31);
    await page.keyboard.press('ArrowRight');
    await expect.poll(at).toBeCloseTo(before + 0.1, 3);
  });
});

test('Piano roll edits change one note and nothing else', () => {
  const abcjs = createRequire(import.meta.url)('abcjs');
  const abc = readFileSync(new URL('./fixtures/engine-score.abc', import.meta.url), 'utf8');
  /** Notes per voice as abcjs, an independent reader, understands them. */
  const heard = text => {
    const [tune] = abcjs.parseOnly(text);
    expect(tune.warnings || []).toEqual([]);
    return tune
      .setUpAudio({})
      .tracks.filter(track => track[0].type === 'name')
      .map(track => track.filter(e => e.cmd === 'note').map(e => [e.pitch, Math.round(e.start * WHOLE), Math.round(e.duration * WHOLE)]));
  };
  const read = text =>
    readAbc(text).voices.map(v => {
      const out = [];
      v.items.forEach((item, i) => {
        if (item.pitch === null) return;
        const prev = v.items[i - 1];
        if (prev?.tie && prev.pitch === item.pitch) out.at(-1)[2] += item.len;
        else out.push([item.pitch, item.at, item.len]);
      });
      return out;
    });
  expect(read(abc)).toEqual(heard(abc));

  const voices = readAbc(abc).voices;
  const which = voices.findIndex(v => v.id === 'Ins');
  const voice = voices[which];
  const other = heard(abc)[1 - which];
  const first = voice.items.findIndex(i => i.pitch !== null);
  const note = voice.items[first];
  const edits = {
    pitch: setPitch(abc, voice, first, note.pitch + 1),
    length: setLength(abc, voice, first, note.len / 2),
    remove: removeNote(abc, voice, first),
  };
  for (const [name, next] of Object.entries(edits)) {
    expect(next, name).not.toBe(abc);
    expect(read(next), name).toEqual(heard(next));
    expect(heard(next)[1 - which], name).toEqual(other);
    expect(heard(next)[which].slice(name === 'remove' ? 0 : 1), name).toEqual(heard(abc)[which].slice(1));
    expect(next.match(/"[^"]*"|%.*/g), name).toEqual(abc.match(/"[^"]*"|%.*/g));
  }
  // Taken out and put back, the music is the same again.
  const emptied = readAbc(edits.remove).voices[which];
  expect(heard(addNote(edits.remove, emptied, note.at, note.len, note.pitch))).toEqual(heard(abc));
});

test('The score window reads what other programs write, at the right time', () => {
  const abcjs = createRequire(import.meta.url)('abcjs');
  const head = 'X:1\nM:4/4\nL:1/8\nK:C\n';
  const scores = {
    triplets: `${head}(3CDE F2 G4|A8|`,
    'triplet of uneven notes': `${head}(3:2:4C2DEF2 A4|G8|`,
    'duplet in 6/8': 'X:1\nM:6/8\nL:1/8\nK:C\n(2CD E3|F6|',
    'dotted rhythm': `${head}C>D E<F G2>A2|B>>c d<<e f4|c8|`,
    'key in the line': `${head}[K:G]F8|F4 G4|[K:F]B8|`,
    'voices in the line': 'X:1\nM:4/4\nL:1/8\nV:1\nV:2\nK:C\n[V:1]C8|D8|\n[V:2]E8|F8|',
    'no unit in 2/4': 'X:1\nM:2/4\nK:C\nC2D2|E4 F4|',
    'no unit in 6/8': 'X:1\nM:6/8\nK:C\nC3D3|',
    repeat: `${head}|:C2 D2 E2 F2:|G8|`,
    'repeat from the start': `${head}C8|D8:|E8|`,
    'two repeats': `${head}|:C8:|:D8:|E8|`,
    endings: `${head}|:C8|D8|1 E8:|2 F8|G8|`,
    pickup: `${head}G2|C8|D8|`,
  };
  for (const [name, abc] of Object.entries(scores)) {
    const score = readAbc(abc);
    const items = score.voices.flatMap(v => v.items.filter(i => i.pitch !== null));
    const heard = abcjs
      .parseOnly(abc)[0]
      .setUpAudio({})
      .tracks.flatMap(track => track.filter(e => e.cmd === 'note').map(e => [e.start * WHOLE, e.pitch]));
    const missing = heard.filter(([at, pitch]) => !items.some(i => i.pitch === pitch && Math.abs(i.at - writtenAt(score, at)) < 2));
    expect(missing, name).toEqual([]);
    const seen = items.filter(i => !heard.some(([at, pitch]) => i.pitch === pitch && Math.abs(at - playedAt(score, i.at)) < 2));
    expect(seen, name).toEqual([]);
  }
});

test('An engine that is only stopped does not stand in the way of generating', async () => {
  await withApp('engine', async ({ page, app }) => {
    await app().evaluate(({ ipcMain }) => {
      const original = ipcMain._invokeHandlers.get('ace:call');
      globalThis.engine = { fixture_mode: false, ready_to_generate: false, can_start: false };
      globalThis.sent = 0;
      ipcMain.removeHandler('ace:call');
      ipcMain.handle('ace:call', async (event, method, params) => {
        if (method === 'track.generate') globalThis.sent += 1;
        const res = await original(event, method, params);
        if (res?.data?.setup) Object.assign(res.data.setup, globalThis.engine);
        return res;
      });
    });
    const sent = () => app().evaluate(() => globalThis.sent);
    const generate = page.getByTestId('btn-simple-generate');
    await page.getByTestId('simple-prompt-input').fill('雨夜');
    await expect(generate).toHaveAttribute('aria-disabled', 'true', { timeout: 15_000 });
    await generate.click({ force: true });
    await expect(page.getByTestId('banner-notice')).toContainText('部署');
    expect(await sent()).toBe(0);
    await app().evaluate(() => {
      globalThis.engine.can_start = true;
    });
    await expect(generate).not.toHaveAttribute('aria-disabled', 'true', { timeout: 15_000 });
    await generate.click();
    await expect.poll(sent).toBe(1);
  });
});

test('Honest instrumental UI, actual ABC sections in TakesPanel, and section snap chips in RetakeDialog', async () => {
  await withApp('honest-ui', async ({ page }) => {
    // 1. Quick create instrumental summary omits misleading "6 段"
    await openTemplateBrowser(page, 'quick');
    await page.getByTestId('template-modal-search').fill('boss');
    await page.getByTestId('simple-vibe-03-8bit-boss-battle').click();
    const summary = page.getByTestId('quick-style-summary');
    await expect(summary).toContainText('154 BPM');
    await expect(summary).not.toContainText('段');

    // Enabling "先写乐谱" shows the honest score tag instead of fake section count
    await setQuickAbc(page, true);
    await expect(summary).toContainText('先写乐谱');
    await expect(summary).not.toContainText('段');

    // 2. Musician instrumental mode: positive stage arrangement guide in InfoPopover (no skeleton push), live arrangement arc, no fake ≈Xs durations
    await page.getByTestId('mode-switch-pro').click();
    await page.getByTestId('info-sections-hints').click();
    await expect(page.getByTestId('info-sections-hints-content')).toContainText('阶段编排引导');
    await page.keyboard.press('Escape');
    await expect(page.getByTestId('btn-generate-abc-skeleton')).toHaveCount(0);
    await expect(page.getByTestId('stage-row')).not.toContainText(/≈\d+s/);

    await page.getByTestId('stage-header-0').click();
    await expect(page.getByTestId('inspector-scope')).toContainText('写入整曲走向提示');
    await page.getByTestId('input-stage-cue').fill('bamboo flute solo opening');
    await expect(page.getByTestId('timeline-arrangement-arc')).toBeVisible({ timeout: 10_000 });
    await expect(page.getByTestId('timeline-arrangement-arc')).toContainText('已融入编排走向');
    await expect(page.getByTestId('timeline-arrangement-arc')).toContainText('bamboo flute solo opening');

    // Switching to Vocal mode restores enforced section semantics (only-affects scope + ≈Xs estimates)
    await selectCreationMode(page, 'musician', 'vocal');
    await expect(page.getByTestId('timeline-mode-banner')).toBeHidden();
    await expect(page.getByTestId('stage-row')).toContainText(/≈\d+s/);
    await page.getByTestId('stage-header-0').click();
    await expect(page.getByTestId('inspector-scope')).toContainText('只影响');

    // Switch back to instrumental and verify compiled preview note
    await selectCreationMode(page, 'musician', 'instrumental');
    await openOutputDrawer(page);
    await page.getByTestId('compiled-preview-toggle').click();
    await expect(page.getByTestId('compiled-lyrics-instrumental-note')).toContainText('[Instrumental]', { timeout: 10_000 });

    // 3. Generate a track WITH score_abc and a track WITHOUT score_abc, verify TakesPanel & RetakeDialog
    await page.getByTestId('mode-switch-simple').click();
    await expect(page.getByTestId('simple-prompt-input')).toBeVisible();
    await selectTakeCount(page, 1);
    await setQuickAbc(page, false);
    await page.getByTestId('simple-prompt-input').fill('无乐谱纯音乐');
    await page.getByTestId('btn-simple-generate').click();
    await expect(page.getByTestId('track-card-0')).toBeVisible({ timeout: 25_000 });

    // Track without score_abc shows honest muted hint, not fake sections
    await page.getByTestId('btn-details-track-0').click();
    await expect(page.getByTestId('track-no-score-hint')).toContainText('未生成乐谱');
    await expect(page.getByTestId('track-actual-sections')).toBeHidden();
    await page.getByTestId('btn-details-track-0').click();

    // Generate track WITH score_abc
    await setQuickAbc(page, true);
    await page.getByTestId('simple-prompt-input').fill('带乐谱纯音乐');
    await page.getByTestId('btn-simple-generate').click();
    await expect(page.getByTestId('track-card-1')).toBeVisible({ timeout: 25_000 });

    // Newest track (track-card-0) has score_abc: shows parsed ABC sections + clickable pills + plan caption
    await page.getByTestId('btn-details-track-0').click();
    const actualSections = page.getByTestId('track-actual-sections');
    await expect(actualSections).toBeVisible();
    await expect(actualSections).toContainText('前奏');
    await expect(actualSections).toContainText('主歌');
    await expect(actualSections).toContainText('2小节');
    await page.getByTestId('track-details-tech-toggle').click();
    await expect(page.getByTestId('track-plan-caption')).toBeVisible();

    // Clicking an actual section pill starts/seeks playback on an inactive track without error
    await page.getByTestId('track-actual-section-1').click();
    await expect(page.getByTestId('player-title')).toContainText('带乐谱纯音乐');
    await expect
      .poll(() => page.locator('audio').first().evaluate(el => el.currentTime), { timeout: 10_000 })
      .toBeGreaterThan(1);

    // Open RetakeDialog on track with score_abc: section snap chips snap the cut slider
    await page.getByTestId('btn-more-track-0').click();
    await page.locator('[data-testid^="btn-retake-track-"]').first().click();
    await expect(page.getByTestId('retake-dialog')).toBeVisible();
    const snapChips = page.getByTestId('retake-section-chips');
    await expect(snapChips).toBeVisible();
    await expect(snapChips).toContainText('主歌');
    await expect(page.getByTestId('btn-retake-preview-cut')).toBeVisible();

    // Move slider away first, then click snap chip and verify slider snaps cleanly
    const slider = page.getByTestId('retake-cut-slider');
    await slider.fill('1');
    await expect(slider).toHaveValue('1');
    await page.getByTestId('retake-section-chip-0').click();
    await expect(slider).toHaveValue('2');
    await page.keyboard.press('Escape');
    await expect(page.getByTestId('retake-dialog')).toBeHidden();

    // 4. Continue with score in Musician mode: Timeline shows "乐谱已锁定分段" & parsed ABC chain + quick ScoreDialog button
    await page.getByTestId('btn-details-continue-score').click();
    await expect(page.getByTestId('studio-view')).toBeVisible();
    await expect(page.getByTestId('timeline-score-locked-badge')).toContainText('乐谱已锁定分段');
    await expect(page.getByTestId('timeline-locked-sections')).toContainText('前奏');
    await expect(page.getByTestId('timeline-locked-sections')).toContainText('主歌');
    await expect(page.getByTestId('timeline-locked-stage-note')).toBeVisible();
    await expect(page.getByTestId('stage-row')).not.toContainText(/≈\d+s/);
    await page.getByTestId('btn-timeline-open-score').click();
    await expect(page.getByTestId('score-dialog')).toBeVisible();
  });
});

test('sliceAbcPrefixBeforeSection slices exact barline-ending prefixes before each section', () => {
  const abc = readFileSync(new URL('./fixtures/engine-score.abc', import.meta.url), 'utf8');
  expect(sliceAbcPrefixBeforeSection(abc, 0)).toBeNull();
  expect(sliceAbcPrefixBeforeSection(abc, -1)).toBeNull();
  expect(sliceAbcPrefixBeforeSection(abc, 99)).toBeNull();

  const beforeVerse = sliceAbcPrefixBeforeSection(abc, 1);
  expect(beforeVerse).not.toBeNull();
  expect(abc.startsWith(beforeVerse)).toBe(true);
  expect(beforeVerse).toMatch(/[|\]:]$/);
  expect(beforeVerse).toContain('% intro');
  expect(beforeVerse).not.toContain('% verse');

  const beforeInterlude = sliceAbcPrefixBeforeSection(abc, 2);
  expect(beforeInterlude).not.toBeNull();
  expect(abc.startsWith(beforeInterlude)).toBe(true);
  expect(beforeInterlude).toMatch(/[|\]:]$/);
  expect(beforeInterlude).toContain('% verse');
  expect(beforeInterlude).not.toContain('% interlude');

  const beforeOutro = sliceAbcPrefixBeforeSection(abc, 3);
  expect(beforeOutro).not.toBeNull();
  expect(abc.startsWith(beforeOutro)).toBe(true);
  expect(beforeOutro).toMatch(/[|\]:]$/);
  expect(beforeOutro).toContain('% interlude');
  expect(beforeOutro).not.toContain('% outro');

  // Edge cases: CRLF, double/repeat barlines, inline comments, quoted chords, empty section 0
  const crlf = 'X:1\r\nM:4/4\r\nL:1/8\r\nK:C\r\n% intro\r\n"C|G"C4 E4 |] % trailing comment\r\n% chorus\r\nG4 c4 |\r\n';
  const crlfPrefix = sliceAbcPrefixBeforeSection(crlf, 1);
  expect(crlfPrefix).not.toBeNull();
  expect(crlf.startsWith(crlfPrefix)).toBe(true);
  expect(crlfPrefix.endsWith('|]')).toBe(true);
  expect(crlfPrefix).not.toContain('trailing comment');
  expect(crlfPrefix).not.toContain('% chorus');

  const repeatEnd = 'X:1\nM:4/4\nL:1/8\nK:C\n% a\nC4 D4 :|  \n% b\nE4 F4 |\n';
  const repeatPrefix = sliceAbcPrefixBeforeSection(repeatEnd, 1);
  expect(repeatPrefix).not.toBeNull();
  expect(repeatEnd.startsWith(repeatPrefix)).toBe(true);
  expect(repeatPrefix.endsWith(':|')).toBe(true);

  const emptyIntro = 'X:1\nM:4/4\nL:1/8\nK:C\n% intro\nV:1\nM:4/4\n% verse\nC4 D4 |\n';
  expect(sliceAbcPrefixBeforeSection(emptyIntro, 1)).toBeNull();

  // Edge cases aligned with acemusic/lm/stages.py:completed_abc_prefix: ::, :|:, note-less |:
  const doubleColonOnly = 'X:1\nM:4/4\nL:1/8\nK:C\n% a\nC4 D4 ::\n% b\nE4 F4 |\n';
  expect(sliceAbcPrefixBeforeSection(doubleColonOnly, 1)).toBeNull();

  const barThenDoubleColon = 'X:1\nM:4/4\nL:1/8\nK:C\n% a\nC4 D4 | E4 F4 ::\n% b\nG4 A4 |\n';
  const barThenDoubleColonPrefix = sliceAbcPrefixBeforeSection(barThenDoubleColon, 1);
  expect(barThenDoubleColonPrefix).not.toBeNull();
  expect(barThenDoubleColon.startsWith(barThenDoubleColonPrefix)).toBe(true);
  expect(barThenDoubleColonPrefix.endsWith('|')).toBe(true);
  expect(barThenDoubleColonPrefix).not.toContain('::');

  const repeatBoth = 'X:1\nM:4/4\nL:1/8\nK:C\n% a\nC4 D4 :|:\n% b\nE4 F4 |\n';
  const repeatBothPrefix = sliceAbcPrefixBeforeSection(repeatBoth, 1);
  expect(repeatBothPrefix).not.toBeNull();
  expect(repeatBoth.startsWith(repeatBothPrefix)).toBe(true);
  expect(repeatBothPrefix.endsWith(':|')).toBe(true);
  expect(repeatBothPrefix.endsWith(':|:')).toBe(false);

  const notelessRepeatStart = 'X:1\nM:4/4\nL:1/8\nK:C\n% a\n"C" |:\n% b\nC4 D4 |\n';
  expect(sliceAbcPrefixBeforeSection(notelessRepeatStart, 1)).toBeNull();

  // playedLength accounts for repeats at the end of a score
  const repeatedScore = readAbc('X:1\nM:4/4\nL:1/8\nK:C\n|:C8|D8:|\n');
  expect(playedLength(repeatedScore)).toBe(WHOLE * 4);
});

test('Timeline shows organic stage-arc guide without skeleton button; Inspector experimental draft locks/unlocks with undo and surfaces RPC errors', async () => {
  await withApp('abc-skeleton', async ({ page, app }) => {
    // Inject a one-shot failure switch for musician.generateAbcSkeleton
    await app().evaluate(({ ipcMain }) => {
      const original = ipcMain._invokeHandlers.get('ace:call');
      globalThis.failNextSkeleton = true;
      ipcMain.removeHandler('ace:call');
      ipcMain.handle('ace:call', async (event, method, params) => {
        if (method === 'musician.generateAbcSkeleton' && globalThis.failNextSkeleton) {
          globalThis.failNextSkeleton = false;
          throw new Error('mock skeleton rpc failure');
        }
        return original(event, method, params);
      });
    });

    // 1. Timeline banner shows positive stage-arrangement guide in InfoPopover and does NOT render btn-generate-abc-skeleton
    await page.getByTestId('mode-switch-pro').click();
    await expect(page.getByTestId('timeline-mode-banner')).toBeVisible();
    await page.getByTestId('info-sections-hints').click();
    await expect(page.getByTestId('info-sections-hints-content')).toContainText('阶段编排引导');
    await page.keyboard.press('Escape');
    await expect(page.getByTestId('btn-generate-abc-skeleton')).toHaveCount(0);
    await expect(page.getByTestId('timeline-arrangement-arc')).toBeHidden();

    // Customizing a stage cue reveals the live arrangement arc preview bar
    await page.getByTestId('stage-header-0').click();
    await page.getByTestId('input-stage-cue').fill('warm pipa solo intro');
    await expect(page.getByTestId('timeline-arrangement-arc')).toBeVisible({ timeout: 10_000 });
    await expect(page.getByTestId('timeline-arrangement-arc')).toContainText('已融入编排走向');
    await expect(page.getByTestId('timeline-arrangement-arc')).toContainText('warm pipa solo intro');

    // 2. Inspector Output Drawer → Score exposes experimental draft button + honest hint in InfoPopover
    await openOutputDrawer(page);
    await page.getByTestId('setting-group-toggle-score').click();
    // V8.8 defaults abc to false; verify skeleton auto-enables abc and unlock restores abc: false.
    await expect(page.getByTestId('advanced-toggle-abc')).not.toBeChecked();
    const skeletonBtn = page.getByTestId('btn-inspector-generate-skeleton');
    await expect(skeletonBtn).toBeVisible();
    await expect(skeletonBtn).toContainText('草稿谱（实验）');
    await page.getByTestId('inspector-skeleton-hint').click();
    await expect(page.getByTestId('inspector-skeleton-hint-content')).toContainText('实验草稿');
    await page.keyboard.press('Escape');

    // RPC failure surfaces role="alert" banner and re-enables the button cleanly
    await skeletonBtn.click();
    await expect(page.getByRole('alert')).toBeVisible({ timeout: 10_000 });
    await expect(page.getByRole('alert')).toContainText('mock skeleton rpc failure');
    await expect(skeletonBtn).toBeEnabled();
    await expect(page.getByTestId('timeline-score-locked-badge')).toBeHidden();

    // 3. Subsequent click succeeds and locks Timeline
    await skeletonBtn.click();

    await expect(page.getByTestId('timeline-score-locked-badge')).toBeVisible({ timeout: 10_000 });
    await expect(page.getByTestId('timeline-locked-sections')).toBeVisible();
    await expect(page.getByTestId('timeline-locked-stage-note')).toBeVisible();
    await expect(page.getByTestId('banner-notice')).toContainText('草稿谱');
    await expect(page.getByTestId('btn-timeline-open-score')).toBeVisible();
    await expect(page.getByTestId('btn-clear-locked-score')).toBeVisible();
    await expect(page.getByTestId('input-abc-score')).not.toHaveValue('');
    await expect(page.getByTestId('btn-open-score')).toBeEnabled();

    // Opening score dialog from the locked banner works immediately
    await page.getByTestId('btn-timeline-open-score').click();
    await expect(page.getByTestId('score-dialog')).toBeVisible();
    await page.keyboard.press('Escape');
    await expect(page.getByTestId('score-dialog')).toBeHidden();

    // 4. Unlock score lock -> returns to stage-arrangement guide banner, restores auto-enabled abc: false, and Undo restores the locked score
    await page.getByTestId('btn-clear-locked-score').click();
    await expect(page.getByTestId('timeline-mode-banner')).toBeVisible();
    await expect(page.getByTestId('timeline-score-locked-badge')).toBeHidden();
    await expect(page.getByTestId('advanced-toggle-abc')).not.toBeChecked();

    await page.getByTestId('btn-notice-undo').click();
    await expect(page.getByTestId('timeline-score-locked-badge')).toBeVisible();
  });
});

test('ScoreDialog 1-click Vocal → Ins moves vocal melody to Ins, switches to instrumental, hides button, and Ctrl+Z restores', async () => {
  await withApp('score-to-instrumental', async ({ page }) => {
    const vocalAbc = [
      'X:1',
      'M:4/4',
      'L:1/8',
      'Q:1/4=96',
      'V: Vocal clef=treble name="Vocal Melody" snm="Vocal"',
      'V: Ins clef=treble name="Ins Melody" snm="Inst."',
      'K:Am',
      '% verse',
      'V: Vocal',
      '"Am"A2 c2 e4 | "G"G2 B2 d4 |',
      'w: night rain falls on the street',
      'V: Ins',
      'z8 | z8 |',
    ].join('\n');

    const alreadyInsAbc = readFileSync(new URL('./fixtures/engine-score.abc', import.meta.url), 'utf8');
    const falsePositiveTrapAbc = [
      'X:1',
      'M:4/4',
      'L:1/8',
      'V: Vocal',
      'V: Ins',
      'K:Am',
      'V: Vocal',
      '$ vocal lyric comment with A B C D E F G',
      '"Am"{g}z8 | !fermata! +p+ z8 |',
      'w: night rain falls on the street',
      '+: faded echo continues here',
      'V: Ins',
      'A2 c2 e4 | G2 B2 d4 |',
    ].join('\n');
    const midVoiceFieldsAbc = [
      'X:1',
      'M:4/4',
      'L:1/8',
      'Q:1/4=118',
      'V: Vocal clef=treble name="Vocal Melody" snm="Vocal"',
      'V: Ins clef=treble name="Ins Melody" snm="Inst."',
      'K:A',
      '% verse',
      'V:Vocal%comment',
      'M:4/4',
      'L:1/8',
      '"50% swing"A2 c2 e4 | "E"B2 d2 f4 |',
      'w: city lights fade away',
      'V: Ins',
      'z8 | z8 |',
    ].join('\n');

    // 1. Edit mode: already-instrumental score & false-positive traps ($ lyric, +: cont, {g}z8 grace-only) hide btn-score-to-instrumental
    await page.getByTestId('mode-switch-pro').click();
    await openOutputDrawer(page);
    await page.getByTestId('setting-group-toggle-score').click();
    for (const nonVocalAbc of [alreadyInsAbc, falsePositiveTrapAbc]) {
      await page.getByTestId('input-abc-score').fill(nonVocalAbc);
      await page.getByTestId('btn-open-score').click();
      await expect(page.getByTestId('score-dialog')).toBeVisible();
      await expect(page.getByTestId('btn-score-to-instrumental')).toBeHidden();
      await page.keyboard.press('Escape');
      await expect(page.getByTestId('score-dialog')).toBeHidden();
    }

    // 2. Edit mode: Vocal preset (20-synthpop-vocal-en) + V:Vocal%comment / M:4/4 / quoted "%" score
    await loadMusicianPreset(page, '20-synthpop-vocal-en');
    await expectCreationMode(page, 'vocal');
    await expect(page.locator('#song-vocal')).not.toHaveValue('');

    await page.getByTestId('input-abc-score').fill(midVoiceFieldsAbc);
    await page.getByTestId('btn-open-score').click();
    await expect(page.getByTestId('score-dialog')).toBeVisible();
    await expect(page.getByTestId('btn-score-to-instrumental')).toBeVisible();
    await page.getByTestId('btn-score-to-instrumental').click();
    await expect(page.getByTestId('banner-notice')).toContainText('移至器乐轨', { timeout: 10_000 });
    await expect(page.getByTestId('btn-score-to-instrumental')).toBeHidden();
    await expect(page.getByTestId('btn-score-undo')).toBeVisible();

    await page.keyboard.press('Escape');
    await expect(page.getByTestId('score-dialog')).toBeHidden();
    await expectCreationMode(page, 'instrumental');

    // Compiled prompt & lyrics must have no contradictory vocal tags while preserving instrumental blocks
    await page.getByTestId('compiled-preview-toggle').click();
    await expect(page.getByTestId('musician-compiled-prompt')).toContainText(/instrumental/i, { timeout: 10_000 });
    const compiledPromptAfter = await page.getByTestId('musician-compiled-prompt').innerText();
    expect(compiledPromptAfter).toContain('synth');
    expect(compiledPromptAfter).not.toMatch(/\b(?:vocals?|singer|sung)\b|人声|女声|男声/i);
    const compiledLyricsAfter = await page.getByTestId('musician-compiled-lyrics').innerText();
    expect(compiledLyricsAfter).not.toMatch(/\b(?:vocals?|singer|sung)\b|人声|女声|男声/i);

    // Switching briefly to vocal mode confirms vocalStyle itself was cleared to ''
    await selectCreationMode(page, 'musician', 'vocal');
    await expect(page.locator('#song-vocal')).toHaveValue('');
    await page.keyboard.press('Control+z');
    await expectCreationMode(page, 'instrumental');

    // 3. Edit mode: Vocal composition with lyrics + vocal ABC score -> convert & Ctrl+Z restores
    await selectCreationMode(page, 'musician', 'vocal');
    await page.getByTestId('stage-header-0').click();
    await page.getByTestId('input-lyrics').fill('夜雨落下');

    await openOutputDrawer(page);
    await page.getByTestId('input-abc-score').fill(vocalAbc);
    await page.getByTestId('btn-open-score').click();
    await expect(page.getByTestId('score-dialog')).toBeVisible();

    const toInsBtn = page.getByTestId('btn-score-to-instrumental');
    await expect(toInsBtn).toBeVisible();
    await expect(toInsBtn).toContainText('转纯音乐');
    await toInsBtn.click();

    // Toast confirms moved notes + kept chords + seed caveat
    await expect(page.getByTestId('banner-notice')).toContainText('移至器乐轨', { timeout: 10_000 });
    await expect(page.getByTestId('banner-notice')).toContainText('和弦');
    await expect(page.getByTestId('banner-notice')).toContainText('种子');

    // Button hides automatically once V: Vocal has zero melody notes
    await expect(toInsBtn).toBeHidden();

    // Resulting ABC preserves chords on Vocal, moves melody to Ins, and leaves zero Vocal melody notes
    await page.getByTestId('score-view-abc').click();
    const convertedAbc = await page.getByTestId('score-abc').inputValue();
    expect(convertedAbc).toContain('"Am"');
    expect(convertedAbc).toContain('"G"');
    const bodyAfterKey = convertedAbc.split(/^K:.*$/m).slice(1).join('\n');
    const vocalLines = [];
    const insLines = [];
    let currentVoice = '';
    for (const line of bodyAfterKey.split(/\r?\n/)) {
      const trimmed = line.trim();
      if (/^V:\s*Vocal\b/i.test(trimmed)) {
        currentVoice = 'vocal';
        continue;
      }
      if (/^V:\s*Ins\b/i.test(trimmed)) {
        currentVoice = 'ins';
        continue;
      }
      if (!trimmed || /^[A-Za-z]:|^%/.test(trimmed)) continue;
      if (currentVoice === 'vocal') vocalLines.push(trimmed.replace(/"[^"]*"/g, ''));
      if (currentVoice === 'ins') insLines.push(trimmed.replace(/"[^"]*"/g, ''));
    }
    expect(vocalLines.join('\n')).not.toMatch(/[A-Ga-g]/);
    expect(insLines.join('\n')).toMatch(/[A-Ga-g]/);

    // Close ScoreDialog and verify composition switched to Instrumental
    await page.keyboard.press('Escape');
    await expect(page.getByTestId('score-dialog')).toBeHidden();
    await expectCreationMode(page, 'instrumental');

    // Ctrl+Z cleanly restores original vocal mode, vocal ABC score, and stage lyrics
    await page.keyboard.press('Control+z');
    await expectCreationMode(page, 'vocal');
    await expect(page.getByTestId('input-abc-score')).toHaveValue(vocalAbc);
    await page.getByTestId('stage-header-0').click();
    await expect(page.getByTestId('input-lyrics')).toHaveValue('夜雨落下');

    // 4. View mode: Track score with V: Vocal melody converts, loads into Musician instrumental mode, and closes dialog
    await page.getByTestId('mode-switch-simple').click();
    await page.getByTestId('btn-simple-drop-score').click();
    await selectTakeCount(page, 1);
    await setQuickAbc(page, true);
    await page.getByTestId('simple-prompt-input').fill('主旋律转纯音乐测试曲');
    await page.getByTestId('btn-simple-generate').click();
    await expect(page.getByTestId('track-card-0')).toBeVisible({ timeout: 25_000 });

    await page.getByTestId('btn-more-track-0').click();
    await page.getByTestId('btn-score-track-0').click();
    await expect(page.getByTestId('score-dialog')).toBeVisible();
    await expect(page.getByTestId('btn-score-to-instrumental')).toBeVisible();
    await page.getByTestId('btn-score-to-instrumental').click();

    await expect(page.getByTestId('score-dialog')).toBeHidden({ timeout: 10_000 });
    await expect(page.getByTestId('studio-view')).toBeVisible();
    await expectCreationMode(page, 'instrumental');
    await expect(page.getByTestId('banner-notice')).toContainText('移至器乐轨');
  });
});

test('RetakeDialog supports optional abc_prefix score retake and cleans up cut preview audio', async () => {
  await withApp('abc-prefix-retake', async ({ page, app }) => {
    // Spy on track.retake calls (passing straight through to real handler)
    await app().evaluate(({ ipcMain }) => {
      const original = ipcMain._invokeHandlers.get('ace:call');
      globalThis.retakeCalls = [];
      ipcMain.removeHandler('ace:call');
      ipcMain.handle('ace:call', (event, method, params) => {
        if (method === 'track.retake') globalThis.retakeCalls.push(params);
        return original(event, method, params);
      });
    });

    // Generate a track with score_abc
    await selectTakeCount(page, 1);
    await setQuickAbc(page, true);
    await page.getByTestId('simple-prompt-input').fill('乐谱分段重做测试');
    await page.getByTestId('btn-simple-generate').click();
    await expect(page.getByTestId('track-card-0')).toBeVisible({ timeout: 25_000 });

    const track = await page.evaluate(async () => (await window.aceStudio.call('state')).tracks[0]);
    expect(track.score_abc).toBeTruthy();

    // Open RetakeDialog: non-section cut hides mode toggle & shows snap hint; clicking section chip reveals toggle
    await page.getByTestId('btn-more-track-0').click();
    await page.locator('[data-testid^="btn-retake-track-"]').first().click();
    await expect(page.getByTestId('retake-dialog')).toBeVisible();

    const slider = page.getByTestId('retake-cut-slider');
    await slider.fill('1');
    await expect(page.getByTestId('retake-mode-toggle')).toBeHidden();
    await expect(page.getByTestId('retake-snap-for-score-hint')).toBeVisible();

    // Preview cut starts playback and stops cleanly when cut point changes or dialog closes
    const previewBtn = page.getByTestId('btn-retake-preview-cut');
    await previewBtn.click();
    await expect(previewBtn).toContainText('停止试听');
    await page.getByTestId('retake-section-chip-0').click();
    await expect(previewBtn).toContainText('试听切点前后');
    await expect
      .poll(() => page.locator('[data-testid="retake-dialog"] audio').evaluate(el => el.paused))
      .toBe(true);

    // Selecting abc_prefix then dragging off boundary resets retakeMode back to audio
    await expect(page.getByTestId('retake-mode-toggle')).toBeVisible();
    await expect(page.getByTestId('retake-mode-audio')).toHaveAttribute('aria-selected', 'true');
    await page.getByTestId('retake-mode-abc-prefix').click();
    await expect(page.getByTestId('retake-mode-abc-prefix')).toHaveAttribute('aria-selected', 'true');
    await slider.fill('1');
    await expect(page.getByTestId('retake-mode-toggle')).toBeHidden();
    await page.getByTestId('retake-section-chip-0').click();
    await expect(page.getByTestId('retake-mode-audio')).toHaveAttribute('aria-selected', 'true');

    // Starting preview and closing dialog cleans up preview audio
    await previewBtn.click();
    await expect(previewBtn).toContainText('停止试听');
    await page.keyboard.press('Escape');
    await expect(page.getByTestId('retake-dialog')).toBeHidden();
    await expect(page.locator('[data-testid="retake-dialog"] audio')).toHaveCount(0);

    // Re-open, choose ABC prefix score retake and submit
    await page.getByTestId('btn-more-track-0').click();
    await page.locator('[data-testid^="btn-retake-track-"]').first().click();
    await expect(page.getByTestId('retake-dialog')).toBeVisible();
    await page.getByTestId('retake-section-chip-0').click();
    await page.getByTestId('retake-mode-abc-prefix').click();
    await page.getByTestId('btn-confirm-retake').click();
    await expect(page.getByTestId('retake-dialog')).toBeHidden({ timeout: 10_000 });

    const scoreRetake = await app().evaluate(() => globalThis.retakeCalls.at(-1));
    expect(scoreRetake).toBeTruthy();
    expect(typeof scoreRetake.abc_prefix).toBe('string');
    expect(track.score_abc.startsWith(scoreRetake.abc_prefix)).toBe(true);
    expect(scoreRetake.abc_prefix).toMatch(/[|\]:]$/);

    // Wait for first retake job to produce its new track, then re-open RetakeDialog on original parent track
    await expect(page.getByTestId('track-card-1')).toBeVisible({ timeout: 25_000 });
    await page.locator('[data-testid^="btn-more-track-"]').last().click();
    await page.locator('[data-testid^="btn-retake-track-"]').first().click();
    await expect(page.getByTestId('retake-dialog')).toBeVisible();
    await page.getByTestId('retake-section-chip-0').click();
    await expect(page.getByTestId('retake-mode-toggle')).toBeVisible();
    await page.getByTestId('btn-confirm-retake').click();
    await expect(page.getByTestId('retake-dialog')).toBeHidden({ timeout: 10_000 });

    const audioRetake = await app().evaluate(() => globalThis.retakeCalls.at(-1));
    expect(audioRetake).toBeTruthy();
    expect(audioRetake.abc_prefix).toBeUndefined();
  });
});

test('v0.4.1 RetakeDialog 3-tab flow: Section Edit (Replace, Insert & Cut) and Rerender Variation', async () => {
  await withApp('v041-edit-tabs', async ({ page, app }) => {
    await app().evaluate(({ ipcMain }) => {
      const original = ipcMain._invokeHandlers.get('ace:call');
      globalThis.replaceCalls = [];
      globalThis.rerenderCalls = [];
      ipcMain.removeHandler('ace:call');
      ipcMain.handle('ace:call', (event, method, params) => {
        if (method === 'track.replaceSection') globalThis.replaceCalls.push(params);
        if (method === 'track.rerender') globalThis.rerenderCalls.push(params);
        return original(event, method, params);
      });
    });

    // Generate a base track with ABC score
    await selectTakeCount(page, 1);
    await setQuickAbc(page, true);
    await page.getByTestId('simple-prompt-input').fill('局部编辑与变奏基准曲');
    await page.getByTestId('btn-simple-generate').click();
    await expect(page.getByTestId('track-card-0')).toBeVisible({ timeout: 25_000 });

    const baseTrack = await page.evaluate(async () => (await window.aceStudio.call('state')).tracks[0]);

    // 1. Open RetakeDialog -> Tab 2 Section Edit -> Replace range with optional caption edit (kept even after collapsing accordion)
    await page.getByTestId('btn-more-track-0').click();
    await page.getByTestId(`btn-retake-track-${baseTrack.id}`).click();
    await expect(page.getByTestId('retake-dialog')).toBeVisible();
    await expect(page.getByTestId('edit-mode-tabs')).toBeVisible();

    await page.getByTestId('tab-edit-section').click();
    await expect(page.getByTestId('section-edit-panel')).toBeVisible();
    await page.getByTestId('section-op-replace').click();
    await page.getByTestId('section-start-input').fill('1');
    await page.getByTestId('section-end-input').fill('3');
    await page.getByTestId('section-text-edit-toggle').click();
    await page.getByTestId('section-caption-input').fill('warm electric guitar solo');
    // Collapse accordion and verify edits are preserved on submit
    await page.getByTestId('section-text-edit-toggle').click();
    await page.getByTestId('btn-confirm-retake').click();
    await expect(page.getByTestId('retake-dialog')).toBeHidden({ timeout: 10_000 });

    const replaceCall = await app().evaluate(() => globalThis.replaceCalls.at(-1));
    expect(replaceCall).toMatchObject({
      track_id: baseTrack.id,
      start_seconds: 1,
      end_seconds: 3,
      caption: 'warm electric guitar solo',
    });
    await expect(page.getByTestId('track-card-1')).toBeVisible({ timeout: 25_000 });

    // 2. Open RetakeDialog on base track -> Tab 2 Section Edit -> Insert (multi-digit typing "15" produces 15, not 25)
    await page.getByTestId('btn-more-track-1').click();
    await page.getByTestId(`btn-retake-track-${baseTrack.id}`).click();
    await expect(page.getByTestId('retake-dialog')).toBeVisible();
    await page.getByTestId('tab-edit-section').click();
    await page.getByTestId('section-op-insert').click();
    await page.getByTestId('section-start-input').fill('2');
    const lenInput = page.getByTestId('section-length-input');
    await lenInput.click();
    await page.keyboard.press('Control+a');
    await page.keyboard.press('Backspace');
    await lenInput.pressSequentially('15');
    await expect(lenInput).toHaveValue('15');
    await page.getByTestId('btn-confirm-retake').click();
    await expect(page.getByTestId('retake-dialog')).toBeHidden({ timeout: 10_000 });

    const insertCall = await app().evaluate(() => globalThis.replaceCalls.at(-1));
    expect(insertCall).toMatchObject({
      track_id: baseTrack.id,
      start_seconds: 2,
      end_seconds: 2,
      length_seconds: 15,
    });
    await expect(page.getByTestId('track-card-2')).toBeVisible({ timeout: 25_000 });

    // 3. Open RetakeDialog on base track -> Tab 2 Section Edit -> Cut (start >= 0, length_seconds = 0, no caption/hissyfilter leak)
    await page.getByTestId('btn-more-track-2').click();
    await page.getByTestId(`btn-retake-track-${baseTrack.id}`).click();
    await expect(page.getByTestId('retake-dialog')).toBeVisible();
    await page.getByTestId('tab-edit-section').click();
    await page.getByTestId('section-op-cut').click();
    await page.getByTestId('section-start-input').fill('0');
    await page.getByTestId('section-end-input').fill('2');
    await page.getByTestId('btn-confirm-retake').click();
    await expect(page.getByTestId('retake-dialog')).toBeHidden({ timeout: 10_000 });

    const cutCall = await app().evaluate(() => globalThis.replaceCalls.at(-1));
    expect(cutCall).toMatchObject({
      track_id: baseTrack.id,
      start_seconds: 0,
      end_seconds: 2,
      length_seconds: 0,
    });
    expect(cutCall.caption).toBeUndefined();
    expect(cutCall.hissyfilter).toBeUndefined();
    await expect(page.getByTestId('track-card-3')).toBeVisible({ timeout: 25_000 });

    // 4. Open RetakeDialog -> Tab 3 Rerender Variation -> adjust strength and submit
    await page.getByTestId('btn-more-track-3').click();
    await page.getByTestId(`btn-retake-track-${baseTrack.id}`).click();
    await expect(page.getByTestId('retake-dialog')).toBeVisible();
    await page.getByTestId('tab-edit-rerender').click();
    await expect(page.getByTestId('rerender-panel')).toBeVisible();
    await page.getByTestId('rerender-strength-slider').fill('0.75');
    await page.getByTestId('btn-confirm-retake').click();
    await expect(page.getByTestId('retake-dialog')).toBeHidden({ timeout: 10_000 });

    const rerenderCall = await app().evaluate(() => globalThis.rerenderCalls.at(-1));
    expect(rerenderCall).toMatchObject({
      track_id: baseTrack.id,
      strength: 0.75,
    });
    await expect(page.getByTestId('track-card-4')).toBeVisible({ timeout: 25_000 });
  });
});

test('v0.4.1 StemsDialog separation, solo/mute/volume mixer, and Save Mix to Works', async () => {
  await withApp('v041-stems', async ({ page, app }) => {
    await app().evaluate(({ ipcMain }) => {
      const original = ipcMain._invokeHandlers.get('ace:call');
      globalThis.saveMixCalls = [];
      globalThis.installStemCalls = [];
      ipcMain.removeHandler('ace:call');
      ipcMain.handle('ace:call', (event, method, params) => {
        if (method === 'stems.saveMix') globalThis.saveMixCalls.push(params);
        if (method === 'stems.installModel') globalThis.installStemCalls.push(params);
        return original(event, method, params);
      });
    });

    await selectTakeCount(page, 1);
    await page.getByTestId('simple-prompt-input').fill('分轨混音测试曲');
    await page.getByTestId('btn-simple-generate').click();
    await expect(page.getByTestId('track-card-0')).toBeVisible({ timeout: 25_000 });

    const track = await page.evaluate(async () => (await window.aceStudio.call('state')).tracks[0]);

    // Open StemsDialog from track menu
    await page.getByTestId('btn-more-track-0').click();
    await page.getByTestId(`btn-stems-track-${track.id}`).click();
    await expect(page.getByTestId('stems-dialog')).toBeVisible();

    // Deterministically test stems.installModel by switching to 4-stem (htdemucs is not pre-installed in fixture mode)
    await page.getByTestId('stems-model-4s').click();
    const installBtn = page.getByTestId('btn-install-stem-model');
    await expect(installBtn).toBeVisible();
    await installBtn.click();
    await expect(page.getByTestId('btn-run-stems')).toBeVisible({ timeout: 10_000 });
    const installCall = await app().evaluate(() => globalThis.installStemCalls.at(-1));
    expect(installCall).toMatchObject({ model: 'htdemucs' });

    // Switch to 6-stem model and run separation
    await page.getByTestId('stems-model-6s').click();
    await page.getByTestId('btn-run-stems').click();

    // Verify 6 stem mixer strips render
    const allStems = ['drums', 'bass', 'guitar', 'piano', 'vocals', 'other'];
    await expect(page.getByTestId('stems-mixer-list')).toBeVisible({ timeout: 15_000 });
    for (const stem of allStems) {
      await expect(page.getByTestId(`stem-strip-${stem}`)).toBeVisible();
    }

    // Test Solo (S) + Play Mix preview toggle
    await page.getByTestId('btn-stem-solo-drums').click();
    await expect(page.getByTestId('btn-stem-solo-drums')).toHaveAttribute('aria-pressed', 'true');
    const playMixBtn = page.getByTestId('btn-stems-play-mix');
    await expect(playMixBtn).toBeEnabled();
    await playMixBtn.click();
    await expect(playMixBtn).toContainText('停止试听');
    await playMixBtn.click();
    await expect(playMixBtn).toContainText('试听混音');
    // Un-solo drums
    await page.getByTestId('btn-stem-solo-drums').click();
    await expect(page.getByTestId('btn-stem-solo-drums')).toHaveAttribute('aria-pressed', 'false');

    // Mute all stems -> Save Mix and Play Mix must be disabled
    for (const stem of allStems) {
      await page.getByTestId(`btn-stem-mute-${stem}`).click();
    }
    await expect(page.getByTestId('btn-save-stems-mix')).toBeDisabled();
    await expect(playMixBtn).toBeDisabled();

    // Unmute all except vocals, boost drums to 150%, save mix as new track
    for (const stem of allStems) {
      if (stem !== 'vocals') {
        await page.getByTestId(`btn-stem-mute-${stem}`).click();
      }
    }
    await expect(page.getByTestId('btn-stem-mute-vocals')).toHaveAttribute('aria-pressed', 'true');
    await expect(page.getByTestId('btn-save-stems-mix')).toBeEnabled();
    await page.getByTestId('slider-stem-volume-drums').fill('1.5');
    await page.getByTestId('btn-save-stems-mix').click();

    await expect(page.getByTestId('stems-dialog')).toBeHidden({ timeout: 15_000 });
    await expect(page.getByTestId('track-card-1')).toBeVisible({ timeout: 15_000 });

    const mixCall = await app().evaluate(() => globalThis.saveMixCalls.at(-1));
    expect(mixCall).toBeTruthy();
    expect(mixCall.tracks.find(tr => tr.name === 'vocals')?.volume).toBe(0);
    expect(mixCall.tracks.find(tr => tr.name === 'drums')?.volume).toBe(1.5);
    await expect(page.getByTestId('track-card-0')).toContainText('Stem Mix');
  });
});

test('v0.4.1 ExportVideoDialog exports MP4 (black & waveform) and shows reveal button', async () => {
  await withApp('v041-video', async ({ page }) => {
    await selectTakeCount(page, 1);
    await page.getByTestId('simple-prompt-input').fill('视频导出测试曲');
    await page.getByTestId('btn-simple-generate').click();
    await expect(page.getByTestId('track-card-0')).toBeVisible({ timeout: 25_000 });

    const track = await page.evaluate(async () => (await window.aceStudio.call('state')).tracks[0]);

    await page.getByTestId('btn-more-track-0').click();
    await page.getByTestId(`btn-export-video-track-${track.id}`).click();
    await expect(page.getByTestId('export-video-dialog')).toBeVisible();

    // Export black style 720p
    await page.getByTestId('video-style-black').click();
    await page.getByTestId('video-res-720p').click();
    await page.getByTestId('btn-confirm-export-video').click();

    const resultBox = page.getByTestId('export-video-result');
    await expect(resultBox).toBeVisible({ timeout: 15_000 });
    await expect(resultBox).toContainText('.mp4');
    await expect(page.getByTestId('btn-reveal-exported-video')).toBeVisible();

    const mp4Path = (await resultBox.locator('p').innerText()).trim();
    expect(existsSync(mp4Path)).toBe(true);

    // Export waveform style 1080p as well
    await page.getByTestId('video-style-waveform').click();
    await page.getByTestId('video-res-1080p').click();
    await page.getByTestId('btn-confirm-export-video').click();
    await expect(resultBox).toContainText('1920x1080', { timeout: 15_000 });

    await page.keyboard.press('Escape');
    await expect(page.getByTestId('export-video-dialog')).toBeHidden();
  });
});

test('v0.4.1 WorksView encodeUpload, Settings addon cards, and Inspector OGG + Hissyfilter', async () => {
  await withApp('v041-upload-settings', async ({ page, app }) => {
    await recordGenerate(app());
    // 1. Generate a fixture wav track so we have a valid local audio file to upload
    await selectTakeCount(page, 1);
    await page.getByTestId('simple-prompt-input').fill('本地样本音频');
    await page.getByTestId('btn-simple-generate').click();
    await expect(page.getByTestId('track-card-0')).toBeVisible({ timeout: 25_000 });
    const sampleTrack = await page.evaluate(async () => (await window.aceStudio.call('state')).tracks[0]);

    // 2. WorksView external audio upload & encode
    await page.getByTestId('nav-works').click();
    await expect(page.getByTestId('btn-encode-upload')).toBeVisible();
    await app().evaluate(({ dialog }, audioPath) => {
      dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [audioPath] });
    }, sampleTrack.audio_path);

    await page.getByTestId('btn-encode-upload').click();
    await expect(page.getByTestId('encode-upload-dialog')).toBeVisible();
    await page.getByTestId('input-encode-title').fill('外部导入的吉他小样');
    await page.getByTestId('works-encode-optional-disclosure').click();
    await page.getByTestId('input-encode-caption').fill('warm acoustic fingerstyle guitar');
    await page.getByTestId('btn-confirm-encode-upload').click();
    await expect(page.getByTestId('encode-upload-dialog')).toBeHidden({ timeout: 15_000 });
    await expect(page.getByTestId('works-view')).toContainText('外部导入的吉他小样');

    // 3. Settings v0.4.1 addon controls (Addons & Stems subtab)
    await page.getByTestId('nav-settings').click();
    await page.getByTestId('settings-tab-addons').click();
    const addonsCard = page.getByTestId('settings-v041-addons-card');
    await expect(addonsCard).toBeVisible();

    await page.getByTestId('btn-upgrade-engine').click();
    await expect(page.getByTestId('banner-notice')).toContainText('0.4.1', { timeout: 10_000 });

    await page.getByTestId('btn-install-audio-encoder').click();
    await expect(page.getByTestId('banner-notice')).toContainText('Hissyfilter', { timeout: 10_000 });

    await page.getByTestId('btn-settings-install-stems').click();
    await expect(page.getByTestId('banner-notice')).toContainText('HTDemucs', { timeout: 10_000 });

    // 4. Inspector OGG Vorbis format + Hissyfilter slider -> verify track.generate receives format: 'ogg' and hissyfilter: 0.35
    await page.getByTestId('mode-switch-pro').click();
    await page.getByTestId('input-prompt').fill('OGG 去嘶声测试曲');
    await openOutputDrawer(page);
    await page.getByTestId('setting-group-toggle-render').click();
    await page.getByTestId('select-advanced-format').selectOption('ogg');
    await expect(page.getByTestId('select-advanced-format')).toHaveValue('ogg');
    const hissySlider = page.getByTestId('input-hissyfilter');
    await expect(hissySlider).toBeVisible();
    await expect(hissySlider).toBeEnabled();
    await hissySlider.fill('0.35');
    await expect(page.getByTestId('setting-hissyfilter')).toContainText('35%');

    await page.getByTestId('btn-generate').click();
    await expect.poll(async () => (await lastGenerate(app()))?.format, { timeout: 15_000 }).toBe('ogg');
    const genPayload = await lastGenerate(app());
    expect(genPayload).toMatchObject({
      format: 'ogg',
      hissyfilter: 0.35,
    });
  });
});

test('V7.2 Native TrackTimelineView, QA Scorecard, Dual-Method Form UX, Library V7.2 & 4-Theme Contrast', async () => {
  await withApp('v72-timeline-qa-form', async ({ page, app }) => {
    await recordGenerate(app());

    // 1. Dual-Method Form UX in Pro Studio + loopPenalty memory + empty draftLyrics guard + loopMode clear
    await page.getByTestId('mode-switch-pro').click();
    await expect(page.getByTestId('instrumental-strategy-tabs')).toBeVisible();
    await expect(page.getByTestId('strategy-tab-organic')).toHaveAttribute('aria-selected', 'true');

    // Load preset 55 (loop_penalty: 1.25) so we can verify toggling Loop Mode OFF restores 1.25 (not 1.2)
    await loadMusicianPreset(page, '55-guofeng-battle-epic');
    await openOutputDrawer(page);
    await page.getByTestId('setting-group-toggle-render').click();
    await expect(page.getByTestId('setting-loopPenalty')).toContainText('1.25');

    const loopToggle = page.getByTestId('btn-toggle-loop-mode');
    await expect(loopToggle).toHaveAttribute('aria-pressed', 'false');
    await loopToggle.click();
    await expect(loopToggle).toHaveAttribute('aria-pressed', 'true');
    await expect(page.getByTestId('setting-loopPenalty')).toContainText('1.18');

    // Verify btn-toggle-loop-mode (ON) meets WCAG AA (>= 4.5:1) across Light, Dark, SlassGear
    for (const theme of ['light', 'dark', 'slassgear']) {
      await pickTheme(page, theme);
      await page.waitForTimeout(200);
      const { fg, bg } = await loopToggle.evaluate(el => {
        const ctx = document.createElement('canvas').getContext('2d', { willReadFrequently: true });
        const parse = str => {
          ctx.clearRect(0, 0, 1, 1);
          ctx.fillStyle = str;
          ctx.fillRect(0, 0, 1, 1);
          const [r, g, b, a] = ctx.getImageData(0, 0, 1, 1).data;
          return [r, g, b, a / 255];
        };
        const comp = (f, b) => [
          Math.round(f[0] * f[3] + b[0] * (1 - f[3])),
          Math.round(f[1] * f[3] + b[1] * (1 - f[3])),
          Math.round(f[2] * f[3] + b[2] * (1 - f[3])),
        ];
        const layers = [];
        for (let cur = el; cur; cur = cur.parentElement) {
          const c = parse(getComputedStyle(cur).backgroundColor);
          if (c[3] > 0) layers.unshift(c);
          if (c[3] >= 0.999) break;
        }
        let rgb = [255, 255, 255];
        for (const l of layers) rgb = comp(l, rgb);
        return { fg: parse(getComputedStyle(el).color).slice(0, 3), bg: rgb };
      });
      const ratio = contrast(fg, bg);
      expect(ratio, `${theme}:btn-toggle-loop-mode ON contrast ${ratio.toFixed(2)}`).toBeGreaterThanOrEqual(4.5);
    }
    await pickTheme(page, 'dark');

    // Toggle Loop Mode OFF -> loopPenalty must restore to 1.25!
    await loopToggle.click();
    await expect(loopToggle).toHaveAttribute('aria-pressed', 'false');
    await expect(page.getByTestId('setting-loopPenalty')).toContainText('1.25');

    // Toggle Loop Mode ON again, then switch to Method 2 -> loopMode must be cleared & penalty restored!
    await loopToggle.click();
    await expect(loopToggle).toHaveAttribute('aria-pressed', 'true');
    await page.getByTestId('strategy-tab-transfer').click();
    await expect(page.getByTestId('strategy-tab-transfer')).toHaveAttribute('aria-selected', 'true');
    await expect(page.getByTestId('setting-loopPenalty')).toContainText('1.25');

    // Empty draftLyrics guard: inline warning visible, Generate blocked (no RPC sent, focuses textarea)
    const draftPanel = page.getByTestId('draft-lyrics-panel');
    await expect(draftPanel).toBeVisible();
    await expect(page.getByTestId('draft-lyrics-empty-warning')).toBeVisible();
    await expect(page.getByTestId('btn-generate')).toHaveAttribute('aria-disabled', 'true');
    await page.getByTestId('input-prompt').fill('国风战鼓六段式写谱转纯器乐测试');
    await page.getByTestId('btn-generate').click({ force: true });
    await expect(page.getByTestId('input-draft-lyrics')).toBeFocused();
    expect(await lastGenerate(app())).toBeNull();

    // Quick-fill 1-click button populates the first template and hides empty warning
    await page.getByTestId('btn-quick-fill-draft-lyrics').click();
    await expect(page.getByTestId('draft-lyrics-empty-warning')).toBeHidden();
    const draftInput = page.getByTestId('input-draft-lyrics');
    await expect(draftInput).not.toHaveValue('');
    await expect(page.getByTestId('btn-draft-tpl-guofeng-battle-6')).toHaveAttribute('aria-pressed', 'true');

    // Edit draft lyrics -> active template chip clears automatically
    const filledLyrics = await draftInput.inputValue();
    const editedLyrics = `${filledLyrics}\n[Outro]\n夜风归寂静`;
    await draftInput.fill(editedLyrics);
    await expect(page.getByTestId('btn-draft-tpl-guofeng-battle-6')).toHaveAttribute('aria-pressed', 'false');

    const keepVocalCheck = page.getByTestId('check-keep-vocal-ref');
    await keepVocalCheck.check();
    await expect(keepVocalCheck).toBeChecked();

    // Generate track and verify RPC payload carries dual-method parameters WITHOUT leaked loop_mode
    await selectTakeCount(page, 1);
    await page.getByTestId('btn-generate').click();
    await expect(page.getByTestId('track-card-0')).toBeVisible({ timeout: 25_000 });
    await expect(page.getByTestId('active-generation-card')).toBeHidden({ timeout: 25_000 });

    const sentTransfer = await lastGenerate(app());
    expect(sentTransfer).toMatchObject({
      instrumental_strategy: 'vocal-score-transfer',
      keep_vocal_reference: true,
    });
    expect(sentTransfer.loop_mode).toBeUndefined();
    expect(sentTransfer.draft_lyrics).toContain('夜风归寂静');

    // 2. Native TrackTimelineView & QA Scorecard in TakesPanel + Active/Playing Contrast Audit
    const firstCard = page.getByTestId('track-card-0');
    await expect(firstCard.getByTestId('track-qa-badge')).toBeVisible({ timeout: 10_000 });

    await page.getByTestId('btn-details-track-0').click();
    const timeline = firstCard.getByTestId('track-timeline-view');
    await expect(timeline).toBeVisible();
    await expect(timeline.getByTestId('timeline-lane-actual')).toBeVisible();
    await expect(timeline.getByTestId('timeline-lane-stages')).toBeVisible();
    await expect(timeline.getByTestId('timeline-btn-ab')).toBeVisible();

    const qaCard = timeline.getByTestId('track-qa-card');
    await expect(qaCard).toBeVisible();
    const qaToggle = qaCard.getByTestId('btn-toggle-qa-breakdown');
    if ((await qaToggle.getAttribute('aria-expanded')) === 'false') {
      await qaToggle.click();
    }
    await expect(qaCard.getByTestId('qa-breakdown-bar')).toHaveCount(4);

    // Trigger manual track.evaluateQa RPC
    await qaCard.getByTestId('btn-evaluate-qa').click();
    await expect(page.getByTestId('banner-notice')).toContainText('QA', { timeout: 10_000 });

    // Click section segment to seek playback (activates active TakeRow + active Lane A & Lane B)
    await timeline.getByTestId('track-actual-section-1').click();
    await expect
      .poll(() => page.locator('audio').first().evaluate(el => el.currentTime), { timeout: 10_000 })
      .toBeGreaterThan(1);

    // Audit WCAG AA contrast on ACTIVE TakeRow QaScoreBadge + ACTIVE Lane A & Lane B across 3 themes!
    for (const theme of ['light', 'dark', 'slassgear']) {
      await pickTheme(page, theme);
      await page.waitForTimeout(220);
      const activeAudit = await firstCard.evaluate(card => {
        const ctx = document.createElement('canvas').getContext('2d', { willReadFrequently: true });
        const parseColor = str => {
          if (!str || !CSS.supports('color', str)) return null;
          ctx.clearRect(0, 0, 1, 1);
          ctx.fillStyle = str;
          ctx.fillRect(0, 0, 1, 1);
          const [r, g, b, a] = ctx.getImageData(0, 0, 1, 1).data;
          return [r, g, b, a / 255];
        };
        const composite = (fg, bg) => [
          Math.round(fg[0] * fg[3] + bg[0] * (1 - fg[3])),
          Math.round(fg[1] * fg[3] + bg[1] * (1 - fg[3])),
          Math.round(fg[2] * fg[3] + bg[2] * (1 - fg[3])),
        ];
        const effectiveBg = el => {
          const layers = [];
          for (let cur = el; cur; cur = cur.parentElement) {
            const bg = parseColor(getComputedStyle(cur).backgroundColor);
            if (bg && bg[3] > 0) layers.unshift(bg);
            if (bg && bg[3] >= 0.999) break;
          }
          let rgb = [255, 255, 255];
          for (const layer of layers) rgb = composite(layer, rgb);
          return rgb;
        };
        const measure = (name, el) => {
          if (!el) return null;
          const bg = effectiveBg(el);
          const fg = parseColor(getComputedStyle(el).color);
          if (!fg) return null;
          return { name, fg: composite(fg, bg), bg };
        };
        const laneA = card.querySelector('[data-testid="timeline-lane-actual"] button[aria-current="true"]');
        const laneB = card.querySelector('[data-testid="timeline-lane-stages"] button[aria-current="true"]');
        const results = [
          measure('active-row-qa-badge', card.querySelector('[data-testid="track-qa-badge"]')),
        ];
        if (laneA) {
          const spans = laneA.querySelectorAll('span');
          spans.forEach((sp, idx) => {
            if (sp.textContent?.trim() && sp.children.length === 0) {
              results.push(measure(`active-lane-a-text-${idx}`, sp));
            }
          });
        }
        if (laneB) {
          const spans = laneB.querySelectorAll('span');
          spans.forEach((sp, idx) => {
            if (sp.textContent?.trim() && sp.children.length === 0) {
              results.push(measure(`active-lane-b-text-${idx}`, sp));
            }
          });
        }
        return results.filter(Boolean);
      });
      expect(activeAudit.length, `${theme} active elements measured`).toBeGreaterThanOrEqual(4);
      for (const item of activeAudit) {
        const ratio = contrast(item.fg, item.bg);
        expect(ratio, `${theme}:${item.name} contrast ${ratio.toFixed(2)}`).toBeGreaterThanOrEqual(4.5);
      }
    }
    await pickTheme(page, 'dark');

    const timelineLoopBtn = timeline.getByTestId('timeline-btn-loop');
    const loopBefore = await timelineLoopBtn.getAttribute('aria-pressed');
    await timelineLoopBtn.click();
    await expect(timelineLoopBtn).toHaveAttribute('aria-pressed', loopBefore === 'true' ? 'false' : 'true');

    // 3. Open PlayerDock expandable Now-Playing Multi-Lane Timeline Tray + A/B swap + deleted partner cleanup
    const dockTimelineBtn = page.getByTestId('btn-dock-timeline');
    await expect(dockTimelineBtn).toBeEnabled();
    await dockTimelineBtn.click();
    await expect(dockTimelineBtn).toHaveAttribute('aria-expanded', 'true');
    const dockTray = page.getByTestId('dock-timeline-tray');
    await expect(dockTray).toBeVisible();
    await expect(dockTray.getByTestId('track-timeline-view')).toBeVisible();
    await expect(dockTray.getByTestId('track-qa-card')).toBeVisible();

    // Compact viewport 1024x700: dock-timeline-tray must not overlap player-dock or overflow horizontally
    await app().evaluate(({ BrowserWindow }) => {
      BrowserWindow.getAllWindows()[0].setContentSize(1024, 700);
    });
    await page.waitForTimeout(150);
    const trayBox = await dockTray.boundingBox();
    const dockBox = await page.getByTestId('player-dock').boundingBox();
    expect(trayBox).toBeTruthy();
    expect(dockBox).toBeTruthy();
    expect(trayBox.y + trayBox.height).toBeLessThanOrEqual(dockBox.y + 1);
    expect(trayBox.width).toBeLessThanOrEqual(1025);
    expect(dockBox.y + dockBox.height).toBeLessThanOrEqual(702);
    // Restore standard viewport
    await app().evaluate(({ BrowserWindow }) => {
      BrowserWindow.getAllWindows()[0].setContentSize(1360, 860);
    });
    await page.waitForTimeout(150);

    // A/B swap in PlayerDock -> swaps to vocal partner, then deleting partner hides A/B button cleanly!
    const dockAbBtn = page.getByTestId('btn-dock-swap-ab');
    await expect(dockAbBtn).toBeVisible();
    await expect(dockTray.getByTestId('timeline-btn-ab')).toBeVisible();
    const titleBeforeSwap = await page.getByTestId('player-title').innerText();
    await dockAbBtn.click();
    await expect(page.getByTestId('player-title')).not.toHaveText(titleBeforeSwap, { timeout: 10_000 });

    // Close dock tray before deleting the partner track via track menu, then reopen to verify A/B hidden
    await dockTimelineBtn.click();
    await expect(dockTray).toBeHidden();
    const moreBtn0 = page.getByTestId('btn-more-track-0');
    await moreBtn0.scrollIntoViewIfNeeded();
    await page.waitForTimeout(100);
    await moreBtn0.click();
    await page.getByTestId('btn-delete-track-0').click();
    await page.getByTestId('btn-confirm-delete').click();
    await expect(dockAbBtn).toBeHidden({ timeout: 10_000 });
    await dockTimelineBtn.click();
    await expect(dockTray.getByTestId('timeline-btn-ab')).toBeHidden();
    await dockTimelineBtn.click();
    await expect(dockTray).toBeHidden();

    // 4. Offline Library V7.2 Featured Tracks + Inline TrackTimelineView + "Use Template" preserves Method 2
    await page.getByTestId('nav-library').click();
    await page.getByTestId('template-tab-online').click();
    await page.getByTestId('btn-view-v72').click();
    const v72Grid = page.getByTestId('library-v72-grid');
    await expect(v72Grid).toBeVisible();

    const anthemCard = page.getByTestId('library-card-56-guofeng-battle-anthem');
    await expect(anthemCard).toBeVisible();
    await expect(anthemCard.getByTestId('track-qa-badge')).toBeVisible();
    await expect(page.getByTestId('library-card-57-guofeng-changan-loop')).toBeVisible();

    await page.getByTestId('btn-lib-timeline-56-guofeng-battle-anthem').click();
    const libTimeline = anthemCard.getByTestId('track-timeline-view');
    await expect(libTimeline).toBeVisible();
    await expect(libTimeline.getByTestId('timeline-lane-actual')).toBeVisible();
    await expect(libTimeline.getByTestId('timeline-lane-actual')).toContainText('Dm');
    await expect(libTimeline.getByTestId('timeline-lane-stages')).toBeVisible();
    await expect(libTimeline.getByTestId('track-qa-card')).toBeVisible();
    const libQaToggle = libTimeline.getByTestId('btn-toggle-qa-breakdown');
    if ((await libQaToggle.getAttribute('aria-expanded')) === 'false') {
      await libQaToggle.click();
    }
    await expect(libTimeline.getByTestId('qa-breakdown-bar')).toHaveCount(4);

    // Multi-theme WCAG AA contrast check on Library TrackTimelineView & QA Scorecard across Light, Dark, SlassGear
    for (const theme of ['light', 'dark', 'slassgear']) {
      await pickTheme(page, theme);
      await page.waitForTimeout(220);
      const audit = await libTimeline.evaluate(root => {
        const ctx = document.createElement('canvas').getContext('2d', { willReadFrequently: true });
        const parseColor = str => {
          if (!str || !CSS.supports('color', str)) return null;
          ctx.clearRect(0, 0, 1, 1);
          ctx.fillStyle = str;
          ctx.fillRect(0, 0, 1, 1);
          const [r, g, b, a] = ctx.getImageData(0, 0, 1, 1).data;
          return [r, g, b, a / 255];
        };
        const composite = (fg, bg) => {
          const a = fg[3];
          return [
            Math.round(fg[0] * a + bg[0] * (1 - a)),
            Math.round(fg[1] * a + bg[1] * (1 - a)),
            Math.round(fg[2] * a + bg[2] * (1 - a)),
          ];
        };
        const effectiveBg = el => {
          const layers = [];
          for (let cur = el; cur; cur = cur.parentElement) {
            const bg = parseColor(getComputedStyle(cur).backgroundColor);
            if (bg && bg[3] > 0) layers.unshift(bg);
            if (bg && bg[3] >= 0.999) break;
          }
          let rgb = [255, 255, 255];
          for (const layer of layers) rgb = composite(layer, rgb);
          return rgb;
        };
        const targets = [
          ['qa-card', root.querySelector('[data-testid="track-qa-card"]')],
          ['qa-badge', root.querySelector('[data-testid="track-qa-badge"]')],
          ['lane-actual-btn', root.querySelector('[data-testid="timeline-actual-section-0"]')],
          ['lane-stage-btn', root.querySelector('[data-testid="timeline-stage-section-0"]')],
        ];
        return targets
          .filter(([, el]) => Boolean(el))
          .map(([name, el]) => {
            const fg = parseColor(getComputedStyle(el).color);
            const bg = effectiveBg(el);
            return { name, fg: fg ? fg.slice(0, 3) : null, bg };
          });
      });
      for (const item of audit) {
        expect(item.fg, `${theme}:${item.name}`).not.toBeNull();
        const ratio = contrast(item.fg, item.bg);
        expect(ratio, `${theme}:${item.name} contrast ${ratio.toFixed(2)}`).toBeGreaterThanOrEqual(4.5);
      }
    }

    // Loading 56-guofeng-battle-anthem via Library "Use Template" preserves Method 2 + draftLyrics
    await page.getByTestId('btn-use-template-56-guofeng-battle-anthem').click();
    await page.getByTestId('mode-switch-pro').click();
    await expect(page.getByTestId('strategy-tab-transfer')).toHaveAttribute('aria-selected', 'true');
    await expect(page.getByTestId('draft-lyrics-panel')).toBeVisible();
    await expect(page.getByTestId('input-draft-lyrics')).not.toHaveValue('');
    await expect(page.getByTestId('btn-draft-tpl-guofeng-battle-6')).toHaveAttribute('aria-pressed', 'true');
  });
});

test('V7.4 Quality Defaults & 3-Tier Quality Selector: midpoint/16 default, fast/default/high/custom, smart Hissyfilter 25%, SFX isolation & locked 8-bit preset', async () => {
  await withApp('v74-quality-defaults', async ({ page, app }) => {
    await recordGenerate(app());

    // 1. Fresh music composition in Quick Create: ABC off by default inside Engine Params, 0 modified settings, 3-tier selector in More Settings
    await expect(page.getByTestId('composer-more-modified')).toBeHidden();
    await expect(page.getByTestId('status-modified-indicator')).toBeHidden();
    await page.getByTestId('btn-quick-more').click();
    const quickTierSelector = page.getByTestId('quality-tier-selector');
    await expect(quickTierSelector).toBeVisible();
    await expect(quickTierSelector.locator('[role="group"]')).toHaveCount(1);
    await expect(page.getByTestId('quality-tier-default')).toHaveAttribute('aria-pressed', 'true');
    await expect(page.getByTestId('quality-tier-custom')).toBeHidden();

    // Switching tiers inside Quick Create "More settings" updates sampler/steps and hides cleanly in SFX mode
    await page.getByTestId('quick-engine-params-toggle').click();
    await expect(page.getByTestId('advanced-toggle-abc')).not.toBeChecked();
    await page.getByTestId('quality-tier-fast').click();
    await expect(page.getByTestId('quality-tier-fast')).toHaveAttribute('aria-pressed', 'true');
    await expect(page.getByTestId('select-advanced-sampler')).toHaveValue('ab3');
    await expect(page.getByTestId('input-advanced-steps')).toHaveValue('15');
    await page.getByTestId('quality-tier-high').click();
    await expect(page.getByTestId('quality-tier-high')).toHaveAttribute('aria-pressed', 'true');
    await expect(page.getByTestId('select-advanced-sampler')).toHaveValue('euler50');
    await expect(page.getByTestId('input-advanced-steps')).toHaveValue('50');
    await page.getByTestId('quality-tier-default').click();
    await expect(page.getByTestId('quality-tier-default')).toHaveAttribute('aria-pressed', 'true');

    await selectCreationMode(page, 'quick', 'sfx');
    await expect(quickTierSelector).toBeHidden();
    await selectCreationMode(page, 'quick', 'instrumental');
    await expect(quickTierSelector).toBeVisible();
    await expect(page.getByTestId('quality-tier-default')).toHaveAttribute('aria-pressed', 'true');
    await page.getByTestId('btn-quick-more').click();

    // Switch to Pro Studio: 0 modified settings, midpoint / 16 default, loopPenalty 1.25, hissyfilter 25% (fixture hissyfilter_ready: true)
    await page.getByTestId('mode-switch-pro').click();
    await expect(page.getByTestId('composer-more-modified')).toBeHidden();
    await expect(page.getByTestId('status-modified-indicator')).toBeHidden();
    await openOutputDrawer(page);
    for (const grp of ['takes', 'score', 'render', 'prompt']) {
      await page.getByTestId(`setting-group-toggle-${grp}`).click();
    }
    await expect(page.getByTestId('advanced-toggle-abc')).not.toBeChecked();
    await expect(page.getByTestId('quality-tier-default')).toHaveAttribute('aria-pressed', 'true');
    await expect(page.getByTestId('select-advanced-sampler')).toHaveValue('midpoint');
    await expect(page.getByTestId('input-advanced-steps')).toHaveValue('16');
    await expect(page.getByTestId('setting-loopPenalty')).toContainText('1.25');
    await expect(page.getByTestId('setting-hissyfilter')).toContainText('25%');
    await expect(page.getByTestId('input-hissyfilter')).toHaveValue('0.25');

    // 2. 3-tier quality selector atomically switches sampler + steps; manual steps shows Custom badge; reset-sampler syncs back to midpoint/16
    const samplerSelect = page.getByTestId('select-advanced-sampler');
    const stepsInput = page.getByTestId('input-advanced-steps');

    await page.getByTestId('quality-tier-fast').click();
    await expect(page.getByTestId('quality-tier-fast')).toHaveAttribute('aria-pressed', 'true');
    await expect(samplerSelect).toHaveValue('ab3');
    await expect(stepsInput).toHaveValue('15');
    await expect(page.getByTestId('modified-mark-qualityTier')).toBeVisible();
    await expect(page.getByTestId('modified-mark-sampler')).toBeVisible();
    await expect(page.getByTestId('drawer-output-changed-badge')).toBeVisible();
    await expect(page.getByTestId('changed-settings')).toHaveCount(0);

    await page.getByTestId('quality-tier-high').click();
    await expect(page.getByTestId('quality-tier-high')).toHaveAttribute('aria-pressed', 'true');
    await expect(samplerSelect).toHaveValue('euler50');
    await expect(stepsInput).toHaveValue('50');

    await page.getByTestId('reset-sampler').click();
    await expect(samplerSelect).toHaveValue('midpoint');
    await expect(stepsInput).toHaveValue('16');
    await expect(page.getByTestId('quality-tier-default')).toHaveAttribute('aria-pressed', 'true');
    await expect(page.getByTestId('composer-more-modified')).toBeHidden();
    await expect(page.getByTestId('drawer-output-changed-badge')).toBeHidden();

    // Manual override steps -> 32 shows quality-tier-custom badge
    await stepsInput.fill('32');
    await expect(page.getByTestId('quality-tier-custom')).toBeVisible();
    await expect(page.getByTestId('quality-tier-default')).toHaveAttribute('aria-pressed', 'false');

    await page.getByTestId('quality-tier-default').click();
    await expect(page.getByTestId('quality-tier-custom')).toBeHidden();
    await expect(page.getByTestId('quality-tier-default')).toHaveAttribute('aria-pressed', 'true');
    await expect(samplerSelect).toHaveValue('midpoint');
    await expect(stepsInput).toHaveValue('16');
    await expect(page.getByTestId('composer-more-modified')).toBeHidden();

    // 3. Switching to SFX isolates defaults (abc: false, midpoint/16, loopPenalty 1.20, hissyfilter 0% disabled, quality selector hidden)
    await selectCreationMode(page, 'musician', 'sfx');
    await expect(page.getByTestId('setting-group-score')).toBeHidden();
    await expect(page.getByTestId('quality-tier-selector')).toBeHidden();
    await expect(samplerSelect).toHaveValue('midpoint');
    await expect(stepsInput).toHaveValue('16');
    await expect(page.getByTestId('setting-loopPenalty')).toContainText('1.20');
    await expect(page.getByTestId('setting-hissyfilter')).toContainText('0%');
    await expect(page.getByTestId('setting-hissyfilter')).toContainText('音效不使用这一项');
    await expect(page.getByTestId('input-hissyfilter')).toBeDisabled();
    await expect(page.getByTestId('composer-more-modified')).toBeHidden();

    // Verify SFX track.generate payload explicitly isolates defaults
    await selectTakeCount(page, 1);
    await page.getByTestId('input-prompt').fill('金属重击音效测试');
    await page.getByTestId('btn-generate').click();
    await expect(page.getByTestId('track-card-0')).toBeVisible({ timeout: 25_000 });
    const sfxPayload = await lastGenerate(app());
    expect(sfxPayload).toMatchObject({
      creation_mode: 'sfx',
      abc: false,
      sampler: 'midpoint',
      steps: 16,
    });
    expect(sfxPayload.hissyfilter).toBeUndefined();

    // Switching back to Instrumental restores music quality defaults cleanly
    await selectCreationMode(page, 'musician', 'instrumental');
    await openOutputDrawer(page);
    await expect(page.getByTestId('advanced-toggle-abc')).not.toBeChecked();
    await expect(page.getByTestId('quality-tier-selector')).toBeVisible();
    await expect(page.getByTestId('quality-tier-default')).toHaveAttribute('aria-pressed', 'true');
    await expect(samplerSelect).toHaveValue('midpoint');
    await expect(stepsInput).toHaveValue('16');
    await expect(page.getByTestId('setting-loopPenalty')).toContainText('1.25');
    await expect(page.getByTestId('setting-hissyfilter')).toContainText('25%');
    await expect(page.getByTestId('input-hissyfilter')).toBeEnabled();
    await expect(page.getByTestId('composer-more-modified')).toBeHidden();

    // 4. Existing 01-8bit-virtuoso keeps lockPlanCaption: false (with abc: false); its nes-pure-locked variant (folded 61-8bit-nes-pure-chip) enables lockPlanCaption: true + twin-seeds + abc: false + loopMode: true + 136 BPM
    await loadMusicianPreset(page, '01-8bit-virtuoso');
    await expect(page.getByTestId('advanced-toggle-abc')).not.toBeChecked();
    await expect(page.getByTestId('chk-lock-plan-caption')).not.toBeChecked();
    await expect(page.getByTestId('composer-more-modified')).toBeHidden();

    await loadMusicianPreset(page, '01-8bit-virtuoso', 'nes-pure-locked');
    await expect(page.getByTestId('composer-bpm-btn')).toContainText('136');
    await expect(page.getByTestId('advanced-toggle-abc')).not.toBeChecked();
    await expect(page.getByTestId('chk-lock-plan-caption')).toBeEnabled();
    await expect(page.getByTestId('chk-lock-plan-caption')).toBeChecked();
    await expect(page.getByTestId('strategy-twin-seeds')).toHaveAttribute('aria-pressed', 'true');
    await expect(page.getByTestId('btn-toggle-loop-mode')).toHaveAttribute('aria-pressed', 'true');
    await expect(page.getByTestId('composer-more-modified')).toBeHidden();

    // Default 2-take generation for 01-8bit-virtuoso@nes-pure-locked preserves twin-seeds + plan_caption_prompt: true + midpoint/16
    await page.getByTestId('btn-generate').click();
    await expect(page.getByTestId('track-card-2')).toBeVisible({ timeout: 25_000 });
    const lockedPresetPayload = await lastGenerate(app());
    expect(lockedPresetPayload).toMatchObject({
      take_count: 2,
      take_strategy: 'twin-seeds',
      plan_caption_prompt: true,
      abc: false,
      sampler: 'midpoint',
      steps: 16,
      hissyfilter: 0,
    });

    // 5. On regular (non-chiptune) music, dragging hissyfilter slider to 0% explicitly sends hissyfilter: 0 and Reset restores 25%
    await loadMusicianPreset(page, '13-orchestra-epic-symphony');
    await selectTakeCount(page, 1);
    await page.getByTestId('input-prompt').fill('V7.4 去嘶声显式关闭验证');
    await openOutputDrawer(page);
    const hissySlider = page.getByTestId('input-hissyfilter');
    await hissySlider.fill('0');
    await expect(page.getByTestId('setting-hissyfilter')).toContainText('0%');
    await expect(page.getByTestId('modified-mark-hissyfilter')).toBeVisible();

    await page.getByTestId('btn-generate').click();
    await expect(page.getByTestId('track-card-3')).toBeVisible({ timeout: 25_000 });
    const disabledPayload = await lastGenerate(app());
    expect(disabledPayload).toMatchObject({
      abc: false,
      sampler: 'midpoint',
      steps: 16,
      hissyfilter: 0,
    });
    await openOutputDrawer(page);
    expect(await hissySlider.inputValue()).toBe('0');

    // Resetting hissyfilter restores smart default 25% and sends hissyfilter: 0.25
    await page.getByTestId('reset-hissyfilter').click();
    await expect(page.getByTestId('setting-hissyfilter')).toContainText('25%');
    await expect(hissySlider).toHaveValue('0.25');
    await page.getByTestId('btn-generate').click();
    await expect(page.getByTestId('track-card-4')).toBeVisible({ timeout: 25_000 });
    const defaultPayload = await lastGenerate(app());
    expect(defaultPayload).toMatchObject({
      abc: false,
      sampler: 'midpoint',
      steps: 16,
      hissyfilter: 0.25,
    });

    // 6. RetakeDialog Hissyfilter defaults to 25% and forwards explicit 0% (hissyfilter: 0) on Retake / Section Replace / Rerender
    await app().evaluate(({ ipcMain }) => {
      const original = ipcMain._invokeHandlers.get('ace:call');
      globalThis.v73RetakeCalls = [];
      globalThis.v73ReplaceCalls = [];
      globalThis.v73RerenderCalls = [];
      ipcMain.removeHandler('ace:call');
      ipcMain.handle('ace:call', (event, method, params) => {
        if (method === 'track.retake') globalThis.v73RetakeCalls.push(params);
        if (method === 'track.replaceSection') globalThis.v73ReplaceCalls.push(params);
        if (method === 'track.rerender') globalThis.v73RerenderCalls.push(params);
        return original(event, method, params);
      });
    });

    const musicTrack = await page.evaluate(async () => (await window.aceStudio.call('state')).tracks[0]);

    // Default 25% on Continue Retake
    await page.getByTestId('btn-more-track-0').click();
    await page.getByTestId(`btn-retake-track-${musicTrack.id}`).click();
    await expect(page.getByTestId('retake-dialog')).toBeVisible();
    await page.getByTestId('retake-advanced-disclosure').click();
    const dialogHissy = page.getByTestId('rerender-hissyfilter-slider');
    await expect(dialogHissy).toHaveValue('0.25');
    await expect(page.getByTestId('retake-dialog')).toContainText('25%');
    await page.getByTestId('btn-confirm-retake').click();
    await expect(page.getByTestId('retake-dialog')).toBeHidden({ timeout: 10_000 });
    expect(await app().evaluate(() => globalThis.v73RetakeCalls.at(-1)?.hissyfilter)).toBe(0.25);
    await expect(page.getByTestId('track-card-5')).toBeVisible({ timeout: 25_000 });

    // Explicit 0% forwarded as hissyfilter: 0 on Continue Retake
    await page.getByTestId('btn-more-track-1').click();
    await page.getByTestId(`btn-retake-track-${musicTrack.id}`).click();
    await expect(page.getByTestId('retake-dialog')).toBeVisible();
    await page.getByTestId('retake-advanced-disclosure').click();
    await dialogHissy.fill('0');
    await expect(page.getByTestId('retake-dialog')).toContainText('0%');
    await page.getByTestId('btn-confirm-retake').click();
    await expect(page.getByTestId('retake-dialog')).toBeHidden({ timeout: 10_000 });
    expect(await app().evaluate(() => globalThis.v73RetakeCalls.at(-1)?.hissyfilter)).toBe(0);
    await expect(page.getByTestId('track-card-6')).toBeVisible({ timeout: 25_000 });

    // Explicit 0% forwarded as hissyfilter: 0 on Section Replace
    await page.getByTestId('btn-more-track-2').click();
    await page.getByTestId(`btn-retake-track-${musicTrack.id}`).click();
    await expect(page.getByTestId('retake-dialog')).toBeVisible();
    await page.getByTestId('tab-edit-section').click();
    await page.getByTestId('retake-advanced-disclosure').click();
    await dialogHissy.fill('0');
    await page.getByTestId('btn-confirm-retake').click();
    await expect(page.getByTestId('retake-dialog')).toBeHidden({ timeout: 10_000 });
    expect(await app().evaluate(() => globalThis.v73ReplaceCalls.at(-1)?.hissyfilter)).toBe(0);
    await expect(page.getByTestId('track-card-7')).toBeVisible({ timeout: 25_000 });

    // Explicit 0% forwarded as hissyfilter: 0 on Rerender
    await page.getByTestId('btn-more-track-3').click();
    await page.getByTestId(`btn-retake-track-${musicTrack.id}`).click();
    await expect(page.getByTestId('retake-dialog')).toBeVisible();
    await page.getByTestId('tab-edit-rerender').click();
    await page.getByTestId('retake-advanced-disclosure').click();
    await dialogHissy.fill('0');
    await page.getByTestId('btn-confirm-retake').click();
    await expect(page.getByTestId('retake-dialog')).toBeHidden({ timeout: 10_000 });
    expect(await app().evaluate(() => globalThis.v73RerenderCalls.at(-1)?.hissyfilter)).toBe(0);
    await expect(page.getByTestId('track-card-8')).toBeVisible({ timeout: 25_000 });

    // 7. track.generate payload carries ab3/15 for Fast tier and euler50/50 for High tier
    await recordGenerate(app());
    await openOutputDrawer(page);
    await page.getByTestId('quality-tier-fast').click();
    await page.getByTestId('btn-generate').click();
    await expect(page.getByTestId('track-card-9')).toBeVisible({ timeout: 25_000 });
    expect(await lastGenerate(app())).toMatchObject({
      sampler: 'ab3',
      steps: 15,
    });

    await openOutputDrawer(page);
    await page.getByTestId('quality-tier-high').click();
    await page.getByTestId('btn-generate').click();
    await expect(page.getByTestId('track-card-10')).toBeVisible({ timeout: 25_000 });
    expect(await lastGenerate(app())).toMatchObject({
      sampler: 'euler50',
      steps: 50,
    });
  });
});

test('V7.4 Duration-Structure Fit UI: Method 1 advisory, loopMode tolerance, Method 2 warning & template auto-sync, Quick Create fit bar', async () => {
  await withApp('v74-duration-fit', async ({ page }) => {
    // 1. Quick Create: Vocal lyrics template at 30s surfaces quick-duration-fit-bar (after dismissing DurationFormDialog if shown) with 1-click sync
    await selectCreationMode(page, 'quick', 'vocal');
    await page.getByTestId('btn-simple-lyrics-template').click();
    await expect(page.getByTestId('quick-duration-fit-bar')).toBeHidden();
    await setComposerDuration(page, 'simple-duration-30', 'keep-if-shown');
    await expect(page.getByTestId('quick-duration-fit-bar')).toBeVisible();
    await page.getByTestId('btn-quick-sync-duration').click();
    await expect(page.getByTestId('quick-duration-fit-bar')).toBeHidden();

    // 2. Pro Studio Method 1 (6 stages at 30s): advisory card visible, StatusBar warning badge stays hidden
    await page.getByTestId('mode-switch-pro').click();
    await selectCreationMode(page, 'musician', 'instrumental');
    await setComposerDuration(page, 'btn-dur-30', 'keep');
    const healthBar = page.getByTestId('structure-health-bar');
    await expect(healthBar).toBeVisible({ timeout: 10_000 });
    await expect(healthBar).toHaveAttribute('data-severity', 'advisory');
    await expect(page.getByTestId('status-warnings-btn')).toBeHidden();
    await expect(page.getByTestId('btn-sync-recommended-duration')).toBeVisible();

    // Loop mode at 50s stays within loop tolerance window -> health bar hidden
    await setComposerDuration(page, 50, 'keep-if-shown');
    await page.getByTestId('btn-toggle-loop-mode').click();
    await expect(healthBar).toBeHidden({ timeout: 10_000 });
    await page.getByTestId('btn-toggle-loop-mode').click();

    // 3. Method 2 (vocal-score-transfer): clicking built-in 6-section template auto-syncs 45s -> 100s with 1-click atomic Undo
    await setComposerDuration(page, 45, 'keep-if-shown');
    await expect(page.getByTestId('composer-duration-btn')).toContainText('45s');
    await page.getByTestId('strategy-tab-transfer').click();
    await page.getByTestId('btn-draft-tpl-guofeng-battle-6').click();
    await expect(page.getByTestId('composer-duration-btn')).toContainText('100s');
    await expect(page.getByTestId('input-draft-lyrics')).not.toHaveValue('');
    await expect(healthBar).toBeHidden({ timeout: 10_000 });

    // Toast Undo atomically reverts both draftLyrics AND synced duration back to 45s
    await expect(page.getByTestId('btn-notice-undo')).toBeVisible();
    await page.getByTestId('btn-notice-undo').click();
    await expect(page.getByTestId('composer-duration-btn')).toContainText('45s');
    await expect(page.getByTestId('input-draft-lyrics')).toHaveValue('');

    // In-range duration (90s) is preserved without overwriting when applying a Method 2 template
    await setComposerDuration(page, 90, 'keep-if-shown');
    await expect(page.getByTestId('composer-duration-btn')).toContainText('90s');
    await page.getByTestId('btn-draft-tpl-guofeng-battle-6').click();
    await expect(page.getByTestId('composer-duration-btn')).toContainText('90s');
    await expect(page.getByTestId('input-draft-lyrics')).not.toHaveValue('');

    // Lowering duration back to 45s with 6-section draft lyrics surfaces warning-severity health bar + StatusBar warning badge
    await setComposerDuration(page, 45, 'keep-if-shown');
    await expect(healthBar).toBeVisible({ timeout: 10_000 });
    await expect(healthBar).toHaveAttribute('data-severity', 'warning');
    await expect(page.getByTestId('status-warnings-btn')).toBeVisible();
    await expect(page.getByTestId('btn-apply-suggested-blueprint')).toBeHidden();
    await page.getByTestId('btn-sync-recommended-duration').click();
    await expect(healthBar).toBeHidden({ timeout: 10_000 });

    // Auto duration (null) is preserved when clicking a Method 2 template
    await setComposerDuration(page, 'btn-dur-auto');
    await expect(page.getByTestId('composer-duration-btn')).toContainText('自动');
    await page.getByTestId('btn-draft-tpl-guofeng-wuxia-6').click();
    await expect(page.getByTestId('composer-duration-btn')).toContainText('自动');

    // 4. Showcase apply clean compiled prompt: untouched baseStageCues not appended; edited stage cue appended
    await page.getByTestId('nav-library').click();
    await page.getByTestId('template-tab-online').click();
    await page.getByTestId('btn-use-template-01-8bit-bgm-generic').click();
    await page.getByTestId('mode-switch-pro').click();
    await openOutputDrawer(page);
    await page.getByTestId('compiled-preview-toggle').click();
    const compiledPrompt = page.getByTestId('musician-compiled-prompt');
    await expect(compiledPrompt).toContainText('Classic upbeat 8-bit chiptune', { timeout: 10_000 });
    await expect(compiledPrompt).not.toContainText('crisp NES square-wave pickup');
    await expect(compiledPrompt).not.toContainText('clean loop turnaround');
    await expect(page.getByTestId('timeline-arrangement-arc')).toBeHidden();

    // Editing a stage cue appends ONLY that edited cue to the compiled prompt
    await page.getByTestId('stage-header-0').click();
    await page.getByTestId('input-stage-cue').fill('soaring chiptune solo intro');
    await expect(page.getByTestId('timeline-arrangement-arc')).toContainText('soaring chiptune solo intro', {
      timeout: 10_000,
    });
    await openOutputDrawer(page);
    await expect(compiledPrompt).toContainText('soaring chiptune solo intro', { timeout: 10_000 });
    await expect(compiledPrompt).not.toContainText('clean loop turnaround');
  });
});

test('V7.5 Magi Dock Settings Subtabs: keyboard nav, per-tab dirty dots, contextual deep-links, logs & 3-theme contrast', async () => {
  await withApp('v75-settings-subtabs', async ({ page }) => {
    const tabs = ['engine', 'environment', 'addons', 'reverse', 'general', 'logs'];

    // Prepare a deterministic service.log so the Logs subtab auto-loads real log output
    const logInfo = await page.evaluate(() => window.aceStudio.call('setup.logs', { tail: 20 }));
    const logPath = logInfo?.path;
    expect(logPath).toBeTruthy();
    mkdirSync(path.dirname(logPath), { recursive: true });
    writeFileSync(logPath, '[2026-12-27 10:00:00] ACE Music service warmed up (fixture)\n', 'utf8');

    // 1. Open Settings -> verify all 6 subtabs exist & engine is active by default
    await page.getByTestId('nav-settings').click();
    await expect(page.getByTestId('settings-view')).toBeVisible();
    await expect(page.getByTestId('settings-tabs')).toBeVisible();
    for (const id of tabs) {
      await expect(page.getByTestId(`settings-tab-${id}`)).toBeVisible();
    }
    await expect(page.getByTestId('settings-tab-engine')).toHaveAttribute('aria-selected', 'true');
    await expect(page.getByTestId('settings-panel-engine')).toBeVisible();
    await expect(page.getByTestId('settings-panel-addons')).toBeHidden();

    // Verify link-ace-music lives in settings-panel-engine and NOT in player-dock
    await expect(page.getByTestId('player-dock').getByTestId('link-ace-music')).toHaveCount(0);
    const aceLink = page.getByTestId('settings-panel-engine').getByTestId('link-ace-music');
    await expect(aceLink).toBeVisible();
    await expect(aceLink).toHaveText('ACE Music');

    // 2. Keyboard navigation: ArrowRight / ArrowLeft / End / Home, wrap-around & roving tabIndex
    const expectRovingTabIndex = async activeId => {
      for (const id of tabs) {
        await expect(page.getByTestId(`settings-tab-${id}`)).toHaveAttribute(
          'tabindex',
          id === activeId ? '0' : '-1',
        );
      }
    };
    await expectRovingTabIndex('engine');

    await page.getByTestId('settings-tab-engine').focus();
    // Wrap-around: ArrowLeft on first tab ('engine') wraps to last tab ('logs')
    await page.keyboard.press('ArrowLeft');
    await expect(page.getByTestId('settings-tab-logs')).toBeFocused();
    await expect(page.getByTestId('settings-tab-logs')).toHaveAttribute('aria-selected', 'true');
    await expect(page.getByTestId('settings-panel-logs')).toBeVisible();
    await expectRovingTabIndex('logs');

    // Wrap-around: ArrowRight on last tab ('logs') wraps to first tab ('engine')
    await page.keyboard.press('ArrowRight');
    await expect(page.getByTestId('settings-tab-engine')).toBeFocused();
    await expect(page.getByTestId('settings-tab-engine')).toHaveAttribute('aria-selected', 'true');
    await expect(page.getByTestId('settings-panel-engine')).toBeVisible();
    await expectRovingTabIndex('engine');

    await page.keyboard.press('ArrowRight');
    await expect(page.getByTestId('settings-tab-environment')).toBeFocused();
    await expect(page.getByTestId('settings-panel-environment')).toBeVisible();

    await page.keyboard.press('ArrowRight');
    await expect(page.getByTestId('settings-tab-addons')).toBeFocused();
    await expect(page.getByTestId('settings-tab-addons')).toHaveAttribute('aria-selected', 'true');
    await expect(page.getByTestId('settings-panel-addons')).toBeVisible();
    await expect(page.getByTestId('settings-panel-engine')).toBeHidden();
    await expectRovingTabIndex('addons');

    await page.keyboard.press('ArrowRight');
    await expect(page.getByTestId('settings-tab-reverse')).toBeFocused();
    await expect(page.getByTestId('settings-panel-reverse')).toBeVisible();

    await page.keyboard.press('End');
    await expect(page.getByTestId('settings-tab-logs')).toBeFocused();
    await expect(page.getByTestId('settings-panel-logs')).toBeVisible();

    await page.keyboard.press('ArrowLeft');
    await expect(page.getByTestId('settings-tab-general')).toBeFocused();
    await expect(page.getByTestId('settings-panel-general')).toBeVisible();

    await page.keyboard.press('Home');
    await expect(page.getByTestId('settings-tab-engine')).toBeFocused();
    await expect(page.getByTestId('settings-panel-engine')).toBeVisible();

    // 3. Per-tab dirty dot: Engine (models_dir) -> survives tab switch to General -> clears on save
    const modelsDirInput = page.locator('#settings-models-dir');
    const originalModelsDir = await modelsDirInput.inputValue();
    const editedModelsDir = `${originalModelsDir || '/tmp/models'}-v75-test`;
    await expect(page.getByTestId('settings-tab-dot-engine')).toBeHidden();
    await modelsDirInput.fill(editedModelsDir);
    await expect(page.getByTestId('settings-tab-dot-engine')).toBeVisible();

    // Switch to general -> dot stays visible and unsaved edit is preserved
    await page.getByTestId('settings-tab-general').click();
    await expect(page.getByTestId('settings-panel-general')).toBeVisible();
    await expect(page.getByTestId('settings-tab-dot-engine')).toBeVisible();

    // Switch back to engine -> edited value is intact; saving clears the dot
    await page.getByTestId('settings-tab-engine').click();
    await expect(modelsDirInput).toHaveValue(editedModelsDir);
    await page.getByTestId('btn-save-settings').click();
    await expect(page.getByTestId('banner-notice')).toBeVisible({ timeout: 10_000 });
    await expect(page.getByTestId('settings-tab-dot-engine')).toBeHidden();

    // Unsaved edit on engine survives btn-check-sheetsage2 on addons + simultaneous dirty dots clear together on save
    const surviveModelsDir = `${originalModelsDir || '/tmp/models'}-survives-check`;
    await modelsDirInput.fill(surviveModelsDir);
    await expect(page.getByTestId('settings-tab-dot-engine')).toBeVisible();

    await page.getByTestId('settings-tab-addons').click();
    await page.getByTestId('input-sheetsage2-dir').fill('/tmp/sheetsage2-checked-v75');
    await page.getByTestId('btn-check-sheetsage2').click();
    await expect(page.getByTestId('sheetsage2-status-badge')).toBeVisible({ timeout: 10_000 });
    // Wait for backend state.settings sync from cover.status to settle sheetsage2_dir
    await expect(page.getByTestId('settings-tab-dot-addons')).toBeHidden({ timeout: 10_000 });
    // Unsaved engine edit and dirty dot must survive backend sheetsage2_dir sync
    await expect(page.getByTestId('settings-tab-dot-engine')).toBeVisible();
    await page.getByTestId('settings-tab-engine').click();
    await expect(modelsDirInput).toHaveValue(surviveModelsDir);

    // Edit addons too so both engine and addons show dirty dots simultaneously, then save clears both
    await page.getByTestId('settings-tab-addons').click();
    await page.getByTestId('input-sheetsage2-dir').fill('/tmp/sheetsage2-v75');
    await expect(page.getByTestId('settings-tab-dot-engine')).toBeVisible();
    await expect(page.getByTestId('settings-tab-dot-addons')).toBeVisible();
    await page.getByTestId('btn-save-addons').click();
    await expect(page.getByTestId('settings-tab-dot-engine')).toBeHidden({ timeout: 10_000 });
    await expect(page.getByTestId('settings-tab-dot-addons')).toBeHidden({ timeout: 10_000 });

    // Restore original models_dir so fixture state stays clean
    await page.getByTestId('settings-tab-engine').click();
    await modelsDirInput.fill(originalModelsDir);
    await page.getByTestId('btn-save-settings').click();
    await expect(page.getByTestId('settings-tab-dot-engine')).toBeHidden();

    // Per-tab dirty dot: Reverse toggle + API key set -> rotate -> clear
    await page.getByTestId('settings-tab-reverse').click();
    await expect(page.getByTestId('settings-tab-dot-reverse')).toBeHidden();
    await page.getByTestId('toggle-reverse-engine-local-cli').click();
    await expect(page.getByTestId('settings-tab-dot-reverse')).toBeVisible();
    await page.getByTestId('btn-save-reverse').click();
    await expect(page.getByTestId('settings-tab-dot-reverse')).toBeHidden();

    // Enable openai-compatible API panel, verify whitespace-only key is not dirty, then set -> rotate -> clear API key
    await page.getByTestId('toggle-reverse-engine-openai-compatible').click();
    await expect(page.getByTestId('settings-api-panel')).toBeVisible();
    await page.getByTestId('btn-save-reverse').click();
    await expect(page.getByTestId('settings-tab-dot-reverse')).toBeHidden();

    const apiKeyInput = page.getByTestId('input-reverse-api-key');
    await apiKeyInput.fill('   ');
    await expect(page.getByTestId('settings-tab-dot-reverse')).toBeHidden();

    await apiKeyInput.fill('sk-v75-initial-secret');
    await expect(page.getByTestId('settings-tab-dot-reverse')).toBeVisible();
    await page.getByTestId('btn-save-reverse').click();
    await expect(page.getByTestId('settings-tab-dot-reverse')).toBeHidden({ timeout: 10_000 });
    await expect(apiKeyInput).toHaveValue('');
    await expect(page.getByTestId('btn-clear-reverse-api-key')).toBeVisible();

    // Rotate key when style_reverse_api_key_set is already true -> clears both dirty dot and plaintext input
    await apiKeyInput.fill('sk-v75-rotated-secret');
    await expect(page.getByTestId('settings-tab-dot-reverse')).toBeVisible();
    await page.getByTestId('btn-save-reverse').click();
    await expect(page.getByTestId('settings-tab-dot-reverse')).toBeHidden({ timeout: 10_000 });
    await expect(apiKeyInput).toHaveValue('');
    await expect(page.getByTestId('btn-clear-reverse-api-key')).toBeVisible();

    // Clear saved API key
    await page.getByTestId('btn-clear-reverse-api-key').click();
    await expect(page.getByTestId('btn-clear-reverse-api-key')).toBeHidden({ timeout: 10_000 });
    await expect(apiKeyInput).toHaveValue('');
    await expect(page.getByTestId('settings-tab-dot-reverse')).toBeHidden();

    // 4. Logs subtab: auto-loads logs, auto-refreshes on tab revisit, manual refresh & copy button notice
    await page.getByTestId('settings-tab-logs').click();
    const logsOutput = page.getByTestId('settings-logs-output');
    await expect(logsOutput).toContainText('ACE Music service warmed up (fixture)', { timeout: 10_000 });

    writeFileSync(
      logPath,
      '[2026-12-27 10:00:00] ACE Music service warmed up (fixture)\n[2026-12-27 10:01:00] Health check OK\n',
      'utf8',
    );
    await page.getByTestId('btn-refresh-logs').click();
    await expect(logsOutput).toContainText('Health check OK', { timeout: 10_000 });

    // Switch away to General, append a fresh log line, return to Logs -> auto-refreshes without clicking refresh
    await page.getByTestId('settings-tab-general').click();
    writeFileSync(
      logPath,
      '[2026-12-27 10:00:00] ACE Music service warmed up (fixture)\n[2026-12-27 10:01:00] Health check OK\n[2026-12-27 10:02:00] Auto-refreshed on tab revisit\n',
      'utf8',
    );
    await page.getByTestId('settings-tab-logs').click();
    await expect(logsOutput).toContainText('Auto-refreshed on tab revisit', { timeout: 10_000 });

    await expect(page.getByTestId('btn-copy-logs')).toBeEnabled();
    await page.getByTestId('btn-copy-logs').click();
    await expect(page.getByTestId('banner-notice')).toContainText('已复制服务日志到剪贴板', {
      timeout: 10_000,
    });

    // Clicking StatusBar engine button while SettingsView is ALREADY mounted on 'logs' switches directly to 'engine'
    await expect(page.getByTestId('settings-tab-logs')).toHaveAttribute('aria-selected', 'true');
    await openStatusEngineSettings(page);
    await expect(page.getByTestId('settings-view')).toBeVisible();
    await expect(page.getByTestId('settings-tab-engine')).toHaveAttribute('aria-selected', 'true');
    await expect(page.getByTestId('settings-panel-engine')).toBeVisible();
    await expect(page.getByTestId('settings-panel-logs')).toBeHidden();

    // 5. Contextual UX deep-links + localStorage tab memory
    // Remember 'general' first, then deep-link from ReverseView -> lands on 'reverse'
    await page.getByTestId('settings-tab-general').click();
    await page.getByTestId('mode-switch-reverse').click();
    await expect(page.getByTestId('reverse-view')).toBeVisible();
    await page.locator('[data-testid^="btn-reverse-source-"]').first().click();
    await expect(page.getByTestId('btn-reverse-more')).toBeVisible({ timeout: 25_000 });
    await page.getByTestId('btn-reverse-more').click();
    await page.getByTestId('btn-reverse-open-settings').click();
    await expect(page.getByTestId('settings-view')).toBeVisible();
    await expect(page.getByTestId('settings-tab-reverse')).toHaveAttribute('aria-selected', 'true');
    await expect(page.getByTestId('settings-panel-reverse')).toBeVisible();

    // Deep-link from StatusBar engine status pill -> lands directly on 'engine'
    await page.getByTestId('nav-library').click();
    await expect(page.getByTestId('library-view')).toBeVisible();
    await openStatusEngineSettings(page);
    await expect(page.getByTestId('settings-view')).toBeVisible();
    await expect(page.getByTestId('settings-tab-engine')).toHaveAttribute('aria-selected', 'true');
    await expect(page.getByTestId('settings-panel-engine')).toBeVisible();

    // Direct nav-settings remembers the last chosen subtab via localStorage
    await page.getByTestId('settings-tab-addons').click();
    await expect(page.getByTestId('settings-tab-addons')).toHaveAttribute('aria-selected', 'true');
    await page.getByTestId('nav-library').click();
    await page.getByTestId('nav-settings').click();
    await expect(page.getByTestId('settings-tab-addons')).toHaveAttribute('aria-selected', 'true');
    await expect(page.getByTestId('settings-panel-addons')).toBeVisible();

    // 6. WCAG AA contrast (>= 4.5:1) on active & inactive settings tabs across Light, Dark, and SlassGear
    const measureContrast = async locator =>
      locator.evaluate(el => {
        const ctx = document.createElement('canvas').getContext('2d', { willReadFrequently: true });
        const parse = str => {
          ctx.clearRect(0, 0, 1, 1);
          ctx.fillStyle = str;
          ctx.fillRect(0, 0, 1, 1);
          const [r, g, b, a] = ctx.getImageData(0, 0, 1, 1).data;
          return [r, g, b, a / 255];
        };
        const comp = (f, b) => [
          Math.round(f[0] * f[3] + b[0] * (1 - f[3])),
          Math.round(f[1] * f[3] + b[1] * (1 - f[3])),
          Math.round(f[2] * f[3] + b[2] * (1 - f[3])),
        ];
        const layers = [];
        for (let cur = el; cur; cur = cur.parentElement) {
          const c = parse(getComputedStyle(cur).backgroundColor);
          if (c[3] > 0) layers.unshift(c);
          if (c[3] >= 0.999) break;
        }
        let rgb = [255, 255, 255];
        for (const l of layers) rgb = comp(l, rgb);
        return { fg: parse(getComputedStyle(el).color).slice(0, 3), bg: rgb };
      });

    for (const theme of ['light', 'dark', 'slassgear']) {
      await pickTheme(page, theme);
      await page.waitForTimeout(150);
      const activeSample = await measureContrast(page.getByTestId('settings-tab-addons'));
      const inactiveSample = await measureContrast(page.getByTestId('settings-tab-general'));
      const activeRatio = contrast(activeSample.fg, activeSample.bg);
      const inactiveRatio = contrast(inactiveSample.fg, inactiveSample.bg);
      expect(activeRatio, `${theme}:active settings tab contrast ${activeRatio.toFixed(2)}`).toBeGreaterThanOrEqual(4.5);
      expect(inactiveRatio, `${theme}:inactive settings tab contrast ${inactiveRatio.toFixed(2)}`).toBeGreaterThanOrEqual(4.5);
    }
  });
});

test('V8.0 Calm-UI Information Hierarchy: InfoPopover Esc/outside, QA 1-line summary + auto-expand, bottom-right toast, contextual Library/Works/Reverse, contextual Online Manual & 3-theme contrast', async () => {
  await withApp('v80-calm-ui', async ({ app, page }) => {
    await app().evaluate(({ ipcMain }) => {
      globalThis.v80ExternalUrls = [];
      ipcMain.removeHandler('ace:openExternal');
      ipcMain.handle('ace:openExternal', (_event, url) => {
        globalThis.v80ExternalUrls.push(url);
        return true;
      });
    });
    // 1. Topbar: nav-knowledge is quiet right-side icon button; idle PlayerDock stays visible (Decisions A1 & A2)
    await expect(page.getByTestId('nav-knowledge')).toBeVisible();
    await expect(page.getByTestId('player-dock')).toBeVisible();
    // V8.1/V8.8/V9.1: TakeControls dropdown + help popover sit beside btn-simple-generate; ABC defaults OFF inside Engine Params
    await expect(page.getByTestId('composer-takes-btn')).toContainText('×2');
    await expect(page.getByTestId('info-take-controls')).toBeVisible();
    const restoreV80Abc = await openQuickEngineParams(page);
    await expect(page.getByTestId('advanced-toggle-abc')).not.toBeChecked();
    await restoreV80Abc();

    // 2. Unified LibraryView: Twin Built-in / Online tabs + 8-category left rail + 8-mood filter bar + view toggles (All / Compare / V7.2)
    await page.getByTestId('nav-library').click();
    await expect(page.getByTestId('template-category-rail')).toBeVisible();
    await expect(page.getByTestId('mood-color-filter')).toBeVisible();
    await page.getByTestId('template-tab-online').click();
    await page.getByTestId('btn-view-v72').click();
    await expect(page.getByTestId('library-v72-grid')).toBeVisible();
    await page.getByTestId('btn-view-all').click();
    await page.getByTestId('template-cat-sfx-cinema-film').click();
    await expect(page.getByTestId('library-card-37-sfx-cinema-boom-braam')).toBeVisible();
    await page.getByTestId('template-cat-all').click();

    // Prompt & Model Plan unified disclosure + InfoPopover Esc/outside-click + 3-theme WCAG AA contrast
    await page.getByTestId('btn-view-v72').click();
    const headerInfo = page.getByTestId('library-header-info');
    for (const theme of ['light', 'dark', 'slassgear']) {
      await pickTheme(page, theme);
      await page.waitForTimeout(120);
      await headerInfo.click();
      await expect(page.getByTestId('library-header-info-content')).toBeVisible();
      const popSample = await page.getByTestId('library-header-info-content').evaluate(el => {
        const ctx = document.createElement('canvas').getContext('2d', { willReadFrequently: true });
        const parse = str => {
          ctx.clearRect(0, 0, 1, 1);
          ctx.fillStyle = str;
          ctx.fillRect(0, 0, 1, 1);
          const [r, g, b, a] = ctx.getImageData(0, 0, 1, 1).data;
          return [r, g, b, a / 255];
        };
        const comp = (f, b) => [
          Math.round(f[0] * f[3] + b[0] * (1 - f[3])),
          Math.round(f[1] * f[3] + b[1] * (1 - f[3])),
          Math.round(f[2] * f[3] + b[2] * (1 - f[3])),
        ];
        const layers = [];
        for (let cur = el; cur; cur = cur.parentElement) {
          const c = parse(getComputedStyle(cur).backgroundColor);
          if (c[3] > 0) layers.unshift(c);
          if (c[3] >= 0.999) break;
        }
        let rgb = [255, 255, 255];
        for (const l of layers) rgb = comp(l, rgb);
        return { fg: parse(getComputedStyle(el).color).slice(0, 3), bg: rgb };
      });
      const ratio = contrast(popSample.fg, popSample.bg);
      expect(ratio, `${theme}:InfoPopover contrast ${ratio.toFixed(2)}`).toBeGreaterThanOrEqual(4.5);
      await page.keyboard.press('Escape');
      await expect(page.getByTestId('library-header-info-content')).toBeHidden();
      await expect(headerInfo).toBeFocused();
    }
    // Outside-click cleanly dismisses InfoPopover
    await headerInfo.click();
    await expect(page.getByTestId('library-header-info-content')).toBeVisible();
    await page.getByTestId('library-view').click({ position: { x: 10, y: 10 } });
    await expect(page.getByTestId('library-header-info-content')).toBeHidden();
    await pickTheme(page, 'dark');

    // 3. ReverseView: compact empty stepper before loading audio
    await page.getByTestId('mode-switch-reverse').click();
    await expect(page.getByTestId('reverse-steps-overview')).toBeVisible();

    // 4. WorksView: contextual batch bar hidden at 0 selected, shown at >=1; bottom-right toast NEVER overlaps btn-encode-upload
    await page.getByTestId('mode-switch-simple').click();
    await selectTakeCount(page, 1);
    await page.getByTestId('simple-prompt-input').fill('V8.0 Calm UI 测试曲');
    await page.getByTestId('btn-simple-generate').click();
    await expect(page.getByTestId('track-card-0')).toBeVisible({ timeout: 25_000 });

    // Verify TrackTimelineView compact tray deduplication & QA 1-line collapsed summary when clean
    await page.getByTestId('btn-play-track-0').click();
    await page.getByTestId('btn-dock-timeline').click();
    const dockTray = page.getByTestId('dock-timeline-tray');
    await expect(dockTray).toBeVisible();
    await expect(dockTray.getByTestId('timeline-waveform-box')).toHaveCount(0);
    await expect(dockTray.getByTestId('timeline-btn-loop')).toBeVisible();
    await page.getByTestId('btn-dock-timeline').click();

    await page.getByTestId('nav-works').click();
    await expect(page.getByTestId('works-batch')).toBeHidden();
    await page.getByTestId('works-select-all').check();
    await expect(page.getByTestId('works-batch')).toBeVisible();
    await page.getByTestId('works-select-all').uncheck();
    await expect(page.getByTestId('works-batch')).toBeHidden();

    // Trigger a toast notice (copy logs / favorite) and verify zero bounding-box overlap with btn-encode-upload
    await page.getByTestId('btn-fav-track-0').click();
    const encodeBtnBox = await page.getByTestId('btn-encode-upload').boundingBox();
    // Copy something or trigger notice via Knowledge -> Works or Settings -> Engine save
    await page.getByTestId('nav-settings').click();
    await page.getByTestId('settings-tab-engine').click();
    await expect(page.getByTestId('settings-engine-maintenance-disclosure')).toBeVisible();
    await expect(page.getByTestId('link-ace-music')).toBeVisible();
    await page.getByTestId('btn-save-settings').click();
    await page.getByTestId('nav-works').click();
    const toast = page.getByTestId('banner-notice');
    if (await toast.isVisible()) {
      const toastBox = await toast.boundingBox();
      expect(encodeBtnBox && toastBox).toBeTruthy();
      const overlaps =
        toastBox.x < encodeBtnBox.x + encodeBtnBox.width &&
        toastBox.x + toastBox.width > encodeBtnBox.x &&
        toastBox.y < encodeBtnBox.y + encodeBtnBox.height &&
        toastBox.y + toastBox.height > encodeBtnBox.y;
      expect(overlaps, 'bottom-right toast must not overlap WorksView btn-encode-upload').toBe(false);
    }

    // 5. V9.2 Online Manual link: in-app KnowledgeView removed; nav-knowledge opens context-aware bilingual manual URLs externally
    await expect(page.getByTestId('knowledge-view')).toHaveCount(0);
    await expect(page.getByTestId('nav-knowledge')).not.toHaveAttribute('aria-current', 'page');

    // Quick Create (zh-CN) -> #quick
    await page.getByTestId('mode-switch-simple').click();
    await expect(page.getByTestId('simple-studio-view')).toBeVisible();
    await page.getByTestId('nav-knowledge').click();
    await expect(page.getByTestId('knowledge-view')).toHaveCount(0);
    await expect(page.getByTestId('nav-knowledge')).not.toHaveAttribute('aria-current', 'page');

    // Musician Mode (zh-CN) -> #musician
    await page.getByTestId('mode-switch-pro').click();
    await expect(page.getByTestId('studio-view')).toBeVisible();
    await page.getByTestId('nav-knowledge').click();

    // Reverse Audio (zh-CN) -> #reverse
    await page.getByTestId('mode-switch-reverse').click();
    await expect(page.getByTestId('reverse-view')).toBeVisible();
    await page.getByTestId('nav-knowledge').click();

    // Settings (zh-CN) -> top of manual (no hash)
    await page.getByTestId('nav-settings').click();
    await page.getByTestId('nav-knowledge').click();

    // Switch to English -> Works & Library -> /en/.../#library-works
    await page.getByTestId('btn-toggle-locale').click();
    await page.getByTestId('nav-works').click();
    await page.getByTestId('nav-knowledge').click();
    await page.getByTestId('nav-library').click();
    await page.getByTestId('nav-knowledge').click();
    await expect(page.getByTestId('knowledge-view')).toHaveCount(0);

    expect(await app().evaluate(() => globalThis.v80ExternalUrls)).toEqual([
      'https://slassgear.com/tools/tape-deck/manual/#quick',
      'https://slassgear.com/tools/tape-deck/manual/#musician',
      'https://slassgear.com/tools/tape-deck/manual/#reverse',
      'https://slassgear.com/tools/tape-deck/manual/',
      'https://slassgear.com/en/tools/tape-deck/manual/#library-works',
      'https://slassgear.com/en/tools/tape-deck/manual/#library-works',
    ]);
  });
});

test('V8.1 Musician DAW IA, Tactile DnD, Quick-Add & Unified TemplateBrowserModal', async () => {
  await withApp('v81-musician-daw-ia', async ({ page }) => {
    const measureContrast = async locator =>
      locator.evaluate(el => {
        const ctx = document.createElement('canvas').getContext('2d', { willReadFrequently: true });
        const parse = str => {
          ctx.clearRect(0, 0, 1, 1);
          ctx.fillStyle = str;
          ctx.fillRect(0, 0, 1, 1);
          const [r, g, b, a] = ctx.getImageData(0, 0, 1, 1).data;
          return [r, g, b, a / 255];
        };
        const comp = (f, b) => [
          Math.round(f[0] * f[3] + b[0] * (1 - f[3])),
          Math.round(f[1] * f[3] + b[1] * (1 - f[3])),
          Math.round(f[2] * f[3] + b[2] * (1 - f[3])),
        ];
        const layers = [];
        for (let cur = el; cur; cur = cur.parentElement) {
          const c = parse(getComputedStyle(cur).backgroundColor);
          if (c[3] > 0) layers.unshift(c);
          if (c[3] >= 0.999) break;
        }
        let rgb = [255, 255, 255];
        for (const l of layers) rgb = comp(l, rgb);
        return { fg: parse(getComputedStyle(el).color).slice(0, 3), bg: rgb };
      });

    // 1. Quick Create: ComposerBox inline Preset popover (6 curated picks) + unified TemplateBrowserModal + TakeControls '?' popover + ABC default-OFF in Engine Params
    await page.getByTestId('composer-preset-btn').click();
    await expect(page.getByTestId('composer-preset-popover').locator('[data-testid^="simple-vibe-"]')).toHaveCount(6);
    await expect(page.getByTestId('simple-toggle-abc')).toHaveCount(0);

    await page.getByTestId('btn-quick-browse-templates').click();
    await expect(page.getByTestId('template-browser-modal')).toBeVisible();
    await page.getByTestId('template-modal-search').fill('boss');
    await page.getByTestId('simple-vibe-03-8bit-boss-battle').click();
    await expect(page.getByTestId('template-browser-modal')).toBeHidden();
    await expect(page.getByTestId('quick-style-summary')).toContainText('154 BPM');

    // TakeControls '?' InfoPopover opens & closes via Escape
    const takeHelp = page.getByTestId('info-take-controls');
    await takeHelp.click();
    await expect(page.getByTestId('info-take-controls-content')).toBeVisible();
    await page.keyboard.press('Escape');
    await expect(page.getByTestId('info-take-controls-content')).toBeHidden();

    // ABC score defaults OFF inside btn-quick-more -> quick-engine-params-toggle; checking adds drawer.abcOnTag ("写谱") + red '*' markers
    await page.getByTestId('btn-quick-more').click();
    const quickParamsToggle = page.getByTestId('quick-engine-params-toggle');
    await quickParamsToggle.click();
    await expect(page.getByTestId('advanced-toggle-abc')).not.toBeChecked();
    await page.getByTestId('advanced-toggle-abc').check();
    await expect(quickParamsToggle).toContainText('写谱');
    await expect(page.getByTestId('composer-more-modified')).toBeVisible();
    await expect(page.getByTestId('modified-mark-engine-params')).toBeVisible();
    await expect(page.getByTestId('status-modified-indicator')).toContainText('1');
    await page.getByTestId('advanced-toggle-abc').uncheck();
    await expect(quickParamsToggle).not.toContainText('写谱');
    await expect(page.getByTestId('composer-more-modified')).toBeHidden();
    await page.getByTestId('btn-quick-more').click();

    // Clear style so Musician Mode enters cleanly on an empty canvas
    await page.getByTestId('btn-simple-clear-style').click();

    // 2. Musician Mode desktop first-glance (V9.1): BOTH left ModuleLibrary AND right Inspector (Takes) OPEN by default; stage-row & active-stage-panel visible immediately
    await page.getByTestId('mode-switch-pro').click();
    await expect(page.getByTestId('studio-view')).toBeVisible();
    const dock = page.getByTestId('module-dock');
    await expect(dock).toBeVisible();
    await expect(dock.locator('[role="tab"]')).toHaveCount(3);
    await expect(page.getByTestId('dock-tab-sound')).toHaveAttribute('aria-selected', 'true');
    await expect(page.getByTestId('dock-tab-color')).toBeVisible();
    await expect(page.getByTestId('dock-tab-form')).toBeVisible();
    await expect(page.getByTestId('inspector')).toBeVisible();
    await expect(page.getByTestId('drawer-tab-takes')).toHaveAttribute('aria-selected', 'true');
    await expect(page.getByTestId('btn-reveal-stages')).toHaveCount(0);
    await expect(page.getByTestId('stage-row')).toBeVisible();
    await expect(page.getByTestId('active-stage-panel')).toBeVisible();
    await expect(page.getByTestId('timeline-mode-banner')).toBeVisible();

    // 3. Shared ComposerBox (input-prompt + inline BPM/Duration pills) remains visible and editable even while a stage is selected
    const promptInput = page.getByTestId('input-prompt');
    await promptInput.fill('深夜电台 Lo-Fi 节拍');
    await expect(promptInput).toHaveValue('深夜电台 Lo-Fi 节拍');
    await page.getByTestId('btn-pro-surprise').click();
    await expect(promptInput).not.toHaveValue('深夜电台 Lo-Fi 节拍');
    await expect(promptInput).not.toHaveValue('');

    const composerBox = page.getByTestId('composer-box');
    await expect(composerBox).toBeVisible();
    await setComposerBpm(page, '118');
    await expect(page.getByTestId('composer-bpm-btn')).toContainText('118');
    await setComposerDuration(page, 'btn-dur-90', 'keep-if-shown');
    await expect(page.getByTestId('composer-duration-btn')).toContainText('90s');

    await page.getByTestId('stage-header-0').click();
    await expect(page.getByTestId('inspector')).toBeVisible();
    await expect(page.getByTestId('drawer-tab-properties')).toHaveAttribute('aria-selected', 'true');
    await expect(promptInput).toBeVisible();
    await expect(composerBox).toBeVisible();
    await promptInput.fill('选中小节时仍可直接编辑整曲描述');
    await expect(promptInput).toHaveValue('选中小节时仍可直接编辑整曲描述');
    await setComposerBpm(page, '124');
    await expect(page.getByTestId('composer-bpm-btn')).toContainText('124');

    // 4. Tactile DnD & Progressive Disclosure in ModuleLibrary
    await expect(page.getByTestId('dock-family-select')).toBeVisible();
    const bassToggle = page.getByTestId('dock-sound-toggle-bass');
    await expect(bassToggle).toHaveAttribute('aria-expanded', 'false');
    await page.getByTestId('dock-search').fill('bass');
    await expect(bassToggle).toHaveAttribute('aria-expanded', 'true');
    await page.getByTestId('dock-search').fill('');

    // Click-only macros & blueprints are clearly separated from draggable items
    await page.getByTestId('dock-tab-color').click();
    const macrosSection = page.getByTestId('dock-macros-section');
    await expect(macrosSection).toBeVisible();
    await expect(macrosSection.locator('button[draggable="true"]')).toHaveCount(0);
    await expect(page.getByTestId('dock-color-toggle-modes')).toHaveAttribute('aria-expanded', 'false');
    await page.getByTestId('dock-color-toggle-modes').click();
    await expect(page.locator('[data-testid^="dock-mode-"][draggable="true"]').first()).toBeVisible();

    await page.getByTestId('dock-tab-form').click();
    const blueprintsSection = page.getByTestId('dock-blueprints-section');
    await expect(blueprintsSection).toBeVisible();
    await expect(blueprintsSection.locator('button[draggable="true"]')).toHaveCount(0);
    await expect(page.getByTestId('dock-section-intro')).toHaveAttribute('draggable', 'true');
    await page.getByTestId('dock-tab-sound').click();

    // 5. In-slot '+' SlotQuickAddPopover on global-drop-zone & stage-drop-zone-0 (Enter adds, Escape closes & restores focus)
    const globalBlocks = page.getByTestId('global-drop-zone').locator('[data-block]');
    const globalBefore = await globalBlocks.count();
    const globalQuickAddBtn = page.getByTestId('btn-quick-add-global');
    await globalQuickAddBtn.click();
    await expect(page.getByTestId('btn-quick-add-global-popover')).toBeVisible();
    const quickAddSearch = page.getByTestId('slot-quick-add-search');
    await expect(quickAddSearch).toBeFocused();
    await quickAddSearch.fill('piano');
    await quickAddSearch.press('Enter');
    await expect(globalBlocks).toHaveCount(globalBefore + 1);
    await page.keyboard.press('Escape');
    await expect(page.getByTestId('btn-quick-add-global-popover')).toBeHidden();
    await expect(globalQuickAddBtn).toBeFocused();

    await page.getByTestId('stage-header-0').click();
    const stage0Blocks = page.getByTestId('active-stage-panel').locator('[data-block]');
    const stage0Before = await stage0Blocks.count();
    const stage0QuickAddBtn = page.getByTestId('btn-quick-add-active-stage');
    await stage0QuickAddBtn.click();
    await expect(page.getByTestId('btn-quick-add-active-stage-popover')).toBeVisible();
    await expect(page.getByTestId('slot-quick-add-search')).toBeFocused();
    await page.getByTestId('slot-quick-add-search').fill('flute');
    await page.getByTestId('slot-quick-add-search').press('Enter');
    await expect(stage0Blocks).toHaveCount(stage0Before + 1);
    await page.keyboard.press('Escape');
    await expect(page.getByTestId('btn-quick-add-active-stage-popover')).toBeHidden();
    await expect(stage0QuickAddBtn).toBeFocused();

    // 6. Unified TemplateBrowserModal in Musician Mode: both Replace (btn-load-preset-*) and + Mix (btn-mashup-preset-*) auto-close
    await openTemplateBrowser(page, 'musician');
    await page.getByTestId('template-modal-search').fill('lofi');
    await expect(page.getByTestId('btn-load-preset-08-lofi-tokyo-rain')).toBeVisible();
    await expect(page.getByTestId('btn-mashup-preset-08-lofi-tokyo-rain')).toBeVisible();
    await page.getByTestId('btn-mashup-preset-08-lofi-tokyo-rain').click();
    await expect(page.getByTestId('template-browser-modal')).toBeHidden();
    await expect(page.getByTestId('banner-notice')).toBeVisible();

    await loadMusicianPreset(page, '03-8bit-boss-battle');
    await expect(page.getByTestId('composer-bpm-btn')).toContainText('154');

    // 7. Method ② (strategy-tab-transfer) folds stage-row inside toggle-transfer-stage-tuning (collapsed by default, expands on click)
    await page.getByTestId('strategy-tab-transfer').click();
    const transferTuningToggle = page.getByTestId('toggle-transfer-stage-tuning');
    await expect(transferTuningToggle).toBeVisible();
    await expect(transferTuningToggle).toHaveAttribute('aria-expanded', 'false');
    await expect(page.getByTestId('stage-row')).toBeHidden();
    await transferTuningToggle.click();
    await expect(transferTuningToggle).toHaveAttribute('aria-expanded', 'true');
    await expect(page.getByTestId('stage-row')).toBeVisible();
    await page.getByTestId('strategy-tab-organic').click();

    // 8. Right 3-Tab On-Demand Drawer: Output tab via btn-open-output-drawer, Generate auto-switches to Takes, close via btn-close-inspector
    if (await page.getByTestId('inspector').isVisible()) {
      await page.getByTestId('btn-close-inspector').click();
    }
    await expect(page.getByTestId('inspector')).toBeHidden();
    await page.getByTestId('btn-open-output-drawer').click();
    await expect(page.getByTestId('inspector')).toBeVisible();
    await expect(page.getByTestId('drawer-tab-output')).toHaveAttribute('aria-selected', 'true');
    await expect(page.getByTestId('input-track-title')).toBeVisible();
    await expect(page.getByTestId('quality-tier-selector')).toBeVisible();
    await expect(page.getByTestId('select-advanced-format')).toBeVisible();

    await selectTakeCount(page, 1);
    await page.getByTestId('btn-generate').click();
    await expect(page.getByTestId('drawer-tab-takes')).toHaveAttribute('aria-selected', 'true');
    await expect(page.getByTestId('track-card-0')).toBeVisible({ timeout: 25_000 });
    await page.getByTestId('btn-close-inspector').click();
    await expect(page.getByTestId('inspector')).toBeHidden();

    // 9. 3-Theme WCAG AA Contrast >= 4.5:1 across light, dark, slassgear on ComposerBox inline pills, SlotQuickAddPopover & template-browser-modal
    for (const theme of ['light', 'dark', 'slassgear']) {
      await pickTheme(page, theme);
      await page.waitForTimeout(150);

      // ComposerBox inline control pills
      for (const [label, loc] of [
        ['composer:preset-btn', page.getByTestId('composer-preset-btn')],
        ['composer:duration-btn', page.getByTestId('composer-duration-btn')],
        ['composer:bpm-btn', page.getByTestId('composer-bpm-btn')],
      ]) {
        const sample = await measureContrast(loc);
        const ratio = contrast(sample.fg, sample.bg);
        expect(ratio, `${theme}:${label} contrast ${ratio.toFixed(2)}`).toBeGreaterThanOrEqual(4.5);
      }

      // SlotQuickAddPopover
      await page.getByTestId('btn-quick-add-global').click();
      await expect(page.getByTestId('btn-quick-add-global-popover')).toBeVisible();
      for (const [label, loc] of [
        ['quick-add:search', page.getByTestId('slot-quick-add-search')],
        ['quick-add:first-item', page.getByTestId('btn-quick-add-global-popover').locator('[data-testid^="quick-add-item-"]').first()],
      ]) {
        const sample = await measureContrast(loc);
        const ratio = contrast(sample.fg, sample.bg);
        expect(ratio, `${theme}:${label} contrast ${ratio.toFixed(2)}`).toBeGreaterThanOrEqual(4.5);
      }
      await page.keyboard.press('Escape');
      await expect(page.getByTestId('btn-quick-add-global-popover')).toBeHidden();

      // TemplateBrowserModal
      await openTemplateBrowser(page, 'musician');
      for (const [label, loc] of [
        ['template-modal:title', page.getByTestId('template-browser-modal').locator('h2')],
        ['template-modal:source-presets', page.getByTestId('template-source-presets')],
        ['template-modal:first-replace-btn', page.getByTestId('template-modal-grid').locator('[data-testid^="btn-load-preset-"]').first()],
      ]) {
        const sample = await measureContrast(loc);
        const ratio = contrast(sample.fg, sample.bg);
        expect(ratio, `${theme}:${label} contrast ${ratio.toFixed(2)}`).toBeGreaterThanOrEqual(4.5);
      }
      await page.keyboard.press('Escape');
      await expect(page.getByTestId('template-browser-modal')).toBeHidden();
    }
  });
});

test('V8.2 Unified Template & Showcase Library, 8 Categories (Game BGM), Mood Filter, Collapsed Left Dock, Top-Right Settings & Audition Download', async () => {
  await withApp('v82-unified-ux', async ({ app, page, root }) => {
    const exportPath = path.join(root, 'downloaded-preview.mp3');
    await app().evaluate(({ ipcMain }, dest) => {
      const orig = ipcMain._invokeHandlers.get('ace:choose');
      ipcMain.removeHandler('ace:choose');
      ipcMain.handle('ace:choose', async (event, kind, opts) => {
        if (kind === 'saveAudio') return dest;
        return orig ? orig(event, kind, opts) : null;
      });
    }, exportPath);

    // 1. Topbar: nav-settings moved out of center nav into right utility cluster beside nav-knowledge
    const navLibraryBox = await page.getByTestId('nav-library').boundingBox();
    const navKnowledgeBox = await page.getByTestId('nav-knowledge').boundingBox();
    const navSettingsBox = await page.getByTestId('nav-settings').boundingBox();
    expect(navLibraryBox && navKnowledgeBox && navSettingsBox).toBeTruthy();
    expect(navSettingsBox.x).toBeGreaterThan(navLibraryBox.x + navLibraryBox.width + 40);
    expect(Math.abs(navSettingsBox.x - (navKnowledgeBox.x + navKnowledgeBox.width))).toBeLessThan(30);

    // 2. Musician Mode: left dock starts OPEN on desktop; ALL 7 sound disclosures & ALL 5 color disclosures start collapsed
    await page.getByTestId('mode-switch-pro').click();
    await expect(page.getByTestId('studio-view')).toBeVisible();
    await expect(page.getByTestId('module-dock')).toBeVisible();
    for (const id of ['ensembles', 'lead', 'harmony', 'bass', 'rhythm', 'texture', 'mixing']) {
      await expect(page.getByTestId(`dock-sound-toggle-${id}`)).toHaveAttribute('aria-expanded', 'false');
    }
    await page.getByTestId('dock-tab-color').click();
    for (const id of ['modes', 'emotions', 'arcs', 'atmospheres', 'motifs']) {
      await expect(page.getByTestId(`dock-color-toggle-${id}`)).toHaveAttribute('aria-expanded', 'false');
    }
    await page.getByTestId('btn-toggle-dock').click();
    await expect(page.getByTestId('module-dock')).toBeHidden();

    // 3. Musician Mode preset quick-picks live inside ComposerBox's inline preset popover (6 curated vibes + play buttons)
    await page.getByTestId('composer-preset-btn').click();
    const presetPopover = page.getByTestId('composer-preset-popover');
    await expect(presetPopover).toBeVisible();
    await expect(presetPopover.locator('[data-testid^="musician-vibe-"]')).toHaveCount(6);
    await expect(presetPopover.locator('[data-testid^="btn-play-style-"]')).toHaveCount(6);

    // 4. Unified Template Browser Modal: 8 categories (Guofeng/World #1, Pop/Funk/CityPop #2, Symphony #3, Retro/8-bit #4) + 8 Mood Colors cross-filtering + 100% audition & download
    await page.getByTestId('btn-open-template-browser').click();
    await expect(page.getByTestId('template-browser-modal')).toBeVisible();
    const catButtons = page.getByTestId('template-category-rail').locator('[data-testid^="template-cat-"]');
    // 1 "all" + 8 categories = 9 buttons
    await expect(catButtons).toHaveCount(9);
    await expect(catButtons.nth(1)).toHaveAttribute('data-testid', 'template-cat-world-electronic-ambient');
    await expect(catButtons.nth(2)).toHaveAttribute('data-testid', 'template-cat-pop-rock-vocal');
    await expect(catButtons.nth(3)).toHaveAttribute('data-testid', 'template-cat-orchestral-cinema');
    await expect(catButtons.nth(4)).toHaveAttribute('data-testid', 'template-cat-game-retro');

    await page.getByTestId('template-cat-game-bgm').click();
    await expect(page.getByTestId('musician-preset-57-guofeng-changan-loop')).toBeVisible();
    await expect(page.getByTestId('musician-preset-55-guofeng-battle-epic')).toBeVisible();
    const bossLoopPill = page.getByTestId('preset-variant-pill-55-guofeng-battle-epic-boss-loop');
    await expect(bossLoopPill).toBeVisible();
    await bossLoopPill.click();
    await expect(bossLoopPill).toHaveAttribute('aria-pressed', 'true');
    // Verify CloudDownload + size badge on online-only preset (Scheme A: 0 MB bundled preset audio)
    await expect(page.getByTestId('preset-cloud-badge-06-cozy-pixel-farm')).toBeVisible();
    // Cross-filter with Mood Color: heroic-battle keeps 55-guofeng-battle-epic (with boss-loop active), filters out cozy farm
    await page.getByTestId('mood-filter-heroic-battle').click();
    await expect(page.getByTestId('musician-preset-55-guofeng-battle-epic')).toBeVisible();
    await expect(bossLoopPill).toHaveAttribute('aria-pressed', 'true');
    await expect(page.getByTestId('musician-preset-06-cozy-pixel-farm')).toHaveCount(0);

    // Audition preset variant inside modal, copy preset prompt & download via preset card download button
    await expect(page.getByTestId('btn-copy-preset-prompt-55-guofeng-battle-epic')).toBeVisible();
    await page.getByTestId('btn-copy-preset-prompt-55-guofeng-battle-epic').click();
    await expect(page.getByTestId('btn-copy-preset-prompt-55-guofeng-battle-epic')).toContainText(/已复制|Copied/i);
    await page.getByTestId('btn-play-style-55-guofeng-battle-epic').click();
    await expect(page.getByTestId('player-title')).toContainText(/魔尊|Boss/i);
    await expect(page.getByTestId('btn-dock-download')).toBeEnabled();
    await page.getByTestId('btn-download-preset-55-guofeng-battle-epic').click();
    await expect(page.getByTestId('banner-notice')).toContainText(/exported|已导出/i, { timeout: 10_000 });
    expect(existsSync(exportPath)).toBeTruthy();

    // Load preset into Musician Mode and verify whole-song block prompt copy + single-block prompt copy
    await page.getByTestId('btn-load-preset-55-guofeng-battle-epic').click();
    await expect(page.getByTestId('template-browser-modal')).toBeHidden();
    await expect(page.getByTestId('btn-copy-blocks-prompt')).toBeVisible();
    await page.getByTestId('btn-copy-blocks-prompt').click();
    await expect(page.getByTestId('banner-notice')).toContainText(/积木提示词|Copied block/i, { timeout: 5_000 });
    await page.getByTestId('global-drop-zone').locator('[data-block]').first().click();
    await expect(page.getByTestId('btn-copy-block-prompt')).toBeVisible();
    await page.getByTestId('btn-copy-block-prompt').click();
    await expect(page.getByTestId('btn-copy-block-prompt')).toContainText(/已复制|Copied/i);
    await page.getByTestId('btn-close-inspector').click();

    // 5. Full-page LibraryView uses the exact same unified browser (Twin Built-in / Online tabs + categories + moods + 100% audition)
    await page.getByTestId('nav-library').click();
    await expect(page.getByTestId('library-view')).toBeVisible();
    await expect(page.getByTestId('template-tab-builtin')).toHaveAttribute('aria-selected', 'true');
    await expect(page.getByTestId('template-cat-game-bgm')).toBeVisible();
    await expect(page.getByTestId('mood-filter-poetic-eastern')).toBeVisible();
    // Switch to Online tab & compare view: clicking Game BGM renders game-bgm showcases (not empty!)
    await page.getByTestId('template-tab-online').click();
    await page.getByTestId('btn-view-compare').click();
    await page.getByTestId('template-cat-game-bgm').click();
    await expect(page.getByTestId('library-card-57-guofeng-changan-loop')).toBeVisible();
    // P0-3 regression: global search bypasses hidden category filter
    await page.getByTestId('template-modal-search').fill('jazz');
    await expect(page.getByTestId('library-card-05-cafe-jazz-generic')).toBeVisible();
    await page.getByTestId('template-modal-search').fill('');
    await page.getByTestId('template-cat-all').click();
    await page.getByTestId('btn-view-all').click();
    // Verify previously missing showcase templates now have playable audition + download buttons
    await expect(page.getByTestId('btn-play-lib-tpl-vocal-synthpop-en')).toBeVisible();
    await expect(page.getByTestId('btn-download-lib-tpl-vocal-synthpop-en')).toBeVisible();
    await expect(page.getByTestId('btn-play-lib-tpl-deep-house-groove')).toBeVisible();
  });
});

test('V8.3 Game OST Presets (64–79), 3/4 Soulsborne Vocal & KAGE Locked 8-Bit', async () => {
  await withApp('v83-game-ost-presets', async ({ page }) => {
    await page.getByTestId('mode-switch-pro').click();
    await expect(page.getByTestId('studio-view')).toBeVisible();

    // 1. Unified Template Browser Modal shows V8.3 Game OST presets under game-bgm & game-retro with cloud badges + play buttons
    await openTemplateBrowser(page, 'musician');
    const modal = page.getByTestId('template-browser-modal');
    await expect(modal).toBeVisible();

    await modal.getByTestId('template-cat-game-bgm').click();
    for (const id of [
      '64-jrpg-royal-road-overworld',
      '73-witcher-slavic-white-voice',
      '76-soulsborne-latin-choir-boss',
    ]) {
      await expect(modal.getByTestId(`musician-preset-${id}`)).toBeVisible();
      await expect(modal.getByTestId(`preset-cloud-badge-${id}`)).toBeVisible();
      await expect(modal.getByTestId(`btn-play-style-${id}`)).toBeVisible();
    }

    await modal.getByTestId('template-cat-game-retro').click();
    await expect(modal.getByTestId('musician-preset-70-kage-cyber-ninja-8bit')).toBeVisible();
    await expect(modal.getByTestId('preset-cloud-badge-70-kage-cyber-ninja-8bit')).toBeVisible();
    await expect(modal.getByTestId('btn-play-style-70-kage-cyber-ninja-8bit')).toBeVisible();

    // 2. Load 64-jrpg-royal-road-overworld: stays instrumental with 112 BPM & 4/4 meter
    await modal.getByTestId('template-cat-game-bgm').click();
    await modal.getByTestId('btn-load-preset-64-jrpg-royal-road-overworld').click();
    await expect(modal).toBeHidden();
    await expectCreationMode(page, 'instrumental');
    await expect(page.getByTestId('daw-vocal-strip')).toBeHidden();
    await expect(page.getByTestId('input-lyrics')).toBeHidden();
    await expect(page.getByTestId('composer-bpm-btn')).toContainText('112');
    await expect(page.getByTestId('composer-key-btn')).toContainText('4/4');

    // 3. Load 76-soulsborne-latin-choir-boss: switches to vocal mode with Latin lyrics ("Di-es i-rae"), 126 BPM & 3/4 time signature
    await loadMusicianPreset(page, '76-soulsborne-latin-choir-boss');
    await expectCreationMode(page, 'vocal');
    await expect(page.getByTestId('daw-vocal-strip')).toBeVisible();
    await expect(page.getByTestId('composer-bpm-btn')).toContainText('126');
    await expect(page.getByTestId('composer-key-btn')).toContainText('3/4');

    // Inspect Chorus 1 stage (index 2: Intro -> Verse 1 -> Chorus 1) to verify Latin choir lyrics
    await page.getByTestId('stage-header-2').click();
    await expect(page.getByTestId('input-lyrics')).toBeVisible();
    await expect(page.getByTestId('input-lyrics')).toHaveValue(/Di-es i-rae/);
  });
});

test('V8.4 Mandatory ONNX Reverse Diagnostics, Modal/Spectral Readouts & Track QA Diagnostics Strip', async () => {
  await withApp('v84-onnx-modal-qa', async ({ app, page }) => {
    await app().evaluate(({ ipcMain }) => {
      const original = ipcMain._invokeHandlers.get('ace:call');
      globalThis.v84OnnxReady = false;
      const makeCaps = () => ({
        cli: { available: [], preferred: null, checked: ['agy', 'claude', 'codex'] },
        tagger: {
          onnx_ready: globalThis.v84OnnxReady,
          runtime_ready: true,
          model_path: '/tmp/panns.onnx',
          provider: globalThis.v84OnnxReady ? 'onnx-panns' : 'builtin-acoustic',
          model_size_mb: 20,
        },
      });
      ipcMain.removeHandler('ace:call');
      ipcMain.handle('ace:call', async (event, method, params) => {
        if (method === 'style.capabilities') {
          return { ok: true, data: makeCaps() };
        }
        if (method === 'style.installTagger') {
          globalThis.v84OnnxReady = true;
          return { ok: true, data: makeCaps().tagger };
        }
        const res = await original(event, method, params);
        if (method === 'state' && res?.ok && res.data?.setup) {
          res.data.setup.reverse_capabilities = makeCaps();
          if (Array.isArray(res.data.tracks) && res.data.tracks.length > 0 && res.data.tracks[0].qa) {
            res.data.tracks[0].qa = {
              ...res.data.tracks[0].qa,
              diagnostics: {
                abc_melody: {
                  checked: true,
                  collapsed: false,
                  total_notes: 48,
                  unique_pitches: 12,
                  unique_pitch_classes: 7,
                  consecutive_repeat_ratio: 0.12,
                },
                spectral_bands: { low: 56, mid: 39, high: 5, status: 'ok' },
                onnx_audit: {
                  checked: true,
                  engine: 'onnx-panns',
                  genres: ['video-game'],
                  has_vocals: false,
                  vocal_confidence: 0.02,
                  mismatch: null,
                },
                modal_fit: {
                  expected_mode: 'dorian',
                  scale_chroma_energy: 0.78,
                  status: 'ok',
                },
              },
            };
          }
        }
        if (method === 'style.reverse' && res?.ok && res.data) {
          res.data = {
            ...res.data,
            detected_genres: [
              { key: 'video-game', name: 'Video game music', name_zh: '游戏音乐', confidence: 0.72 },
              { key: 'chiptune', name: 'Chiptune', name_zh: '芯片音乐', confidence: 0.58 },
            ],
            modal_profile: {
              primary_mode: 'dorian',
              primary_label_en: 'Dorian',
              primary_label_zh: '多利亚',
              in_scale_pct: 78.5,
              lift_pct: 16.0,
              secondary_mode: 'phrygian',
              secondary_label_en: 'Phrygian',
              secondary_label_zh: '弗里吉亚',
              secondary_lift_pct: 6.4,
              characteristic_intervals: ['♮6', '♭7'],
              hybrid_traits: [{ id: 'raised-7', en: 'Raised ♯7 leading tone', 'zh-CN': '含 ♯7 导音' }],
            },
            spectral_profile: {
              low_pct: 56,
              mid_pct: 39,
              high_pct: 5,
              balance_label: 'lead-forward',
              mono_hardware: true,
              stereo_width: 0.04,
              onset_density_hz: 7.2,
              note_density_label: 'driving',
            },
          };
        }
        return res;
      });
    });

    // 1. Settings -> Style Reverse tab reflects mandatory ONNX base layer copy and preserves priority list
    await page.getByTestId('nav-settings').click();
    await page.getByTestId('settings-tab-reverse').click();
    await expect(page.getByTestId('reverse-priority-list')).toBeVisible();
    await expect(page.getByTestId('reverse-engine-item-local-tagger')).toContainText('必选基座');
    await expect(page.getByTestId('settings-tagger-panel')).toContainText(/ONNX PANNs|PANNs ONNX/);
    await expect(page.getByTestId('btn-install-onnx-tagger')).toBeVisible();

    // 2. ReverseView shows mandatory ONNX install banner, installs cleanly in 1 click, and hides at rest (Calm-UI)
    await page.getByTestId('mode-switch-reverse').click();
    await expect(page.getByTestId('reverse-onnx-required-banner')).toBeVisible({ timeout: 10_000 });
    await page.getByTestId('btn-reverse-install-onnx').click();
    await expect(page.getByTestId('reverse-onnx-required-banner')).toBeHidden({ timeout: 10_000 });

    // 3. ReverseView Step 2 modal_profile chip + hybrid trait + InfoPopover + More drawer genres & spectral balance
    await page.locator('[data-testid^="btn-reverse-source-"]').first().click();
    await expect(page.getByTestId('reverse-detected-mode')).toBeVisible({ timeout: 25_000 });
    await expect(page.getByTestId('reverse-detected-mode')).toContainText('多利亚');
    await expect(page.getByTestId('reverse-detected-mode')).toContainText('+16.0%');
    await expect(page.getByTestId('reverse-hybrid-trait-raised-7')).toContainText('含 ♯7 导音');
    await page.getByTestId('info-reverse-modal-profile').click();
    await expect(page.getByTestId('info-reverse-modal-profile-content')).toContainText('78.5%');
    await expect(page.getByTestId('info-reverse-modal-profile-content')).toContainText('弗里吉亚');
    await page.keyboard.press('Escape');

    await page.getByTestId('btn-reverse-more').click();
    await expect(page.getByTestId('reverse-detected-genres')).toContainText('游戏音乐');
    await expect(page.getByTestId('reverse-detected-genres')).toContainText('芯片音乐');
    await expect(page.getByTestId('reverse-spectral-balance')).toContainText('低 56% · 中 39% · 高 5%');
    await expect(page.getByTestId('reverse-spectral-balance')).toContainText('7.2 Hz');
    await expect(page.getByTestId('reverse-spectral-balance')).toContainText('Mono 2A03');

    // 4. TrackTimelineView preserves exactly 4 qa-breakdown-bar rows and renders compact qa-diagnostics-strip
    await page.getByTestId('mode-switch-simple').click();
    await selectTakeCount(page, 1);
    await page.getByTestId('simple-prompt-input').fill('V8.4 质检诊断条测试曲');
    await page.getByTestId('btn-simple-generate').click();
    await expect(page.getByTestId('track-card-0')).toBeVisible({ timeout: 25_000 });

    await page.getByTestId('btn-details-track-0').click();
    const qaCard = page.getByTestId('track-card-0').getByTestId('track-qa-card');
    await expect(qaCard).toBeVisible();
    const qaToggle = qaCard.getByTestId('btn-toggle-qa-breakdown');
    if ((await qaToggle.getAttribute('aria-expanded')) === 'false') {
      await qaToggle.click();
    }
    await expect(qaCard.getByTestId('qa-breakdown-bar')).toHaveCount(4);
    const diagStrip = qaCard.getByTestId('qa-diagnostics-strip');
    await expect(diagStrip).toBeVisible({ timeout: 10_000 });
    await expect(diagStrip.getByTestId('qa-diag-pill-abc-melody')).toContainText('7 音类');
    await expect(diagStrip.getByTestId('qa-diag-pill-spectral-bands')).toContainText('56/39/5%');
    await expect(diagStrip.getByTestId('qa-diag-pill-onnx-audit')).toContainText('video-game');
    await expect(diagStrip.getByTestId('qa-diag-pill-modal-fit')).toContainText('78%');
  });
});

test('V8.5 Preset Variants: Inline Card Switcher, Smart Alias Search, Active Workspace Switcher & 3-Theme Contrast', async () => {
  await withApp('v85-preset-variants', async ({ app, page }) => {
    const stubAudioPath = fileURLToPath(
      new URL('../../examples/showcase/audio/01_8bit-bgm_generic.mp3', import.meta.url),
    );
    await app().evaluate(({ ipcMain }, audioPath) => {
      const original = ipcMain._invokeHandlers.get('ace:call');
      globalThis.v85DownloadedSamples = [];
      ipcMain.removeHandler('ace:call');
      ipcMain.handle('ace:call', async (event, method, params) => {
        if (method === 'musician.downloadSample') {
          globalThis.v85DownloadedSamples.push(params?.id || '');
          const stateRes = await original(event, 'state', {});
          return {
            ok: true,
            data: { id: params?.id || '', audio_path: audioPath, state: stateRes.data },
          };
        }
        return original(event, method, params);
      });
    }, stubAudioPath);

    // 1. Open TemplateBrowserModal under game-retro and verify inline variant strip on #70 KAGE + zero clutter on single-style #02
    await page.getByTestId('mode-switch-pro').click();
    await expect(page.getByTestId('studio-view')).toBeVisible();
    await openTemplateBrowser(page, 'musician');
    const modal = page.getByTestId('template-browser-modal');
    await expect(modal).toBeVisible();
    await modal.getByTestId('template-cat-game-retro').click();

    const kageCard = modal.getByTestId('musician-preset-70-kage-cyber-ninja-8bit');
    await expect(kageCard).toBeVisible();
    const kageStrip = modal.getByTestId('preset-variant-strip-70-kage-cyber-ninja-8bit');
    await expect(kageStrip).toBeVisible();
    const pillDefault = modal.getByTestId('preset-variant-pill-70-kage-cyber-ninja-8bit-default');
    const pillBoss = modal.getByTestId('preset-variant-pill-70-kage-cyber-ninja-8bit-boss-phrygian');
    const pillHd = modal.getByTestId('preset-variant-pill-70-kage-cyber-ninja-8bit-hd-stereo');
    await expect(pillDefault).toHaveAttribute('aria-pressed', 'true');
    await expect(pillBoss).toHaveAttribute('aria-pressed', 'false');
    await expect(pillHd).toHaveAttribute('aria-pressed', 'false');
    await expect(kageCard).toContainText('156 BPM');

    // Click boss-phrygian pill -> card updates live to 150 BPM, E minor & variant-specific prompt preview
    await modal.getByTestId('disclosure-preset-prompt-70-kage-cyber-ninja-8bit').click();
    const promptPreview = kageCard.locator('p.select-text');
    await expect(promptPreview).toBeVisible();
    const defaultPromptText = (await promptPreview.textContent()) || '';
    await pillBoss.click();
    await expect(pillBoss).toHaveAttribute('aria-pressed', 'true');
    await expect(pillDefault).toHaveAttribute('aria-pressed', 'false');
    await expect(kageCard).toContainText('150 BPM');
    await expect(kageCard).toContainText(/E (?:minor|小调)/i);
    const bossPromptText = (await promptPreview.textContent()) || '';
    expect(bossPromptText.trim().length).toBeGreaterThan(20);
    expect(bossPromptText).not.toBe(defaultPromptText);

    // Audition variant while boss-phrygian is selected -> downloads/plays @boss-phrygian cleanly
    await modal.getByTestId('btn-play-style-70-kage-cyber-ninja-8bit').click();
    await expect(page.getByTestId('player-title')).toContainText(/暗夜|Boss/i, { timeout: 10_000 });
    const downloadedIds = await app().evaluate(() => globalThis.v85DownloadedSamples);
    expect(downloadedIds).toContain('70-kage-cyber-ninja-8bit@boss-phrygian');

    // Single-style preset (#02 Twilight Town) has NO variant strip (Calm-UI zero clutter)
    await expect(modal.getByTestId('musician-preset-02-8bit-twilight-town')).toBeVisible();
    await expect(modal.getByTestId('preset-variant-strip-02-8bit-twilight-town')).toHaveCount(0);

    // 2. Smart legacy alias search: searching folded ID or tag surfaces parent #01 and auto-selects gameboy-locked
    const searchInput = modal.getByTestId('template-modal-search');
    await searchInput.fill('63-8bit-gameboy-chiptune-locked');
    await expect(modal.getByTestId('musician-preset-01-8bit-virtuoso')).toBeVisible();
    await expect(
      modal.getByTestId('preset-variant-pill-01-8bit-virtuoso-gameboy-locked'),
    ).toHaveAttribute('aria-pressed', 'true');

    await searchInput.fill('Game Boy');
    await expect(modal.getByTestId('musician-preset-01-8bit-virtuoso')).toBeVisible();
    await expect(
      modal.getByTestId('preset-variant-pill-01-8bit-virtuoso-gameboy-locked'),
    ).toHaveAttribute('aria-pressed', 'true');

    // 3. Load #70 (boss-phrygian) into Musician Mode -> verify active-variant-switcher & 1-click live switch to hd-stereo
    await searchInput.fill('');
    await modal.getByTestId('template-cat-game-retro').click();
    await expect(pillBoss).toHaveAttribute('aria-pressed', 'true');
    await modal.getByTestId('btn-load-preset-70-kage-cyber-ninja-8bit').click();
    await expect(modal).toBeHidden();

    await expect(page.getByTestId('active-variant-switcher')).toBeVisible();
    await expect(page.getByTestId('active-variant-pill-boss-phrygian')).toHaveAttribute('aria-pressed', 'true');
    await expect(page.getByTestId('musician-style-summary')).toContainText(/暗夜|Boss/i);
    await expect(page.getByTestId('composer-bpm-btn')).toContainText('150');

    await page.getByTestId('active-variant-pill-hd-stereo').click();
    await expect(page.getByTestId('active-variant-pill-hd-stereo')).toHaveAttribute('aria-pressed', 'true');
    await expect(page.getByTestId('active-variant-pill-boss-phrygian')).toHaveAttribute('aria-pressed', 'false');
    await expect(page.getByTestId('musician-style-summary')).toContainText(/立体声|HD/i);
    await expect(page.getByTestId('composer-bpm-btn')).toContainText('156');

    // 4. Switch to Quick Create -> quick-style-summary shows active variant title + active-variant-switcher visible; 1-click switch back to default
    await page.getByTestId('mode-switch-simple').click();
    await expect(page.getByTestId('quick-style-summary')).toBeVisible();
    await expect(page.getByTestId('quick-style-summary')).toContainText(/立体声|HD/i);
    await expect(page.getByTestId('active-variant-switcher')).toBeVisible();
    await expect(page.getByTestId('active-variant-pill-hd-stereo')).toHaveAttribute('aria-pressed', 'true');

    await page.getByTestId('active-variant-pill-default').click();
    await expect(page.getByTestId('active-variant-pill-default')).toHaveAttribute('aria-pressed', 'true');
    await expect(page.getByTestId('active-variant-pill-hd-stereo')).toHaveAttribute('aria-pressed', 'false');
    await expect(page.getByTestId('quick-style-summary')).toContainText(/暗夜忍者|Night Shinobi/i);

    // 5. Automated WCAG AA (>= 4.5:1) contrast audit on active & inactive active-variant-pill-* across light, dark, slassgear
    const measureContrast = async locator =>
      locator.evaluate(el => {
        const ctx = document.createElement('canvas').getContext('2d', { willReadFrequently: true });
        const parse = str => {
          ctx.clearRect(0, 0, 1, 1);
          ctx.fillStyle = str;
          ctx.fillRect(0, 0, 1, 1);
          const [r, g, b, a] = ctx.getImageData(0, 0, 1, 1).data;
          return [r, g, b, a / 255];
        };
        const comp = (f, b) => [
          Math.round(f[0] * f[3] + b[0] * (1 - f[3])),
          Math.round(f[1] * f[3] + b[1] * (1 - f[3])),
          Math.round(f[2] * f[3] + b[2] * (1 - f[3])),
        ];
        const layers = [];
        for (let cur = el; cur; cur = cur.parentElement) {
          const c = parse(getComputedStyle(cur).backgroundColor);
          if (c[3] > 0) layers.unshift(c);
          if (c[3] >= 0.999) break;
        }
        let rgb = [255, 255, 255];
        for (const l of layers) rgb = comp(l, rgb);
        return { fg: parse(getComputedStyle(el).color).slice(0, 3), bg: rgb };
      });

    for (const theme of ['light', 'dark', 'slassgear']) {
      await pickTheme(page, theme);
      await page.waitForTimeout(150);
      const activeSample = await measureContrast(page.getByTestId('active-variant-pill-default'));
      const inactiveSample = await measureContrast(page.getByTestId('active-variant-pill-boss-phrygian'));
      const activeRatio = contrast(activeSample.fg, activeSample.bg);
      const inactiveRatio = contrast(inactiveSample.fg, inactiveSample.bg);
      expect(
        activeRatio,
        `${theme}:active-variant-pill-default contrast ${activeRatio.toFixed(2)}`,
      ).toBeGreaterThanOrEqual(4.5);
      expect(
        inactiveRatio,
        `${theme}:active-variant-pill-boss-phrygian contrast ${inactiveRatio.toFixed(2)}`,
      ).toBeGreaterThanOrEqual(4.5);

      // Also verify card inline preset-variant-pill-* contrast inside TemplateBrowserModal across all 3 themes
      await openTemplateBrowser(page, 'quick');
      await modal.getByTestId('template-cat-game-retro').click();
      const cardActive = await measureContrast(
        modal.getByTestId('preset-variant-pill-70-kage-cyber-ninja-8bit-default'),
      );
      const cardInactive = await measureContrast(
        modal.getByTestId('preset-variant-pill-70-kage-cyber-ninja-8bit-boss-phrygian'),
      );
      const cardActiveRatio = contrast(cardActive.fg, cardActive.bg);
      const cardInactiveRatio = contrast(cardInactive.fg, cardInactive.bg);
      expect(
        cardActiveRatio,
        `${theme}:preset-variant-pill-default contrast ${cardActiveRatio.toFixed(2)}`,
      ).toBeGreaterThanOrEqual(4.5);
      expect(
        cardInactiveRatio,
        `${theme}:preset-variant-pill-boss-phrygian contrast ${cardInactiveRatio.toFixed(2)}`,
      ).toBeGreaterThanOrEqual(4.5);
      await page.keyboard.press('Escape');
      await expect(modal).toBeHidden();
    }
    await pickTheme(page, 'dark');
  });
});

test('V8.6 3-Domain QA Scorecard, Hardware Purity Diagnostics, Advisory Warnings vs Hard Defects, 1-Click NES 2A03 Render & 3-Theme Contrast', async () => {
  await withApp('v86-qa-3domain-nes', async ({ app, page }) => {
    const stubAudioPath = fileURLToPath(
      new URL('../../examples/showcase/audio/01_8bit-bgm_generic.mp3', import.meta.url),
    );
    const kageScoreAbc = [
      'X:1',
      'T:#70 KAGE Cyber Ninja Boss',
      'M:4/4',
      'L:1/8',
      'Q:1/4=150',
      'K:Em',
      'V: Ins',
      '[P:Intro]',
      '"Em" E2 G2 B2 e2 | "Em" d2 B2 G2 E2 |',
      '[P:Chorus]',
      '"Em" e2 g2 b2 g2 | "Em" f2 e2 d2 B2 |]',
    ].join('\n');

    await app().evaluate(
      ({ ipcMain }, { audioPath, scoreAbc }) => {
        const original = ipcMain._invokeHandlers.get('ace:call');
        const fatalText = '35-95Hz 现代低音鼓能量过重: 21.6% (门禁 <=8.0%)';
        const warningText = '单和弦停滞: 34/34 小节均停留在 Em (参考建议)';
        const extraIssueText = '额外常规提示';

        const seededTrack = {
          id: 'v86-kage-boss-test',
          title: '#70 KAGE Cyber Ninja Boss (ACE-Step)',
          prompt: 'NES 2A03 8-bit cyber ninja boss battle chiptune',
          lyrics: '',
          instrumental: true,
          creation_mode: 'music',
          genre_key: '70-kage-cyber-ninja-8bit',
          template_id: '70-kage-cyber-ninja-8bit',
          audio_path: audioPath,
          filename: 'v86-kage-boss-test.mp3',
          format: 'mp3',
          duration: 32,
          duration_seconds: 32,
          bpm: 150,
          keyscale: 'E minor',
          timesignature: 4,
          score_abc: scoreAbc,
          purity_profile: 'nes-2a03-pure',
          created_at: '2026-12-29T12:00:00Z',
          qa: {
            total_score: 79.9,
            grade: 'C',
            passed: false,
            kind: 'music',
            analyzer_domain: 'chiptune_hardware',
            purity_profile: 'nes-2a03-pure',
            breakdown: {
              plan_adherence: 21.5,
              audio_fidelity: 14.0,
              semantic_alignment: 22.4,
              acoustic_profile: 22.0,
            },
            metrics: {
              rms_dbfs: -13.2,
              crest_db: 11.4,
              stereo_width: 0.24,
              onset_density_hz: 7.4,
            },
            fatal_issues: [fatalText],
            warnings: [warningText],
            issues: [fatalText, extraIssueText],
            remediations: [
              {
                id: 'switch_nes_2a03_synth',
                action: 'render_nes_2a03',
                severity: 'fatal',
                label_en: 'Render with True 5-ch NES 2A03 Hardware Synth',
                label_zh: '切换真 5 通道 NES 2A03 硬件波形渲染',
              },
            ],
            diagnostics: {
              hardware_purity: {
                profile: 'nes-2a03-pure',
                severity: 'fatal',
                total_score: 28.0,
                grade: 'F',
                metrics: {
                  sub_20_75_pct: 14.2,
                  kick_35_95_pct: 21.6,
                  kick_spike: 0.227,
                  side_ratio: 0.244,
                  hf_sfm_burst: 0.146,
                },
              },
            },
          },
        };

        globalThis.v86Tracks = [seededTrack];
        globalThis.v86RenderCalls = [];

        const mergeTracks = baseTracks => {
          const existing = Array.isArray(baseTracks) ? baseTracks : [];
          const injectedIds = new Set(globalThis.v86Tracks.map(t => t.id));
          return [...globalThis.v86Tracks, ...existing.filter(t => !injectedIds.has(t.id))];
        };

        ipcMain.removeHandler('ace:call');
        ipcMain.handle('ace:call', async (event, method, params) => {
          if (method === 'track.renderNesHardware') {
            globalThis.v86RenderCalls.push({ ...(params || {}) });
            const drumMode = params?.drum_mode || 'full_5ch_dpcm';
            const pureTrack = {
              id: 'v86-kage-boss-nes-2a03',
              parent_track_id: params?.id || seededTrack.id,
              title: '#70 KAGE Cyber Ninja Boss (NES 2A03)',
              prompt: seededTrack.prompt,
              lyrics: '',
              instrumental: true,
              creation_mode: 'music',
              genre_key: seededTrack.genre_key,
              template_id: seededTrack.template_id,
              audio_path: audioPath,
              filename: 'v86-kage-boss-nes-2a03.mp3',
              format: 'mp3',
              duration: 32,
              duration_seconds: 32,
              bpm: 150,
              keyscale: 'E minor',
              timesignature: 4,
              score_abc: params?.score_abc || scoreAbc,
              render_engine: 'nes-2a03-hardware',
              nes_drum_mode: drumMode,
              purity_profile: 'nes-2a03-pure',
              created_at: '2026-12-29T12:05:00Z',
              qa: {
                total_score: 100.0,
                grade: 'S',
                passed: true,
                kind: 'music',
                analyzer_domain: 'chiptune_hardware',
                purity_profile: 'nes-2a03-pure',
                breakdown: {
                  plan_adherence: 25.0,
                  audio_fidelity: 25.0,
                  semantic_alignment: 25.0,
                  acoustic_profile: 25.0,
                },
                metrics: {
                  rms_dbfs: -14.0,
                  crest_db: 12.1,
                  stereo_width: 0.0,
                  onset_density_hz: 7.5,
                },
                fatal_issues: [],
                warnings: [],
                issues: [],
                remediations: [],
                diagnostics: {
                  hardware_purity: {
                    profile: 'nes-2a03-pure',
                    severity: 'ok',
                    total_score: 100.0,
                    grade: 'S',
                    metrics: {
                      sub_20_75_pct: 0.4,
                      kick_35_95_pct: 1.8,
                      kick_spike: 0.042,
                      side_ratio: 0.0,
                      hf_sfm_burst: 0.34,
                    },
                  },
                },
              },
            };
            globalThis.v86Tracks = [
              pureTrack,
              ...globalThis.v86Tracks.filter(t => t.id !== pureTrack.id),
            ];
            const stateRes = await original(event, 'state', {});
            const nextState = stateRes?.data
              ? { ...stateRes.data, tracks: mergeTracks(stateRes.data.tracks) }
              : undefined;
            return {
              ok: true,
              data: { id: pureTrack.id, track: pureTrack, state: nextState },
            };
          }

          const res = await original(event, method, params);
          if (method === 'state' && res?.ok && res.data) {
            res.data = { ...res.data, tracks: mergeTracks(res.data.tracks) };
          }
          return res;
        });
      },
      { audioPath: stubAudioPath, scoreAbc: kageScoreAbc },
    );

    // 1. Navigate to Works and open the seeded #70 KAGE track's QA scorecard
    await page.getByTestId('nav-works').click();
    await expect(page.getByTestId('works-view')).toBeVisible();
    const kageCard = page.getByTestId('track-card-0');
    await expect(kageCard).toBeVisible({ timeout: 10_000 });
    await expect(kageCard).toContainText('#70 KAGE Cyber Ninja Boss');
    await expect(kageCard).toContainText('79.9');

    await page.getByTestId('btn-details-track-0').click();
    const qaCard = kageCard.getByTestId('track-qa-card');
    await expect(qaCard).toBeVisible();
    const qaToggle = qaCard.getByTestId('btn-toggle-qa-breakdown');
    if ((await qaToggle.getAttribute('aria-expanded')) === 'false') {
      await qaToggle.click();
    }

    // 2. Verify 3-domain badge, hardware purity telemetry, fatal vs advisory separation, deduplication, and 4 breakdown bars
    const domainBadge = qaCard.getByTestId('qa-domain-badge');
    await expect(domainBadge).toBeVisible();
    await expect(domainBadge).toContainText('8-Bit');

    const diagStrip = qaCard.getByTestId('qa-diagnostics-strip');
    await expect(diagStrip).toBeVisible();
    const purityPill = diagStrip.getByTestId('qa-hardware-purity');
    await expect(purityPill).toBeVisible();
    await expect(purityPill).toContainText('F (28)');
    await expect(purityPill).toContainText('14.2%');
    await expect(purityPill).toContainText('0.227');
    await expect(purityPill).toContainText(/side 0\.24/);
    await expect(purityPill).toContainText('0.15');

    const fatalBox = qaCard.getByTestId('qa-fatal-issues');
    const advisoryBox = qaCard.getByTestId('qa-advisory-warnings');
    const generalBox = qaCard.getByTestId('qa-issues-box');
    await expect(fatalBox).toBeVisible();
    await expect(fatalBox).toContainText('35-95Hz 现代低音鼓能量过重: 21.6% (门禁 <=8.0%)');
    await expect(advisoryBox).toBeVisible();
    await expect(advisoryBox).toContainText('单和弦停滞: 34/34 小节均停留在 Em (参考建议)');
    await expect(generalBox).toBeVisible();
    await expect(generalBox).toContainText('额外常规提示');
    await expect(generalBox).not.toContainText('35-95Hz 现代低音鼓能量过重');

    await expect(qaCard.getByTestId('qa-breakdown-bar')).toHaveCount(4);
    await expect(qaCard.getByTestId('btn-qa-remediation-switch_nes_2a03_synth')).toBeVisible();

    // 3. Automated WCAG AA (>= 4.5:1) contrast audit across light, dark, and slassgear themes
    const measureContrast = async locator =>
      locator.evaluate(el => {
        const ctx = document.createElement('canvas').getContext('2d', { willReadFrequently: true });
        const parse = str => {
          ctx.clearRect(0, 0, 1, 1);
          ctx.fillStyle = str;
          ctx.fillRect(0, 0, 1, 1);
          const [r, g, b, a] = ctx.getImageData(0, 0, 1, 1).data;
          return [r, g, b, a / 255];
        };
        const comp = (f, b) => [
          Math.round(f[0] * f[3] + b[0] * (1 - f[3])),
          Math.round(f[1] * f[3] + b[1] * (1 - f[3])),
          Math.round(f[2] * f[3] + b[2] * (1 - f[3])),
        ];
        const layers = [];
        for (let cur = el; cur; cur = cur.parentElement) {
          const c = parse(getComputedStyle(cur).backgroundColor);
          if (c[3] > 0) layers.unshift(c);
          if (c[3] >= 0.999) break;
        }
        let rgb = [255, 255, 255];
        for (const l of layers) rgb = comp(l, rgb);
        return { fg: parse(getComputedStyle(el).color).slice(0, 3), bg: rgb };
      });

    const contrastTargets = [
      ['qa-domain-badge', domainBadge],
      ['qa-hardware-purity', purityPill],
      ['qa-fatal-issues', fatalBox],
      ['qa-advisory-warnings', advisoryBox],
    ];
    for (const theme of ['light', 'dark', 'slassgear']) {
      await pickTheme(page, theme);
      await page.waitForTimeout(150);
      for (const [label, locator] of contrastTargets) {
        const sample = await measureContrast(locator);
        const ratio = contrast(sample.fg, sample.bg);
        expect(ratio, `${theme}:${label} contrast ${ratio.toFixed(2)}`).toBeGreaterThanOrEqual(4.5);
      }
    }
    await pickTheme(page, 'dark');

    // 4. Switch NES drum mode lfsr_only -> full_5ch_dpcm and click 1-click NES 2A03 hardware render
    const drumSelect = qaCard.getByTestId('select-nes-drum-mode');
    await expect(drumSelect).toBeVisible();
    await drumSelect.selectOption('lfsr_only');
    await expect(drumSelect).toHaveValue('lfsr_only');
    await drumSelect.selectOption('full_5ch_dpcm');
    await expect(drumSelect).toHaveValue('full_5ch_dpcm');

    await qaCard.getByTestId('btn-render-nes-hardware').click();

    // Verify RPC params received by mock worker
    await expect
      .poll(async () => app().evaluate(() => globalThis.v86RenderCalls.length), { timeout: 10_000 })
      .toBe(1);
    const renderCalls = await app().evaluate(() => globalThis.v86RenderCalls);
    expect(renderCalls[0]).toMatchObject({
      id: 'v86-kage-boss-test',
      drum_mode: 'full_5ch_dpcm',
      score_abc: kageScoreAbc,
    });

    // Verify the brand-new 100.0 (S) pure NES 2A03 track appears at the top of Works
    const pureCard = page.getByTestId('track-card-0');
    await expect(pureCard).toContainText('#70 KAGE Cyber Ninja Boss (NES 2A03)', { timeout: 10_000 });
    await expect(pureCard).toContainText('100.0');
    await expect(pureCard).toContainText('S');

    await page.getByTestId('btn-details-track-0').click();
    const pureQaCard = pureCard.getByTestId('track-qa-card');
    await expect(pureQaCard).toBeVisible();
    const pureToggle = pureQaCard.getByTestId('btn-toggle-qa-breakdown');
    if ((await pureToggle.getAttribute('aria-expanded')) === 'false') {
      await pureToggle.click();
    }
    await expect(pureQaCard.getByTestId('qa-domain-badge')).toContainText('8-Bit');
    await expect(pureQaCard.getByTestId('qa-hardware-purity')).toContainText('S (100)');
    await expect(pureQaCard.getByTestId('qa-fatal-issues')).toHaveCount(0);
    await expect(pureQaCard.getByTestId('qa-advisory-warnings')).toHaveCount(0);
  });
});

test('V8.7 In-App QA Standards & Benchmark Panel (Backend + Fallback), 3-Theme Contrast & V9.2 Contextual Online Manual Action', async () => {
  await withApp('v87-qa-standards-benchmarks', async ({ app, page }) => {
    const stubAudioPath = fileURLToPath(
      new URL('../../examples/showcase/audio/01_8bit-bgm_generic.mp3', import.meta.url),
    );
    const kageScoreAbc = [
      'X:1',
      'T:#70 KAGE Cyber Ninja Boss',
      'M:4/4',
      'L:1/8',
      'Q:1/4=150',
      'K:Em',
      'V: Ins',
      '[P:Intro]',
      '"Em" E2 G2 B2 e2 | "Em" d2 B2 G2 E2 |',
      '[P:Chorus]',
      '"Em" e2 g2 b2 g2 | "Em" f2 e2 d2 B2 |]',
    ].join('\n');

    await app().evaluate(
      ({ ipcMain }, { audioPath, scoreAbc }) => {
        const original = ipcMain._invokeHandlers.get('ace:call');
        const fatalText = '35-95Hz 现代低音鼓能量过重: 21.6% (门禁 <=8.0%)';
        const warningText = '单和弦停滞: 34/34 小节均停留在 Em (参考建议)';

        // Track 0: Backend-emitted V8.7 qa_checks + spectral_bars (diagnostics intentionally minimal to prove backend payload is used verbatim)
        const backendTrack = {
          id: 'v87-kage-backend',
          title: '#70 KAGE Cyber Ninja Boss (Backend V8.7 QA)',
          prompt: 'NES 2A03 8-bit cyber ninja boss battle chiptune',
          lyrics: '',
          instrumental: true,
          creation_mode: 'music',
          genre_key: '70-kage-cyber-ninja-8bit',
          template_id: '70-kage-cyber-ninja-8bit',
          audio_path: audioPath,
          filename: 'v87-kage-backend.mp3',
          format: 'mp3',
          duration: 32,
          duration_seconds: 32,
          bpm: 150,
          keyscale: 'E minor',
          timesignature: 4,
          score_abc: scoreAbc,
          purity_profile: 'nes-2a03-pure',
          created_at: '2026-12-29T13:05:00Z',
          qa: {
            total_score: 79.9,
            grade: 'C',
            passed: false,
            kind: 'music',
            analyzer_domain: 'chiptune_hardware',
            purity_profile: 'nes-2a03-pure',
            breakdown: {
              plan_adherence: 21.5,
              audio_fidelity: 14.0,
              semantic_alignment: 22.4,
              acoustic_profile: 22.0,
            },
            metrics: {
              rms_dbfs: -13.2,
              crest_db: 11.4,
              stereo_width: 0.244,
              onset_density_hz: 7.4,
            },
            fatal_issues: [fatalText],
            warnings: [warningText],
            issues: [fatalText],
            remediations: [],
            qa_checks: [
              {
                id: 'chip_sub_20_75',
                group: 'hardware_purity',
                label_zh: '20–75 Hz 底鼓能量',
                label_en: '20–75 Hz Sub-Kick Energy',
                value: 14.2,
                value_text: '14.2%',
                threshold_text_zh: '门禁 ≤ 5.0%',
                threshold_text_en: 'Gate ≤ 5.0%',
                reference_zh: '真 1990 NES: 2.2–2.3%',
                reference_en: '1990 NES Ref: 2.2–2.3%',
                status: 'fail',
                is_advisory: false,
              },
              {
                id: 'chip_kick_35_95',
                group: 'hardware_purity',
                label_zh: '35–95 Hz 底鼓主体',
                label_en: '35–95 Hz Kick Body',
                value: 21.6,
                value_text: '21.6%',
                threshold_text_zh: '门禁 ≤ 8.0%',
                threshold_text_en: 'Gate ≤ 8.0%',
                reference_zh: '真 1990 NES: 2.8–3.1%',
                reference_en: '1990 NES Ref: 2.8–3.1%',
                status: 'fail',
                is_advisory: false,
              },
              {
                id: 'chip_kick_spike',
                group: 'hardware_purity',
                label_zh: '低频底鼓瞬态 spike',
                label_en: 'Low-Freq Kick Spike',
                value: 0.227,
                value_text: '0.227',
                threshold_text_zh: '门禁 ≤ 0.170',
                threshold_text_en: 'Gate ≤ 0.170',
                reference_zh: '真 1990 NES: 0.119–0.126',
                reference_en: '1990 NES Ref: 0.119–0.126',
                status: 'fail',
                is_advisory: false,
              },
              {
                id: 'chip_side_mid',
                group: 'hardware_purity',
                label_zh: '单声道宽度 side/mid',
                label_en: 'Mono Purity (side/mid)',
                value: 0.244,
                value_text: '0.244',
                threshold_text_zh: '门禁 ≤ 0.050',
                threshold_text_en: 'Gate ≤ 0.050',
                reference_zh: '真 1990 NES: 0.000',
                reference_en: '1990 NES Ref: 0.000',
                status: 'fail',
                is_advisory: false,
              },
              {
                id: 'chip_lfsr_sfm',
                group: 'hardware_purity',
                label_zh: 'LFSR 军鼓/踩镲 sfm_burst',
                label_en: 'LFSR Noise Perc (sfm_burst)',
                value: 0.146,
                value_text: '0.146',
                threshold_text_zh: '提醒 ≥ 0.20',
                threshold_text_en: 'Advisory ≥ 0.20',
                reference_zh: '真 1990 NES: 0.34–0.39 · 0鼓: 0.05',
                reference_en: '1990 NES: 0.34–0.39 · Drumless: 0.05',
                status: 'warning',
                is_advisory: true,
              },
              {
                id: 'abc_unique_chords',
                group: 'abc_musicality',
                label_zh: '和弦种类',
                label_en: 'Unique Chords',
                value: 1,
                value_text: '1',
                threshold_text_zh: '提醒 ≥ 2',
                threshold_text_en: 'Advisory ≥ 2',
                reference_zh: '45首语料中位: 5 个',
                reference_en: '45-Track Median: 5',
                status: 'warning',
                is_advisory: true,
              },
              {
                id: 'abc_unique_bar_ratio',
                group: 'abc_musicality',
                label_zh: '不重复小节率',
                label_en: 'Unique Bar Ratio',
                value: 22.9,
                value_text: '22.9%',
                threshold_text_zh: '提醒 ≥ 35%',
                threshold_text_en: 'Advisory ≥ 35%',
                reference_zh: '45首语料中位: 64.4%',
                reference_en: '45-Track Median: 64.4%',
                status: 'warning',
                is_advisory: true,
              },
            ],
            spectral_bars: [
              {
                id: 'sub_20_75',
                label_zh: '20-75Hz 底鼓',
                label_en: '20-75Hz Sub-Kick',
                pct: 14.2,
                ref_text_zh: 'NES: 2.2–2.3%',
                ref_text_en: 'NES: 2.2–2.3%',
                tone: 'fail',
              },
              {
                id: 'kick_35_95',
                label_zh: '35-95Hz 鼓体',
                label_en: '35-95Hz Kick Body',
                pct: 21.6,
                ref_text_zh: 'NES: 2.8–3.1%',
                ref_text_en: 'NES: 2.8–3.1%',
                tone: 'fail',
              },
              {
                id: 'bass_95_250',
                label_zh: '95-250Hz 三角波贝斯',
                label_en: '95-250Hz Triangle Bass',
                pct: 30.2,
                ref_text_zh: 'NES: 53–65%',
                ref_text_en: 'NES: 53–65%',
                tone: 'ok',
              },
              {
                id: 'mid_250_2k',
                label_zh: '250-2kHz 脉冲主奏',
                label_en: '250-2kHz Pulse Lead',
                pct: 25.8,
                ref_text_zh: 'NES: 25–45%',
                ref_text_en: 'NES: 25–45%',
                tone: 'ok',
              },
              {
                id: 'hi_2k_8k',
                label_zh: '2-8kHz LFSR/泛音',
                label_en: '2-8kHz LFSR / Harmonics',
                pct: 8.2,
                ref_text_zh: 'NES: 5–20%',
                ref_text_en: 'NES: 5–20%',
                tone: 'ok',
              },
            ],
            diagnostics: {},
          },
        };

        // Track 1: Historical pre-V8.7 track WITHOUT qa_checks or spectral_bars (tests client-side deriveQaChecksAndBars fallback)
        const fallbackTrack = {
          id: 'v87-kage-fallback',
          title: '#70 KAGE Cyber Ninja Boss (Fallback Derived QA)',
          prompt: 'NES 2A03 8-bit cyber ninja boss battle chiptune',
          lyrics: '',
          instrumental: true,
          creation_mode: 'music',
          genre_key: '70-kage-cyber-ninja-8bit',
          template_id: '70-kage-cyber-ninja-8bit',
          audio_path: audioPath,
          filename: 'v87-kage-fallback.mp3',
          format: 'mp3',
          duration: 32,
          duration_seconds: 32,
          bpm: 150,
          keyscale: 'E minor',
          timesignature: 4,
          score_abc: scoreAbc,
          purity_profile: 'nes-2a03-pure',
          created_at: '2026-12-29T13:00:00Z',
          qa: {
            total_score: 79.9,
            grade: 'C',
            passed: false,
            kind: 'music',
            analyzer_domain: 'chiptune_hardware',
            purity_profile: 'nes-2a03-pure',
            breakdown: {
              plan_adherence: 21.5,
              audio_fidelity: 14.0,
              semantic_alignment: 22.4,
              acoustic_profile: 22.0,
            },
            metrics: {
              rms_dbfs: -13.2,
              crest_db: 11.4,
              stereo_width: 0.244,
              onset_density_hz: 7.4,
            },
            fatal_issues: [fatalText],
            warnings: [warningText],
            issues: [fatalText],
            remediations: [],
            diagnostics: {
              hardware_purity: {
                profile: 'nes-2a03-pure',
                severity: 'fatal',
                total_score: 28.0,
                grade: 'F',
                metrics: {
                  sub_20_75_pct: 14.2,
                  kick_35_95_pct: 21.6,
                  kick_spike: 0.227,
                  side_ratio: 0.244,
                  hf_sfm_burst: 0.146,
                  bass_95_250_pct: 30.2,
                  mid_250_2k_pct: 25.8,
                  hi_2k_8k_pct: 8.2,
                },
              },
              abc_melody: {
                checked: true,
                collapsed: false,
                total_notes: 128,
                unique_pitches: 10,
                unique_pitch_classes: 6,
                bar_count: 34,
                unique_chords: 1,
                unique_bar_ratio: 0.229,
                dead_air_rest_ratio: 0.286,
                max_2bar_loop_repeats: 6,
                warnings: [
                  'single_chord_stasis',
                  'low_bar_diversity',
                  'excessive_rest_bars',
                  'copy_paste_2bar_loop',
                ],
              },
            },
          },
        };

        const seededTracks = [backendTrack, fallbackTrack];
        const injectedIds = new Set(seededTracks.map(t => t.id));

        ipcMain.removeHandler('ace:call');
        ipcMain.handle('ace:call', async (event, method, params) => {
          const res = await original(event, method, params);
          if (method === 'state' && res?.ok && res.data) {
            const existing = Array.isArray(res.data.tracks) ? res.data.tracks : [];
            res.data = {
              ...res.data,
              tracks: [...seededTracks, ...existing.filter(t => !injectedIds.has(t.id))],
            };
          }
          return res;
        });
      },
      { audioPath: stubAudioPath, scoreAbc: kageScoreAbc },
    );

    const verifyQaStandardsPanel = async (qaCard, modeLabel) => {
      const toggle = qaCard.getByTestId('btn-toggle-qa-standards');
      const panel = qaCard.getByTestId('qa-standards-panel');

      // Auto-expands for chiptune_hardware / warning / fatal tracks
      await expect(toggle, `${modeLabel}: auto-expanded`).toHaveAttribute('aria-expanded', 'true');
      await expect(panel, `${modeLabel}: panel visible`).toBeVisible();

      // Toggles cleanly off and back on
      await toggle.click();
      await expect(toggle, `${modeLabel}: collapsed`).toHaveAttribute('aria-expanded', 'false');
      await expect(panel, `${modeLabel}: panel hidden`).toBeHidden();
      await toggle.click();
      await expect(toggle, `${modeLabel}: re-expanded`).toHaveAttribute('aria-expanded', 'true');
      await expect(panel, `${modeLabel}: panel visible again`).toBeVisible();

      // Verify all 5 chiptune hardware purity check cards + 2 ABC advisory cards
      const subCard = panel.getByTestId('qa-check-card-chip_sub_20_75');
      await expect(subCard).toBeVisible();
      await expect(subCard).toContainText('14.2%');
      await expect(subCard).toContainText(/(?:≤|<=)\s*5\.0%/);
      await expect(subCard).toContainText('1990 NES');

      const kickCard = panel.getByTestId('qa-check-card-chip_kick_35_95');
      await expect(kickCard).toBeVisible();
      await expect(kickCard).toContainText('21.6%');
      await expect(kickCard).toContainText(/(?:≤|<=)\s*8\.0%/);
      await expect(kickCard).toContainText('1990 NES');

      const spikeCard = panel.getByTestId('qa-check-card-chip_kick_spike');
      await expect(spikeCard).toBeVisible();
      await expect(spikeCard).toContainText('0.227');
      await expect(spikeCard).toContainText(/(?:≤|<=)\s*0\.170/);
      await expect(spikeCard).toContainText('1990 NES');

      const sideCard = panel.getByTestId('qa-check-card-chip_side_mid');
      await expect(sideCard).toBeVisible();
      await expect(sideCard).toContainText('0.244');
      await expect(sideCard).toContainText(/(?:≤|<=)\s*0\.050/);
      await expect(sideCard).toContainText('1990 NES');

      const lfsrCard = panel.getByTestId('qa-check-card-chip_lfsr_sfm');
      await expect(lfsrCard).toBeVisible();
      await expect(lfsrCard).toContainText('0.146');
      await expect(lfsrCard).toContainText(/(?:≥|>=)\s*0\.20/);
      await expect(lfsrCard).toContainText('1990 NES');

      const chordsCard = panel.getByTestId('qa-check-card-abc_unique_chords');
      await expect(chordsCard).toBeVisible();
      await expect(chordsCard).toContainText('1');
      await expect(chordsCard).toContainText(/(?:≥|>=)\s*2/);
      await expect(chordsCard).toContainText('45');

      const uniqueBarsCard = panel.getByTestId('qa-check-card-abc_unique_bar_ratio');
      await expect(uniqueBarsCard).toBeVisible();
      await expect(uniqueBarsCard).toContainText('22.9%');
      await expect(uniqueBarsCard).toContainText(/(?:≥|>=)\s*35%/);
      await expect(uniqueBarsCard).toContainText('64.4%');

      // Verify all 5 chiptune spectral frequency bars render with measured percentages
      const spectralBars = panel.getByTestId('qa-spectral-bars');
      await expect(spectralBars).toBeVisible();
      for (const band of ['20-75Hz', '35-95Hz', '95-250Hz', '250-2kHz', '2-8kHz']) {
        await expect(spectralBars, `${modeLabel}: spectral band ${band}`).toContainText(band);
      }
      await expect(spectralBars).toContainText('14.2%');
      await expect(spectralBars).toContainText('21.6%');
      await expect(spectralBars).toContainText('30.2%');
      await expect(spectralBars).toContainText('25.8%');
      await expect(spectralBars).toContainText('8.2%');
    };

    // 1a. Navigate to Works and verify Backend-provided qa_checks + spectral_bars on track-card-0
    await page.getByTestId('nav-works').click();
    await expect(page.getByTestId('works-view')).toBeVisible();

    const backendCard = page.getByTestId('track-card-0');
    await expect(backendCard).toBeVisible({ timeout: 10_000 });
    await expect(backendCard).toContainText('#70 KAGE Cyber Ninja Boss (Backend V8.7 QA)');
    await page.getByTestId('btn-details-track-0').click();
    const backendQaCard = backendCard.getByTestId('track-qa-card');
    await expect(backendQaCard).toBeVisible();
    await verifyQaStandardsPanel(backendQaCard, 'backend');

    // 1b. Automated WCAG AA (>= 4.5:1) contrast audit on fail value text & warning value text across light, dark, slassgear
    const measureContrast = async locator =>
      locator.evaluate(el => {
        const ctx = document.createElement('canvas').getContext('2d', { willReadFrequently: true });
        const parse = str => {
          ctx.clearRect(0, 0, 1, 1);
          ctx.fillStyle = str;
          ctx.fillRect(0, 0, 1, 1);
          const [r, g, b, a] = ctx.getImageData(0, 0, 1, 1).data;
          return [r, g, b, a / 255];
        };
        const comp = (f, b) => [
          Math.round(f[0] * f[3] + b[0] * (1 - f[3])),
          Math.round(f[1] * f[3] + b[1] * (1 - f[3])),
          Math.round(f[2] * f[3] + b[2] * (1 - f[3])),
        ];
        const layers = [];
        for (let cur = el; cur; cur = cur.parentElement) {
          const c = parse(getComputedStyle(cur).backgroundColor);
          if (c[3] > 0) layers.unshift(c);
          if (c[3] >= 0.999) break;
        }
        let rgb = [255, 255, 255];
        for (const l of layers) rgb = comp(l, rgb);
        return { fg: parse(getComputedStyle(el).color).slice(0, 3), bg: rgb };
      });

    const failValueLocator = backendQaCard
      .getByTestId('qa-check-card-chip_sub_20_75')
      .locator('> div')
      .nth(1);
    const warnValueLocator = backendQaCard
      .getByTestId('qa-check-card-abc_unique_chords')
      .locator('> div')
      .nth(1);
    await expect(failValueLocator).toHaveText('14.2%');
    await expect(warnValueLocator).toHaveText('1');

    for (const theme of ['light', 'dark', 'slassgear']) {
      await pickTheme(page, theme);
      await page.waitForTimeout(150);
      const failSample = await measureContrast(failValueLocator);
      const warnSample = await measureContrast(warnValueLocator);
      const failRatio = contrast(failSample.fg, failSample.bg);
      const warnRatio = contrast(warnSample.fg, warnSample.bg);
      expect(
        failRatio,
        `${theme}:qa-check-card-chip_sub_20_75 fail value contrast ${failRatio.toFixed(2)}`,
      ).toBeGreaterThanOrEqual(4.5);
      expect(
        warnRatio,
        `${theme}:qa-check-card-abc_unique_chords warning value contrast ${warnRatio.toFixed(2)}`,
      ).toBeGreaterThanOrEqual(4.5);
    }
    await pickTheme(page, 'dark');

    // 1c. Verify Client-side fallback derivation (deriveQaChecksAndBars) on historical track-card-1
    await page.getByTestId('btn-details-track-0').click();
    const fallbackCard = page.getByTestId('track-card-1');
    await expect(fallbackCard).toBeVisible();
    await expect(fallbackCard).toContainText('#70 KAGE Cyber Ninja Boss (Fallback Derived QA)');
    await page.getByTestId('btn-details-track-1').click();
    const fallbackQaCard = fallbackCard.getByTestId('track-qa-card');
    await expect(fallbackQaCard).toBeVisible();
    await verifyQaStandardsPanel(fallbackQaCard, 'client-fallback');

    // 2. Verify V9.2 IPC cleanup & contextual online manual link while Track QA Diagnostics Panel remains intact
    const stateHasKnowledge = await page.evaluate(async () => {
      const state = await window.aceStudio.call('state');
      return Object.prototype.hasOwnProperty.call(state || {}, 'knowledge');
    });
    expect(stateHasKnowledge).toBe(false);

    await app().evaluate(({ ipcMain }) => {
      globalThis.v87ExternalUrls = [];
      ipcMain.removeHandler('ace:openExternal');
      ipcMain.handle('ace:openExternal', (_event, url) => {
        globalThis.v87ExternalUrls.push(url);
        return true;
      });
    });

    await page.getByTestId('nav-knowledge').click();
    await expect(page.getByTestId('knowledge-view')).toHaveCount(0);
    await expect(fallbackQaCard).toBeVisible();

    await page.getByTestId('btn-toggle-locale').click();
    await page.getByTestId('nav-knowledge').click();
    expect(await app().evaluate(() => globalThis.v87ExternalUrls)).toEqual([
      'https://slassgear.com/tools/tape-deck/manual/#library-works',
      'https://slassgear.com/en/tools/tape-deck/manual/#library-works',
    ]);
  });
});

test('V9.0 UX Refactor: Focal ComposerBox, Mode Help, Musician Dual Docks & Ghost Slots, Twin Library, Red-Star Markers, DurationFormDialog & Graphical StatusBar', async () => {
  await withApp(
    'v90-ux-refactor',
    async ({ page }) => {
      const measureContrast = async locator =>
        locator.evaluate(el => {
          const ctx = document.createElement('canvas').getContext('2d', { willReadFrequently: true });
          const parse = str => {
            ctx.clearRect(0, 0, 1, 1);
            ctx.fillStyle = str;
            ctx.fillRect(0, 0, 1, 1);
            const [r, g, b, a] = ctx.getImageData(0, 0, 1, 1).data;
            return [r, g, b, a / 255];
          };
          const comp = (f, b) => [
            Math.round(f[0] * f[3] + b[0] * (1 - f[3])),
            Math.round(f[1] * f[3] + b[1] * (1 - f[3])),
            Math.round(f[2] * f[3] + b[2] * (1 - f[3])),
          ];
          const layers = [];
          for (let cur = el; cur; cur = cur.parentElement) {
            const c = parse(getComputedStyle(cur).backgroundColor);
            if (c[3] > 0) layers.unshift(c);
            if (c[3] >= 0.999) break;
          }
          let rgb = [255, 255, 255];
          for (const l of layers) rgb = comp(l, rgb);
          return { fg: parse(getComputedStyle(el).color).slice(0, 3), bg: rgb };
        });

      const surfaceBg = async selector =>
        page.locator(selector).first().evaluate(el => getComputedStyle(el).backgroundColor);

      // 1. Quick Mode: Focal ComposerBox, distinct canvas vs card surface, Mode '?' popover, inline Preset/Duration/BPM/Key popovers, clean footer
      const composer = page.getByTestId('composer-box');
      await expect(composer).toBeVisible();
      expect(await surfaceBg('.studio-canvas-surface')).not.toBe(await surfaceBg('.composer-card-surface'));

      // TakeControls + btn-simple-generate sit inside composer-box, and old 6-card grid is gone
      await expect(composer.getByTestId('composer-takes-btn')).toContainText('×2');
      await expect(composer.getByTestId('btn-simple-generate')).toBeVisible();
      await expect(page.getByTestId('quick-style-grid')).toHaveCount(0);
      await expect(page.getByTestId('quick-style-picker')).toHaveCount(0);

      // Mode '?' help popover opens and explains Instrumental / Vocal / SFX, then closes on Escape
      const modeHelpBtn = page.getByTestId('info-creation-mode');
      await modeHelpBtn.click();
      const modeHelpContent = page.getByTestId('info-creation-mode-content');
      await expect(modeHelpContent).toBeVisible();
      await expect(modeHelpContent).toContainText('纯音乐');
      await expect(modeHelpContent).toContainText('歌曲');
      await expect(modeHelpContent).toContainText('人声');
      await expect(modeHelpContent).toContainText('音效');
      await page.keyboard.press('Escape');
      await expect(modeHelpContent).toBeHidden();

      // Inline Preset popover loads a preset and clears cleanly via inline X
      await page.getByTestId('composer-preset-btn').click();
      const presetPop = page.getByTestId('composer-preset-popover');
      await expect(presetPop).toBeVisible();
      await expect(presetPop.locator('[data-testid^="simple-vibe-"]')).toHaveCount(6);
      await presetPop.locator('[data-testid^="simple-vibe-"]').first().click();
      await expect(presetPop).toBeHidden();
      await expect(page.getByTestId('quick-style-summary')).toBeVisible();
      await expect(page.getByTestId('btn-simple-clear-style')).toBeVisible();
      await page.getByTestId('btn-simple-clear-style').click();
      await expect(page.getByTestId('quick-style-summary')).toBeHidden();

      // Duration / BPM / Key inline popovers work cleanly
      await page.getByTestId('composer-key-btn').click();
      await expect(page.getByTestId('composer-key-popover')).toBeVisible();
      await page.getByTestId('select-key').selectOption('D minor');
      await page.getByTestId('btn-meter-3').click();
      await page.keyboard.press('Escape');
      await expect(page.getByTestId('composer-key-btn')).toContainText('3/4');
      await expect(page.getByTestId('modified-mark-keyscale')).toBeVisible();
      // Reset Key & Meter
      await page.getByTestId('composer-key-btn').click();
      await page.getByTestId('reset-key-meter').click();
      await page.keyboard.press('Escape');
      await expect(page.getByTestId('modified-mark-keyscale')).toBeHidden();

      // 2. In-place red '*' markers (NO changed-settings summary card) + single-item reset
      await setComposerBpm(page, '132');
      await expect(page.getByTestId('modified-mark-bpm')).toBeVisible();
      await expect(page.getByTestId('changed-settings')).toHaveCount(0);

      await page.getByTestId('btn-quick-more').click();
      await page.getByTestId('select-advanced-format').selectOption('flac');
      await expect(page.getByTestId('composer-more-modified')).toBeVisible();
      await expect(page.getByTestId('modified-mark-format')).toBeVisible();
      await page.getByTestId('quick-engine-params-toggle').click();
      await page.getByTestId('input-cfgScale').fill('4.5');
      await expect(page.getByTestId('modified-mark-cfgScale')).toBeVisible();
      await expect(page.getByTestId('modified-mark-engine-params')).toBeVisible();
      await expect(page.getByTestId('changed-settings')).toHaveCount(0);

      // Single-item reset clears cfgScale's red '*' while format & bpm stay marked
      await page.getByTestId('reset-cfgScale').click();
      await expect(page.getByTestId('modified-mark-cfgScale')).toBeHidden();
      await expect(page.getByTestId('modified-mark-format')).toBeVisible();
      await expect(page.getByTestId('modified-mark-bpm')).toBeVisible();

      // 3. 3-Theme Surface Contrast & ModifiedStar WCAG AA (>= 4.5:1) spot-check
      for (const theme of ['dark', 'light', 'slassgear']) {
        await pickTheme(page, theme);
        await page.waitForTimeout(150);
        const canvasColor = await surfaceBg('.studio-canvas-surface');
        const cardColor = await surfaceBg('.composer-card-surface');
        expect(canvasColor, `${theme}: canvas vs composer card background must differ`).not.toBe(cardColor);

        const starSample = await measureContrast(page.getByTestId('modified-mark-bpm'));
        const starRatio = contrast(starSample.fg, starSample.bg);
        expect(starRatio, `${theme}:modified-mark-bpm contrast ${starRatio.toFixed(2)}`).toBeGreaterThanOrEqual(4.5);

        const formatStarSample = await measureContrast(page.getByTestId('modified-mark-format'));
        const formatStarRatio = contrast(formatStarSample.fg, formatStarSample.bg);
        expect(
          formatStarRatio,
          `${theme}:modified-mark-format contrast ${formatStarRatio.toFixed(2)}`,
        ).toBeGreaterThanOrEqual(4.5);
      }
      await pickTheme(page, 'dark');
      await page.getByTestId('btn-quick-more').click();

      // 4. Graphical StatusBar: unified Engine+GPU pill hides "ACE-Music" text until opened, upward popovers close on Escape
      const statusBar = page.getByTestId('status-bar');
      await expect(statusBar).toBeVisible();
      await expect(page.getByTestId('status-engine-btn')).not.toContainText('ACE-Music');
      const engineBtnTitle = await page.getByTestId('status-engine-btn').getAttribute('title');
      expect(engineBtnTitle || '').not.toContain('ACE-Music');
      await expect(page.getByTestId('status-gpu-btn')).toHaveCount(0);
      const statusBarBox = await statusBar.boundingBox();
      expect(statusBarBox).toBeTruthy();

      for (const triggerId of ['status-engine-btn', 'status-library-btn', 'status-modified-indicator']) {
        await page.getByTestId(triggerId).click();
        const pop = page.getByTestId(`${triggerId}-popover`);
        await expect(pop).toBeVisible();
        if (triggerId === 'status-engine-btn') {
          await expect(pop).toContainText('ACE-Music');
        }
        const popBox = await pop.boundingBox();
        expect(popBox && popBox.y + popBox.height).toBeLessThanOrEqual(statusBarBox.y + 2);
        await page.keyboard.press('Escape');
        await expect(pop).toBeHidden();
      }

      // 5. Musician Mode on 1280x800: BOTH module-dock (3 tabs) AND inspector (Takes tab) OPEN by default + Ghost Slots
      await page.getByTestId('mode-switch-pro').click();
      await expect(page.getByTestId('studio-view')).toBeVisible();

      const dock = page.getByTestId('module-dock');
      await expect(dock).toBeVisible();
      await expect(page.getByTestId('dock-tab-sound')).toBeVisible();
      await expect(page.getByTestId('dock-tab-color')).toBeVisible();
      await expect(page.getByTestId('dock-tab-form')).toBeVisible();
      await expect(page.getByTestId('select-add-target')).toHaveCount(0);

      await expect(page.getByTestId('inspector')).toBeVisible();
      await expect(page.getByTestId('drawer-tab-takes')).toHaveAttribute('aria-selected', 'true');

      // Global blocks empty CTA -> click -> add 1st block -> empty CTA disappears & inline ghost chip appears -> add 2nd block
      const globalBlocks = page.getByTestId('global-drop-zone').locator('[data-block]');
      await expect(globalBlocks).toHaveCount(0);
      const emptyCta = page.getByTestId('global-blocks-empty-cta');
      await expect(emptyCta).toBeVisible();
      await emptyCta.click();
      await expect(page.getByTestId('global-blocks-empty-cta-popover')).toBeVisible();
      await page.getByTestId('slot-quick-add-search').fill('piano');
      await page.getByTestId('slot-quick-add-search').press('Enter');
      await expect(globalBlocks).toHaveCount(1);
      await expect(emptyCta).toBeHidden();

      const ghostGlobal = page.getByTestId('btn-ghost-add-global');
      await expect(ghostGlobal).toBeVisible();
      await ghostGlobal.click();
      await expect(page.getByTestId('btn-ghost-add-global-popover')).toBeVisible();
      await page.getByTestId('slot-quick-add-search').fill('bass');
      await page.getByTestId('slot-quick-add-search').press('Enter');
      await expect(globalBlocks).toHaveCount(2);
      await page.keyboard.press('Escape');
      await expect(page.getByTestId('btn-ghost-add-global-popover')).toBeHidden();

      // Clicking a module in the left dock opens a target-lane popup (Whole Song + Stages) instead of a fixed dropdown
      await page.getByTestId('dock-sound-toggle-rhythm').click();
      const firstRhythmRow = page.locator('[data-testid^="dock-inst-rhythm-"]').first();
      await expect(firstRhythmRow).toBeVisible();
      await firstRhythmRow.click();
      const targetPop = page.getByTestId('dock-add-target-popover');
      await expect(targetPop).toBeVisible();
      await expect(page.getByTestId('dock-add-target-global')).toBeVisible();
      await expect(page.getByTestId('dock-add-target-stage-0')).toBeVisible();
      await page.getByTestId('dock-add-target-global').click();
      await expect(targetPop).toBeHidden();
      await expect(globalBlocks).toHaveCount(3);

      // Stage master-detail panel empty CTA is visible without hovering
      await expectUnifiedSectionsCard(page);
      await expect(page.getByTestId('active-stage-empty-cta')).toBeVisible();

      // 6. DurationFormDialog (Keep + Apply) + input-duration typing '180' without mid-typing hijack
      const stageCards = page.getByTestId('stage-row').locator('[data-stage]');
      const initialStageCount = await stageCards.count();
      expect(initialStageCount).toBeGreaterThanOrEqual(5);

      // Trigger mismatch (6 stages -> 30s) -> click Keep Form
      await setComposerDuration(page, 'btn-dur-30', 'keep');
      await expect(page.getByTestId('composer-duration-btn')).toContainText('30s');
      expect(await stageCards.count()).toBe(initialStageCount);

      // Trigger again (change to 90s then back to 30s) -> click Apply Recommended Form -> shorter stage count, 30s preserved
      await setComposerDuration(page, 'btn-dur-90', 'keep-if-shown');
      await setComposerDuration(page, 'btn-dur-30', 'apply');
      await expect(page.getByTestId('composer-duration-btn')).toContainText('30s');
      const shortStageCount = await stageCards.count();
      expect(shortStageCount).toBeLessThan(initialStageCount);

      // Typing '180' in input-duration must NOT hijack focus mid-typing and only commits on Enter
      await page.getByTestId('composer-duration-btn').click();
      const durInput = page.getByTestId('input-duration');
      await expect(durInput).toBeVisible();
      await durInput.click();
      await page.keyboard.press('Control+a');
      await page.keyboard.press('Backspace');
      await durInput.pressSequentially('180');
      await expect(durInput).toBeFocused();
      await expect(durInput).toHaveValue('180');
      await expect(page.getByTestId('duration-form-dialog')).toBeHidden();
      await durInput.press('Enter');
      await expect(page.getByTestId('duration-form-dialog')).toBeVisible();
      await page.getByTestId('btn-duration-apply-form').click();
      await expect(page.getByTestId('duration-form-dialog')).toBeHidden();
      await expect(page.getByTestId('composer-duration-btn')).toContainText('180s');
      expect(await stageCards.count()).toBeGreaterThan(shortStageCount);

      // 7. Unified Library Twin First-Class Citizens
      await page.getByTestId('nav-library').click();
      await expect(page.getByTestId('library-view')).toBeVisible();
      await expect(page.getByTestId('template-tab-builtin')).toHaveAttribute('aria-selected', 'true');
      await expect(page.getByTestId('template-subbar-builtin')).toBeVisible();
      await expect(page.getByTestId('template-category-rail').locator('[data-testid^="template-cat-"]')).toHaveCount(9);
      await expect(page.getByTestId('mood-color-filter').locator('[data-testid^="mood-filter-"]')).toHaveCount(9);

      // Switch to Online tab: showcases + Compare + V7.2 + 8 categories & 8 moods
      await page.getByTestId('template-tab-online').click();
      await expect(page.getByTestId('template-tab-online')).toHaveAttribute('aria-selected', 'true');
      await expect(page.getByTestId('template-subbar-online')).toBeVisible();
      await expect(page.getByTestId('btn-view-compare')).toBeVisible();
      await expect(page.getByTestId('btn-view-v72')).toBeVisible();
      await expect(page.getByTestId('unified-showcases-section')).toBeVisible();
      await expect(page.getByTestId('template-category-rail').locator('[data-testid^="template-cat-"]')).toHaveCount(9);
      await expect(page.getByTestId('mood-color-filter').locator('[data-testid^="mood-filter-"]')).toHaveCount(9);

      // Cross-source global search displays BOTH unified-presets-section and unified-showcases-section
      await page.getByTestId('template-modal-search').fill('8-bit');
      await expect(page.getByTestId('unified-presets-section')).toBeVisible();
      await expect(page.getByTestId('unified-showcases-section')).toBeVisible();
    },
    { width: 1280, height: 800 },
  );
});

test('V9.1 UX Polish: First-Visit Guide Modal, Default Sections, Master-Detail Stages, Blueprint Migration Confirm, Two-Row ComposerBox & StatusBar/PlayerDock Alignment', async () => {
  await withApp(
    'v91-ux-polish',
    async ({ page, app, restart }) => {
      const installExternalSpy = async () => {
        await app().evaluate(({ ipcMain }) => {
          globalThis.v91ExternalUrls = [];
          ipcMain.removeHandler('ace:openExternal');
          ipcMain.handle('ace:openExternal', (_event, url) => {
            globalThis.v91ExternalUrls.push(url);
            return true;
          });
        });
      };
      await installExternalSpy();

      // 1. First-visit musician-guide-modal (showMusicianGuide: true)
      await page.getByTestId('mode-switch-pro').click();
      const guideModal = page.getByTestId('musician-guide-modal');
      await expect(guideModal).toBeVisible();
      const manualBtn = page.getByTestId('btn-open-online-manual');
      await expect(manualBtn).toBeVisible();
      await manualBtn.click();
      await expect(guideModal).toBeHidden();
      expect(await app().evaluate(() => globalThis.v91ExternalUrls)).toEqual([
        'https://slassgear.com/tools/tape-deck/manual/#musician',
      ]);

      // Verify English locale MusicianGuideModal opens EN #musician anchor
      await page.getByTestId('mode-switch-simple').click();
      await expect(page.getByTestId('simple-prompt-input')).toBeVisible();
      await page.evaluate(() => window.localStorage.removeItem('tape-deck:musician-guide-seen-v1'));
      await page.getByTestId('btn-toggle-locale').click();
      await page.getByTestId('mode-switch-pro').click();
      await expect(guideModal).toBeVisible();
      await page.getByTestId('btn-open-online-manual').click();
      await expect(guideModal).toBeHidden();
      expect(await app().evaluate(() => globalThis.v91ExternalUrls)).toEqual([
        'https://slassgear.com/tools/tape-deck/manual/#musician',
        'https://slassgear.com/en/tools/tape-deck/manual/#musician',
      ]);
      await page.getByTestId('btn-toggle-locale').click();

      // Already seen -> re-switching back to Musician Mode stays hidden
      await page.getByTestId('mode-switch-simple').click();
      await expect(page.getByTestId('simple-prompt-input')).toBeVisible();
      await page.getByTestId('mode-switch-pro').click();
      await expect(page.getByTestId('studio-view')).toBeVisible();
      await expect(guideModal).toBeHidden();

      // Reset flag while on Quick Mode, then enter Musician Mode -> verify dismiss button ("开始创作") + persistence across re-switch & full app restart
      await page.getByTestId('mode-switch-simple').click();
      await expect(page.getByTestId('simple-prompt-input')).toBeVisible();
      await page.evaluate(() => window.localStorage.removeItem('tape-deck:musician-guide-seen-v1'));
      await page.getByTestId('mode-switch-pro').click();
      await expect(page.getByTestId('studio-view')).toBeVisible();
      await expect(guideModal).toBeVisible();
      await page.getByTestId('btn-dismiss-musician-guide').click();
      await expect(guideModal).toBeHidden();
      expect(await page.evaluate(() => window.localStorage.getItem('tape-deck:musician-guide-seen-v1'))).toBe('1');

      await page.getByTestId('mode-switch-simple').click();
      await expect(page.getByTestId('simple-prompt-input')).toBeVisible();
      await page.getByTestId('mode-switch-pro').click();
      await expect(page.getByTestId('studio-view')).toBeVisible();
      await expect(guideModal).toBeHidden();

      page = await restart();
      await expect(page.getByTestId('studio-view')).toBeVisible();
      await expect(page.getByTestId('musician-guide-modal')).toBeHidden();

      // 2. Musician default sections visible immediately + no reverse entry on canvas
      await expectUnifiedSectionsCard(page);
      await expect(page.getByTestId('btn-reveal-stages')).toHaveCount(0);
      await expect(page.getByTestId('btn-pro-reverse-audio')).toHaveCount(0);
      await expect(page.getByTestId('start-audio')).toHaveCount(0);
      await expect(page.getByTestId('musician-starts')).toHaveCount(0);
      await expect(page.getByTestId('mode-switch-reverse')).toBeVisible();

      // 3. Master-Detail active stage blocks
      await expect(page.getByTestId('stage-header-0')).toHaveAttribute('aria-pressed', 'true');
      const activePanel = page.getByTestId('active-stage-panel');
      const activeBlocks = activePanel.locator('[data-block]');
      await expect(activeBlocks).toHaveCount(0);

      const quickAddInActiveStage = async (triggerTestId, query) => {
        await activePanel.evaluate(el => el.scrollIntoView({ block: 'center' }));
        const trigger = page.getByTestId(triggerTestId);
        await expect(trigger).toBeVisible();
        await trigger.evaluate(el => el.scrollIntoView({ block: 'center' }));
        await page.evaluate(
          () => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))),
        );
        await trigger.click();
        const popover = page.getByTestId(`${triggerTestId}-popover`);
        await expect(popover).toBeVisible();
        const search = popover.getByTestId('slot-quick-add-search');
        await expect(search).toBeVisible();
        await expect(search).toBeFocused();
        await search.fill(query);
        await expect(search).toHaveValue(query);
        await search.press('Enter');
      };

      // Add 1st block via active-stage-empty-cta -> empty CTA hides & btn-ghost-add-active-stage appears
      const stageEmptyCta = page.getByTestId('active-stage-empty-cta');
      await quickAddInActiveStage('active-stage-empty-cta', 'piano');
      await expect(activeBlocks).toHaveCount(1);
      await expect(stageEmptyCta).toBeHidden();
      await expect(page.getByTestId('stage-block-count-0')).toHaveText('1');
      // Wait for the 75ms-debounced compileComposition() to mount the arrangement-arc banner above
      // stage-row before opening the next popover; otherwise Chromium's scroll anchoring fires a
      // scroll event on the canvas mid-interaction and dismisses SlotQuickAddPopover.
      await expect(page.getByTestId('timeline-arrangement-arc')).toBeVisible();

      // Add 2nd block via btn-ghost-add-active-stage
      await quickAddInActiveStage('btn-ghost-add-active-stage', 'flute');
      await expect(activeBlocks).toHaveCount(2);
      await expect(page.getByTestId('stage-block-count-0')).toHaveText('2');
      await page.keyboard.press('Escape');
      await expect(page.getByTestId('btn-ghost-add-active-stage-popover')).toBeHidden();

      // Switch to stage 1 -> active-stage-panel switches cleanly to stage 1's empty state
      await page.getByTestId('stage-header-1').click();
      await expect(page.getByTestId('stage-header-1')).toHaveAttribute('aria-pressed', 'true');
      await expect(page.getByTestId('stage-header-0')).toHaveAttribute('aria-pressed', 'false');
      await expect(activeBlocks).toHaveCount(0);
      await expect(page.getByTestId('active-stage-empty-cta')).toBeVisible();

      // Switch back to stage 0 -> 2 blocks still there
      await page.getByTestId('stage-header-0').click();
      await expect(page.getByTestId('stage-header-0')).toHaveAttribute('aria-pressed', 'true');
      await expect(activeBlocks).toHaveCount(2);

      // 4. Blueprint migration confirmation & loss warning (6-stage -> 4-stage loss warning, then 4-stage -> 6-stage zero-loss auto-migrate)
      // Place 1 block each on middle stages 1, 2, 3 so shrinking 6 stages -> 4 stages (`short-clip`) drops at least 1 stage's block
      for (const [stageIdx, query] of [
        [1, 'violin'],
        [2, 'guitar'],
        [3, 'cello'],
      ]) {
        await page.getByTestId(`stage-header-${stageIdx}`).click();
        await quickAddInActiveStage('active-stage-empty-cta', query);
        await expect(activeBlocks).toHaveCount(1);
        await page.keyboard.press('Escape');
      }

      // Open dock-tab-form and click 4-stage short-clip blueprint
      await page.getByTestId('dock-tab-form').click();
      await page.getByTestId('btn-blueprint-short-clip').click();
      const formDialog = page.getByTestId('duration-form-dialog');
      await expect(formDialog).toBeVisible();
      await expect(page.getByTestId('form-migration-loss-warning')).toBeVisible();
      await page.getByTestId('btn-duration-apply-form').click();
      await expect(formDialog).toBeHidden();

      // Verify matched blocks migrated cleanly (Intro kept 2 blocks; Theme A & Climax received 2 middle stages' blocks)
      await expect(page.getByTestId('stage-row').locator('[data-stage]')).toHaveCount(4);
      await expect(page.getByTestId('stage-block-count-0')).toHaveText('2');
      await expect(page.getByTestId('stage-block-count-1')).toHaveText('1');
      await expect(page.getByTestId('stage-block-count-2')).toHaveText('1');

      // Switch to larger blueprint (6-stage game-bgm-loop) -> zero-loss form-migration-auto-info shown
      await page.getByTestId('btn-blueprint-game-bgm-loop').click();
      await expect(formDialog).toBeVisible();
      await expect(page.getByTestId('form-migration-auto-info')).toBeVisible();
      await expect(page.getByTestId('form-migration-loss-warning')).toHaveCount(0);
      await page.getByTestId('btn-duration-apply-form').click();
      await expect(formDialog).toBeHidden();
      await expect(page.getByTestId('stage-row').locator('[data-stage]')).toHaveCount(6);
      await expect(page.getByTestId('stage-block-count-0')).toHaveText('2');

      // 5. Two-row ComposerBox controls (Musician & Quick)
      const verifyTwoRowComposer = async variant => {
        const isQuick = variant === 'quick';
        const paramsRow = page.getByTestId('composer-params-row');
        const genRow = page.getByTestId('composer-generate-row');
        await expect(paramsRow).toBeVisible();
        await expect(genRow).toBeVisible();

        await expect(paramsRow.getByTestId('composer-mode-btn')).toBeVisible();
        await expect(paramsRow.getByTestId('info-creation-mode')).toBeVisible();
        await expect(paramsRow.getByTestId('composer-preset-btn')).toBeVisible();
        await expect(paramsRow.getByTestId('composer-duration-btn')).toBeVisible();
        if (isQuick) {
          await expect(paramsRow.getByTestId('btn-simple-reverse-audio')).toBeVisible();
        } else {
          await expect(paramsRow.getByTestId('btn-simple-reverse-audio')).toHaveCount(0);
        }

        const advBtn = paramsRow.getByTestId(isQuick ? 'btn-quick-more' : 'btn-open-output-drawer');
        await expect(advBtn).toBeVisible();
        const advText = (await advBtn.innerText()).replace(/\*/g, '').trim();
        expect(advText, `${variant}: advanced settings button must be icon-only (no "更多")`).toBe('');
        await expect(advBtn.locator('svg')).toHaveCount(1);

        const durationBox = await paramsRow.getByTestId('composer-duration-btn').boundingBox();
        const advBox = await advBtn.boundingBox();
        expect(durationBox && advBox).toBeTruthy();
        expect(advBox.x, `${variant}: advanced icon sits at far right`).toBeGreaterThan(
          durationBox.x + durationBox.width,
        );

        const paramsBox = await paramsRow.boundingBox();
        const genRowBox = await genRow.boundingBox();
        expect(paramsBox && genRowBox).toBeTruthy();
        expect(genRowBox.y, `${variant}: generate row sits below params row`).toBeGreaterThanOrEqual(
          paramsBox.y + paramsBox.height - 2,
        );

        // Ensure take count is 2 so both composer-takes-btn and composer-strategy-btn are visible
        await selectTakeCount(page, 2);
        const takesBtn = genRow.getByTestId('composer-takes-btn');
        const strategyBtn = genRow.getByTestId('composer-strategy-btn');
        const genBtn = genRow.getByTestId(isQuick ? 'btn-simple-generate' : 'btn-generate');
        await expect(takesBtn).toBeVisible();
        await expect(takesBtn).toContainText('×2');
        await expect(strategyBtn).toBeVisible();
        await expect(genBtn).toBeVisible();

        const takesBox = await takesBtn.boundingBox();
        const strategyBox = await strategyBtn.boundingBox();
        const genBtnBox = await genBtn.boundingBox();
        expect(takesBox && strategyBox && genBtnBox).toBeTruthy();
        expect(strategyBox.x).toBeGreaterThan(takesBox.x);
        expect(genBtnBox.x, `${variant}: Generate button is right-aligned`).toBeGreaterThan(
          strategyBox.x + strategyBox.width,
        );
      };

      await verifyTwoRowComposer('musician');
      await page.getByTestId('mode-switch-simple').click();
      await verifyTwoRowComposer('quick');

      // 6. StatusBar & PlayerDock pixel alignment (<= 3px tolerance left & right)
      const statusEngineBox = await page.getByTestId('status-engine-btn').boundingBox();
      const playerMedallionBox = await page
        .getByTestId('player-dock')
        .locator('> div')
        .first()
        .locator('> div')
        .first()
        .boundingBox();
      expect(statusEngineBox && playerMedallionBox).toBeTruthy();
      expect(
        Math.abs(statusEngineBox.x - playerMedallionBox.x),
        `StatusBar left (${statusEngineBox.x}) vs PlayerDock medallion left (${playerMedallionBox.x})`,
      ).toBeLessThanOrEqual(3);

      const rightmostVisibleEdge = async testId =>
        page.getByTestId(testId).evaluate(root => {
          let maxRight = -Infinity;
          for (const el of root.querySelectorAll('*')) {
            const rect = el.getBoundingClientRect();
            const style = getComputedStyle(el);
            if (rect.width > 0 && rect.height > 0 && style.visibility !== 'hidden' && style.display !== 'none') {
              if (rect.right > maxRight) maxRight = rect.right;
            }
          }
          return maxRight;
        });

      const statusRight = await rightmostVisibleEdge('status-bar');
      const playerRight = await rightmostVisibleEdge('player-dock');
      expect(
        Math.abs(statusRight - playerRight),
        `StatusBar right (${statusRight}) vs PlayerDock right (${playerRight})`,
      ).toBeLessThanOrEqual(3);
    },
    { width: 1360, height: 860 },
    {},
    { showMusicianGuide: true },
  );
});

test('V9.3 Song Reverse: external original audio playback (200/206) + local AI refine progress, elapsed timer & completion highlight', async () => {
  const { mkdtempSync, realpathSync } = await import('node:fs');
  const os = await import('node:os');
  // The worker answers with the long path; the temporary folder of a Windows runner is a short one (RUNNER~1).
  const externalDir = realpathSync.native(mkdtempSync(path.join(os.tmpdir(), 'tape-deck-external-ref-')));
  const externalWav = path.join(externalDir, 'external-kage-ost.wav');
  // Generate a valid 12-second 11025 Hz mono PCM WAV (music duration, not SFX) strictly outside TAPE_DECK_HOME & showcaseDir
  const sampleRate = 11025;
  const numSamples = sampleRate * 12;
  const dataBytes = numSamples * 2;
  const buf = Buffer.alloc(44 + dataBytes);
  buf.write('RIFF', 0);
  buf.writeUInt32LE(36 + dataBytes, 4);
  buf.write('WAVE', 8);
  buf.write('fmt ', 12);
  buf.writeUInt32LE(16, 16);
  buf.writeUInt16LE(1, 20);
  buf.writeUInt16LE(1, 22);
  buf.writeUInt32LE(sampleRate, 24);
  buf.writeUInt32LE(sampleRate * 2, 28);
  buf.writeUInt16LE(2, 32);
  buf.writeUInt16LE(16, 34);
  buf.write('data', 36);
  buf.writeUInt32LE(dataBytes, 40);
  for (let i = 0; i < numSamples; i++) {
    const freq = i % sampleRate < sampleRate / 2 ? 440 : 523.25;
    const s = Math.round(Math.sin((2 * Math.PI * freq * i) / sampleRate) * 8000);
    buf.writeInt16LE(s, 44 + i * 2);
  }
  writeFileSync(externalWav, buf);

  try {
    await withApp('v93-reverse-play-and-refine', async ({ app, page }) => {
      // 1. Mock native file dialog to return the external WAV outside TAPE_DECK_HOME + expose mocked agy CLI & progress stream
      await app().evaluate(({ ipcMain }, wavPath) => {
        const origChoose = ipcMain._invokeHandlers.get('ace:choose');
        ipcMain.removeHandler('ace:choose');
        ipcMain.handle('ace:choose', async (event, kind, opts) => {
          if (kind === 'audioFile') return wavPath;
          return origChoose(event, kind, opts);
        });

        const origCall = ipcMain._invokeHandlers.get('ace:call');
        const mockedCaps = {
          cli: { available: [{ id: 'agy', name: 'Antigravity CLI', binary: '/usr/bin/agy' }], preferred: 'agy', checked: ['agy', 'claude', 'codex'] },
          tagger: { onnx_ready: true, runtime_ready: true, model_size_mb: 20, engine: 'onnx-panns' },
        };
        ipcMain.removeHandler('ace:call');
        ipcMain.handle('ace:call', async (event, method, params) => {
          if (method === 'style.capabilities') {
            return { ok: true, data: mockedCaps };
          }
          if (method === 'style.reverse' && (params?.provider_override === 'cli' || params?.cli_override === 'agy')) {
            const base = await origCall(event, method, { audio_path: params.audio_path });
            if (!event.sender.isDestroyed()) event.sender.send('ace:reverseProgress', { stage: 'onnx' });
            await new Promise(r => setTimeout(r, 250));
            if (!event.sender.isDestroyed()) event.sender.send('ace:reverseProgress', { stage: 'cli', engine: 'agy' });
            await new Promise(r => setTimeout(r, 1150));
            if (!event.sender.isDestroyed()) event.sender.send('ace:reverseProgress', { stage: 'fuse', engine: 'agy' });
            await new Promise(r => setTimeout(r, 150));
            return {
              ok: true,
              data: {
                ...base.data,
                analyzer: 'cli:agy+mir',
                cli_used: 'agy',
                multimodal_error: null,
                prompt_zh: '由 agy 深度精析后的 8-bit 忍者动作 BGM 描述',
                prompt_en: 'Refined by agy: high-energy 8-bit ninja action BGM',
              },
            };
          }
          const res = await origCall(event, method, params);
          if (method === 'state' && res?.ok && res.data?.setup) {
            res.data.setup.reverse_capabilities = mockedCaps;
          }
          return res;
        });
      }, externalWav);

      // Switch to Song Reverse and pick the external audio file
      await page.getByTestId('mode-switch-reverse').click();
      await expect(page.getByTestId('reverse-view')).toBeVisible();
      await page.getByTestId('btn-reverse-choose-file').click();
      await expect(page.getByTestId('btn-reverse-play-ref')).toBeVisible({ timeout: 20_000 });

      // Verify music-asset:// serves external reference audio with HTTP 200 AND 206 Range + CORS
      const assetChecks = await page.evaluate(async wavPath => {
        const url = window.aceStudio.assetUrl(wavPath);
        const full = await fetch(url);
        const ranged = await fetch(url, { headers: { Range: 'bytes=0-63' } });
        return {
          fullStatus: full.status,
          fullCors: full.headers.get('access-control-allow-origin'),
          fullBytes: (await full.arrayBuffer()).byteLength,
          rangedStatus: ranged.status,
          rangedCors: ranged.headers.get('access-control-allow-origin'),
          rangedBytes: (await ranged.arrayBuffer()).byteLength,
        };
      }, externalWav);
      expect(assetChecks.fullStatus).toBe(200);
      expect(assetChecks.fullCors).toBe('*');
      expect(assetChecks.fullBytes).toBe(buf.byteLength);
      expect(assetChecks.rangedStatus).toBe(206);
      expect(assetChecks.rangedCors).toBe('*');
      expect(assetChecks.rangedBytes).toBe(64);

      // Clicking Play loads real metadata on the <audio> element with zero error
      await page.getByTestId('btn-reverse-play-ref').click();
      await expect
        .poll(
          () =>
            page.evaluate(() => {
              const el = document.querySelector('audio');
              return el
                ? { ready: el.readyState >= 1 && el.duration > 10, error: el.error?.code ?? null }
                : null;
            }),
          { timeout: 10_000 },
        )
        .toEqual({ ready: true, error: null });

      // 2. Local AI refine (agy): verify live progress banner, spinning loader, elapsed time & completion flash border
      await page.getByTestId('btn-reverse-more').click();
      const cliBtn = page.getByTestId('btn-reverse-use-local-cli');
      await expect(cliBtn).toBeVisible({ timeout: 10_000 });
      await cliBtn.click();

      // Immediately shows live progress banner with stage, elapsed timer & active button label
      const progressBanner = page.getByTestId('reverse-refine-progress');
      await expect(progressBanner).toBeVisible({ timeout: 5_000 });
      await expect(progressBanner).toContainText(/agy/);
      await expect(page.getByTestId('reverse-elapsed-time')).toContainText(/已用 \d+s|Elapsed \d+s/);
      await expect(cliBtn).toContainText(/精析|Refining/);

      // Upon completion: Step 2 & Step 3 receive highlight flash border + done badge + updated engine badge
      await expect(progressBanner).toBeHidden({ timeout: 10_000 });
      await expect(page.getByTestId('reverse-step-2')).toHaveClass(/reverse-updated-flash/);
      await expect(page.getByTestId('reverse-step-3')).toHaveClass(/reverse-updated-flash/);
      await expect(page.getByTestId('reverse-refine-done-badge')).toBeVisible();
      await expect(page.getByTestId('reverse-refine-done-badge')).toContainText(/agy/);
      await expect(page.getByTestId('reverse-engine-badge')).toContainText(/agy/);
    });
  } finally {
    safeCleanup(externalDir);
  }
});

test('V9.4 StatusBar Engine popover: direct Start Engine when configured, setup guidance only when env missing', async () => {
  await withApp('v94-statusbar-start-engine', async ({ app, page }) => {
    // 1. Environment ready (can_start: true) but engine stopped -> shows "启动引擎" button and starts directly without leaving Studio
    await app().evaluate(({ ipcMain }) => {
      const origCall = ipcMain._invokeHandlers.get('ace:call');
      globalThis.v94Phase = 'stopped-ready-env';
      globalThis.v94StartCalls = 0;
      ipcMain.removeHandler('ace:call');
      ipcMain.handle('ace:call', async (event, method, params) => {
        if (method === 'setup.serviceStart') {
          globalThis.v94StartCalls += 1;
          await new Promise(r => setTimeout(r, 350));
          globalThis.v94Phase = 'running';
          const res = await origCall(event, 'state', {});
          if (res?.ok && res.data?.setup) {
            res.data.setup.fixture_mode = false;
            res.data.setup.ready_to_generate = true;
            res.data.setup.can_start = true;
            res.data.setup.service_running = true;
            res.data.setup.service_readiness = 'ready';
          }
          return res;
        }
        const res = await origCall(event, method, params);
        if (method === 'state' && res?.ok && res.data?.setup) {
          res.data.setup.fixture_mode = false;
          if (globalThis.v94Phase === 'stopped-ready-env') {
            res.data.setup.ready_to_generate = false;
            res.data.setup.can_start = true;
            res.data.setup.service_running = false;
            res.data.setup.service_readiness = 'stopped';
          } else if (globalThis.v94Phase === 'needs-setup') {
            res.data.setup.ready_to_generate = false;
            res.data.setup.can_start = false;
            res.data.setup.service_running = false;
            res.data.setup.service_readiness = 'stopped';
          } else {
            res.data.setup.ready_to_generate = true;
            res.data.setup.can_start = true;
            res.data.setup.service_running = true;
            res.data.setup.service_readiness = 'ready';
          }
        }
        return res;
      });
    });

    // Wait for next state poll to reflect stopped-ready-env
    await expect(page.getByTestId('status-engine-alert-icon')).toBeVisible({ timeout: 10_000 });
    await page.getByTestId('status-engine-btn').click();
    const pop = page.getByTestId('status-engine-btn-popover');
    await expect(pop).toBeVisible();
    const startBtn = page.getByTestId('status-engine-start-btn');
    await expect(startBtn).toBeVisible();
    await expect(startBtn).toContainText(/启动引擎|Start Engine/);
    await expect(page.getByTestId('status-engine-setup-hint')).toHaveCount(0);
    await expect(page.getByTestId('status-engine-open-settings')).toHaveCount(0);

    // Click Start Engine -> shows live starting state, stays on Studio, transitions to Ready
    await startBtn.click();
    await expect(startBtn).toContainText(/正在启动引擎|Starting Engine/);
    await expect(startBtn).toHaveCount(0, { timeout: 10_000 });
    expect(await app().evaluate(() => globalThis.v94StartCalls)).toBe(1);
    await expect(page.getByTestId('settings-view')).toHaveCount(0);
    await page.keyboard.press('Escape');

    // 2. Environment missing (can_start: false) -> hides Start Engine, shows setup hint & guides to Engine settings
    await app().evaluate(() => {
      globalThis.v94Phase = 'needs-setup';
    });
    await expect(page.getByTestId('status-engine-alert-icon')).toBeVisible({ timeout: 10_000 });
    await page.getByTestId('status-engine-btn').click();
    await expect(pop).toBeVisible();
    await expect(page.getByTestId('status-engine-start-btn')).toHaveCount(0);
    await expect(page.getByTestId('status-engine-setup-hint')).toBeVisible();
    const setupBtn = page.getByTestId('status-engine-open-settings');
    await expect(setupBtn).toContainText(/前往配置环境与引擎|Set Up Environment/);
    await setupBtn.click();
    await expect(page.getByTestId('settings-view')).toBeVisible();
    await expect(page.getByTestId('settings-panel-engine')).toBeVisible();
  });
});

test('V9.5 Faithful EngineStatusBanner across stopped, partial, failed & not-deployed states', async () => {
  await withApp('v95-faithful-engine-banner', async ({ app, page }) => {
    await app().evaluate(({ ipcMain }) => {
      const origCall = ipcMain._invokeHandlers.get('ace:call');
      globalThis.v95Mode = 'stopped';
      globalThis.v95Starts = 0;
      ipcMain.removeHandler('ace:call');
      ipcMain.handle('ace:call', async (event, method, params) => {
        if (method === 'setup.serviceStart') {
          globalThis.v95Starts += 1;
          globalThis.v95Mode = 'ready';
          const res = await origCall(event, 'state', {});
          if (res?.ok && res.data?.setup) {
            res.data.setup.fixture_mode = false;
            res.data.setup.ready_to_generate = true;
            res.data.setup.can_start = true;
            res.data.setup.binary_ready = true;
            res.data.setup.runtime_ready = true;
            res.data.setup.models_ready = true;
            res.data.setup.service_running = true;
            res.data.setup.service_readiness = 'ready';
          }
          return res;
        }
        const res = await origCall(event, method, params);
        if (method === 'state' && res?.ok && res.data?.setup) {
          res.data.setup.fixture_mode = false;
          const m = globalThis.v95Mode;
          if (m === 'stopped') {
            Object.assign(res.data.setup, {
              ready_to_generate: false,
              can_start: true,
              binary_ready: true,
              runtime_ready: true,
              models_ready: true,
              service_running: false,
              service_readiness: 'stopped',
            });
          } else if (m === 'partial') {
            Object.assign(res.data.setup, {
              ready_to_generate: false,
              can_start: false,
              binary_ready: true,
              runtime_ready: false,
              models_ready: true,
              service_running: false,
              service_readiness: 'stopped',
            });
          } else if (m === 'failed') {
            Object.assign(res.data.setup, {
              ready_to_generate: false,
              can_start: true,
              binary_ready: true,
              runtime_ready: true,
              models_ready: true,
              service_running: false,
              service_readiness: 'failed',
            });
          } else if (m === 'deploying') {
            Object.assign(res.data.setup, {
              ready_to_generate: true,
              can_start: true,
              binary_ready: true,
              runtime_ready: true,
              models_ready: true,
              service_running: true,
              service_readiness: 'ready',
            });
            res.data.jobs = [
              { id: 'job-v95-deploy', kind: 'deploy', status: 'running', title: 'Deploy', progress: 0.5 },
            ];
          } else if (m === 'not-deployed') {
            Object.assign(res.data.setup, {
              ready_to_generate: false,
              can_start: false,
              binary_ready: false,
              runtime_ready: false,
              models_ready: false,
              service_running: false,
              service_readiness: 'stopped',
            });
          } else {
            Object.assign(res.data.setup, {
              ready_to_generate: true,
              can_start: true,
              binary_ready: true,
              runtime_ready: true,
              models_ready: true,
              service_running: true,
              service_readiness: 'ready',
            });
          }
        }
        return res;
      });
    });

    // 1. Deployed but stopped -> faithfully states deployed & not started (NEVER "还没部署"), offers direct Start Engine
    const banner = page.getByTestId('engine-status-banner');
    await expect(banner).toBeVisible({ timeout: 10_000 });
    await expect(banner).toHaveAttribute('data-engine-status', 'stopped');
    await expect(banner).toContainText(/已部署就绪|deployed and ready/);
    await expect(banner).not.toContainText('还没部署');
    await expect(page.getByTestId('btn-banner-start-engine')).toBeVisible();
    await expect(page.getByTestId('btn-banner-open-settings')).toHaveCount(0);

    // 2. Partial (binary + models ready, only runtime missing) -> names exact missing component
    await app().evaluate(() => {
      globalThis.v95Mode = 'partial';
    });
    await expect(banner).toHaveAttribute('data-engine-status', 'partial', { timeout: 10_000 });
    await expect(banner).toContainText(/Python \/ GPU 运行时|Python \/ GPU runtime/);
    await expect(page.getByTestId('btn-banner-open-settings')).toBeVisible();

    // 3. Failed startup (already deployed) -> shows retry start + logs/settings in BOTH banner (role=alert) and StatusBar popover
    await app().evaluate(() => {
      globalThis.v95Mode = 'failed';
    });
    await expect(banner).toHaveAttribute('data-engine-status', 'failed', { timeout: 10_000 });
    await expect(banner).toHaveAttribute('role', 'alert');
    await expect(banner).toContainText(/上次启动失败|last startup failed/);
    await expect(page.getByTestId('btn-banner-start-engine')).toBeVisible();
    await expect(page.getByTestId('btn-banner-open-settings')).toBeVisible();
    await page.getByTestId('status-engine-btn').click();
    await expect(page.getByTestId('status-engine-start-btn')).toBeVisible();
    await expect(page.getByTestId('status-engine-open-settings')).toBeVisible();
    await page.keyboard.press('Escape');

    // 3b. Active deploy/upgrade job takes precedence over ready_to_generate
    await app().evaluate(() => {
      globalThis.v95Mode = 'deploying';
    });
    await expect(banner).toHaveAttribute('data-engine-status', 'deploying', { timeout: 10_000 });
    await expect(page.getByTestId('status-engine-btn')).toHaveAttribute('aria-label', /正在部署|Deploying/);

    // 4. Not deployed at all -> clearly states not deployed & offers Deploy Engine
    await app().evaluate(() => {
      globalThis.v95Mode = 'not-deployed';
    });
    await expect(banner).toHaveAttribute('data-engine-status', 'not-deployed', { timeout: 10_000 });
    await expect(banner).toContainText(/尚未部署|not deployed yet/);

    // 5. Switch back to stopped and click direct Start Engine -> starts engine & dismisses banner
    await app().evaluate(() => {
      globalThis.v95Mode = 'stopped';
    });
    await expect(banner).toHaveAttribute('data-engine-status', 'stopped', { timeout: 10_000 });
    await page.getByTestId('btn-banner-start-engine').click();
    await expect(banner).toBeHidden({ timeout: 10_000 });
    expect(await app().evaluate(() => globalThis.v95Starts)).toBe(1);
  });
});

test('Song Reverse: displays reference-only chord progression, confidence details and empirical note without Keep toggle', async () => {
  const { mkdtempSync, realpathSync } = await import('node:fs');
  const os = await import('node:os');
  const extDir = realpathSync.native(mkdtempSync(path.join(os.tmpdir(), 'tape-deck-chords-e2e-')));
  const chordWav = path.join(extDir, 'pop-4chord.wav');
  // Synthesize 24-second C -> G -> Am -> F polyphonic WAV (120 BPM, 4 beats/chord, 3 repeats)
  const sr = 22050;
  const chords = [
    [130.81, 261.63, 329.63, 392.0], // C
    [196.0, 392.0, 493.88, 587.33], // G
    [220.0, 220.0, 261.63, 329.63], // Am
    [174.61, 349.23, 440.0, 523.25], // F
  ];
  const chordSec = 2.0;
  const seq = [...chords, ...chords, ...chords];
  const nFrames = Math.round(seq.length * chordSec * sr);
  const dataBytes = nFrames * 4;
  const buf = Buffer.alloc(44 + dataBytes);
  buf.write('RIFF', 0);
  buf.writeUInt32LE(36 + dataBytes, 4);
  buf.write('WAVE', 8);
  buf.write('fmt ', 12);
  buf.writeUInt32LE(16, 16);
  buf.writeUInt16LE(1, 20);
  buf.writeUInt16LE(2, 22);
  buf.writeUInt32LE(sr, 24);
  buf.writeUInt32LE(sr * 4, 28);
  buf.writeUInt16LE(4, 32);
  buf.writeUInt16LE(16, 34);
  buf.write('data', 36);
  buf.writeUInt32LE(dataBytes, 40);
  for (let c = 0; c < seq.length; c++) {
    const freqs = seq[c];
    const s0 = Math.round(c * chordSec * sr);
    const s1 = Math.min(nFrames, Math.round((c + 1) * chordSec * sr));
    for (let i = s0; i < s1; i++) {
      const t = i / sr;
      let v = 0;
      for (const f of freqs) v += 0.2 * Math.sin(2 * Math.PI * f * t);
      const sample = Math.max(-32767, Math.min(32767, Math.round(v * 32767)));
      buf.writeInt16LE(sample, 44 + i * 4);
      buf.writeInt16LE(sample, 44 + i * 4 + 2);
    }
  }
  writeFileSync(chordWav, buf);

  try {
    await withApp('reverse-chord-progression', async ({ app, page }) => {
      await app().evaluate(({ ipcMain }, wavPath) => {
        const origChoose = ipcMain._invokeHandlers.get('ace:choose');
        ipcMain.removeHandler('ace:choose');
        ipcMain.handle('ace:choose', async (event, kind, opts) => {
          if (kind === 'audioFile') return wavPath;
          return origChoose(event, kind, opts);
        });
      }, chordWav);

      await page.getByTestId('mode-switch-reverse').click();
      await expect(page.getByTestId('reverse-view')).toBeVisible();
      await page.getByTestId('btn-reverse-choose-file').click();

      // Chord progression row appears with chords, Roman numerals, high confidence, and reference-only badge
      const chordsRow = page.getByTestId('reverse-detected-chords');
      await expect(chordsRow).toBeVisible({ timeout: 20_000 });
      await expect(chordsRow).toContainText(/C.*G.*Am.*F|Am.*F.*C.*G/);
      const confBadge = page.getByTestId('reverse-chord-confidence');
      await expect(confBadge).toHaveAttribute('data-confidence-level', 'high');
      await expect(confBadge).toContainText(/%/);
      await expect(page.getByTestId('reverse-chords-reference-tag')).toContainText(/仅参考|Reference/);

      // Reference-only: no Keep checkbox exists, and prompt never injects chord progression
      await expect(page.getByTestId('reverse-keep-chords')).toHaveCount(0);
      await page.getByTestId('btn-reverse-tune').click();
      const promptInput = page.getByTestId('reverse-prompt-textarea');
      await expect(promptInput).toBeVisible();
      await expect(promptInput).not.toHaveValue(/和弦进行|harmonic chord progression/i);

      // Popover displays the 4 calibrated confidence sub-metrics and empirical control disclaimer
      await page.getByTestId('info-reverse-chord-details').click();
      await expect(page.getByText(/模板拟合|Template fit/)).toBeVisible();
      await expect(page.getByText(/区分度|Margin/)).toBeVisible();
      await expect(page.getByText(/有调占比|Harmonic/)).toBeVisible();
      await expect(page.getByText(/循环一致|Loop/)).toBeVisible();
      await expect(page.getByText(/没有稳定控制力|no reliable control/i)).toBeVisible();
      await page.keyboard.press('Escape');

      // Opening in Musician Mode does not inject chord text into prompt
      await page.getByTestId('btn-apply-reverse-style').click();
      await expect(page.getByTestId('input-prompt')).not.toHaveValue(/和弦进行|harmonic chord progression/i, {
        timeout: 10_000,
      });
    });
  } finally {
    rmSync(extDir, { recursive: true, force: true });
  }
});
