#!/usr/bin/env node
/**
 * Tape Deck V9.1 User Manual Annotated Screenshot Pipeline
 *
 * Captures 9 annotated scenes in BOTH zh-CN and en (Dark Studio theme) + 1 shared
 * 3-theme side-by-side comparison composite (19 WebP images total).
 *
 * Usage:
 *   cd tape-deck/desktop && node tests/capture-manual-screenshots.mjs
 */

import { _electron as electron } from '@playwright/test';
import { execFileSync } from 'node:child_process';
import {
  copyFileSync,
  existsSync,
  mkdirSync,
  mkdtempSync,
  realpathSync,
  rmSync,
  statSync,
  writeFileSync,
} from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const DESKTOP_DIR = path.resolve(__dirname, '..');
const REPO_ROOT = path.resolve(DESKTOP_DIR, '..');
const WORKSPACE_ROOT = path.resolve(REPO_ROOT, '..');

const DOCS_IMG_ROOT = path.join(REPO_ROOT, 'docs', 'manual', 'images');
const SITE_IMG_ROOT = path.join(WORKSPACE_ROOT, 'slassgear-home', 'src', 'img', 'tape-deck-manual');
const MANIFEST_PATH = path.join(DOCS_IMG_ROOT, 'manifest.json');

const VIEWPORT = { width: 1400, height: 880 };
const DPR = 2;

const FIXTURE_ENV = { TAPE_DECK_TEST_MODE: 'fixture' };

const VOCAL_LYRICS_ZH = `[Intro]
(古筝拨弦与细雨声渐入)

[Verse 1]
青石板落满昨夜的雨
灯火映着旧城墙的影
风吹过折扇微凉的字句
远山如墨在云端静静听

[Chorus]
一曲长歌寄与明月光
踏破流年不问归途长
竹笛声起满城星火亮
此心安处便是故乡`;

const VOCAL_LYRICS_EN = `[Intro]
(Soft guzheng plucks over gentle evening rain)

[Verse 1]
Lanterns glow along the cobblestone street
Raindrops echo where the old walls meet
Ink and paper drift across the breeze
Distant mountains rest in quiet ease

[Chorus]
Sing this melody into the silver night
Through the turning years we chase the light
Bamboo flute awakens every star above
Home is where the heart remembers love`;

const QUICK_PROMPTS = {
  lofi: {
    'zh-CN': '深夜东京雨夜咖啡馆，温暖复古电钢琴、微弱黑胶底噪与雨滴敲窗，适合专注编码',
    en: 'Late-night Tokyo rain cafe, warm muffled Rhodes electric piano, gentle vinyl crackle, relaxing focus groove',
  },
  vocal: {
    'zh-CN': '唯美国风抒情流行，清澈细腻女声搭配古筝拨弦与竹笛点缀，副歌情感层层递进',
    en: 'Poetic modern Chinese ballad, expressive clear female vocal with delicate guzheng plucks and airy bamboo flute',
  },
  sfx: {
    'zh-CN': '【起音】极低频次声重击与金属撞击瞬间爆发；【主体】厚重铜管 Braam 宏大共鸣；【尾音】干净利落衰减收尾，无旋律残留',
    en: 'Attack: massive sub-bass impact with metallic clang; Body: wide cinematic brass braam swell; Tail: clean controlled decay, zero melodic residue',
  },
  kage: {
    'zh-CN': '1990 红白机夜港忍者疾走主旋律，高穿透方波主奏配三角波贝斯与 15-bit LFSR 噪声鼓',
    en: '1990 NES night-harbor ninja action theme, piercing pulse lead with triangle bass and crisp LFSR noise drums',
  },
  orchestra: {
    'zh-CN': '宏大电影级管弦史诗，圆号铜管主旋律层层推进，弦乐织体与定音鼓共同推向高潮',
    en: 'Heroic cinematic symphony orchestra, soaring French horn theme backed by lush strings and thunderous timpani',
  },
};

function ensureDir(dir) {
  mkdirSync(dir, { recursive: true });
}

function makeTempDir(prefix) {
  const root = realpathSync.native(mkdtempSync(path.join(os.tmpdir(), prefix)));
  const dir = path.join(root, 'studio-workspace');
  mkdirSync(dir, { recursive: true });
  return { root, dir };
}

function safeCleanup(root) {
  try {
    rmSync(root, { recursive: true, force: true, maxRetries: 10, retryDelay: 200 });
  } catch {
    // best-effort cleanup
  }
}

function launchManualApp(userDataDir, extraEnv = {}) {
  const homeDir = extraEnv.TAPE_DECK_HOME || path.join(userDataDir, 'home');
  const args = [
    DESKTOP_DIR,
    '--no-sandbox',
    '--disable-gpu',
    `--force-device-scale-factor=${DPR}`,
    `--user-data-dir=${userDataDir}`,
  ];
  if (process.platform === 'linux') {
    args.push('--ozone-platform=x11');
  }
  const env = {
    ...process.env,
    TAPE_DECK_HOME: homeDir,
    ...extraEnv,
  };
  delete env.WAYLAND_DISPLAY;
  delete env.ELECTRON_RUN_AS_NODE;
  return electron.launch({ args, env });
}

/** Convert PNG to crisp WebP via Python Pillow and return dimensions + byte size. */
function convertPngToWebp(pngPath, webpPath, quality = 90) {
  ensureDir(path.dirname(webpPath));
  const script = `
import json, sys
from PIL import Image
src, dst, q = sys.argv[1], sys.argv[2], int(sys.argv[3])
im = Image.open(src)
if im.mode not in ('RGB', 'RGBA'):
    im = im.convert('RGB')
im.save(dst, 'WEBP', quality=q, method=6)
w, h = im.size
print(json.dumps({'width': w, 'height': h}))
`;
  const out = execFileSync('python3', ['-c', script, pngPath, webpPath, String(quality)], {
    encoding: 'utf8',
  }).trim();
  const { width, height } = JSON.parse(out);
  const bytes = statSync(webpPath).size;
  return { width, height, bytes };
}

/** Compose 3 theme PNGs side-by-side into a crisp labeled comparison WebP via Python Pillow. */
function composeThemesCompare(panels, webpPath) {
  ensureDir(path.dirname(webpPath));
  const script = `
import json, os, sys
from PIL import Image, ImageDraw, ImageFont

panels = json.loads(sys.argv[1])
dst = sys.argv[2]

font_candidates = [
    '/usr/share/fonts/google-noto/NotoSans-SemiCondensedBold.ttf',
    '/usr/share/fonts/google-noto/NotoSans-Bold.ttf',
    '/usr/share/fonts/dejavu-sans-fonts/DejaVuSans-Bold.ttf',
    '/usr/share/fonts/liberation-sans/LiberationSans-Bold.ttf',
]
font_path = next((p for p in font_candidates if os.path.exists(p)), None)
title_font = ImageFont.truetype(font_path, 34) if font_path else ImageFont.load_default()
sub_font = ImageFont.truetype(font_path, 20) if font_path else ImageFont.load_default()

panel_w = 780
pad_x = 32
gap = 28
header_h = 84
pad_bottom = 32

resized = []
panel_h = None
for p in panels:
    im = Image.open(p['path']).convert('RGB')
    h = int(round(im.height * (panel_w / im.width)))
    if panel_h is None:
        panel_h = h
    im = im.resize((panel_w, panel_h), Image.Resampling.LANCZOS)
    resized.append((p['label'], p['sub'], p['accent'], im))

total_w = pad_x * 2 + panel_w * len(resized) + gap * (len(resized) - 1)
total_h = header_h + panel_h + pad_bottom

canvas = Image.new('RGB', (total_w, total_h), (14, 17, 23))
draw = ImageDraw.Draw(canvas)

for idx, (label, sub, accent, im) in enumerate(resized):
    x = pad_x + idx * (panel_w + gap)
    y = header_h

    # Accent pill dot + Title
    dot_r = 7
    draw.ellipse((x + 2, 26, x + 2 + dot_r * 2, 26 + dot_r * 2), fill=tuple(accent))
    draw.text((x + 26, 16), label, font=title_font, fill=(244, 246, 250))
    draw.text((x + 26, 54), sub, font=sub_font, fill=(148, 163, 184))

    # Crisp frame border around panel
    draw.rounded_rectangle(
        (x - 2, y - 2, x + panel_w + 2, y + panel_h + 2),
        radius=12,
        outline=(64, 74, 92),
        width=2,
    )
    # Rounded mask for panel image
    mask = Image.new('L', (panel_w, panel_h), 0)
    mdraw = ImageDraw.Draw(mask)
    mdraw.rounded_rectangle((0, 0, panel_w - 1, panel_h - 1), radius=10, fill=255)
    canvas.paste(im, (x, y), mask)

canvas.save(dst, 'WEBP', quality=92, method=6)
print(json.dumps({'width': total_w, 'height': total_h}))
`;
  const out = execFileSync('python3', ['-c', script, JSON.stringify(panels), webpPath], {
    encoding: 'utf8',
  }).trim();
  const { width, height } = JSON.parse(out);
  const bytes = statSync(webpPath).size;
  return { width, height, bytes };
}

/**
 * Installs IPC interceptors in Electron main process so fixture mode exhibits
 * realistic studio telemetry (RTX 4090 GPU ready, ONNX tagger installed, rich
 * 3-domain QA diagnostics for KAGE 8-bit & Lofi tracks, and rich MIR+ONNX
 * reverse-audio readouts).
 */
async function installStudioMocks(app) {
  await app.evaluate(({ ipcMain }) => {
    const original = ipcMain._invokeHandlers.get('ace:call');
    if (!original) throw new Error('ace:call handler not registered');

    const kageQa = {
      total_score: 94.8,
      grade: 'S',
      passed: true,
      kind: 'music',
      analyzer_domain: 'chiptune_hardware',
      purity_profile: 'nes-2a03-pure',
      breakdown: {
        plan_adherence: 28.6,
        audio_fidelity: 24.2,
        semantic_alignment: 23.4,
        acoustic_profile: 18.6,
      },
      metrics: {
        rms_dbfs: -13.4,
        crest_db: 10.8,
        stereo_width: 0.02,
        onset_density_hz: 7.4,
        scale_chroma_energy: 0.84,
      },
      issues: [],
      warnings: [],
      fatal_issues: [],
      diagnostics: {
        abc_melody: {
          checked: true,
          collapsed: false,
          total_notes: 168,
          unique_pitches: 15,
          unique_pitch_classes: 7,
          consecutive_repeat_ratio: 0.14,
          bar_count: 32,
          unique_chords: 8,
          warnings: [],
        },
        spectral_bands: { low: 46, mid: 42, high: 12, status: 'balanced' },
        onnx_audit: {
          checked: true,
          engine: 'PANNs ONNX',
          genres: ['Chiptune', 'Video game music'],
          has_vocals: false,
          vocal_confidence: 0.03,
          mismatch: null,
        },
        modal_fit: {
          expected_mode: 'D Dorian',
          scale_chroma_energy: 0.84,
          status: 'ok',
        },
        hardware_purity: {
          profile: 'nes-2a03-pure',
          purity_profile: 'nes-2a03-pure',
          severity: 'ok',
          total_score: 96.2,
          grade: 'S',
          metrics: {
            sub_20_75_pct: 1.4,
            kick_spike: 0.042,
            side_ratio: 0.01,
            hf_sfm_burst: 0.68,
          },
          warnings: [],
          fatal_issues: [],
        },
      },
      qa_checks: [
        {
          id: 'sub-bass',
          group: 'hardware_purity',
          label_zh: '20-75Hz 超低频纯净度',
          label_en: '20-75Hz Sub-Bass Purity',
          value: 1.4,
          value_text: '1.4%',
          threshold_text_zh: '<= 4.0%',
          threshold_text_en: '<= 4.0%',
          reference_zh: 'NES 2A03 实机三角波基线',
          reference_en: 'NES 2A03 hardware triangle baseline',
          status: 'ok',
          is_advisory: false,
        },
        {
          id: 'mono-width',
          group: 'hardware_purity',
          label_zh: '单声道硬件声像',
          label_en: 'Mono Hardware Width',
          value: 0.01,
          value_text: '0.01',
          threshold_text_zh: '<= 0.08',
          threshold_text_en: '<= 0.08',
          reference_zh: '单声道 FC 输出',
          reference_en: 'Mono NES output',
          status: 'ok',
          is_advisory: false,
        },
        {
          id: 'lfsr-noise',
          group: 'hardware_purity',
          label_zh: 'LFSR 噪声鼓瞬态',
          label_en: 'LFSR Noise Percussion',
          value: 0.68,
          value_text: 'SFM 0.68',
          threshold_text_zh: '>= 0.35',
          threshold_text_en: '>= 0.35',
          reference_zh: 'KAGE 实机噪声通道',
          reference_en: 'KAGE hardware noise channel',
          status: 'ok',
          is_advisory: false,
        },
      ],
      spectral_bars: [
        { id: 'sub', label_zh: '20-75Hz', label_en: '20-75Hz', pct: 1.4, ref_text_zh: 'ref <4%', ref_text_en: 'ref <4%', tone: 'ok' },
        { id: 'low', label_zh: '75-300Hz', label_en: '75-300Hz', pct: 28, ref_text_zh: 'ref 20-35%', ref_text_en: 'ref 20-35%', tone: 'ok' },
        { id: 'mid', label_zh: '300-3kHz', label_en: '300-3kHz', pct: 54, ref_text_zh: 'ref 45-65%', ref_text_en: 'ref 45-65%', tone: 'ok' },
        { id: 'high', label_zh: '3k-10kHz', label_en: '3k-10kHz', pct: 16.6, ref_text_zh: 'ref 10-25%', ref_text_en: 'ref 10-25%', tone: 'ok' },
      ],
    };

    const lofiQa = {
      total_score: 91.4,
      grade: 'A',
      passed: true,
      kind: 'music',
      analyzer_domain: 'standard_music',
      breakdown: {
        plan_adherence: 27.5,
        audio_fidelity: 23.4,
        semantic_alignment: 22.8,
        acoustic_profile: 17.7,
      },
      metrics: {
        rms_dbfs: -15.2,
        crest_db: 12.1,
        stereo_width: 0.42,
        onset_density_hz: 3.1,
        scale_chroma_energy: 0.79,
      },
      issues: [],
      warnings: [],
      fatal_issues: [],
      diagnostics: {
        spectral_bands: { low: 44, mid: 45, high: 11, status: 'balanced' },
        onnx_audit: {
          checked: true,
          engine: 'PANNs ONNX',
          genres: ['Lo-fi', 'Chillhop'],
          has_vocals: false,
          vocal_confidence: 0.04,
          mismatch: null,
        },
        modal_fit: {
          expected_mode: 'D Dorian',
          scale_chroma_energy: 0.79,
          status: 'ok',
        },
      },
    };

    ipcMain.removeHandler('ace:call');
    ipcMain.handle('ace:call', async (event, method, params) => {
      if (method === 'style.reverse') {
        const srcPath = String(params?.audio_path || '');
        return {
          ok: true,
          data: {
            source_path: srcPath,
            filename: '70-kage-cyber-ninja-8bit.mp3',
            analyzer: 'local-tagger+onnx',
            tagger_engine: 'PANNs ONNX',
            duration_seconds: 55,
            recommended_mode: 'instrumental',
            recommended_preset_id: '70-kage-cyber-ninja-8bit',
            recommended_duration: 55,
            recommended_abc: true,
            bpm: 156,
            bpm_confidence: 0.94,
            key_root: 'D',
            key_scale: 'minor',
            key_label: 'D minor',
            suggested_mode: 'dorian',
            key_confidence: 0.89,
            metrics: {
              bpm: 156,
              rms_dbfs: -13.4,
              dynamic_range_db: 10.8,
              spectral_centroid_hz: 1920,
              onset_density_hz: 7.4,
              stereo_width: 0.04,
            },
            descriptors: {
              tempo: 'fast driving',
              energy: 'high',
              mood: 'heroic cyber ninja',
              texture: 'crisp 8-bit square & triangle pulse',
            },
            top_presets: [
              { id: '70-kage-cyber-ninja-8bit', score: 0.94, name: { 'zh-CN': '赤影战士 · 1990 红白机 D 多利亚忍者芯片', en: 'KAGE Shadow Ninja · 1990 NES 2A03' } },
              { id: '03-8bit-boss-battle', score: 0.81, name: { 'zh-CN': '8-bit 像素 Boss 战', en: '8-bit Pixel Boss Battle' } },
              { id: '05-synthwave-neon-drive', score: 0.67, name: { 'zh-CN': '合成波霓虹夜驰', en: 'Synthwave Neon Drive' } },
            ],
            detected_instruments: [
              '8-bit square wave lead',
              '25% pulse counter-melody',
              'NES triangle bass',
              '15-bit LFSR noise percussion',
            ],
            detected_instrument_roles: [
              { instrument: '8-bit square wave lead', role: 'lead', confidence: 0.95 },
              { instrument: 'NES triangle bass', role: 'bass', confidence: 0.91 },
              { instrument: '15-bit LFSR noise percussion', role: 'rhythm', confidence: 0.88 },
              { instrument: '25% pulse counter-melody', role: 'harmony', confidence: 0.82 },
            ],
            energy_curve: [
              0.35, 0.42, 0.58, 0.66, 0.74, 0.82, 0.88, 0.79,
              0.64, 0.72, 0.85, 0.94, 0.98, 0.91, 0.86, 0.78,
              0.84, 0.92, 0.96, 0.89, 0.72, 0.58, 0.44, 0.31,
            ],
            segment_profile: {
              arc_shape: 'peak-loop',
              section_count: 4,
              loop_friendly: true,
            },
            suggested_blocks: ['inst-nes-pulse-lead', 'inst-nes-triangle-bass', 'inst-nes-noise-drums'],
            suggested_sections: [
              { tag: 'Hook A1', start_s: 0, end_s: 14, energy: 0.78 },
              { tag: 'Hook A2', start_s: 14, end_s: 28, energy: 0.88 },
              { tag: 'Turnaround B', start_s: 28, end_s: 42, energy: 0.95 },
              { tag: 'Loop Return', start_s: 42, end_s: 55, energy: 0.84 },
            ],
            detected_genres: [
              { key: 'video-game', name: 'Video game music', name_zh: '游戏音乐', confidence: 0.86 },
              { key: 'chiptune', name: 'Chiptune', name_zh: '芯片音乐', confidence: 0.79 },
              { key: 'synthwave', name: 'Synthwave', name_zh: '合成波', confidence: 0.54 },
            ],
            modal_profile: {
              primary_mode: 'dorian',
              primary_label_en: 'Dorian',
              primary_label_zh: '多利亚',
              in_scale_pct: 82.4,
              lift_pct: 17.8,
              secondary_mode: 'phrygian',
              secondary_label_en: 'Phrygian',
              secondary_label_zh: '弗里吉亚',
              secondary_lift_pct: 6.4,
              characteristic_intervals: ['♮6', '♭7'],
              hybrid_traits: [
                { id: 'raised-7', en: 'Raised ♯7 leading tone', 'zh-CN': '含 ♯7 导音' },
              ],
            },
            spectral_profile: {
              low_pct: 48,
              mid_pct: 41,
              high_pct: 11,
              balance_label: 'lead-forward',
              mono_hardware: true,
              stereo_width: 0.04,
              onset_density_hz: 7.4,
              note_density_label: 'driving',
            },
            prompt_en:
              'Authentic 1990 NES 2A03 8-bit cyber ninja action stage BGM at 156 BPM in D Dorian, crisp 50% pulse lead, 25% pulse counter-melody, quantized triangle bass, and punchy 15-bit LFSR noise drums.',
            prompt_zh:
              '1990 红白机 2A03 纯血 8-bit 赛博忍者动作关卡 BGM，156 BPM D 多利亚调式，高穿透 50% 方波主奏、25% 方波对位和声、量化三角波贝斯与 15-bit LFSR 噪声鼓。',
          },
        };
      }

      const res = await original(event, method, params);

      if (method === 'state' && res && typeof res === 'object') {
        const data = res.ok && res.data ? res.data : res;
        if (data && typeof data === 'object') {
          data.gpu_memory = [
            {
              index: 0,
              name: 'NVIDIA GeForce RTX 4090',
              used_mib: 6840,
              total_mib: 24576,
            },
          ];
          if (data.setup) {
            data.setup.ready_to_generate = true;
            data.setup.service_readiness = 'ready';
            data.setup.service_running = true;
            if (data.setup.reverse_capabilities) {
              if (data.setup.reverse_capabilities.tagger) {
                data.setup.reverse_capabilities.tagger.runtime_ready = true;
                data.setup.reverse_capabilities.tagger.onnx_ready = true;
                data.setup.reverse_capabilities.tagger.ready = true;
              }
              if (data.setup.reverse_capabilities.local_tagger) {
                data.setup.reverse_capabilities.local_tagger.runtime_ready = true;
                data.setup.reverse_capabilities.local_tagger.onnx_ready = true;
                data.setup.reverse_capabilities.local_tagger.ready = true;
              }
            }
          }
          if (Array.isArray(data.tracks)) {
            data.tracks = data.tracks.map(tr => {
              const title = String(tr.title || '');
              const prompt = String(tr.prompt || tr.user_direction || '');
              const isKage =
                /kage|8-bit|8bit|cyber|ninja|忍者|芯片/i.test(title) ||
                /kage|2a03|chiptune|8-bit/i.test(prompt);
              if (isKage) {
                return {
                  ...tr,
                  purity_profile: 'nes-2a03-pure',
                  nes_drum_mode: tr.nes_drum_mode || 'full_5ch_dpcm',
                  qa: kageQa,
                };
              }
              return {
                ...tr,
                qa: tr.qa && tr.qa.diagnostics ? tr.qa : lofiQa,
              };
            });
          }
        }
      }

      if (method === 'style.reverse.capabilities' && res && typeof res === 'object') {
        const cap = res.ok && res.data ? res.data : res;
        if (cap?.tagger) {
          cap.tagger.runtime_ready = true;
          cap.tagger.onnx_ready = true;
          cap.tagger.ready = true;
        }
      }

      return res;
    });
  });
}

async function setLocale(page, targetLocale) {
  const locBtn = page.getByTestId('btn-toggle-locale');
  await locBtn.waitFor({ state: 'visible', timeout: 25_000 });
  const text = (await locBtn.innerText()).trim();
  // Button shows 'EN' when currently zh-CN, and '中文' when currently en
  const isCurrentlyZh = text.includes('EN');
  if (targetLocale === 'zh-CN' && !isCurrentlyZh) {
    await locBtn.click();
    await page.waitForFunction(
      () => document.querySelector('[data-testid="btn-toggle-locale"]')?.textContent?.includes('EN'),
      { timeout: 10_000 },
    );
  } else if (targetLocale === 'en' && isCurrentlyZh) {
    await locBtn.click();
    await page.waitForFunction(
      () => document.querySelector('[data-testid="btn-toggle-locale"]')?.textContent?.includes('中文'),
      { timeout: 10_000 },
    );
  }
  await page.waitForTimeout(250);
}

async function pickTheme(page, theme) {
  await page.getByTestId('btn-toggle-theme').click();
  await page.getByTestId(`theme-option-${theme}`).click();
  await page.waitForTimeout(250);
}

async function waitSettle(page, ms = 220) {
  await page.evaluate(() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))));
  await page.waitForTimeout(ms);
}

async function selectCreationMode(page, variant, mode) {
  const popover = page.getByTestId('composer-mode-popover');
  if (!(await popover.isVisible())) {
    await page.getByTestId('composer-mode-btn').click();
    await popover.waitFor({ state: 'visible', timeout: 5_000 });
  }
  const itemId = variant === 'quick' ? `simple-mode-${mode}` : `btn-mode-${mode}`;
  await page.getByTestId(itemId).click();
  await popover.waitFor({ state: 'hidden', timeout: 5_000 });
  await waitSettle(page, 180);
}

async function dismissBanners(page) {
  await page.evaluate(() => {
    for (const tid of ['banner-notice', 'banner-error']) {
      const el = document.querySelector(`[data-testid="${tid}"]`);
      if (!el) continue;
      const buttons = [...el.querySelectorAll('button')];
      const closeBtn = buttons.at(-1);
      if (closeBtn) closeBtn.click();
    }
  });
  await waitSettle(page, 120);
}

async function openTemplateBrowser(page, mode) {
  const browseId = mode === 'quick' ? 'btn-quick-browse-templates' : 'btn-open-template-browser';
  const modal = page.getByTestId('template-browser-modal');
  for (let attempt = 0; attempt < 4; attempt += 1) {
    if (await modal.isVisible()) return modal;
    // Scroll composer-preset-btn cleanly into view BEFORE opening scroll-dismissed popover
    const presetBtn = page.getByTestId('composer-preset-btn');
    await presetBtn.waitFor({ state: 'visible', timeout: 8_000 });
    await presetBtn.scrollIntoViewIfNeeded();
    await waitSettle(page, 120);

    const browseBtn = page.getByTestId(browseId);
    if (!(await browseBtn.isVisible())) {
      await presetBtn.click();
      try {
        await browseBtn.waitFor({ state: 'visible', timeout: 3_000 });
      } catch {
        continue;
      }
    }
    await waitSettle(page, 80);
    // Click directly via DOM to avoid Playwright auto-scroll dismissing the popover
    await browseBtn.evaluate(el => el.click());
    try {
      await modal.waitFor({ state: 'visible', timeout: 4_000 });
      return modal;
    } catch {
      await page.keyboard.press('Escape');
      await waitSettle(page, 120);
    }
  }
  throw new Error(`Failed to open template-browser-modal (${mode}) after retries`);
}

async function loadQuickPreset(page, presetId) {
  const modal = await openTemplateBrowser(page, 'quick');
  const search = modal.getByTestId('template-modal-search');
  await search.fill(presetId);
  const cardBtn = modal.getByTestId(`simple-vibe-${presetId}`);
  await cardBtn.waitFor({ state: 'visible', timeout: 8_000 });
  const pressed = await cardBtn.getAttribute('aria-pressed');
  if (pressed === 'true') {
    await page.keyboard.press('Escape');
  } else {
    await cardBtn.click();
  }
  await modal.waitFor({ state: 'hidden', timeout: 8_000 });
  await waitSettle(page, 220);
}

async function loadMusicianPreset(page, presetId) {
  const modal = await openTemplateBrowser(page, 'musician');
  const search = modal.getByTestId('template-modal-search');
  await search.fill(presetId);
  const loadBtn = modal.getByTestId(`btn-load-preset-${presetId}`);
  await loadBtn.waitFor({ state: 'visible', timeout: 8_000 });
  await loadBtn.click();
  await modal.waitFor({ state: 'hidden', timeout: 8_000 });
  await waitSettle(page, 250);
}

async function selectTakeCount(page, n) {
  const popover = page.getByTestId('composer-takes-popover');
  if (!(await popover.isVisible())) {
    await page.getByTestId('composer-takes-btn').click();
    await popover.waitFor({ state: 'visible', timeout: 5_000 });
  }
  await page.getByTestId(`studio-takes-${n}`).click();
  await popover.waitFor({ state: 'hidden', timeout: 5_000 });
  await waitSettle(page, 120);
}

async function addBlockToActiveStage(page, query) {
  for (let attempt = 0; attempt < 3; attempt += 1) {
    const emptyCta = page.getByTestId('active-stage-empty-cta');
    const ghostBtn = page.getByTestId('btn-ghost-add-active-stage');
    const trigger = (await emptyCta.isVisible()) ? emptyCta : ghostBtn;
    if (!(await trigger.isVisible())) return;

    await trigger.evaluate(el => el.scrollIntoView({ block: 'center' }));
    await waitSettle(page, 140);
    await trigger.click();

    const search = page.getByTestId('slot-quick-add-search');
    try {
      await search.waitFor({ state: 'visible', timeout: 3_000 });
      await search.fill(query, { noWaitAfter: true });
      await waitSettle(page, 80);
      await page.keyboard.press('Enter');
      await waitSettle(page, 100);
      await page.keyboard.press('Escape');
      await waitSettle(page, 100);
      return;
    } catch {
      await page.keyboard.press('Escape');
      await waitSettle(page, 120);
    }
  }
}

async function ensureMusicianDocksOpen(page) {
  if (!(await page.getByTestId('module-dock').isVisible())) {
    await page.getByTestId('btn-toggle-dock').click();
    await page.getByTestId('module-dock').waitFor({ state: 'visible', timeout: 5_000 });
  }
  if (!(await page.getByTestId('inspector').isVisible())) {
    await page.getByTestId('btn-toggle-inspector').click();
    await page.getByTestId('inspector').waitFor({ state: 'visible', timeout: 5_000 });
  }
  await waitSettle(page, 180);
}

/**
 * Injects a crisp vector SVG annotation overlay for all callouts, captures a PNG,
 * removes the overlay cleanly, converts PNG -> WebP, and copies to the site img dir.
 */
async function annotateAndCapture(page, tmpPngPath, docsWebpPath, siteWebpPath, callouts) {
  await dismissBanners(page);
  await waitSettle(page, 200);

  const report = await page.evaluate(specs => {
    const EXISTING_ID = '__manual-annotation-overlay__';
    document.getElementById(EXISTING_ID)?.remove();

    const vw = window.innerWidth;
    const vh = window.innerHeight;
    const SVG_NS = 'http://www.w3.org/2000/svg';

    const clipToScrollAncestors = el => {
      let rect = el.getBoundingClientRect();
      let left = rect.left;
      let top = rect.top;
      let right = rect.right;
      let bottom = rect.bottom;
      let cur = el.parentElement;
      while (cur && cur !== document.body && cur !== document.documentElement) {
        const st = getComputedStyle(cur);
        const ovX = st.overflowX;
        const ovY = st.overflowY;
        if (
          ovX === 'hidden' ||
          ovX === 'auto' ||
          ovX === 'scroll' ||
          ovX === 'clip' ||
          ovY === 'hidden' ||
          ovY === 'auto' ||
          ovY === 'scroll' ||
          ovY === 'clip'
        ) {
          const cr = cur.getBoundingClientRect();
          left = Math.max(left, cr.left);
          top = Math.max(top, cr.top);
          right = Math.min(right, cr.right);
          bottom = Math.min(bottom, cr.bottom);
        }
        cur = cur.parentElement;
      }
      return { left, top, right, bottom, width: right - left, height: bottom - top };
    };

    const svg = document.createElementNS(SVG_NS, 'svg');
    svg.id = EXISTING_ID;
    svg.setAttribute('viewBox', `0 0 ${vw} ${vh}`);
    svg.setAttribute('width', String(vw));
    svg.setAttribute('height', String(vh));
    svg.style.cssText =
      'position:fixed;inset:0;width:100vw;height:100vh;z-index:999999;pointer-events:none;overflow:visible;';

    const defs = document.createElementNS(SVG_NS, 'defs');
    defs.innerHTML = `
      <filter id="ann-shadow" x="-30%" y="-30%" width="160%" height="160%">
        <feDropShadow dx="0" dy="2" stdDeviation="3" flood-color="#000000" flood-opacity="0.62" />
      </filter>
    `;
    svg.appendChild(defs);

    const results = [];
    const missing = [];

    for (const c of specs) {
      const selectors = Array.isArray(c.selector) ? c.selector : [c.selector];
      let minX = Infinity;
      let minY = Infinity;
      let maxX = -Infinity;
      let maxY = -Infinity;
      let matchedCount = 0;

      for (const sel of selectors) {
        const nodes = [...document.querySelectorAll(sel)];
        for (const el of nodes) {
          const st = getComputedStyle(el);
          if (
            st.visibility === 'hidden' ||
            st.display === 'none' ||
            parseFloat(st.opacity || '1') === 0
          ) {
            continue;
          }
          const r = clipToScrollAncestors(el);
          if (r.width <= 1 || r.height <= 1) {
            continue;
          }
          // Skip elements completely outside viewport
          if (r.bottom <= 0 || r.top >= vh || r.right <= 0 || r.left >= vw) {
            continue;
          }
          matchedCount += 1;
          minX = Math.min(minX, r.left);
          minY = Math.min(minY, r.top);
          maxX = Math.max(maxX, r.right);
          maxY = Math.max(maxY, r.bottom);
          if (!c.allMatches) break;
        }
      }

      if (matchedCount === 0 || !Number.isFinite(minX)) {
        missing.push({ badge: c.badge, selector: c.selector });
        continue;
      }

      const pad = c.pad ?? 4;
      const rx1 = Math.max(2, minX - pad);
      const ry1 = Math.max(2, minY - pad);
      const rx2 = Math.min(vw - 2, maxX + pad);
      const ry2 = Math.min(vh - 2, maxY + pad);
      const rw = Math.max(4, rx2 - rx1);
      const rh = Math.max(4, ry2 - ry1);

      const strokeColor = c.color || '#fbbf24';
      const badgeColor = c.badgeColor || '#e11d48';
      const r = 14;
      const dx = c.dx ?? 0;
      const dy = c.dy ?? 0;
      const gap = 14;

      let cx = rx1;
      let cy = ry1;
      switch (c.place || 'tl') {
        case 'tl':
          cx = rx1 - 6;
          cy = ry1 - 6;
          break;
        case 'tr':
          cx = rx2 + 6;
          cy = ry1 - 6;
          break;
        case 'bl':
          cx = rx1 - 6;
          cy = ry2 + 6;
          break;
        case 'br':
          cx = rx2 + 6;
          cy = ry2 + 6;
          break;
        case 'top':
          cx = (rx1 + rx2) / 2;
          cy = ry1 - gap - r * 0.55;
          break;
        case 'bottom':
          cx = (rx1 + rx2) / 2;
          cy = ry2 + gap + r * 0.55;
          break;
        case 'left':
          cx = rx1 - gap - r * 0.55;
          cy = (ry1 + ry2) / 2;
          break;
        case 'right':
          cx = rx2 + gap + r * 0.55;
          cy = (ry1 + ry2) / 2;
          break;
        default:
          cx = rx1 - 6;
          cy = ry1 - 6;
      }

      cx = Math.max(18, Math.min(vw - 18, cx + dx));
      cy = Math.max(18, Math.min(vh - 18, cy + dy));

      // Draw outer dark halo rect
      const halo = document.createElementNS(SVG_NS, 'rect');
      halo.setAttribute('x', String(rx1));
      halo.setAttribute('y', String(ry1));
      halo.setAttribute('width', String(rw));
      halo.setAttribute('height', String(rh));
      halo.setAttribute('rx', '8');
      halo.setAttribute('ry', '8');
      halo.setAttribute('fill', 'rgba(251, 191, 36, 0.055)');
      halo.setAttribute('stroke', 'rgba(0, 0, 0, 0.72)');
      halo.setAttribute('stroke-width', '5.5');
      svg.appendChild(halo);

      // Draw crisp inner highlight rect
      const rect = document.createElementNS(SVG_NS, 'rect');
      rect.setAttribute('x', String(rx1));
      rect.setAttribute('y', String(ry1));
      rect.setAttribute('width', String(rw));
      rect.setAttribute('height', String(rh));
      rect.setAttribute('rx', '8');
      rect.setAttribute('ry', '8');
      rect.setAttribute('fill', 'none');
      rect.setAttribute('stroke', strokeColor);
      rect.setAttribute('stroke-width', '2.5');
      svg.appendChild(rect);

      // Optional short leader line if badge sits cleanly detached from highlight box
      const nearX = Math.max(rx1, Math.min(rx2, cx));
      const nearY = Math.max(ry1, Math.min(ry2, cy));
      const dist = Math.hypot(cx - nearX, cy - nearY);
      if (dist > r + 4) {
        const ux = (cx - nearX) / dist;
        const uy = (cy - nearY) / dist;
        const lx2 = cx - ux * (r + 1);
        const ly2 = cy - uy * (r + 1);

        const lineHalo = document.createElementNS(SVG_NS, 'line');
        lineHalo.setAttribute('x1', String(nearX));
        lineHalo.setAttribute('y1', String(nearY));
        lineHalo.setAttribute('x2', String(lx2));
        lineHalo.setAttribute('y2', String(ly2));
        lineHalo.setAttribute('stroke', 'rgba(0, 0, 0, 0.75)');
        lineHalo.setAttribute('stroke-width', '4.5');
        lineHalo.setAttribute('stroke-linecap', 'round');
        svg.appendChild(lineHalo);

        const line = document.createElementNS(SVG_NS, 'line');
        line.setAttribute('x1', String(nearX));
        line.setAttribute('y1', String(nearY));
        line.setAttribute('x2', String(lx2));
        line.setAttribute('y2', String(ly2));
        line.setAttribute('stroke', strokeColor);
        line.setAttribute('stroke-width', '2');
        line.setAttribute('stroke-linecap', 'round');
        svg.appendChild(line);
      }

      // Draw badge group
      const g = document.createElementNS(SVG_NS, 'g');
      g.setAttribute('filter', 'url(#ann-shadow)');

      const circle = document.createElementNS(SVG_NS, 'circle');
      circle.setAttribute('cx', String(cx));
      circle.setAttribute('cy', String(cy));
      circle.setAttribute('r', String(r));
      circle.setAttribute('fill', badgeColor);
      circle.setAttribute('stroke', '#ffffff');
      circle.setAttribute('stroke-width', '2.5');
      g.appendChild(circle);

      const text = document.createElementNS(SVG_NS, 'text');
      text.setAttribute('x', String(cx));
      text.setAttribute('y', String(cy + 0.5));
      text.setAttribute('text-anchor', 'middle');
      text.setAttribute('dominant-baseline', 'central');
      text.setAttribute('fill', '#ffffff');
      text.setAttribute('font-family', 'Inter, "Noto Sans", system-ui, -apple-system, sans-serif');
      text.setAttribute('font-size', '14');
      text.setAttribute('font-weight', '800');
      text.textContent = String(c.badge);
      g.appendChild(text);

      svg.appendChild(g);

      results.push({
        badge: String(c.badge),
        selector: c.selector,
        box: {
          x: Math.round(rx1),
          y: Math.round(ry1),
          width: Math.round(rw),
          height: Math.round(rh),
        },
        badgeCenter: { x: Math.round(cx), y: Math.round(cy) },
      });
    }

    document.body.appendChild(svg);
    return { viewport: { vw, vh, dpr: window.devicePixelRatio }, results, missing };
  }, callouts);

  try {
    await waitSettle(page, 120);
    await page.screenshot({ path: tmpPngPath });
  } finally {
    await page.evaluate(() => {
      document.getElementById('__manual-annotation-overlay__')?.remove();
    });
  }

  const meta = convertPngToWebp(tmpPngPath, docsWebpPath, 90);
  ensureDir(path.dirname(siteWebpPath));
  copyFileSync(docsWebpPath, siteWebpPath);

  return {
    file: path.relative(DOCS_IMG_ROOT, docsWebpPath),
    width: meta.width,
    height: meta.height,
    bytes: meta.bytes,
    viewport: report.viewport,
    callouts: report.results,
    missing: report.missing,
  };
}

/** Pre-populate realistic works (a KAGE 8-bit 2-take batch with ABC score + a Lofi Tokyo Rain track). */
async function seedRealisticTracks(page) {
  console.log('  [seed] Generating KAGE 8-bit 2-take batch (with ABC score)...');
  await page.getByTestId('mode-switch-pro').click();
  await page.getByTestId('studio-view').waitFor({ state: 'visible', timeout: 15_000 });
  await loadMusicianPreset(page, '70-kage-cyber-ninja-8bit');

  // Open Output tab and enable ABC score so track gets score_abc + NES Hardware strip
  await ensureMusicianDocksOpen(page);
  await page.getByTestId('drawer-tab-output').click();
  await page.getByTestId('drawer-panel-output').waitFor({ state: 'visible', timeout: 5_000 });
  const scoreToggle = page.getByTestId('setting-group-toggle-score');
  if ((await scoreToggle.getAttribute('aria-expanded')) !== 'true') {
    await scoreToggle.click();
  }
  const abcToggle = page.getByTestId('advanced-toggle-abc');
  await abcToggle.waitFor({ state: 'visible', timeout: 5_000 });
  if (!(await abcToggle.isChecked())) {
    await abcToggle.check();
  }

  await selectTakeCount(page, 2);
  await page.getByTestId('btn-generate').click();
  // Wait for 2 tracks to finish in Takes tab
  await page.getByTestId('drawer-tab-takes').click();
  await page.getByTestId('track-card-1').waitFor({ state: 'visible', timeout: 30_000 });
  await waitSettle(page, 300);

  console.log('  [seed] Generating Lofi Tokyo Rain track...');
  await page.getByTestId('mode-switch-simple').click();
  await page.getByTestId('simple-prompt-input').waitFor({ state: 'visible', timeout: 10_000 });
  await loadQuickPreset(page, '08-lofi-tokyo-rain');
  await selectTakeCount(page, 1);
  await page.getByTestId('btn-simple-generate').click();
  // Wait for 3rd track (index 2) to appear in Works
  await page.getByTestId('nav-works').click();
  await page.getByTestId('track-card-2').waitFor({ state: 'visible', timeout: 30_000 });

  // Load KAGE Take A into PlayerDock (then pause) so PlayerDock is populated & sleek
  // Tracks are newest-first, so track-card-0 is Lofi, track-card-1 & 2 are KAGE Take A/B
  await page.getByTestId('btn-play-track-1').click();
  await waitSettle(page, 300);
  await page.getByTestId('btn-dock-play').click();
  await waitSettle(page, 200);
  console.log('  [seed] Tracks seeded & PlayerDock primed.');
}

async function captureLocaleSuite(page, locale, langDir, tmpDir) {
  console.log(`\n=== Capturing locale: ${locale} (${langDir}) ===`);
  await setLocale(page, locale);
  await pickTheme(page, 'dark');

  const records = [];
  const captureScene = async (filename, callouts) => {
    const tmpPng = path.join(tmpDir, `${langDir}-${filename.replace(/\.webp$/, '.png')}`);
    const docsPath = path.join(DOCS_IMG_ROOT, langDir, filename);
    const sitePath = path.join(SITE_IMG_ROOT, langDir, filename);
    const rec = await annotateAndCapture(page, tmpPng, docsPath, sitePath, callouts);
    const status = rec.missing.length === 0 ? 'OK' : `MISSING(${rec.missing.length})`;
    console.log(
      `  [${langDir}/${filename}] ${rec.width}x${rec.height} ${(rec.bytes / 1024).toFixed(1)} KB | callouts=${rec.callouts.length} | ${status}`,
    );
    if (rec.missing.length > 0) {
      console.warn('    MISSING SELECTORS:', JSON.stringify(rec.missing));
    }
    records.push({ locale, scene: filename, ...rec });
  };

  // -------------------------------------------------------------------------
  // Scene 1: 01-quick-lofi.webp
  // -------------------------------------------------------------------------
  await page.getByTestId('mode-switch-simple').click();
  await page.getByTestId('simple-prompt-input').waitFor({ state: 'visible', timeout: 10_000 });
  const moreBtn = page.getByTestId('btn-quick-more');
  if ((await moreBtn.getAttribute('aria-expanded')) === 'true') {
    await moreBtn.click();
  }
  await selectCreationMode(page, 'quick', 'instrumental');
  await loadQuickPreset(page, '08-lofi-tokyo-rain');
  await page.getByTestId('simple-prompt-input').fill(QUICK_PROMPTS.lofi[locale]);
  await selectTakeCount(page, 2);
  await waitSettle(page, 250);

  await captureScene('01-quick-lofi.webp', [
    {
      badge: '1',
      selector: ['[data-testid="composer-mode-btn"]', '[data-testid="info-creation-mode"]'],
      place: 'top',
      dx: -24,
      dy: -16,
    },
    {
      badge: '2',
      selector: '[data-testid="simple-prompt-input"]',
      place: 'top',
      dx: 180,
      dy: -14,
    },
    {
      badge: '3',
      selector: [
        '[data-testid="composer-preset-btn"]',
        '[data-testid="composer-duration-btn"]',
        '[data-testid="composer-bpm-btn"]',
        '[data-testid="composer-key-btn"]',
      ],
      place: 'top',
      dx: 120,
      dy: -14,
    },
    {
      badge: '4',
      selector: '[data-testid="btn-quick-more"]',
      place: 'right',
      dx: 12,
    },
    {
      badge: '5',
      selector: '[data-testid="composer-generate-row"]',
      place: 'bottom',
      dx: 140,
      dy: 14,
    },
    {
      badge: '6',
      selector: ['[data-testid="status-bar"]', '[data-testid="player-dock"]'],
      place: 'top',
      dx: -360,
      dy: -14,
    },
  ]);

  // -------------------------------------------------------------------------
  // Scene 2: 02-quick-vocal.webp
  // -------------------------------------------------------------------------
  await selectCreationMode(page, 'quick', 'vocal');
  await loadQuickPreset(page, '21-guofeng-vocal-zh');
  await page.getByTestId('simple-prompt-input').fill(QUICK_PROMPTS.vocal[locale]);
  await selectTakeCount(page, 2);
  const lyricsInput = page.getByTestId('simple-lyrics-input');
  await lyricsInput.waitFor({ state: 'visible', timeout: 8_000 });
  const existingLyrics = (await lyricsInput.inputValue()).trim();
  if (!existingLyrics || (locale === 'en' && /[\u4e00-\u9fff]/.test(existingLyrics))) {
    await lyricsInput.fill(locale === 'zh-CN' ? VOCAL_LYRICS_ZH : VOCAL_LYRICS_EN);
  }
  await waitSettle(page, 250);

  await captureScene('02-quick-vocal.webp', [
    {
      badge: '1',
      selector: '[data-testid="composer-mode-btn"]',
      place: 'left',
      dx: -54,
    },
    {
      badge: '2',
      selector: '[data-testid="simple-language"]',
      place: 'top',
      dx: 24,
      dy: -12,
    },
    {
      badge: '3',
      selector: '[data-testid="simple-lyrics-input"]',
      place: 'right',
      dx: 14,
    },
    {
      badge: '4',
      selector: '[data-testid="composer-generate-row"]',
      place: 'bottom',
      dx: 140,
      dy: 12,
    },
  ]);

  // -------------------------------------------------------------------------
  // Scene 3: 03-quick-sfx.webp
  // -------------------------------------------------------------------------
  await selectCreationMode(page, 'quick', 'sfx');
  await loadQuickPreset(page, '37-sfx-cinema-boom-braam');
  await page.getByTestId('simple-prompt-input').fill(QUICK_PROMPTS.sfx[locale]);
  await waitSettle(page, 250);

  await captureScene('03-quick-sfx.webp', [
    {
      badge: '1',
      selector: '[data-testid="composer-mode-btn"]',
      place: 'left',
      dx: -54,
    },
    {
      badge: '2',
      selector: '[data-testid="simple-prompt-input"]',
      place: 'top',
      dx: 180,
      dy: -14,
    },
    {
      badge: '3',
      selector: '[data-testid="composer-duration-btn"]',
      place: 'bottom',
      dy: 14,
    },
    {
      badge: '4',
      selector: '[data-testid="btn-simple-generate"]',
      place: 'right',
      dx: 14,
    },
  ]);

  // -------------------------------------------------------------------------
  // Scene 4: 04-musician-8bit-kage.webp
  // -------------------------------------------------------------------------
  await page.getByTestId('mode-switch-pro').click();
  await page.getByTestId('studio-view').waitFor({ state: 'visible', timeout: 10_000 });
  await ensureMusicianDocksOpen(page);
  await loadMusicianPreset(page, '70-kage-cyber-ninja-8bit');
  await page.getByTestId('input-prompt').fill(QUICK_PROMPTS.kage[locale]);

  // Make sure left dock is on Sounds tab with Lead category expanded so drag grips are visible
  await page.getByTestId('dock-tab-sound').click();
  const leadToggle = page.getByTestId('dock-sound-toggle-lead');
  if ((await leadToggle.isVisible()) && (await leadToggle.getAttribute('aria-expanded')) !== 'true') {
    await leadToggle.click();
  }
  await waitSettle(page, 180);

  // Add a global block if global-drop-zone is empty so ghost '+ Add block' chip is visible
  const globalCount = await page.getByTestId('global-drop-zone').locator('[data-block]').count();
  if (globalCount === 0) {
    const emptyGlobal = page.getByTestId('global-blocks-empty-cta');
    if (await emptyGlobal.isVisible()) {
      await emptyGlobal.click();
      await page.getByTestId('slot-quick-add-search').fill('square');
      await page.getByTestId('slot-quick-add-search').press('Enter');
      await page.keyboard.press('Escape');
    }
  }

  // Click stage 1 (Hook A2) and ensure it has at least 1 block so active-stage-panel is rich
  const stageHeader1 = page.getByTestId('stage-header-1');
  if (await stageHeader1.isVisible()) {
    await stageHeader1.click();
    await waitSettle(page, 150);
    const activeCount = await page.getByTestId('active-stage-panel').locator('[data-block]').count();
    if (activeCount === 0) {
      await addBlockToActiveStage(page, '8-bit');
    }
  }

  // Switch right inspector back to Takes tab AFTER selecting stage so Recent Works + QA badges show
  await page.getByTestId('drawer-tab-takes').click();

  // Scroll the center musician timeline so composer-params-row is 100% unclipped at the top
  // while keeping stage-row + active-stage-panel clearly visible at the bottom.
  await page.evaluate(() => {
    const tl = document.querySelector('[data-testid="musician-timeline"]');
    let cur = tl?.parentElement;
    while (cur && cur !== document.body) {
      const st = getComputedStyle(cur);
      if (st.overflowY === 'auto' || st.overflowY === 'scroll') {
        cur.scrollTop = 0;
        const cr = cur.getBoundingClientRect();
        const paramsRow = document.querySelector('[data-testid="composer-params-row"]');
        const panel = document.querySelector('[data-testid="active-stage-panel"]');
        const maxScrollForParams = paramsRow
          ? Math.max(0, paramsRow.getBoundingClientRect().top - cr.top - 10)
          : 150;
        if (panel) {
          const pr = panel.getBoundingClientRect();
          const overflow = pr.bottom - (cr.bottom - 14);
          if (overflow > 0) {
            cur.scrollTop = Math.min(overflow, maxScrollForParams);
          }
        }
        break;
      }
      cur = cur.parentElement;
    }
  });
  await waitSettle(page, 250);

  await captureScene('04-musician-8bit-kage.webp', [
    {
      badge: '1',
      selector: '[data-testid="module-dock"]',
      place: 'tr',
      dx: -22,
      dy: 24,
      pad: 2,
    },
    {
      badge: '2',
      selector: ['[data-testid="composer-box"]', '[data-testid="global-drop-zone"]'],
      place: 'top',
      dx: 0,
      dy: -4,
      pad: 3,
    },
    {
      badge: '3',
      selector: ['[data-testid="stage-row"]', '[data-testid="active-stage-panel"]'],
      place: 'tr',
      dx: -20,
      dy: 22,
      pad: 3,
    },
    {
      badge: '4',
      selector: '[data-testid="inspector"]',
      place: 'tl',
      dx: 24,
      dy: 24,
      pad: 2,
    },
    {
      badge: '5',
      selector: '[data-testid="status-bar"]',
      place: 'top',
      dx: -540,
      dy: -10,
      pad: 2,
    },
  ]);

  // -------------------------------------------------------------------------
  // Scene 5: 05-musician-migration.webp
  // -------------------------------------------------------------------------
  await loadMusicianPreset(page, '64-jrpg-royal-road-overworld');
  await waitSettle(page, 200);

  // Ensure composition starts with a 6-stage blueprint (game-bgm-loop) so shrinking to 4-stage short-clip
  // triggers DurationFormDialog with BOTH auto-migration info AND dropped-stage warning!
  await page.getByTestId('dock-tab-form').click();
  await page.getByTestId('btn-blueprint-game-bgm-loop').waitFor({ state: 'visible', timeout: 5_000 });
  const currentStageCount = await page.getByTestId('stage-row').locator('[data-stage]').count();
  if (currentStageCount < 6) {
    await page.getByTestId('btn-blueprint-game-bgm-loop').click();
    await waitSettle(page, 180);
    const dlg = page.getByTestId('duration-form-dialog');
    if (await dlg.isVisible()) {
      await page.getByTestId('btn-duration-apply-form').click();
      await dlg.waitFor({ state: 'hidden', timeout: 5_000 });
    }
    await waitSettle(page, 200);
  }

  // Place blocks on stages 0, 1, 2, 3, 4 so shrinking 6 stages -> 4 stages shows BOTH auto-migration AND drop warning
  const stageCards = page.getByTestId('stage-row').locator('[data-stage]');
  const totalStages = await stageCards.count();
  const stageQueries = ['flute', 'violin', 'harp', 'trumpet', 'cello'];
  for (let i = 0; i < Math.min(5, totalStages); i += 1) {
    await page.getByTestId(`stage-header-${i}`).click();
    await waitSettle(page, 80);
    const activeBlocks = await page.getByTestId('active-stage-panel').locator('[data-block]').count();
    if (activeBlocks === 0) {
      await addBlockToActiveStage(page, stageQueries[i]);
    }
  }

  // Click 4-stage short-clip blueprint to trigger DurationFormDialog (6 -> 4 migration confirm)
  await page.getByTestId('dock-tab-form').click();
  await page.getByTestId('btn-blueprint-short-clip').waitFor({ state: 'visible', timeout: 5_000 });
  await page.getByTestId('btn-blueprint-short-clip').click();
  await page.getByTestId('duration-form-dialog').waitFor({ state: 'visible', timeout: 5_000 });
  await waitSettle(page, 250);

  await captureScene('05-musician-migration.webp', [
    {
      badge: '1',
      selector: '[data-testid="duration-form-dialog"] > div.space-y-2\\.5',
      place: 'left',
      dx: -16,
    },
    {
      badge: '2',
      selector: '[data-testid="form-migration-notice"]',
      place: 'right',
      dx: 16,
    },
    {
      badge: '3',
      selector: ['[data-testid="btn-duration-keep-form"]', '[data-testid="btn-duration-apply-form"]'],
      place: 'bottom',
      dy: 14,
    },
  ]);

  // Dismiss modal cleanly
  await page.getByTestId('btn-duration-keep-form').click();
  await page.getByTestId('duration-form-dialog').waitFor({ state: 'hidden', timeout: 5_000 });
  await waitSettle(page, 180);

  // -------------------------------------------------------------------------
  // Scene 6: 06-musician-inspector.webp
  // -------------------------------------------------------------------------
  await loadMusicianPreset(page, '13-orchestra-epic-symphony');
  await page.getByTestId('input-prompt').fill(QUICK_PROMPTS.orchestra[locale]);
  await page.getByTestId('dock-tab-sound').click();
  await ensureMusicianDocksOpen(page);
  await page.getByTestId('drawer-tab-output').click();
  await page.getByTestId('drawer-panel-output').waitFor({ state: 'visible', timeout: 5_000 });

  // Keep Takes & Render collapsed, expand Score (abc) and keep Prompt collapsed (header shows plan_caption) so all 4 callouts fit cleanly!
  for (const grp of ['takes', 'render', 'prompt']) {
    const toggle = page.getByTestId(`setting-group-toggle-${grp}`);
    if ((await toggle.isVisible()) && (await toggle.getAttribute('aria-expanded')) === 'true') {
      await toggle.click();
    }
  }
  const scoreToggle6 = page.getByTestId('setting-group-toggle-score');
  if ((await scoreToggle6.isVisible()) && (await scoreToggle6.getAttribute('aria-expanded')) !== 'true') {
    await scoreToggle6.click();
  }

  // Toggle ABC ON (red '*' + reset button appear) and switch format to FLAC
  const abcChk = page.getByTestId('advanced-toggle-abc');
  await abcChk.waitFor({ state: 'visible', timeout: 5_000 });
  if (!(await abcChk.isChecked())) {
    await abcChk.check();
  }
  await page.getByTestId('select-advanced-format').selectOption('flac');

  // Scroll drawer-panel-output cleanly so quality-tier-selector, format, and setting-abc are ALL 100% unclipped
  await page.evaluate(() => {
    const panel = document.querySelector('[data-testid="drawer-panel-output"]');
    if (panel) panel.scrollTop = 62;
  });
  await waitSettle(page, 250);

  await captureScene('06-musician-inspector.webp', [
    {
      badge: '1',
      selector: '[data-testid="quality-tier-selector"]',
      place: 'left',
      dx: -14,
    },
    {
      badge: '2',
      selector: ['[data-testid="modified-mark-format"]', '[data-testid="reset-format"]'],
      place: 'tr',
      dx: -10,
      dy: -12,
      pad: 4,
    },
    {
      badge: '3',
      selector: '[data-testid="setting-abc"]',
      place: 'left',
      dx: -14,
    },
    {
      badge: '4',
      selector: '[data-testid="select-advanced-format"]',
      place: 'left',
      dx: -14,
    },
  ]);

  // Reset format & abc so subsequent scenes stay clean
  await page.getByTestId('btn-reset-advanced').click();
  await waitSettle(page, 150);

  // -------------------------------------------------------------------------
  // Scene 7: 07-reverse-audio.webp
  // -------------------------------------------------------------------------
  await page.getByTestId('mode-switch-reverse').click();
  await page.getByTestId('reverse-view').waitFor({ state: 'visible', timeout: 10_000 });
  await waitSettle(page, 200);

  // If ONNX install banner somehow still appeared, install in 1 click (fixture instant)
  const onnxBtn = page.getByTestId('btn-reverse-install-onnx');
  if (await onnxBtn.isVisible()) {
    await onnxBtn.click();
    await page.getByTestId('reverse-onnx-required-banner').waitFor({ state: 'hidden', timeout: 10_000 });
  }

  // Trigger reverse analysis if no result yet
  const hasResult = await page.getByTestId('reverse-findings').isVisible();
  if (!hasResult) {
    const firstSource = page.locator('[data-testid^="btn-reverse-source-"]').first();
    await firstSource.waitFor({ state: 'visible', timeout: 10_000 });
    await firstSource.click();
    await page.getByTestId('reverse-findings').waitFor({ state: 'visible', timeout: 25_000 });
  }
  await page.getByTestId('reverse-detected-mode').waitFor({ state: 'visible', timeout: 10_000 });
  await waitSettle(page, 250);

  // Scroll reverse view to show Step 1, Step 2 (findings + modal profile), Step 3 (variation selector), and bottom actions
  await page.evaluate(() => {
    const scroller = document.querySelector('[data-testid="reverse-view"] .overflow-y-auto');
    if (scroller) scroller.scrollTop = 0;
  });
  await waitSettle(page, 200);

  // Verify reverse-variation-selector is visible in viewport; if below fold, scroll down slightly while keeping reverse-step-1 visible
  const varInView = await page.evaluate(() => {
    const el = document.querySelector('[data-testid="reverse-variation-selector"]');
    if (!el) return false;
    const r = el.getBoundingClientRect();
    return r.top >= 0 && r.bottom <= window.innerHeight - 100;
  });
  if (!varInView) {
    await page.evaluate(() => {
      const scroller = document.querySelector('[data-testid="reverse-view"] .overflow-y-auto');
      const v = document.querySelector('[data-testid="reverse-variation-selector"]');
      if (scroller && v) {
        const vr = v.getBoundingClientRect();
        const delta = vr.bottom - (window.innerHeight - 135);
        if (delta > 0) scroller.scrollTop += delta;
      }
    });
    await waitSettle(page, 200);
  }

  await captureScene('07-reverse-audio.webp', [
    {
      badge: '1',
      selector: '[data-testid="reverse-step-1"]',
      place: 'left',
      dx: -16,
    },
    {
      badge: '2',
      selector: '[data-testid="reverse-findings"]',
      place: 'left',
      dx: -16,
    },
    {
      badge: '3',
      selector: '[data-testid="reverse-variation-selector"]',
      place: 'left',
      dx: -16,
    },
    {
      badge: '4',
      selector: '[data-testid="reverse-actions"]',
      place: 'top',
      dx: 260,
      dy: -14,
    },
  ]);

  // -------------------------------------------------------------------------
  // Scene 8: 08-template-library.webp
  // -------------------------------------------------------------------------
  await page.getByTestId('nav-library').click();
  await page.getByTestId('library-view').waitFor({ state: 'visible', timeout: 10_000 });
  await page.getByTestId('template-tab-builtin').click();
  await page.getByTestId('template-modal-search').fill('');
  await page.getByTestId('mood-filter-all').click();
  await page.getByTestId('template-cat-game-bgm').click();
  await waitSettle(page, 300);

  // Pick a visible preset card in Game BGM that has a variant strip (55-guofeng-battle-epic or 57-guofeng-changan-loop)
  const preferredCardId = (await page.getByTestId('musician-preset-55-guofeng-battle-epic').isVisible())
    ? 'musician-preset-55-guofeng-battle-epic'
    : (await page.getByTestId('musician-preset-57-guofeng-changan-loop').isVisible())
      ? 'musician-preset-57-guofeng-changan-loop'
      : null;

  const cardSelector = preferredCardId
    ? `[data-testid="${preferredCardId}"]`
    : '[data-testid^="musician-preset-"]';

  if (preferredCardId) {
    await page.getByTestId(preferredCardId).scrollIntoViewIfNeeded();
    await waitSettle(page, 200);
  }

  await captureScene('08-template-library.webp', [
    {
      badge: '1',
      selector: ['[data-testid="template-tab-builtin"]', '[data-testid="template-tab-online"]'],
      place: 'right',
      dx: 10,
    },
    {
      badge: '2',
      selector: '[data-testid="template-category-rail"]',
      place: 'tr',
      dx: 14,
      dy: 36,
    },
    {
      badge: '3',
      selector: '[data-testid="mood-color-filter"]',
      place: 'right',
      dx: -42,
      dy: 0,
    },
    {
      badge: '4',
      selector: cardSelector,
      place: 'bottom',
      dx: 0,
      dy: -2,
    },
  ]);

  // -------------------------------------------------------------------------
  // Scene 9: 09-works-qa-post.webp
  // -------------------------------------------------------------------------
  await page.getByTestId('nav-works').click();
  await page.getByTestId('works-view').waitFor({ state: 'visible', timeout: 10_000 });
  await waitSettle(page, 250);

  // Scroll works view to top
  await page.evaluate(() => {
    const view = document.querySelector('[data-testid="works-view"]');
    if (view) view.scrollTop = 0;
  });

  // Expand track-card-1 (KAGE 8-bit Take A in 2-take batch) so both Lofi (QA A) and KAGE (QA S + 3-domain pure 8-bit diagnostics + A/B compare) are shown!
  const kageDetailsBtn = page.getByTestId('btn-details-track-1');
  await kageDetailsBtn.waitFor({ state: 'visible', timeout: 8_000 });
  if ((await kageDetailsBtn.getAttribute('aria-expanded')) !== 'true') {
    await kageDetailsBtn.click();
    await waitSettle(page, 250);
  }

  // Ensure QA breakdown is expanded inside KAGE track card
  const kageCard = page.getByTestId('track-card-1');
  const qaCard = kageCard.getByTestId('track-qa-card');
  await qaCard.waitFor({ state: 'visible', timeout: 8_000 });
  const qaToggle = qaCard.getByTestId('btn-toggle-qa-breakdown');
  if ((await qaToggle.getAttribute('aria-expanded')) !== 'true') {
    await qaToggle.click();
    await waitSettle(page, 250);
  }

  // Scroll slightly so track list header (A/B compare), QA card, and action menu are all cleanly framed
  await page.evaluate(() => {
    const view = document.querySelector('[data-testid="works-view"]');
    if (view) view.scrollTop = 55;
  });
  await waitSettle(page, 200);

  // Open the More menu on KAGE track-card-1 so Retake / Stems / Export Video / View Score / Export are clearly displayed!
  await page.getByTestId('btn-more-track-1').click();
  await page.locator('[role="menu"]').first().waitFor({ state: 'visible', timeout: 5_000 });
  await waitSettle(page, 220);

  await captureScene('09-works-qa-post.webp', [
    {
      badge: '1',
      selector: [
        '[data-testid="works-list"] > div:nth-child(2) > div:first-child',
        '[data-testid="track-card-1"] > div:first-child',
      ],
      place: 'left',
      dx: -16,
    },
    {
      badge: '2',
      selector: '[data-testid="track-card-1"] [data-testid="track-qa-card"]',
      place: 'left',
      dx: -16,
    },
    {
      badge: '3',
      selector: '[role="menu"]',
      place: 'right',
      dx: 16,
    },
    {
      badge: '4',
      selector: '[data-testid="player-dock"]',
      place: 'top',
      dx: 540,
      dy: -12,
    },
  ]);

  // Close open menu
  await page.keyboard.press('Escape');
  await waitSettle(page, 120);

  return records;
}

async function captureSharedThemesCompare(page, tmpDir) {
  console.log('\n=== Capturing shared/10-themes-compare.webp ===');
  await setLocale(page, 'zh-CN');
  await page.getByTestId('mode-switch-pro').click();
  await page.getByTestId('studio-view').waitFor({ state: 'visible', timeout: 10_000 });
  await ensureMusicianDocksOpen(page);
  await loadMusicianPreset(page, '70-kage-cyber-ninja-8bit');
  await page.getByTestId('input-prompt').fill(QUICK_PROMPTS.kage['zh-CN']);
  await page.getByTestId('dock-tab-sound').click();
  await page.getByTestId('drawer-tab-takes').click();
  await page.evaluate(() => {
    const tl = document.querySelector('[data-testid="musician-timeline"]');
    let cur = tl?.parentElement;
    while (cur && cur !== document.body) {
      const st = getComputedStyle(cur);
      if (st.overflowY === 'auto' || st.overflowY === 'scroll') {
        cur.scrollTop = 0;
        break;
      }
      cur = cur.parentElement;
    }
  });
  await dismissBanners(page);
  await waitSettle(page, 250);

  const themes = [
    { id: 'dark', label: 'Dark Studio', sub: 'Default low-glare mastering theme', accent: [251, 191, 36] },
    { id: 'light', label: 'Light', sub: 'High-contrast daylight workspace', accent: [59, 130, 246] },
    { id: 'slassgear', label: 'SlassGear', sub: 'Handheld hardware-inspired theme', accent: [16, 185, 129] },
  ];

  const panels = [];
  for (const th of themes) {
    await pickTheme(page, th.id);
    await waitSettle(page, 280);
    const pngPath = path.join(tmpDir, `theme-${th.id}.png`);
    await page.screenshot({ path: pngPath });
    panels.push({ path: pngPath, label: th.label, sub: th.sub, accent: th.accent });
  }

  // Restore Dark Studio theme
  await pickTheme(page, 'dark');

  const docsWebp = path.join(DOCS_IMG_ROOT, 'shared', '10-themes-compare.webp');
  const siteWebp = path.join(SITE_IMG_ROOT, 'shared', '10-themes-compare.webp');
  const meta = composeThemesCompare(panels, docsWebp);
  ensureDir(path.dirname(siteWebp));
  copyFileSync(docsWebp, siteWebp);

  console.log(
    `  [shared/10-themes-compare.webp] ${meta.width}x${meta.height} ${(meta.bytes / 1024).toFixed(1)} KB | OK`,
  );

  return {
    locale: 'shared',
    scene: '10-themes-compare.webp',
    file: 'shared/10-themes-compare.webp',
    width: meta.width,
    height: meta.height,
    bytes: meta.bytes,
    callouts: [],
    missing: [],
  };
}

async function main() {
  ensureDir(path.join(DOCS_IMG_ROOT, 'zh'));
  ensureDir(path.join(DOCS_IMG_ROOT, 'en'));
  ensureDir(path.join(DOCS_IMG_ROOT, 'shared'));
  ensureDir(path.join(SITE_IMG_ROOT, 'zh'));
  ensureDir(path.join(SITE_IMG_ROOT, 'en'));
  ensureDir(path.join(SITE_IMG_ROOT, 'shared'));

  const { root, dir } = makeTempDir('tape-deck-manual-shots-');
  const tmpPngDir = path.join(root, 'pngs');
  ensureDir(tmpPngDir);

  let app = null;
  try {
    console.log(`Launching Tape Deck Electron (${VIEWPORT.width}x${VIEWPORT.height} @ ${DPR}x DPR)...`);
    app = await launchManualApp(dir, FIXTURE_ENV);
    const page = await app.firstWindow();

    // Set exact content size & hide musician first-visit guide modal
    await app.evaluate(({ BrowserWindow }, { width, height }) => {
      const win = BrowserWindow.getAllWindows()[0];
      win.setContentSize(width, height);
    }, VIEWPORT);

    await installStudioMocks(app);

    await page.getByTestId('btn-toggle-locale').waitFor({ state: 'visible', timeout: 30_000 });
    await page.evaluate(() => {
      window.localStorage.setItem('tape-deck:musician-guide-seen-v1', '1');
    });

    // Force fresh state poll with our mocked GPU & ONNX status
    await page.evaluate(async () => {
      if (window.aceStudio?.call) await window.aceStudio.call('state');
    });
    await waitSettle(page, 400);

    const actualDims = await page.evaluate(() => ({
      w: window.innerWidth,
      h: window.innerHeight,
      dpr: window.devicePixelRatio,
    }));
    console.log(`Window ready: ${actualDims.w}x${actualDims.h} (DPR ${actualDims.dpr})`);

    await seedRealisticTracks(page);

    const zhRecords = await captureLocaleSuite(page, 'zh-CN', 'zh', tmpPngDir);
    const enRecords = await captureLocaleSuite(page, 'en', 'en', tmpPngDir);
    const sharedRecord = await captureSharedThemesCompare(page, tmpPngDir);

    const allRecords = [...zhRecords, ...enRecords, sharedRecord];
    const totalMissing = allRecords.reduce((acc, r) => acc + r.missing.length, 0);

    const manifest = {
      generatedAt: new Date().toISOString(),
      viewport: VIEWPORT,
      deviceScaleFactor: actualDims.dpr,
      totalImages: allRecords.length,
      missingSelectorsCount: totalMissing,
      docsRoot: path.relative(REPO_ROOT, DOCS_IMG_ROOT).split(path.sep).join('/'),
      siteRoot: path.relative(REPO_ROOT, SITE_IMG_ROOT).split(path.sep).join('/'),
      images: allRecords,
    };

    writeFileSync(MANIFEST_PATH, JSON.stringify(manifest, null, 2) + '\n', 'utf8');

    console.log('\n=== Summary ===');
    console.log(`Total images generated: ${allRecords.length}`);
    console.log(`Missing selectors: ${totalMissing}`);
    console.log(`Manifest written: ${MANIFEST_PATH}`);

    if (allRecords.length !== 19) {
      throw new Error(`Expected 19 WebP images, got ${allRecords.length}`);
    }
    if (totalMissing > 0) {
      throw new Error(`Found ${totalMissing} missing callout selector(s)! Check warnings above.`);
    }
  } finally {
    if (app) {
      try {
        await app.close();
      } catch {
        // ignore
      }
    }
    safeCleanup(root);
  }
}

main().catch(err => {
  console.error('\n[FATAL]', err);
  process.exit(1);
});
