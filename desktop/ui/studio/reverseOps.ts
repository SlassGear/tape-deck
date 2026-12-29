import { presetToModular } from '../modularUtils';
import type {
  BlockKind,
  Locale,
  ModularComposition,
  ModularStage,
  MusicianCatalog,
  ReverseVariationMode,
  StyleReverseInstrumentRole,
  StyleReverseResult,
  StyleReverseVariationResult,
  StyleReverseVocalProfile,
} from '../types';
import {
  buildInstrumentBlock,
  emptyComposition,
  makeBlock,
  newStage,
  normalizeKeyLabel,
  resolveSuggestedBlock,
  sameBlock,
} from './compositionOps';

/** Which findings of the analysis go into the composition. */
export interface ReverseKeep {
  bpm: boolean;
  key: boolean;
  sections: boolean;
  instruments: boolean;
  vocals?: boolean;
}

export const KEEP_ALL: ReverseKeep = { bpm: true, key: true, sections: true, instruments: true, vocals: true };

export interface ReverseChoice {
  presetId: string;
  prompt: string;
  result: StyleReverseResult;
  variation?: StyleReverseVariationResult | null;
  keep?: ReverseKeep;
  /** Write a melody score first; left out, the engine's recommendation is used. */
  abc?: boolean | null;
}

/** The rhythm sentence that follows the sentence about how the sections develop. */
const AFTER_ARC_EN = '(?=(?:spacious unhurried ambient flow|steady organic mid-tempo groove|energetic driving rhythmic pulse))';

function escapeRegExp(text: string): string {
  return text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

/**
 * Take what is switched off out of the prompt as well: the engine reads tempo, key and instruments
 * from there too. Works on the prompts the analysis writes; free text from an audio LLM only loses
 * its tempo and key.
 */
export function trimReversePrompt(
  prompt: string,
  keep: ReverseKeep,
  mode: ReverseVariationMode,
  vocalProfile?: StyleReverseVocalProfile | null,
): string {
  let out = prompt;
  if (!keep.bpm) {
    out = out
      .replace(/速度约?\s*\d{2,3}(?:\.\d+)?\s*BPM，?\s*/gi, '')
      .replace(/\s*(?:\bat )?(?:\b(?:around|about) )?\b\d{2,3}(?:\.\d+)?\s*BPM\b/gi, '');
  }
  if (!keep.key) {
    out = out
      .replace(/\s*\bin [A-G][#b♯♭]?\s*(?:major|minor)\b(?:\s*\((?:[^()]|\([^()]*\))*\))?/gi, '')
      .replace(/调性\s*[A-G][#b♯♭]?\s*(?:major|minor)(?:\s*（[^）]*）)?/gi, '');
  }
  if (!keep.instruments && mode !== 'mashup') {
    out = out
      .replace(/(?:^|(?<=\. ))(?:led by|layered with|anchored by|textured with) [^.]*\.\s*/gi, '')
      .replace(/核心配器：[^；。]*[；。]?/g, '');
  }
  if (!keep.sections || (!keep.instruments && mode !== 'mashup')) {
    out = out.replace(new RegExp(`(?<=\\. )[^.]*\\. ${AFTER_ARC_EN}`, 'i'), '').replace(/动态演进：[^；。]*[；。]?/g, '');
  }
  if (keep.vocals === false) {
    let replaced = false;
    const enPhrase = vocalProfile?.prompt_en?.trim();
    if (enPhrase) {
      const reEn = new RegExp(`${escapeRegExp(enPhrase)}\\.?`, 'i');
      if (reEn.test(out)) {
        out = out.replace(reEn, 'instrumental.');
        replaced = true;
      }
    }
    const zhPhrase = vocalProfile?.prompt_zh?.trim();
    if (!replaced && zhPhrase) {
      const reZh = new RegExp(`${escapeRegExp(zhPhrase)}。?`);
      if (reZh.test(out)) {
        out = out.replace(reZh, '纯音乐（无人声）。');
        replaced = true;
      }
    }
    if (!replaced) {
      if (/[\u4e00-\u9fff]/.test(out)) {
        if (!/纯音乐（无人声）/.test(out)) {
          out = out.replace(
            /(^|；)[^；。]*(?:含人声|人声|主唱|合唱|咏叹|吟唱|圣咏|哼唱|说唱|白声|呐喊)[^；。]*。?$/,
            '$1纯音乐（无人声）。',
          );
        }
      } else if (!/\binstrumental\.?$/i.test(out.trim())) {
        out = out.replace(
          /(^|\.\s+)[^.]*\b(?:vocals?|vocalise|choir|chant|singing|soprano|tenor|humming)\b[^.]*\.?$/i,
          '$1instrumental.',
        );
      }
    }
  }
  return out
    .replace(/，(?=[；。])/g, '')
    .replace(/；\s*，\s*/g, '；')
    .replace(/；{2,}/g, '；')
    .replace(/\.{2,}/g, '.')
    .replace(/\s+([.,;])/g, '$1')
    .replace(/ {2,}/g, ' ')
    .trim();
}

function positive(...values: Array<number | null | undefined>): number | null {
  for (const v of values) {
    if (typeof v === 'number' && Number.isFinite(v) && v > 0) return v;
  }
  return null;
}

export function applyReverseStyle(
  { presetId, prompt, result, variation, keep = KEEP_ALL, abc }: ReverseChoice,
  catalog: MusicianCatalog | undefined,
  locale: Locale,
): ModularComposition {
  const isSfx = result.recommended_mode === 'sfx';
  const mode = variation?.variation_mode || 'faithful';
  const preset = catalog?.presets.find(p => p.id === presetId);
  const presetFits = preset ? (preset.creation_mode === 'sfx') === isSfx : false;
  const base =
    preset && presetFits ? presetToModular(preset, catalog, locale) : emptyComposition(isSfx ? 'sfx' : 'instrumental');
  const name = result.filename.replace(/\.[^.]+$/, '');

  if (isSfx) {
    const seconds = positive(result.recommended_duration, result.duration_seconds) || 4;
    return {
      ...base,
      name,
      basePresetId: presetFits ? base.basePresetId : null,
      styleEn: base.styleEn || result.prompt_en || '',
      styleZh: base.styleZh || result.prompt_zh || '',
      freePrompt: prompt,
      autoPrompt: prompt,
      seed: '',
      duration: Math.min(10, Math.max(1.5, Math.round(seconds * 2) / 2)),
    };
  }

  // Modules of the whole song. The preset was picked for sounding like the reference, so what is
  // switched off has to go from the preset's own modules too.
  const dropped = new Set<BlockKind>();
  if (!keep.instruments && mode !== 'mashup') dropped.add('instrument').add('ensemble');
  if (!keep.instruments || !keep.sections) dropped.add('arc'); // describes sections by their instruments
  if (!keep.key) dropped.add('mode');
  let blocks = base.globalBlocks.filter(b => !dropped.has(b.kind));
  if (mode === 'mashup' && variation?.target_ensemble_id) {
    blocks = blocks.filter(b => b.kind !== 'ensemble' && b.kind !== 'instrument' && b.kind !== 'mixing');
    const ens = resolveSuggestedBlock(catalog, variation.target_ensemble_id);
    if (ens) blocks.unshift(ens);
  }
  const detected: StyleReverseInstrumentRole[] = variation?.detected_instrument_roles?.length
    ? variation.detected_instrument_roles
    : result.detected_instrument_roles?.length
      ? result.detected_instrument_roles
      : (variation?.detected_instruments || result.detected_instruments || []).map((instrument, i) => ({
          name: instrument,
          role: i === 0 ? 'lead' : 'harmony',
        }));
  // In a mashup the listed instruments are the new ensemble's, not the reference's.
  if (detected.length > 0 && (keep.instruments || mode === 'mashup')) {
    blocks = blocks.filter(b => b.kind !== 'instrument');
    for (const inst of detected) {
      if (!inst.name?.trim()) continue;
      const block = buildInstrumentBlock(catalog, inst.name, inst.role);
      if (!blocks.some(b => sameBlock(b, block))) blocks.push(block);
    }
  }
  const targetMode = (result.modal_profile?.primary_mode || result.suggested_mode || '').toLowerCase();
  const flavor =
    keep.key && targetMode
      ? catalog?.palettes.mode_flavors?.find(m => m.id.toLowerCase() === targetMode)
      : undefined;
  if (flavor) {
    blocks = [
      ...blocks.filter(b => b.kind !== 'mode'),
      makeBlock({ kind: 'mode', value: flavor.id, labelZh: flavor['zh-CN'], labelEn: flavor.en }),
    ];
  }

  // Sections
  const sections = (
    variation?.suggested_sections?.length ? variation.suggested_sections : result.suggested_sections || []
  ).filter(s => s && typeof s.tag === 'string' && s.tag.trim());
  const useSections =
    keep.sections &&
    sections.length > 0 &&
    (Boolean(variation?.suggested_sections?.length) ||
      !presetFits ||
      result.analyzer === 'multimodal+mir' ||
      sections.length > base.stages.length);
  let stages: ModularStage[] = useSections
    ? sections.map(s => ({ ...newStage(s.tag.trim()), customCue: (s.cue || '').trim(), lyrics: (s.lyrics || '').trim() }))
    : keep.sections
      ? base.stages
      : emptyComposition('instrumental').stages;
  // Section notes name instruments.
  if (!keep.instruments && mode !== 'mashup') stages = stages.map(s => ({ ...s, customCue: '' }));
  if (mode === 'fresh-twist' && variation?.bridge_solo?.trim() && stages.length > 0) {
    const solo = buildInstrumentBlock(catalog, variation.bridge_solo, 'lead');
    const bridge = stages.findIndex(s => /bridge|solo|break/i.test(s.tag));
    const at = bridge >= 0 ? bridge : Math.floor(stages.length / 2);
    stages = stages.map((s, i) => (i === at ? { ...s, blocks: [...s.blocks, solo] } : s));
  }

  // Remaining suggestions. Instruments were handled above with their roles.
  for (const raw of variation?.suggested_blocks?.length ? variation.suggested_blocks : result.suggested_blocks || []) {
    const block = resolveSuggestedBlock(catalog, raw);
    if (!block || block.kind === 'instrument') continue;
    if (block.kind === 'mode') {
      if (keep.key && (!flavor || variation?.suggested_blocks?.length)) {
        blocks = [...blocks.filter(b => b.kind !== 'mode'), block];
      }
      continue;
    }
    if (block.kind === 'ensemble' && (dropped.has('ensemble') || blocks.some(b => b.kind === 'ensemble'))) continue;
    if (blocks.some(b => sameBlock(b, block)) || stages.some(s => s.blocks.some(b => sameBlock(b, block)))) continue;
    blocks.push(block);
  }

  const recommended = positive(variation?.recommended_duration, result.recommended_duration);
  const bpm = positive(result.bpm);
  const mashupStyle = mode === 'mashup';
  const hasVocals = Boolean(result.vocal_detection?.has_vocals);
  const stripVocals = keep.vocals === false;
  const keepVocals = hasVocals && !stripVocals;
  const vocalProfile = result.vocal_detection?.profile ?? null;
  if (stripVocals) {
    stages = stages.map(s => (s.lyrics ? { ...s, lyrics: '' } : s));
  }
  const detectedVocalStyle = keepVocals
    ? vocalProfile
      ? locale === 'zh-CN'
        ? vocalProfile.prompt_zh || vocalProfile.prompt_en
        : vocalProfile.prompt_en || vocalProfile.prompt_zh
      : result.vocal_detection?.label || ''
    : '';
  // QA Rule 3: only switch into vocal mode when singable stage lyrics exist (never treat style prompt as lyrics)
  const hasStageLyrics = stages.some(s => s.lyrics.trim());
  const useVocalMode = keepVocals && hasStageLyrics;
  const rawStyleEn =
    (!mashupStyle && base.styleEn) || variation?.prompt_en || result.prompt_en || '';
  const rawStyleZh =
    (!mashupStyle && base.styleZh) || variation?.prompt_zh || result.prompt_zh || '';
  const styleEn = stripVocals
    ? trimReversePrompt(rawStyleEn, keep, mode, vocalProfile)
    : keepVocals && !mashupStyle && base.styleEn
      ? base.styleEn.replace(/\s*\binstrumental\b\.?$/i, '').trim()
      : (!mashupStyle && base.styleEn) ||
        trimReversePrompt(variation?.prompt_en || result.prompt_en || '', keep, mode, vocalProfile);
  const styleZh = stripVocals
    ? trimReversePrompt(rawStyleZh, keep, mode, vocalProfile)
    : keepVocals && !mashupStyle && base.styleZh
      ? base.styleZh.replace(/（?纯音乐（无人声）|纯器乐）?。?$/u, '').trim()
      : (!mashupStyle && base.styleZh) ||
        trimReversePrompt(variation?.prompt_zh || result.prompt_zh || '', keep, mode, vocalProfile);
  return {
    ...base,
    name,
    creationMode: useVocalMode ? 'vocal' : 'instrumental',
    instrumental: !useVocalMode,
    language: useVocalMode ? base.language || (locale === 'zh-CN' ? 'zh' : 'en') : '',
    vocalStyle: detectedVocalStyle,
    seed: '',
    freePrompt: prompt,
    autoPrompt: prompt,
    styleEn,
    styleZh,
    globalBlocks: blocks,
    stages,
    bpm: keep.bpm ? (bpm ? Math.round(bpm) : base.bpm) : null,
    keyscale: keep.key ? normalizeKeyLabel(result.key_label) || base.keyscale : '',
    duration: recommended && recommended >= 15 ? Math.round(recommended) : base.duration,
    abc: abc ?? Boolean(variation?.recommended_abc ?? result.recommended_abc ?? base.abc),
    takeStrategy: variation?.take_strategy || (mode === 'faithful' ? 'twin-seeds' : 'safe-vs-creative'),
    loopPenalty:
      positive(variation?.loop_penalty) ||
      (stages.length >= 4 ? Math.max(base.loopPenalty || 1.15, 1.25) : base.loopPenalty),
  };
}
