/**
 * Automated visual walkthrough recorder for Tape Deck.
 * Connects to the real local GPU home (RTX 4070 SUPER) and captures both
 * crisp high-res screenshots and a smooth video frame sequence -> MP4.
 */
import { _electron as electron } from '@playwright/test';
import { execFileSync } from 'node:child_process';
import { mkdirSync, rmSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const DESKTOP_DIR = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const REPO_DIR = path.resolve(DESKTOP_DIR, '..');
const OUT_DIR = path.join(REPO_DIR, 'docs', 'walkthrough');
const FRAMES_DIR = path.join(OUT_DIR, 'frames');

rmSync(FRAMES_DIR, { recursive: true, force: true });
mkdirSync(FRAMES_DIR, { recursive: true });

let frameIdx = 0;
async function hold(page, count = 12, delayMs = 80) {
  for (let i = 0; i < count; i++) {
    frameIdx++;
    const fname = `frame_${String(frameIdx).padStart(4, '0')}.png`;
    await page.screenshot({ path: path.join(FRAMES_DIR, fname) });
    if (delayMs > 0) await page.waitForTimeout(delayMs);
  }
}

async function main() {
  const userDataDir = path.join(OUT_DIR, '.userdata');
  mkdirSync(userDataDir, { recursive: true });
  const env = { ...process.env, TAPE_DECK_HOME: REPO_DIR };
  delete env.WAYLAND_DISPLAY;
  delete env.ELECTRON_RUN_AS_NODE;

  const app = await electron.launch({
    args: [DESKTOP_DIR, '--no-sandbox', '--disable-gpu', '--ozone-platform=x11', `--user-data-dir=${userDataDir}`],
    env,
  });

  try {
    const page = await app.firstWindow();
    await page.setViewportSize({ width: 1360, height: 860 });
    await page.getByTestId('studio-view').waitFor({ state: 'visible', timeout: 20_000 });

    // Switch to Simplified Chinese first
    const locText = await page.getByTestId('btn-toggle-locale').innerText();
    if (locText.includes('中文')) {
      await page.getByTestId('btn-toggle-locale').click();
      await page.waitForTimeout(250);
    }

    // Scene 1: Studio Home (Chinese, Live GPU Ready)
    await page.screenshot({ path: path.join(OUT_DIR, '01-live-studio-zh.png') });
    await hold(page, 18, 60);

    // Scene 2: Templates & Showcase Library (8-Genre A/B Compare)
    await page.getByTestId('nav-library').click();
    await page.waitForTimeout(300);
    await page.getByTestId('btn-play-lib-01-8bit-bgm-generic').click();
    await page.waitForTimeout(400);
    await page.screenshot({ path: path.join(OUT_DIR, '02-live-library-ab-zh.png') });
    await hold(page, 22, 60);

    // Scene 3: Instant A/B Swap + Filter Lofi
    await page.getByTestId('btn-dock-swap-ab').click();
    await page.waitForTimeout(400);
    await hold(page, 14, 60);

    await page.getByTestId('filter-genre-lofi-chill').click();
    await page.waitForTimeout(300);
    await page.getByTestId('btn-play-lib-02-lofi-chill-ambient').click();
    await page.waitForTimeout(350);
    await page.screenshot({ path: path.join(OUT_DIR, '03-live-library-lofi-zh.png') });
    await hold(page, 18, 60);

    // Scene 4: Apply Lofi Ambient Template into Studio
    await page.getByTestId('btn-use-template-02-lofi-chill-ambient').click();
    await page.waitForTimeout(350);
    await page.screenshot({ path: path.join(OUT_DIR, '04-live-studio-applied-zh.png') });
    await hold(page, 18, 60);

    // Scene 5: Engine & Settings (Real RTX 4070 SUPER GPU + All 4 Components Ready!)
    await page.getByTestId('nav-settings').click();
    await page.waitForTimeout(350);
    await page.screenshot({ path: path.join(OUT_DIR, '05-live-settings-gpu-zh.png') });
    await hold(page, 22, 60);

    // Scene 6: Switch to English & Light Mode
    await page.getByTestId('btn-toggle-locale').click();
    await page.waitForTimeout(250);
    await hold(page, 14, 60);
    await page.getByTestId('btn-toggle-theme').click();
    await page.getByTestId('theme-option-light').click();
    await page.waitForTimeout(250);
    await page.screenshot({ path: path.join(OUT_DIR, '06-live-settings-en-light.png') });
    await hold(page, 18, 60);

    // Scene 7: English Dark Showcase Library + Vocal Mode Studio
    await page.getByTestId('btn-toggle-theme').click();
    await page.getByTestId('theme-option-dark').click();
    await page.getByTestId('nav-library').click();
    await page.waitForTimeout(300);
    await page.getByTestId('btn-view-all').click();
    await page.waitForTimeout(300);
    await page.screenshot({ path: path.join(OUT_DIR, '07-live-library-all-en.png') });
    await hold(page, 18, 60);

    await page.getByTestId('mode-switch-simple').click();
    await page.getByTestId('simple-mode-vocal').click();
    await page.waitForTimeout(300);
    await page.screenshot({ path: path.join(OUT_DIR, '08-live-studio-vocal-en.png') });
    await hold(page, 18, 60);
  } finally {
    await app.close();
    rmSync(userDataDir, { recursive: true, force: true });
  }

  // Encode walkthrough MP4 with soundtrack from our real 01_8bit-bgm_ambient.mp3!
  const bgm = path.join(REPO_DIR, 'examples', 'showcase', 'audio', '01_8bit-bgm_ambient.mp3');
  const outMp4 = path.join(OUT_DIR, 'tape-deck-walkthrough.mp4');
  execFileSync('ffmpeg', [
    '-y', '-v', 'error',
    '-framerate', '12',
    '-i', path.join(FRAMES_DIR, 'frame_%04d.png'),
    '-i', bgm,
    '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '22',
    '-c:a', 'aac', '-b:a', '160k',
    '-shortest', '-movflags', '+faststart',
    outMp4,
  ]);
  rmSync(FRAMES_DIR, { recursive: true, force: true });
  console.log(`Walkthrough video ready: ${outMp4} (${frameIdx} frames)`);
}

main().catch(err => {
  console.error(err);
  process.exit(1);
});
