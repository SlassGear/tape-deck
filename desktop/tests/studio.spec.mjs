import { test, expect } from '@playwright/test';
import { mkdirSync, readFileSync, readdirSync, rmSync } from 'node:fs';
import { createRequire } from 'node:module';
import path from 'node:path';
import { ensureZhLocale, lastGenerate, launchApp, makeTempDir, pickTheme, recordGenerate, safeCleanup } from './helpers.mjs';
import { WHOLE, addNote, readAbc, playedAt, removeNote, setLength, setPitch, writtenAt } from '../ui/studio/score/abcRoll.ts';

const FIXTURE = { TAPE_DECK_TEST_MODE: 'fixture' };

/** Opens the app in its own folders, runs `body`, and cleans up. */
async function withApp(name, body, size = { width: 1360, height: 860 }) {
  const { root, dir } = makeTempDir(`tape-deck-e2e-${name}-`);
  let app = await launchApp(dir, FIXTURE);
  const open = async () => {
    const page = await app.firstWindow();
    // The window itself, not Playwright's viewport: that one does not go with the zoom.
    await app.evaluate(({ BrowserWindow }, { width, height }) => {
      const win = BrowserWindow.getAllWindows()[0];
      win.setContentSize(width, height);
    }, size);
    await ensureZhLocale(page);
    return page;
  };
  const restart = async () => {
    await app.close();
    app = await launchApp(dir, FIXTURE);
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
    await page.getByTestId('simple-toggle-abc').check();
    await page.getByTestId('studio-takes-4').click();
    await page.getByTestId('takes-strategy-twin-seeds').click();

    // A style that is not one of the picks, by search and by group.
    await expect(page.getByTestId('simple-vibe-03-8bit-boss-battle')).toBeHidden();
    await page.getByTestId('quick-style-search').fill('boss');
    const boss = page.getByTestId('simple-vibe-03-8bit-boss-battle');
    await boss.click();
    await expect(boss).toHaveAttribute('aria-pressed', 'true');
    await expect(page.getByTestId('quick-style-summary')).toContainText('154 BPM');
    await boss.click();
    await expect(page.getByTestId('quick-style-summary')).toBeHidden();
    await page.getByTestId('quick-style-search').fill('');
    await page.getByTestId('quick-source-all').click();
    const cards = page.getByTestId('quick-style-grid').locator('[data-testid^="simple-vibe-"]');
    expect(await cards.count()).toBe(await page.evaluate(async () => (await window.aceStudio.call('state')).musician.presets.length));
    await cards.first().focus();
    await page.keyboard.press('ArrowRight');
    await expect(cards.nth(1)).toBeFocused();
    await page.keyboard.press('ArrowRight');
    await page.keyboard.press('Enter');
    await expect(cards.nth(2)).toHaveAttribute('aria-pressed', 'true');

    await expect(page.getByTestId('simple-toggle-abc')).toBeChecked();
    await expect(page.getByTestId('takes-strategy-twin-seeds')).toHaveAttribute('aria-pressed', 'true');

    // Tempo and the rest are one click away, without leaving the page.
    await page.getByTestId('btn-quick-more').click();
    await page.getByTestId('input-bpm').fill('99');
    await page.getByTestId('select-advanced-format').selectOption('flac');
    await expect(page.getByTestId('quick-carried-settings')).toContainText('1');
    await generate.click();
    await expect(page.getByTestId('track-card-3')).toBeVisible({ timeout: 25_000 });
    expect(await lastGenerate(app())).toMatchObject({
      abc: true,
      bpm: 99,
      format: 'flac',
      take_count: 4,
      take_strategy: 'twin-seeds',
    });
    await page.getByTestId('takes-strategy-safe-vs-creative').click();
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
    await page.getByTestId('studio-takes-1').click();
    await page.getByTestId('quick-source-mine').click();
    await page.locator('[data-testid^="simple-custom-"]').click();
    await expect(page.getByTestId('banner-notice')).toContainText('我的夜行');
    await expect(page.getByTestId('quick-style-summary')).toContainText('99 BPM');
    await expect(page.getByTestId('simple-prompt-input')).toHaveValue('我自己写的描述');
    await expect(page.getByTestId('studio-takes-1')).toHaveAttribute('aria-pressed', 'true');
    await expect(page.getByTestId('simple-toggle-abc')).toBeChecked();
  });
});

test('A written score can be seen, heard, edited and rendered again', async () => {
  await withApp('score', async ({ page, app }) => {
    await recordGenerate(app());
    await page.getByTestId('simple-prompt-input').fill('雨夜钢琴');
    await page.getByTestId('btn-simple-generate').click();
    await expect(page.getByTestId('track-card-1')).toBeVisible({ timeout: 25_000 });
    // Without a score there is nothing to go on from.
    await page.getByTestId('btn-more-track-0').click();
    await expect(page.getByTestId('btn-delete-track-0')).toBeVisible();
    await expect(page.getByTestId('btn-continue-score-0')).toBeHidden();
    await page.keyboard.press('Escape');

    await page.getByTestId('simple-toggle-abc').check();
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
    const boss = page.getByTestId('quick-style-grid').locator('[data-testid^="simple-vibe-"]').first();
    await boss.click();
    await expect(page.getByTestId('simple-using-score')).toBeVisible();
    await boss.click();
    await expect(page.getByTestId('simple-using-score')).toBeVisible();
    await page.getByTestId('btn-simple-drop-score').click();
    await expect(page.getByTestId('simple-toggle-abc')).toBeVisible();
    await page.getByTestId('btn-simple-generate').click();
    await expect.poll(async () => (await lastGenerate(app())).score || '').toBe('');
  });
});

test('Requests wait in line, and one of them can be taken out', async () => {
  await withApp('queue', async ({ page }) => {
    const names = ['第一首', '第二首', '第三首'];
    await page.getByTestId('studio-takes-4').click();
    await page.getByTestId('simple-toggle-abc').check();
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
  });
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
          await expect(page.getByTestId('link-ace-music')).toBeInViewport({ ratio: 1 });
          await expect(page.getByTestId('btn-dock-play')).toBeInViewport({ ratio: 1 });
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
      // The inspector is put away, and comes when a readout asks for it.
      await expect(page.getByTestId('inspector')).toBeHidden();
      await page.getByTestId('lcd-bpm').click();
      await expect(page.getByTestId('input-bpm')).toBeFocused();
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
      await expect(page.getByTestId('select-zoom')).toHaveValue('1');
    },
    { width: 1024, height: 700 },
  );
});

test('The player shows the real shape of the audio, with a slider that works as before', async () => {
  await withApp('wave', async ({ page }) => {
    await page.getByTestId('nav-library').click();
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
      globalThis.engine = { ready_to_generate: false, can_start: false };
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
