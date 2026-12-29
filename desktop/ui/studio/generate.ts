import type { ActiveReferenceTape, ModularComposition, MusicianCompiledResult } from '../types';
import { creationModeOf } from './compositionOps';
import { resolveEffectiveHissyfilter } from './settingsMeta';

export function compileComposition(comp: ModularComposition): Promise<MusicianCompiledResult> {
  return window.aceStudio.call<MusicianCompiledResult>('musician.compileModular', {
    composition: comp,
    prompt_lang: comp.promptLang || 'en',
  });
}

/** The reference kept with a track: enough to show it and to analyse it again. */
function referenceDigest(reference: ActiveReferenceTape): ActiveReferenceTape {
  const { result: _result, ...digest } = reference;
  return digest;
}

export interface GenerateRequest {
  title: string;
  payload: Record<string, unknown>;
}

/**
 * The one way to a generation request. It compiles the composition as it is now, so a late preview
 * can never be sent, and fails when the compile fails instead of sending the bare description.
 */
export async function buildGenerateRequest(
  comp: ModularComposition,
  opts: {
    titleFrom: 'description' | 'name';
    reference?: ActiveReferenceTape | null;
    fallbackTitle: string;
    hissyfilterReady?: boolean;
  },
): Promise<GenerateRequest> {
  const compiled = await compileComposition(comp);
  const engine = compiled.engine_options;
  const mode = creationModeOf(comp);
  const isSfx = mode === 'sfx';
  const description = comp.freePrompt.trim();
  const name = comp.name.trim();
  const title =
    (opts.titleFrom === 'name' ? name || description.slice(0, 42) : description.slice(0, 42) || name) ||
    opts.fallbackTitle;
  const prompt = String(engine.caption || compiled.active_prompt || description).trim();
  const score = isSfx ? '' : comp.score.trim();

  const payload: Record<string, unknown> = {
    title,
    prompt,
    lyrics: isSfx ? '' : String(engine.lyrics ?? compiled.compiled_lyrics ?? ''),
    creation_mode: mode,
    sfx_post: isSfx
      ? {
          trim_silence: comp.sfxPost?.trimSilence ?? true,
          fade_edges: comp.sfxPost?.fadeEdges ?? true,
          normalize: comp.sfxPost?.normalize ?? true,
        }
      : undefined,
    duration: comp.duration,
    bpm: isSfx ? null : comp.bpm || null,
    keyscale: isSfx ? null : comp.keyscale || null,
    timesignature: comp.timesignature || 4,
    language: mode === 'vocal' ? comp.language || null : null,
    format: comp.format,
    hissyfilter: !isSfx && opts.hissyfilterReady ? resolveEffectiveHissyfilter(comp, true) : undefined,
    seed: comp.seed.trim() ? Number(comp.seed) : null,
    abc: isSfx ? false : comp.abc || Boolean(score),
    sampler: engine.sampler ?? comp.sampler,
    steps: engine.steps ?? comp.steps,
    sampling: engine.sampling ?? null,
    cfg_scale: engine.cfg_scale ?? null,
    score: score || null,
    score_semitones: score ? comp.scoreSemitones || null : null,
    score_octaves: score ? comp.scoreOctaves || null : null,
    user_direction: description,
    take_count: comp.takeCount,
    take_strategy: isSfx ? 'twin-seeds' : comp.takeStrategy,
    genre_key: isSfx ? 'sfx-cinema-film' : comp.basePresetId || 'custom',
    template_id: comp.basePresetId || null,
    recipe: {
      composition: comp,
      reference: opts.reference ? referenceDigest(opts.reference) : undefined,
    },
  };
  const isTransfer =
    mode === 'instrumental' && (comp.instrumentalStrategy || 'organic-arc') === 'vocal-score-transfer';
  if (mode === 'instrumental') {
    const strategy = comp.instrumentalStrategy || 'organic-arc';
    payload.instrumental_strategy = strategy;
    if (strategy === 'vocal-score-transfer') {
      const draft = (comp.draftLyrics || '').trim();
      if (draft) payload.draft_lyrics = draft;
      payload.keep_vocal_reference = Boolean(comp.keepVocalReference);
    }
  }
  if (!isSfx && !isTransfer && comp.loopMode) {
    payload.loop_mode = true;
  }
  if ((isSfx || comp.lockPlanCaption) && prompt) {
    payload.plan_caption = prompt;
    payload.plan_caption_prompt = true;
  }
  return { title, payload };
}
