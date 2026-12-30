import type { Locale, ModularComposition, MusicBlock, MusicianCatalog, StructureBlueprint, StructureHealth } from '../types';
import { creationModeOf, sameBlock } from './compositionOps';
import { WHOLE, playedAt, playedLength, readAbc } from './score/abcRoll';
import { SETTINGS, settingValueLabel } from './settingsMeta';

type Translate = (key: string, vars?: Record<string, string | number>) => string;

export interface AbcSectionSummary {
  name: string;
  bars: number;
  atSeconds: number;
  endSeconds: number;
  chords: string[];
}

const CHORD_SYMBOL_RE =
  /^[A-G][#b♯♭]?(?:(?:maj|min|dim|aug|sus|add|alt|m|M|[0-9]+|6\/9|[#b♯♭+-][0-9]+|\((?:(?:maj|min|dim|aug|sus|add|alt)?[#b♯♭+-]?[0-9]+|alt)(?:,\s*(?:maj|min|dim|aug|sus|add|alt)?[#b♯♭+-]?[0-9]+)*\))*)(?:\/[A-G][#b♯♭]?)?$/;

function compactChordSequence(raw: string[]): string[] {
  const deduped: string[] = [];
  for (const chord of raw) {
    if (deduped.length === 0 || deduped[deduped.length - 1] !== chord) {
      deduped.push(chord);
    }
  }
  if (deduped.length >= 4 && deduped.length % 2 === 0) {
    const half = deduped.length / 2;
    const repeated = deduped.slice(0, half).every((c, i) => c === deduped[half + i]);
    if (repeated) return deduped.slice(0, Math.min(half, 8));
  }
  return deduped.slice(0, 8);
}

/**
 * Extract sequential chord symbols ("Dm", "Bb", "G7sus4", "C6/9", "Bm7(b5)", ...) grouped by column-0
 * `% section` comments in the ABC body, matching `readAbc`'s exact `K:` (uppercase) and `%` boundaries.
 * Tracks `V:` voices per section so multi-voice scores never duplicate chords, preferring `Vocal` if present.
 */
function extractSectionChords(abcText: string): string[][] {
  const groups: Array<Map<string, string[]>> = [];
  let inBody = false;
  let currentSection: Map<string, string[]> | null = null;
  let defaultVoice = '';
  let currentVoice = '';

  for (const rawLine of abcText.split('\n')) {
    const text = rawLine.replace(/\r$/, '');
    if (/^%%/.test(text) || !text.trim()) continue;
    if (text.startsWith('%')) {
      if (inBody) {
        const name = text.slice(1).trim();
        if (name.length > 0) {
          currentSection = new Map<string, string[]>();
          groups.push(currentSection);
        }
      }
      continue;
    }
    const field = /^([A-Za-z]):\s*(.*)$/.exec(text);
    if (field) {
      const letter = field[1];
      const val = field[2].replace(/%.*$/, '').trim();
      if (letter === 'K') {
        inBody = true;
      } else if (letter === 'V') {
        const vid = val.split(/\s+/)[0] || '1';
        if (!inBody && !defaultVoice) defaultVoice = vid;
        if (inBody) currentVoice = vid;
      }
      continue;
    }
    if (!inBody || !currentSection) continue;

    let activeVoice = currentVoice || defaultVoice || '1';
    let i = 0;
    while (i < text.length) {
      const ch = text[i];
      if (ch === '%') break; // Comment outside double quotes
      if (ch === '"') {
        const end = text.indexOf('"', i + 1);
        if (end < 0) break;
        const sym = text.slice(i + 1, end).trim();
        if (sym && sym.length <= 20 && !/^[\^_<>@]/.test(sym)) {
          if (CHORD_SYMBOL_RE.test(sym) || /^N\.?C\.?$/i.test(sym)) {
            let bucket = currentSection.get(activeVoice);
            if (!bucket) {
              bucket = [];
              currentSection.set(activeVoice, bucket);
            }
            bucket.push(sym);
          }
        }
        i = end + 1;
        continue;
      }
      if (ch === '[') {
        const inline = /^\[([A-Za-z]):([^\]]*)\]/.exec(text.slice(i));
        if (inline) {
          if (inline[1] === 'V') {
            const vid = inline[2].trim().split(/\s+/)[0];
            if (vid) {
              activeVoice = vid;
              currentVoice = vid;
            }
          }
          i += inline[0].length;
          continue;
        }
      }
      i += 1;
    }
  }

  return groups.map(voiceMap => {
    let chosen: string[] | undefined;
    for (const [vid, chords] of voiceMap.entries()) {
      if (chords.length > 0 && vid.toLowerCase() === 'vocal') {
        chosen = chords;
        break;
      }
    }
    if (!chosen) {
      for (const chords of voiceMap.values()) {
        if (chords.length > 0) {
          chosen = chords;
          break;
        }
      }
    }
    return compactChordSequence(chosen || []);
  });
}

/**
 * Parse `% section` comments from an ABC score into actual sections with bar counts, start/end times, and chord progressions.
 * Falls back to proportional timing when nominal tempo duration exceeds or misses the rendered audio length.
 */
export function parseAbcSections(abc: string | null | undefined, durationSeconds?: number | null): AbcSectionSummary[] {
  const text = (abc || '').trim();
  if (!text) return [];
  const score = readAbc(text);
  const named = score.sections.filter(s => s.name.trim().length > 0);
  if (named.length === 0) return [];
  const chordsBySection = extractSectionChords(text);
  const primary = [...score.voices].sort((a, b) => b.len - a.len)[0];
  const totalTicks = primary?.len || 0;
  const bars = primary?.bars || [];
  const tempo = score.tempo || 120;
  const totalPlayed = playedLength(score) || totalTicks;
  const nominalTotal = totalPlayed > 0 ? ((totalPlayed / WHOLE) * 240) / tempo : 0;
  const hasDur = typeof durationSeconds === 'number' && Number.isFinite(durationSeconds) && durationSeconds > 0;
  const useProportional =
    hasDur &&
    totalPlayed > 0 &&
    (!score.tempo || (nominalTotal > 0 && (nominalTotal > durationSeconds * 1.15 || nominalTotal < durationSeconds * 0.6)));

  const timeFor = (playedTicks: number): number => {
    const raw = useProportional
      ? (playedTicks / totalPlayed) * durationSeconds!
      : ((playedTicks / WHOLE) * 240) / tempo;
    return Number.isFinite(raw) && raw >= 0 ? raw : 0;
  };

  return named.map((sec, i) => {
    const nextAt = i + 1 < named.length ? named[i + 1].at : totalTicks;
    const barCount = bars.filter(b => b.len > 0 && b.at >= sec.at && b.at < nextAt).length;
    const played = playedAt(score, sec.at);
    const endPlayed = i + 1 < named.length ? playedAt(score, nextAt) : totalPlayed;
    const atSeconds = timeFor(played);
    let endSeconds = timeFor(endPlayed);
    if (i === named.length - 1 && hasDur) {
      endSeconds = Math.max(atSeconds, durationSeconds!);
    } else if (endSeconds < atSeconds) {
      endSeconds = atSeconds;
    }
    return {
      name: sec.name.trim(),
      bars: barCount,
      atSeconds,
      endSeconds,
      chords: chordsBySection[i] || [],
    };
  });
}

/** Total non-empty bars in the longest voice of an ABC score. */
export function countAbcBars(abc: string | null | undefined): number {
  const text = (abc || '').trim();
  if (!text) return 0;
  const score = readAbc(text);
  const primary = [...score.voices].sort((a, b) => b.len - a.len)[0];
  return (primary?.bars || []).filter(b => b.len > 0).length;
}

/**
 * Show structure-vs-duration guidance whenever the backend flags an advisory or warning.
 * Both Method 1 arrangement-density tips (`advisory`) and enforced mismatches (`warning`) are honest and actionable.
 */
export function visibleStructureHealth(
  _composition: ModularComposition,
  health?: StructureHealth,
): StructureHealth | undefined {
  if (!health || health.status === 'ok') return undefined;
  return health;
}

export function isAdvisoryStructureHealth(health?: StructureHealth): boolean {
  return Boolean(health && health.status !== 'ok' && health.severity === 'advisory');
}

export interface QuickDurationFit {
  status: 'too_short' | 'too_long';
  sections: number;
  min: number;
  max: number;
  recommendedDuration: number;
}

/** Match Python's round-half-to-even so 5s rounding stays 1:1 with backend `catalog_v4.py`. */
function roundHalfToEven(n: number): number {
  const floor = Math.floor(n);
  if (Math.abs(n - floor - 0.5) < 1e-9) {
    return floor % 2 === 0 ? floor : floor + 1;
  }
  return Math.round(n);
}

function vocalDurationBounds(stageCnt: number, lyricLines: number): { min: number; max: number } {
  let min: number;
  let max: number;
  if (stageCnt <= 2) {
    min = 15;
    max = 50;
  } else if (stageCnt <= 4) {
    min = 25;
    max = 65;
  } else if (stageCnt <= 6) {
    min = 55;
    max = 130;
  } else if (stageCnt <= 8) {
    min = 80;
    max = 165;
  } else {
    min = 100;
    max = 220;
  }

  if (lyricLines >= 20) {
    min = Math.max(min, 95);
    max = Math.max(max, 180);
  } else if (lyricLines > 0 && lyricLines <= 10 && stageCnt <= 4) {
    max = Math.min(max, 65);
  }

  return { min, max };
}

/**
 * Lightweight local structure-duration check for Quick Create when Vocal lyrics or Method 2 draft lyrics
 * are present with an explicit duration. Zero RPC overhead; mirrors backend `analyze_structure_duration_fit`.
 */
export function quickDurationFit(composition: ModularComposition): QuickDurationFit | null {
  const dur = composition.duration;
  if (dur === null || !Number.isFinite(dur)) return null;
  if ((composition.score || '').trim()) return null;

  const mode = creationModeOf(composition);
  if (mode === 'sfx') return null;

  let stageCnt = 0;
  let recMin: number;
  let recMax: number;
  let recommendedDuration: number;

  if (mode === 'vocal') {
    const enabled = composition.stages.filter(s => s.enabled !== false);
    let lyricLines = 0;
    for (const s of enabled) {
      lyricLines += s.lyrics
        .split('\n')
        .filter(line => line.trim().length > 0).length;
    }
    if (lyricLines === 0) return null;
    stageCnt = enabled.length;

    const bounds = vocalDurationBounds(stageCnt, lyricLines);
    recMin = bounds.min;
    recMax = bounds.max;
    recommendedDuration = roundHalfToEven((recMin + recMax) / 2 / 5) * 5;
  } else if (composition.instrumentalStrategy === 'vocal-score-transfer') {
    const draft = (composition.draftLyrics || '').trim();
    if (!draft) return null;
    const lines = draft.split('\n').map(l => l.trim()).filter(Boolean);
    let draftHeaders = 0;
    let lyricLines = 0;
    for (const line of lines) {
      if (line.startsWith('[') && line.endsWith(']') && line.length > 2) draftHeaders += 1;
      else lyricLines += 1;
    }
    if (draftHeaders === 0 && lyricLines === 0) return null;
    const effDraftStages =
      draftHeaders > 0 ? draftHeaders : Math.max(2, Math.min(8, Math.floor((lyricLines + 3) / 4)));
    stageCnt = effDraftStages;

    if (effDraftStages <= 2) {
      recMin = 25;
      recMax = 60;
    } else if (effDraftStages <= 4) {
      recMin = 50;
      recMax = 100;
    } else if (effDraftStages <= 6) {
      recMin = 75;
      recMax = 130;
    } else if (effDraftStages <= 8) {
      recMin = 95;
      recMax = 165;
    } else {
      recMin = 110;
      recMax = 210;
    }

    if (lyricLines >= 12) {
      recMin = Math.max(recMin, 85);
      recMax = Math.max(recMax, 135);
    } else if (lyricLines > 0 && lyricLines <= 6 && effDraftStages <= 4) {
      recMax = Math.min(recMax, 75);
    }

    recommendedDuration = Math.max(
      recMin,
      Math.min(recMax, roundHalfToEven((recMin * 0.65 + recMax * 0.35) / 5) * 5),
    );
  } else {
    return null;
  }

  if (dur < recMin - 10) {
    return { status: 'too_short', sections: stageCnt, min: recMin, max: recMax, recommendedDuration };
  }
  if (dur > recMax + 15) {
    return { status: 'too_long', sections: stageCnt, min: recMin, max: recMax, recommendedDuration };
  }
  return null;
}

export interface DurationFormSuggestion {
  status: 'too_short' | 'too_long';
  targetDuration: number;
  currentSections: number;
  currentMin: number;
  currentMax: number;
  blueprint: StructureBlueprint;
  hasLyrics: boolean;
}

export function findDurationFormSuggestion(
  composition: ModularComposition,
  nextDuration: number | null,
  catalog?: MusicianCatalog,
): DurationFormSuggestion | null {
  if (nextDuration === null || !Number.isFinite(nextDuration)) return null;
  if (nextDuration === composition.duration) return null;
  const mode = creationModeOf(composition);
  if (mode === 'sfx') return null;
  if (mode === 'instrumental' && composition.instrumentalStrategy === 'vocal-score-transfer') return null;
  if ((composition.score || '').trim()) return null;
  if (!catalog?.blueprints?.length) return null;

  const enabledStages = composition.stages.filter(s => s.enabled !== false);
  const stageCnt = enabledStages.length;
  if (stageCnt === 0) return null;

  const currentSections = stageCnt;
  let recMin: number;
  let recMax: number;

  if (mode === 'vocal') {
    let lyricLines = 0;
    for (const s of enabledStages) {
      lyricLines += s.lyrics
        .split('\n')
        .filter(line => line.trim().length > 0).length;
    }

    const bounds = vocalDurationBounds(stageCnt, lyricLines);
    recMin = bounds.min;
    recMax = bounds.max;
  } else {
    if (stageCnt <= 2) {
      recMin = 15;
      recMax = 50;
    } else if (stageCnt <= 4) {
      recMin = 30;
      recMax = 75;
    } else if (stageCnt <= 6) {
      recMin = 60;
      recMax = 135;
    } else if (stageCnt <= 8) {
      recMin = 85;
      recMax = 175;
    } else {
      recMin = 110;
      recMax = 240;
    }
  }

  let status: 'too_short' | 'too_long' | null = null;
  if (nextDuration < recMin - 10) {
    status = 'too_short';
  } else if (nextDuration > recMax + 15) {
    status = 'too_long';
  }
  if (!status) return null;

  const modeMatched = catalog.blueprints.filter(b => b.mode === mode);
  const candidates = (
    modeMatched.length > 0 ? modeMatched : catalog.blueprints.filter(b => b.mode !== 'sfx')
  ).filter(b => b.stages.length !== currentSections);

  if (candidates.length === 0) return null;

  const inRange = candidates
    .filter(b => nextDuration >= b.min_duration - 5 && nextDuration <= b.max_duration + 5)
    .sort((a, b) => Math.abs(a.recommended_duration - nextDuration) - Math.abs(b.recommended_duration - nextDuration));

  let blueprint: StructureBlueprint | undefined = inRange[0];
  if (!blueprint) {
    const directional = candidates
      .filter(b => {
        const rightDirection =
          status === 'too_short' ? b.stages.length < currentSections : b.stages.length > currentSections;
        return rightDirection && Math.abs(b.recommended_duration - nextDuration) <= 35;
      })
      .sort((a, b) => Math.abs(a.recommended_duration - nextDuration) - Math.abs(b.recommended_duration - nextDuration));
    blueprint = directional[0];
  }

  if (!blueprint) return null;

  const hasLyrics = mode === 'vocal' && enabledStages.some(s => s.lyrics.trim().length > 0);

  return {
    status,
    targetDuration: nextDuration,
    currentSections,
    currentMin: recMin,
    currentMax: recMax,
    blueprint,
    hasLyrics,
  };
}

export function formatClock(sec?: number | null): string {
  if (sec == null || !Number.isFinite(sec) || sec < 0) return '0:00';
  const total = Math.round(sec);
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, '0')}`;
}

export function keyLabel(key: string, locale: Locale, t: Translate): string {
  if (!key) return t('recipe.auto');
  return locale === 'zh-CN' ? key.replace(/\s*major$/i, ' 大调').replace(/\s*minor$/i, ' 小调') : key;
}

export function durationLabel(seconds: number | null, t: Translate): string {
  return seconds == null ? t('recipe.auto') : `${seconds}s`;
}

export function blockLabel(block: MusicBlock, locale: Locale): string {
  return locale === 'zh-CN' ? block.labelZh || block.labelEn : block.labelEn || block.labelZh;
}

/**
 * Exact prompt phrase contributed by a building block (for one-click copy into free-form prompts).
 * Resolves ensemble/mode catalog IDs to their natural-language descriptors and omits engine-only controls.
 */
export function blockPromptText(block: MusicBlock, catalog?: MusicianCatalog): string {
  if (block.kind === 'engine') return '';
  if (block.kind === 'ensemble') {
    const kit = catalog?.ensembles?.find(e => e.id === block.value);
    return (kit?.desc?.en || kit?.name?.en || block.labelEn || block.value).trim();
  }
  if (block.kind === 'mode') {
    const mode = catalog?.palettes?.mode_flavors?.find(m => m.id === block.value);
    return (mode?.en || block.labelEn || block.value).trim();
  }
  return (block.value || block.labelEn || '').trim();
}

/** Reliable clipboard copy across Electron file://, headless Linux/Windows, and standard browsers. */
export async function copyTextToClipboard(text: string): Promise<boolean> {
  if (!text) return false;
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch {
    // Fall through to execCommand fallback (e.g. unfocused Electron or restricted file:// clipboard)
  }
  try {
    const ta = document.createElement('textarea');
    ta.value = text;
    ta.setAttribute('readonly', '');
    ta.style.position = 'fixed';
    ta.style.left = '-9999px';
    ta.style.opacity = '0';
    document.body.appendChild(ta);
    ta.select();
    const ok = document.execCommand('copy');
    document.body.removeChild(ta);
    return ok;
  } catch {
    return false;
  }
}

/** One line that says what a composition is: "132 BPM · C 大调 · 6 段 · 方波主奏" (sections only when enforced). */
export function compositionSummary(comp: ModularComposition, locale: Locale, t: Translate): string {
  const mode = creationModeOf(comp);
  if (mode === 'sfx') {
    const names = comp.globalBlocks.filter(b => b.enabled).slice(0, 2).map(b => blockLabel(b, locale));
    return [t('studio.modeSfx'), durationLabel(comp.duration, t), ...names].join(' · ');
  }
  const parts: string[] = [];
  if (comp.bpm) parts.push(`${comp.bpm} BPM`);
  if (comp.keyscale) parts.push(keyLabel(comp.keyscale, locale, t));
  const hasLockedScore = Boolean((comp.score || '').trim());
  if (mode === 'vocal') {
    parts.push(t('recipe.sections', { count: comp.stages.filter(s => s.enabled).length }));
  } else if (hasLockedScore) {
    const abcSecs = parseAbcSections(comp.score);
    parts.push(abcSecs.length > 0 ? t('recipe.sections', { count: abcSecs.length }) : t('recipe.withScore'));
  } else if (comp.abc) {
    parts.push(t('recipe.withScore'));
  }
  const lead = comp.globalBlocks.find(b => b.enabled && b.kind === 'instrument' && b.role === 'lead');
  if (lead) parts.push(blockLabel(lead, locale));
  return parts.join(' · ');
}

export interface RecipeChange {
  id: string;
  label: string;
  from: string;
  to: string;
}

function allBlocks(comp: ModularComposition): MusicBlock[] {
  return [...comp.globalBlocks, ...comp.stages.flatMap(s => s.blocks)].filter(b => b.enabled);
}

/** What differs between the recipe of a track and what is being edited now. */
export function recipeChanges(
  from: ModularComposition,
  to: ModularComposition,
  locale: Locale,
  t: Translate,
  hissyReady = false,
): RecipeChange[] {
  const out: RecipeChange[] = [];
  const push = (id: string, label: string, a: string, b: string) => {
    if (a !== b) out.push({ id, label, from: a, to: b });
  };
  const yes = (text: string) => t(text.trim() ? 'setting.filled' : 'setting.empty');

  push('mode', t('recipe.type'), t(`recipe.mode.${creationModeOf(from)}`), t(`recipe.mode.${creationModeOf(to)}`));
  if (from.freePrompt.trim() !== to.freePrompt.trim()) {
    out.push({ id: 'prompt', label: t('recipe.description'), from: from.freePrompt.trim() || '—', to: to.freePrompt.trim() || '—' });
  }
  push('bpm', t('recipe.bpm'), from.bpm ? String(from.bpm) : t('recipe.auto'), to.bpm ? String(to.bpm) : t('recipe.auto'));
  push('key', t('recipe.key'), keyLabel(from.keyscale, locale, t), keyLabel(to.keyscale, locale, t));
  push('meter', t('recipe.meter'), String(from.timesignature), String(to.timesignature));
  push('duration', t('recipe.duration'), durationLabel(from.duration, t), durationLabel(to.duration, t));
  push(
    'sections',
    t('recipe.structure'),
    from.stages.filter(s => s.enabled).map(s => s.tag).join(' → '),
    to.stages.filter(s => s.enabled).map(s => s.tag).join(' → '),
  );
  const lyrics = (c: ModularComposition) => c.stages.map(s => s.lyrics.trim()).join('\n').trim();
  if (lyrics(from) !== lyrics(to)) {
    out.push({ id: 'lyrics', label: t('recipe.lyrics'), from: yes(lyrics(from)), to: lyrics(to) ? t('recipe.edited') : t('setting.empty') });
  }
  const a = allBlocks(from);
  const b = allBlocks(to);
  const names = (blocks: MusicBlock[]) => blocks.map(x => blockLabel(x, locale)).join('、') || '—';
  const removed = a.filter(x => !b.some(y => sameBlock(x, y)));
  const added = b.filter(x => !a.some(y => sameBlock(x, y)));
  if (removed.length || added.length) {
    out.push({ id: 'blocks', label: t('recipe.modules'), from: names(removed), to: names(added) });
  }
  for (const { key } of SETTINGS) {
    if (key === 'seed') continue; // each take has its own; it is shown with the track
    const before = settingValueLabel(from, key, t, hissyReady);
    const after = settingValueLabel(to, key, t, hissyReady);
    push(key, t(`setting.${key}`), before, after);
  }
  return out;
}
