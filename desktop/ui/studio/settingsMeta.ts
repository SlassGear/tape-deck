import { SAMPLER_DEFAULT_STEPS, findPresetAndVariant, presetToModular } from '../modularUtils';
import type { Locale, ModularComposition, MusicianCatalog } from '../types';
import { creationModeOf, emptyComposition } from './compositionOps';

export { SAMPLER_DEFAULT_STEPS };

export const QUALITY_TIERS = {
  fast: { sampler: 'ab3', steps: 15 },
  default: { sampler: 'midpoint', steps: 16 },
  high: { sampler: 'euler50', steps: 50 },
} as const;

export type QualityTier = 'fast' | 'default' | 'high' | 'custom';

export function qualityTierOf(sampler: string, steps: number): QualityTier {
  const normalized = (sampler || '').trim().toLowerCase();
  if (normalized === QUALITY_TIERS.fast.sampler && steps === QUALITY_TIERS.fast.steps) return 'fast';
  if (normalized === QUALITY_TIERS.default.sampler && steps === QUALITY_TIERS.default.steps) return 'default';
  if (normalized === QUALITY_TIERS.high.sampler && steps === QUALITY_TIERS.high.steps) return 'high';
  return 'custom';
}

/** The four groups of advanced settings, most used first. Every advanced setting lives in exactly one of them. */
export type SettingGroup = 'takes' | 'render' | 'score' | 'prompt';
export const SETTING_GROUPS: SettingGroup[] = ['takes', 'score', 'render', 'prompt'];

export type SettingKey =
  | 'takeCount'
  | 'takeStrategy'
  | 'musicTemperature'
  | 'seed'
  | 'loopPenalty'
  | 'sampler'
  | 'steps'
  | 'cfgScale'
  | 'format'
  | 'hissyfilter'
  | 'sfxPost'
  | 'abc'
  | 'score'
  | 'scoreSemitones'
  | 'scoreOctaves'
  | 'lockPlanCaption'
  | 'promptLang';

export const SETTINGS: Array<{ key: SettingKey; group: SettingGroup }> = [
  { key: 'takeCount', group: 'takes' },
  { key: 'takeStrategy', group: 'takes' },
  { key: 'musicTemperature', group: 'takes' },
  { key: 'seed', group: 'takes' },
  { key: 'loopPenalty', group: 'render' },
  { key: 'sampler', group: 'render' },
  { key: 'steps', group: 'render' },
  { key: 'cfgScale', group: 'render' },
  { key: 'format', group: 'render' },
  { key: 'hissyfilter', group: 'render' },
  { key: 'sfxPost', group: 'render' },
  { key: 'abc', group: 'score' },
  { key: 'score', group: 'score' },
  { key: 'scoreSemitones', group: 'score' },
  { key: 'scoreOctaves', group: 'score' },
  { key: 'lockPlanCaption', group: 'prompt' },
  { key: 'promptLang', group: 'prompt' },
];

/** Values a setting returns to: what the loaded preset recommends, or the default of this type. */
export function settingsBaseline(
  comp: ModularComposition,
  catalog: MusicianCatalog | undefined,
  locale: Locale,
): ModularComposition {
  const mode = creationModeOf(comp);
  const preset = findPresetAndVariant(catalog, comp.basePresetId, comp.baseVariantId)?.resolved;
  const base = preset ? presetToModular(preset, catalog, locale) : emptyComposition(mode);
  return { ...(creationModeOf(base) === mode ? base : emptyComposition(mode)), seed: '', promptLang: 'en' };
}

const CHIPTUNE_PRESET_OR_TEXT_RE = /\b(?:8[-\s]?bit|chiptune|nes|2a03|famicom|game\s*boy|gameboy|dmg)\b/i;

export function isChiptuneComposition(comp: ModularComposition): boolean {
  if (creationModeOf(comp) === 'sfx') return false;
  if (comp.globalBlocks.some(b => b.enabled && b.kind === 'ensemble' && b.value === 'nes-2a03-chip')) {
    return true;
  }
  const haystack = [comp.basePresetId, comp.baseVariantId, comp.styleEn, comp.freePrompt]
    .filter(Boolean)
    .join(' ');
  return CHIPTUNE_PRESET_OR_TEXT_RE.test(haystack);
}

/** Effective hissyfilter strength: 0 for SFX, chiptune, or uninstalled addon; otherwise explicit value or smart default 0.25. */
export function resolveEffectiveHissyfilter(comp: ModularComposition, hissyReady: boolean): number {
  if (creationModeOf(comp) === 'sfx' || !hissyReady) return 0;
  if (comp.hissyfilter !== undefined) return comp.hissyfilter;
  return isChiptuneComposition(comp) ? 0 : 0.25;
}

function valueOf(comp: ModularComposition, key: SettingKey, hissyReady = false): string {
  if (key === 'promptLang') return comp.promptLang || 'en';
  if (key === 'hissyfilter') return String(resolveEffectiveHissyfilter(comp, hissyReady));
  if (key === 'sfxPost') {
    const p = comp.sfxPost;
    return `${p?.trimSilence ?? true}/${p?.fadeEdges ?? true}/${p?.normalize ?? true}`;
  }
  return String(comp[key] ?? '').trim();
}

/** Settings that have no effect right now, with the reason (a locale key). */
export function settingIgnoredReason(comp: ModularComposition, key: SettingKey): string | null {
  const sfx = creationModeOf(comp) === 'sfx';
  if (sfx && ['takeStrategy', 'abc', 'score', 'scoreSemitones', 'scoreOctaves', 'lockPlanCaption'].includes(key)) {
    return 'effect.sfxIgnores';
  }
  if (!sfx && key === 'sfxPost') return 'effect.sfxOnly';
  if (key === 'takeStrategy' && comp.takeCount < 2) return 'effect.needsTwoTakes';
  if (key === 'musicTemperature' && !sfx && comp.takeCount > 1 && comp.takeStrategy === 'safe-vs-creative') {
    return 'effect.temperatureFixed';
  }
  if (key === 'abc' && comp.score.trim()) return 'effect.scoreForcesAbc';
  if ((key === 'scoreSemitones' || key === 'scoreOctaves') && !comp.score.trim()) return 'effect.needsScore';
  return null;
}

export function changedSettings(
  comp: ModularComposition,
  baseline: ModularComposition,
  hissyReady = false,
): SettingKey[] {
  return SETTINGS.map(s => s.key).filter(
    key => valueOf(comp, key, hissyReady) !== valueOf(baseline, key, hissyReady) && settingIgnoredReason(comp, key) === null,
  );
}

export type BasicParamKey = 'bpm' | 'keyscale' | 'timesignature' | 'duration';
export const BASIC_PARAM_KEYS: BasicParamKey[] = ['bpm', 'keyscale', 'timesignature', 'duration'];

export function isBasicParamModified(
  comp: ModularComposition,
  baseline: ModularComposition,
  key: BasicParamKey,
): boolean {
  if (creationModeOf(comp) === 'sfx') {
    return key === 'duration' ? comp.duration !== baseline.duration : false;
  }
  switch (key) {
    case 'bpm':
      return comp.bpm !== baseline.bpm;
    case 'keyscale':
      return (comp.keyscale || '').trim() !== (baseline.keyscale || '').trim();
    case 'timesignature':
      return comp.timesignature !== baseline.timesignature;
    case 'duration':
      return comp.duration !== baseline.duration;
  }
}

export function countModifiedBasics(
  comp: ModularComposition,
  baseline: ModularComposition,
): number {
  return BASIC_PARAM_KEYS.filter(key => isBasicParamModified(comp, baseline, key)).length;
}

export function isGroupModified(
  changed: SettingKey[],
  group: SettingGroup,
  hide: SettingKey[] = [],
): boolean {
  if (changed.length === 0) return false;
  const hidden = new Set(hide);
  const changedSet = new Set(changed);
  return SETTINGS.some(s => s.group === group && !hidden.has(s.key) && changedSet.has(s.key));
}

export function resetSettings(
  comp: ModularComposition,
  baseline: ModularComposition,
  keys: SettingKey[] = SETTINGS.map(s => s.key),
): ModularComposition {
  const next = { ...comp, ...Object.fromEntries(keys.map(key => [key, baseline[key]])) } as ModularComposition;
  if (
    keys.includes('sampler') &&
    !keys.includes('steps') &&
    comp.steps === SAMPLER_DEFAULT_STEPS[comp.sampler]
  ) {
    next.steps = baseline.steps;
  }
  return next;
}

type Translate = (key: string, vars?: Record<string, string | number>) => string;

export function settingValueLabel(
  comp: ModularComposition,
  key: SettingKey,
  t: Translate,
  hissyReady = false,
): string {
  switch (key) {
    case 'takeCount':
      return `×${comp.takeCount}`;
    case 'takeStrategy':
      return t(comp.takeStrategy === 'twin-seeds' ? 'setting.takeStrategy.twin' : 'setting.takeStrategy.safe');
    case 'musicTemperature':
    case 'loopPenalty':
      return comp[key].toFixed(2);
    case 'cfgScale':
      return comp.cfgScale.toFixed(1);
    case 'format':
      return comp.format === 'ogg' ? 'OGG' : comp.format.toUpperCase();
    case 'hissyfilter':
      return `${Math.round(resolveEffectiveHissyfilter(comp, hissyReady) * 100)}%`;
    case 'seed':
      return comp.seed.trim() ? `#${comp.seed.trim()}` : t('setting.random');
    case 'score':
      return t(comp.score.trim() ? 'setting.filled' : 'setting.empty');
    case 'promptLang':
      return comp.promptLang === 'zh-CN' ? '中文' : 'English';
    case 'abc':
    case 'lockPlanCaption':
      return t(comp[key] ? 'setting.on' : 'setting.off');
    case 'sfxPost':
      return t('setting.custom');
    default:
      return String(comp[key]);
  }
}
