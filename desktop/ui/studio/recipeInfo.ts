import type { Locale, ModularComposition, MusicBlock, StructureHealth } from '../types';
import { creationModeOf, sameBlock } from './compositionOps';
import { WHOLE, playedAt, playedLength, readAbc } from './score/abcRoll';
import { SETTINGS, settingValueLabel } from './settingsMeta';

type Translate = (key: string, vars?: Record<string, string | number>) => string;

export interface AbcSectionSummary {
  name: string;
  bars: number;
  atSeconds: number;
}

/**
 * Parse `% section` comments from an ABC score into actual sections with bar counts and start times.
 * Falls back to proportional timing when nominal tempo duration exceeds or misses the rendered audio length.
 */
export function parseAbcSections(abc: string | null | undefined, durationSeconds?: number | null): AbcSectionSummary[] {
  const text = (abc || '').trim();
  if (!text) return [];
  const score = readAbc(text);
  const named = score.sections.filter(s => s.name.trim().length > 0);
  if (named.length === 0) return [];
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

  return named.map((sec, i) => {
    const nextAt = i + 1 < named.length ? named[i + 1].at : totalTicks;
    const barCount = bars.filter(b => b.len > 0 && b.at >= sec.at && b.at < nextAt).length;
    const played = playedAt(score, sec.at);
    const atSeconds = useProportional
      ? (played / totalPlayed) * durationSeconds!
      : ((played / WHOLE) * 240) / tempo;
    return {
      name: sec.name.trim(),
      bars: barCount,
      atSeconds: Number.isFinite(atSeconds) && atSeconds >= 0 ? atSeconds : 0,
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
 * Only show structure-vs-duration warnings when sections are actually enforced
 * (Vocal mode or locked ABC score). Hard duration limits (e.g. <12s music or >10s SFX) still show.
 */
export function visibleStructureHealth(
  composition: ModularComposition,
  health?: StructureHealth,
): StructureHealth | undefined {
  if (!health || health.status === 'ok') return undefined;
  const isInstrumental = creationModeOf(composition) === 'instrumental';
  const hasLockedScore = Boolean((composition.score || '').trim());
  const isStageCountWarning =
    health.status === 'too_long_for_structure' || health.status === 'too_short_for_structure';
  if (isStageCountWarning && (health.structure_enforced === false || (isInstrumental && !hasLockedScore))) {
    return undefined;
  }
  return health;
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
    const before = settingValueLabel(from, key, t);
    const after = settingValueLabel(to, key, t);
    push(key, t(`setting.${key}`), before, after);
  }
  return out;
}
