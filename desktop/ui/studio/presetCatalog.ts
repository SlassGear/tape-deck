import { pickLocalized } from '../i18n';
import type { Locale, MusicianCatalog, MusicianPreset, PlayableItem } from '../types';
import type { Translate } from './musicianModel';
import { CURATED_VIBES, type CuratedVibeMeta } from './quickContent';
import { keyLabel } from './recipeInfo';

/** What both ways to create know about the styles, so that they cannot offer different ones. */
export function presetMeta(p: MusicianPreset, locale: Locale, t: Translate): string {
  if (p.creation_mode === 'sfx') return `${t('recipe.mode.sfx')} · ${p.duration}s`;
  return [`${p.bpm} BPM`, keyLabel(p.keyscale, locale, t), !p.instrumental && t('recipe.mode.vocal')].filter(Boolean).join(' · ');
}

function playablePreset(p: MusicianPreset, locale: Locale, t: Translate): PlayableItem {
  return {
    id: `musician:${p.id}`,
    title: pickLocalized(p.name, locale),
    subtitle: presetMeta(p, locale, t),
    audioPath: p.sample_audio_path!,
    accent: p.accent,
  };
}

/** The sample of a preset, with those of all others to step through. */
export function presetPlayback(
  p: MusicianPreset,
  catalog: MusicianCatalog,
  locale: Locale,
  t: Translate,
): [PlayableItem, PlayableItem[]] {
  const queue = catalog.presets.filter(x => x.sample_audio_path).map(x => playablePreset(x, locale, t));
  return [playablePreset(p, locale, t), queue];
}

export function matchesQuery(query: string, ...texts: Array<string | undefined>): boolean {
  const q = query.trim().toLowerCase();
  return !q || texts.join(' ').toLowerCase().includes(q);
}

export const curatedOf = (id: string): CuratedVibeMeta | undefined => CURATED_VIBES.find(v => v.presetId === id);

export function presetMatches(p: MusicianPreset, query: string): boolean {
  const curated = curatedOf(p.id);
  return matchesQuery(
    query,
    p.id,
    p.name['zh-CN'],
    p.name.en,
    p.summary['zh-CN'],
    p.summary.en,
    p.keyscale,
    String(p.bpm),
    curated && `${curated.labelZh} ${curated.labelEn} ${curated.tagZh} ${curated.tagEn}`,
  );
}

export function presetCategories(catalog: MusicianCatalog, locale: Locale): Array<{ id: string; label: string }> {
  return catalog.categories.map(c => ({ id: c.key, label: pickLocalized(c.name, locale) }));
}
