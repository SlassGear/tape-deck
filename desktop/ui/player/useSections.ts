import { useEffect, useMemo, useState } from 'react';
import { normalizeComposition } from '../studio/compositionOps';
import { sectionLabel, sectionWeight } from '../studio/musicianModel';
import { WHOLE, playedAt, readAbc } from '../studio/score/abcRoll';
import type { Locale, ModularStage, TrackRecipe, TrackRecord } from '../types';

export interface SongSection {
  name: string;
  /** Seconds from the start. An estimate: the engine does not tell where a section begins. */
  at: number;
}

/**
 * An instrumental without a score has none to show: the engine drops section tags without words when it
 * plans the song, so the sections of the recipe are not the ones that are heard.
 *
 * Sections of a finished track: from the score written for it, else shared out over the length of its recipe.
 */
export function useSections(track: TrackRecord | undefined, duration: number, locale: Locale): SongSection[] {
  const [recipe, setRecipe] = useState<{ id: string; stages: ModularStage[] } | null>(null);
  const abc = track?.score_abc || '';
  const wantsRecipe = Boolean(track?.has_recipe && !abc && track.creation_mode === 'vocal');

  useEffect(() => {
    if (!track || !wantsRecipe) return;
    let alive = true;
    window.aceStudio
      .call<{ recipe: TrackRecipe | null }>('track.recipe', { id: track.id })
      .then(res => {
        if (alive && res.recipe) setRecipe({ id: track.id, stages: normalizeComposition(res.recipe.composition).stages.filter(s => s.enabled) });
      })
      .catch(() => {});
    return () => {
      alive = false;
    };
  }, [track?.id, wantsRecipe]);

  return useMemo(() => {
    if (!track || !(duration > 0)) return [];
    let sections: SongSection[] = [];
    if (abc) {
      const score = readAbc(abc);
      sections = score.sections.map(s => ({ name: sectionLabel(s.name, locale), at: ((playedAt(score, s.at) / WHOLE) * 240) / (score.tempo || 120) }));
    } else if (wantsRecipe && recipe?.id === track.id) {
      const total = recipe.stages.reduce((sum, s) => sum + sectionWeight(s), 0);
      let before = 0;
      sections = recipe.stages.map(s => {
        const at = (before / total) * duration;
        before += sectionWeight(s);
        return { name: sectionLabel(s.tag, locale), at };
      });
    }
    sections = sections.filter(s => s.at < duration - 0.5);
    return sections.length > 1 ? sections : [];
  }, [track?.id, abc, recipe, wantsRecipe, duration, locale]);
}
