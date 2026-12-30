import { pickLocalized } from './i18n';
import type {
  AudioFormat,
  BlockKind,
  CreationMode,
  LibraryEntry,
  Locale,
  ModularComposition,
  ModularStage,
  MusicBlock,
  MusicianCatalog,
  MusicianPreset,
  MusicianVariationMacro,
  StarterCombo,
  StructureBlueprint,
  TrackRecord,
} from './types';

let _uidCounter = 1;
export function makeUid(prefix = 'blk'): string {
  _uidCounter += 1;
  return `${prefix}-${Date.now().toString(36)}-${_uidCounter}`;
}

export const SAMPLER_DEFAULT_STEPS: Record<string, number> = {
  midpoint: 16,
  ab3: 15,
  euler50: 50,
  euler16: 16,
};

export const BLOCK_KIND_COLORS: Record<BlockKind, string> = {
  ensemble: '#22c55e',
  instrument: '#38bdf8',
  mode: '#f59e0b',
  motif: '#eab308',
  emotion: '#f97316',
  arc: '#fb923c',
  atmosphere: '#14b8a6',
  mixing: '#a855f7',
  engine: '#64748b',
};

export function createEmptyComposition(): ModularComposition {
  return {
    name: '',
    basePresetId: null,
    baseVariantId: undefined,
    creationMode: 'instrumental',
    icon: 'sparkles',
    accent: '#38bdf8',
    freePrompt: '',
    styleEn: '',
    styleZh: '',
    globalBlocks: [],
    stages: [
      { id: makeUid('stg'), tag: 'Intro', enabled: true, blocks: [], customCue: '', lyrics: '' },
      { id: makeUid('stg'), tag: 'Theme A', enabled: true, blocks: [], customCue: '', lyrics: '' },
      { id: makeUid('stg'), tag: 'Theme B', enabled: true, blocks: [], customCue: '', lyrics: '' },
      { id: makeUid('stg'), tag: 'Bridge', enabled: true, blocks: [], customCue: '', lyrics: '' },
      { id: makeUid('stg'), tag: 'Theme A Reprise', enabled: true, blocks: [], customCue: '', lyrics: '' },
      { id: makeUid('stg'), tag: 'Outro', enabled: true, blocks: [], customCue: '', lyrics: '' },
    ],
    bpm: null,
    keyscale: '',
    timesignature: 4,
    duration: 75,
    instrumental: true,
    vocalStyle: '',
    language: '',
    seed: '',
    abc: false,
    lockPlanCaption: false,
    musicTemperature: 1.0,
    loopPenalty: 1.25,
    cfgScale: 1.0,
    sampler: 'midpoint',
    steps: 16,
    score: '',
    scoreSemitones: 0,
    scoreOctaves: 0,
    format: 'mp3',
    hissyfilter: undefined,
    takeCount: 2,
    takeStrategy: 'safe-vs-creative',
    sfxPost: { trimSilence: true, fadeEdges: true, normalize: true },
    instrumentalStrategy: 'organic-arc',
    draftLyrics: '',
    keepVocalReference: false,
    loopMode: false,
  };
}

const EXTRA_ZH_FALLBACK: Record<string, string> = {
  'sweeping high violins': '高亢抒情高音小提琴群',
  'expressive solo cello': '深情独奏大提琴',
  'spiccato string ostinato': '短弓急促弦乐固定音型',
  'soaring trumpet melody': '高亢小号主奏',
  'gentle music box celesta': '清透八音盒与钢片琴',
  'delicate harp arpeggios': '轻盈竖琴分解和弦',
  'muted jazz trumpet': '弱音爵士小号',
  'acoustic upright double bass': '原声低音贝斯',
};

function lookupZh(catalog: MusicianCatalog | undefined, value: string): string {
  const low = value.trim().toLowerCase();
  if (EXTRA_ZH_FALLBACK[low]) return EXTRA_ZH_FALLBACK[low];
  if (!catalog) return value;
  for (const role of Object.values(catalog.palettes.instruments)) {
    const f = role.find(x => x.en.toLowerCase() === low);
    if (f) return f['zh-CN'];
  }
  for (const group of [
    catalog.palettes.motifs || [],
    catalog.palettes.emotions || [],
    catalog.palettes.dynamic_arcs || [],
    catalog.palettes.atmospheres || [],
    catalog.palettes.mixing_post || [],
  ]) {
    const f = group.find(x => x.en.toLowerCase() === low);
    if (f) return f['zh-CN'];
  }
  return value;
}

export function resolvePresetVariant(
  preset: MusicianPreset,
  variantId?: string | null,
): MusicianPreset {
  const variants = preset.variants;
  if (!variants || variants.length === 0) {
    return { ...preset, active_variant_id: undefined };
  }
  const defaultVariant = variants.find(v => v.is_default || v.id === 'default') || variants[0];
  const defaultId = defaultVariant?.id || 'default';
  if (!variantId || variantId === 'default' || (variantId === defaultId && defaultVariant?.is_default)) {
    return {
      ...preset,
      active_variant_id: defaultId,
    };
  }
  const variant = variants.find(
    v => v.id === variantId || (v.legacy_preset_id && v.legacy_preset_id === variantId),
  );
  if (!variant || variant.is_default || variant.id === 'default') {
    return {
      ...preset,
      active_variant_id: variant?.id || defaultId,
    };
  }
  const ov = variant.overrides || {};
  const mergedInstruments = ov.instruments
    ? {
        lead: ov.instruments.lead ?? preset.instruments.lead,
        harmony: ov.instruments.harmony ?? preset.instruments.harmony,
        bass: ov.instruments.bass ?? preset.instruments.bass,
        rhythm: ov.instruments.rhythm ?? preset.instruments.rhythm,
        texture: ov.instruments.texture ?? preset.instruments.texture,
      }
    : preset.instruments;
  const mergedSections = ov.sections
    ? ov.sections.map(sec => ({ ...sec }))
    : preset.sections;
  const resolvedSampleAudio =
    variant.sample_audio !== undefined
      ? variant.sample_audio
      : ov.sample_audio !== undefined
        ? ov.sample_audio
        : preset.sample_audio;
  const explicitPath =
    variant.sample_audio_path !== undefined
      ? variant.sample_audio_path
      : ov.sample_audio_path !== undefined
        ? ov.sample_audio_path
        : undefined;
  const sameAudio =
    !resolvedSampleAudio ||
    (preset.sample_audio != null && resolvedSampleAudio.sha256 === preset.sample_audio.sha256);
  const resolvedSampleAudioPath =
    explicitPath !== undefined ? explicitPath : sameAudio ? preset.sample_audio_path : null;
  const resolvedSampleAudioReady =
    variant.sample_audio_ready !== undefined
      ? variant.sample_audio_ready
      : ov.sample_audio_ready !== undefined
        ? ov.sample_audio_ready
        : Boolean(resolvedSampleAudioPath);
  const resolvedCompiled = variant.compiled ?? ov.compiled ?? preset.compiled;
  return {
    ...preset,
    ...ov,
    id: preset.id,
    variants: preset.variants,
    instruments: mergedInstruments,
    sections: mergedSections,
    sample_audio: resolvedSampleAudio ?? preset.sample_audio,
    sample_audio_path: resolvedSampleAudioPath,
    sample_audio_ready: resolvedSampleAudioReady,
    compiled: resolvedCompiled,
    active_variant_id: variant.id,
  };
}

export function findPresetAndVariant(
  catalog: MusicianCatalog | undefined,
  presetId: string | undefined | null,
  variantId?: string | null,
): { preset: MusicianPreset; variantId: string; resolved: MusicianPreset } | null {
  if (!catalog || !presetId) return null;
  const raw = presetId.trim();
  if (!raw) return null;

  let lookupId = raw;
  let targetVariantId = variantId || undefined;
  const atIdx = raw.indexOf('@');
  if (atIdx > 0) {
    lookupId = raw.slice(0, atIdx);
    if (!targetVariantId) {
      targetVariantId = raw.slice(atIdx + 1) || undefined;
    }
  }

  let preset = catalog.presets.find(p => p.id === lookupId);
  if (!preset && catalog.preset_aliases) {
    const alias = catalog.preset_aliases[lookupId];
    if (alias) {
      preset = catalog.presets.find(p => p.id === alias.preset_id);
      if (!targetVariantId) {
        targetVariantId = alias.variant_id;
      }
    }
  }
  if (!preset) {
    for (const candidate of catalog.presets) {
      const legacyVar = candidate.variants?.find(v => v.legacy_preset_id === lookupId);
      if (legacyVar) {
        preset = candidate;
        if (!targetVariantId) {
          targetVariantId = legacyVar.id;
        }
        break;
      }
    }
  }
  if (!preset) return null;

  const resolved = resolvePresetVariant(preset, targetVariantId);
  return {
    preset,
    variantId: resolved.active_variant_id || 'default',
    resolved,
  };
}

export function presetAudioKey(preset: MusicianPreset): string {
  const vid = preset.active_variant_id;
  if (!vid || vid === 'default') return preset.id;
  const variant = preset.variants?.find(v => v.id === vid);
  if (variant?.is_default) return preset.id;
  return variant?.audio_key || `${preset.id}@${vid}`;
}

export function formatSelectedPresetId(
  presetId: string | undefined | null,
  variantId?: string | null,
): string | null {
  if (!presetId) return null;
  if (variantId && variantId !== 'default') {
    return `${presetId}@${variantId}`;
  }
  return presetId;
}

export function presetToModular(
  preset: MusicianPreset,
  catalog: MusicianCatalog | undefined,
  locale: Locale,
  preserveDuration?: number | null
): ModularComposition {
  const blocks: MusicBlock[] = [];
  const push = (
    kind: BlockKind,
    value: string,
    labelZh: string,
    labelEn: string,
    role?: MusicBlock['role'],
    accent?: string
  ) => {
    if (!value.trim()) return;
    blocks.push({
      uid: makeUid('blk'),
      kind,
      value: value.trim(),
      labelZh: labelZh || value,
      labelEn: labelEn || value,
      role,
      enabled: true,
      accent: accent || BLOCK_KIND_COLORS[kind],
    });
  };

  if (preset.ensemble_id && catalog?.ensembles) {
    const ens = catalog.ensembles.find(e => e.id === preset.ensemble_id);
    if (ens) {
      push('ensemble', ens.id, ens.name['zh-CN'], ens.name.en, undefined, ens.accent);
    }
  }
  if (preset.mode_flavor && catalog?.palettes.mode_flavors) {
    const m = catalog.palettes.mode_flavors.find(x => x.id === preset.mode_flavor);
    if (m) push('mode', m.id, m['zh-CN'], m.en);
  }
  if (preset.motif?.en) {
    push('motif', preset.motif.en, preset.motif['zh-CN'] || preset.motif.en, preset.motif.en);
  }
  const roles: Array<'lead' | 'harmony' | 'bass' | 'rhythm' | 'texture'> = [
    'lead',
    'harmony',
    'bass',
    'rhythm',
    'texture',
  ];
  for (const r of roles) {
    for (const val of preset.instruments[r] || []) {
      push('instrument', val, lookupZh(catalog, val), val, r);
    }
  }
  if (preset.emotion?.en) {
    push('emotion', preset.emotion.en, preset.emotion['zh-CN'] || preset.emotion.en, preset.emotion.en);
  }
  if (preset.dynamic_arc?.en) {
    push('arc', preset.dynamic_arc.en, preset.dynamic_arc['zh-CN'] || preset.dynamic_arc.en, preset.dynamic_arc.en);
  }
  if (preset.atmosphere?.en) {
    push('atmosphere', preset.atmosphere.en, preset.atmosphere['zh-CN'] || preset.atmosphere.en, preset.atmosphere.en);
  }
  for (const mx of preset.mixing_post || []) {
    push('mixing', mx, lookupZh(catalog, mx), mx);
  }

  const stages: ModularStage[] = (preset.sections || []).map(sec => ({
    id: makeUid('stg'),
    tag: sec.tag || 'Section',
    enabled: true,
    blocks: [],
    customCue: sec.cue || '',
    lyrics: sec.lyrics || '',
  }));

  const cmode: CreationMode =
    preset.creation_mode || (preset.instrumental ? 'instrumental' : 'vocal');
  const isSfx = cmode === 'sfx';
  const sampler = isSfx ? 'midpoint' : (preset.sampler || 'midpoint');
  const steps = isSfx ? 16 : (preset.steps ?? SAMPLER_DEFAULT_STEPS[sampler] ?? 16);
  return {
    name: pickLocalized(preset.name, locale),
    basePresetId: preset.id,
    baseVariantId: preset.active_variant_id || (preset.variants?.length ? 'default' : undefined),
    baseStageCues: undefined,
    creationMode: cmode,
    icon: preset.icon || 'music',
    accent: preset.accent || '#38bdf8',
    freePrompt: preset.user_direction || '',
    autoPrompt: preset.user_direction || undefined,
    styleEn: preset.style.en || '',
    styleZh: preset.style['zh-CN'] || preset.style.en || '',
    globalBlocks: blocks,
    stages: stages.length > 0 ? stages : createEmptyComposition().stages,
    bpm: isSfx ? null : preset.bpm || null,
    keyscale: isSfx ? '' : preset.keyscale || '',
    timesignature: preset.timesignature || 4,
    duration: preserveDuration !== undefined ? preserveDuration : preset.duration || (isSfx ? 3 : 75),
    instrumental: isSfx ? true : preset.instrumental,
    vocalStyle: preset.vocal_style?.en || preset.vocal_style?.['zh-CN'] || '',
    language: isSfx ? '' : preset.language || '',
    seed: preset.seed ? String(preset.seed) : '',
    abc: isSfx ? false : Boolean(preset.abc ?? false),
    lockPlanCaption: isSfx ? true : Boolean(preset.lock_plan_caption),
    musicTemperature: preset.music_temperature ?? 1.0,
    loopPenalty: preset.loop_penalty ?? (preset.loop_mode ? 1.18 : isSfx ? 1.2 : 1.25),
    cfgScale: preset.cfg_scale ?? 1.0,
    sampler,
    steps,
    score: preset.score || '',
    scoreSemitones: preset.score_semitones || 0,
    scoreOctaves: preset.score_octaves || 0,
    format: isSfx ? 'wav' : 'mp3',
    hissyfilter: isSfx ? 0 : undefined,
    takeCount: isSfx ? 4 : 2,
    takeStrategy: isSfx || Boolean(preset.lock_plan_caption) ? 'twin-seeds' : 'safe-vs-creative',
    sfxPost: { trimSilence: true, fadeEdges: true, normalize: true },
    instrumentalStrategy: isSfx
      ? 'organic-arc'
      : preset.form_method || preset.instrumental_strategy || 'organic-arc',
    draftLyrics:
      isSfx
        ? ''
        : preset.draft_lyrics ||
          (preset.draft_lyrics_template_id
            ? catalog?.draft_lyrics_templates?.find(tpl => tpl.id === preset.draft_lyrics_template_id)?.lyrics || ''
            : ''),
    keepVocalReference: isSfx ? false : Boolean(preset.keep_vocal_reference),
    loopMode: isSfx ? false : Boolean(preset.loop_mode),
  };
}

export interface StageMigrationPlan {
  fromCount: number;
  toCount: number;
  migratedBlockCount: number;
  droppedBlockCount: number;
  droppedStageNames: string[];
  hasLyricsLoss: boolean;
  nextStages: ModularStage[];
}

export function planStageMigration(
  oldStages: ModularStage[],
  targetTemplates: Array<{ tag: string; cue: string; lyrics: string }>
): StageMigrationPlan {
  const norm = (tag: string) => tag.trim().toLowerCase();
  const family = (tag: string) => norm(tag).replace(/\s*\d+$/, '').trim();

  const usedOld = new Set<number>();
  const assignedOldIdx: Array<number | null> = targetTemplates.map(() => null);

  // Pass 1: Exact normalized tag match
  for (let ti = 0; ti < targetTemplates.length; ti++) {
    const targetNorm = norm(targetTemplates[ti].tag);
    for (let oi = 0; oi < oldStages.length; oi++) {
      if (usedOld.has(oi)) continue;
      if (norm(oldStages[oi].tag) === targetNorm) {
        assignedOldIdx[ti] = oi;
        usedOld.add(oi);
        break;
      }
    }
  }

  // Pass 2: Same-family sequential match
  for (let ti = 0; ti < targetTemplates.length; ti++) {
    if (assignedOldIdx[ti] !== null) continue;
    const targetFamily = family(targetTemplates[ti].tag);
    if (!targetFamily) continue;
    for (let oi = 0; oi < oldStages.length; oi++) {
      if (usedOld.has(oi)) continue;
      if (family(oldStages[oi].tag) === targetFamily) {
        assignedOldIdx[ti] = oi;
        usedOld.add(oi);
        break;
      }
    }
  }

  // Pass 3: Positional sequential fallback for remaining unused old stages
  // Prioritize unused old stages that carry content (blocks or lyrics), then empty ones, preserving order
  const remainingWithContent: number[] = [];
  const remainingEmpty: number[] = [];
  for (let oi = 0; oi < oldStages.length; oi++) {
    if (usedOld.has(oi)) continue;
    const stg = oldStages[oi];
    if ((stg.blocks?.length ?? 0) > 0 || Boolean(stg.lyrics?.trim())) {
      remainingWithContent.push(oi);
    } else {
      remainingEmpty.push(oi);
    }
  }
  const fallbackPool = [...remainingWithContent, ...remainingEmpty];
  let poolCursor = 0;
  for (let ti = 0; ti < targetTemplates.length; ti++) {
    if (assignedOldIdx[ti] !== null) continue;
    if (poolCursor >= fallbackPool.length) break;
    const oi = fallbackPool[poolCursor++];
    assignedOldIdx[ti] = oi;
    usedOld.add(oi);
  }

  const nextStages: ModularStage[] = targetTemplates.map((tpl, ti) => {
    const oi = assignedOldIdx[ti];
    const prev = oi !== null ? oldStages[oi] : undefined;
    return {
      id: makeUid('stg'),
      tag: tpl.tag,
      enabled: true,
      blocks: prev?.blocks ? [...prev.blocks] : [],
      customCue: prev?.customCue?.trim() ? prev.customCue : tpl.cue,
      lyrics: prev?.lyrics?.trim() ? prev.lyrics : tpl.lyrics,
    };
  });

  let migratedBlockCount = 0;
  let droppedBlockCount = 0;
  const droppedStageNames: string[] = [];
  let hasLyricsLoss = false;

  for (let oi = 0; oi < oldStages.length; oi++) {
    const stg = oldStages[oi];
    const blockCount = stg.blocks?.length ?? 0;
    if (usedOld.has(oi)) {
      migratedBlockCount += blockCount;
    } else {
      droppedBlockCount += blockCount;
      if (blockCount > 0) {
        droppedStageNames.push(stg.tag);
      }
      if (stg.lyrics?.trim()) {
        hasLyricsLoss = true;
      }
    }
  }

  return {
    fromCount: oldStages.length,
    toCount: targetTemplates.length,
    migratedBlockCount,
    droppedBlockCount,
    droppedStageNames,
    hasLyricsLoss,
    nextStages,
  };
}

export function applyBlueprintToComposition(
  current: ModularComposition,
  blueprint: StructureBlueprint
): ModularComposition {
  const isSfx = blueprint.mode === 'sfx';
  const wasSfx = (current.creationMode || (current.instrumental ? 'instrumental' : 'vocal')) === 'sfx';
  const { nextStages } = planStageMigration(current.stages, blueprint.stages);
  const isLoopBlueprint = blueprint.id === 'game-earworm-loop';
  return {
    ...current,
    basePresetId: isSfx !== wasSfx ? null : current.basePresetId,
    baseVariantId: isSfx !== wasSfx ? undefined : current.baseVariantId,
    baseStageCues: undefined,
    creationMode: isSfx ? 'sfx' : wasSfx ? blueprint.mode : current.creationMode || blueprint.mode,
    instrumental: isSfx ? true : blueprint.mode === 'vocal' ? false : current.instrumental,
    duration: blueprint.recommended_duration,
    stages: nextStages,
    abc: isSfx ? false : wasSfx ? false : current.abc,
    lockPlanCaption: isSfx ? true : wasSfx ? false : current.lockPlanCaption,
    sampler: isSfx ? 'midpoint' : wasSfx ? 'midpoint' : current.sampler,
    steps: isSfx ? 16 : wasSfx ? 16 : current.steps,
    hissyfilter: isSfx ? 0 : wasSfx ? undefined : current.hissyfilter,
    format: isSfx ? 'wav' : wasSfx ? 'mp3' : current.format,
    takeCount: isSfx ? 4 : wasSfx ? 2 : current.takeCount,
    takeStrategy: isSfx ? 'twin-seeds' : wasSfx ? 'safe-vs-creative' : current.takeStrategy,
    bpm: isSfx ? null : current.bpm,
    keyscale: isSfx ? '' : current.keyscale,
    loopMode: isSfx ? false : isLoopBlueprint,
    loopPenalty: isSfx
      ? 1.2
      : isLoopBlueprint
        ? 1.18
        : wasSfx || current.loopPenalty === 1.18
          ? 1.25
          : current.loopPenalty,
    instrumentalStrategy: isLoopBlueprint ? 'organic-arc' : current.instrumentalStrategy,
  };
}

export function applyStarterCombo(
  combo: StarterCombo,
  catalog: MusicianCatalog,
  locale: Locale
): ModularComposition | null {
  const baseMatch = findPresetAndVariant(catalog, combo.base_preset_id);
  const base = baseMatch?.resolved;
  if (!base) return null;
  let comp = presetToModular(base, catalog, locale, combo.duration);
  if (combo.mashup_preset_id) {
    const extraMatch = findPresetAndVariant(catalog, combo.mashup_preset_id);
    if (extraMatch) {
      comp = mergePresetIntoComposition(comp, extraMatch.resolved, catalog, locale);
    }
  }
  const bp = catalog.blueprints?.find(b => b.id === combo.blueprint_id);
  if (bp && base.creation_mode !== 'sfx' && !base.sections?.some(s => s.lyrics?.trim())) {
    comp = applyBlueprintToComposition(comp, bp);
  }
  return {
    ...comp,
    name: pickLocalized(combo.name, locale),
    duration: combo.duration,
  };
}

export function mergePresetIntoComposition(
  current: ModularComposition,
  preset: MusicianPreset,
  catalog: MusicianCatalog | undefined,
  locale: Locale
): ModularComposition {
  const incoming = presetToModular(preset, catalog, locale);
  const existingKeys = new Set(current.globalBlocks.map(b => `${b.kind}:${b.value.toLowerCase()}`));
  const toAppend = incoming.globalBlocks.filter(
    b =>
      (b.kind === 'ensemble' || b.kind === 'instrument' || b.kind === 'mixing' || b.kind === 'motif') &&
      !existingKeys.has(`${b.kind}:${b.value.toLowerCase()}`)
  );
  return {
    ...current,
    name: current.name ? `${current.name} × ${pickLocalized(preset.name, locale)}` : pickLocalized(preset.name, locale),
    globalBlocks: [...current.globalBlocks, ...toAppend],
  };
}

export function applyMacroToComposition(
  current: ModularComposition,
  macro: MusicianVariationMacro,
  catalog?: MusicianCatalog
): ModularComposition {
  const nextBpm = Math.max(55, Math.min(185, (current.bpm || 100) + (macro.bpm_delta || 0)));
  const tonic = (current.keyscale || 'C major').split(' ')[0];
  let nextKey = current.keyscale || 'C major';
  if (macro.force_minor) nextKey = `${tonic} minor`;
  else if (macro.force_major) nextKey = `${tonic} major`;

  // Replace emotion / arc / mode blocks cleanly with macro targets
  const filtered = current.globalBlocks.filter(b => {
    if (macro.mode_flavor && b.kind === 'mode') return false;
    if (macro.emotion && b.kind === 'emotion') return false;
    if (macro.dynamic_arc && b.kind === 'arc') return false;
    if (macro.atmosphere && b.kind === 'atmosphere') return false;
    return true;
  });

  const added: MusicBlock[] = [];
  if (macro.mode_flavor) {
    const modeOpt = catalog?.palettes.mode_flavors?.find(m => m.id === macro.mode_flavor);
    added.push({
      uid: makeUid('blk'),
      kind: 'mode',
      value: macro.mode_flavor,
      labelZh: modeOpt?.['zh-CN'] || macro.mode_flavor,
      labelEn: modeOpt?.en || macro.mode_flavor,
      enabled: true,
      accent: BLOCK_KIND_COLORS.mode,
    });
  }
  if (macro.emotion) {
    added.push({
      uid: makeUid('blk'),
      kind: 'emotion',
      value: macro.emotion.en,
      labelZh: macro.emotion['zh-CN'],
      labelEn: macro.emotion.en,
      enabled: true,
      accent: BLOCK_KIND_COLORS.emotion,
    });
  }
  if (macro.dynamic_arc) {
    added.push({
      uid: makeUid('blk'),
      kind: 'arc',
      value: macro.dynamic_arc.en,
      labelZh: macro.dynamic_arc['zh-CN'],
      labelEn: macro.dynamic_arc.en,
      enabled: true,
      accent: BLOCK_KIND_COLORS.arc,
    });
  }
  if (macro.atmosphere) {
    added.push({
      uid: makeUid('blk'),
      kind: 'atmosphere',
      value: macro.atmosphere.en,
      labelZh: macro.atmosphere['zh-CN'],
      labelEn: macro.atmosphere.en,
      enabled: true,
      accent: BLOCK_KIND_COLORS.atmosphere,
    });
  }
  for (const mx of macro.add_mixing || []) {
    if (!filtered.some(b => b.kind === 'mixing' && b.value.toLowerCase() === mx.toLowerCase())) {
      added.push({
        uid: makeUid('blk'),
        kind: 'mixing',
        value: mx,
        labelZh: lookupZh(catalog, mx),
        labelEn: mx,
        enabled: true,
        accent: BLOCK_KIND_COLORS.mixing,
      });
    }
  }

  return {
    ...current,
    bpm: nextBpm,
    keyscale: nextKey,
    accent: macro.accent || current.accent,
    globalBlocks: [...filtered, ...added],
  };
}

export function parseLyricsIntoStages(rawLyrics: string): ModularStage[] {
  const text = rawLyrics.trim();
  if (!text) return createEmptyComposition().stages;
  const parts = text.split(/\n(?=\[)/g);
  const stages: ModularStage[] = [];
  for (const part of parts) {
    const lines = part.trim().split('\n');
    const first = lines[0]?.trim() || '';
    // The dash before the cue has a space next to it; the one in "Pre-Chorus" has none.
    const m = /^\[([^\]]+?)(?:(?:\s+-\s*|-\s+)([^\]]+))?\]$/.exec(first);
    if (m) {
      stages.push({
        id: makeUid('stg'),
        tag: m[1].trim(),
        enabled: true,
        blocks: [],
        customCue: (m[2] || '').trim(),
        lyrics: lines.slice(1).join('\n').trim(),
      });
    } else {
      stages.push({
        id: makeUid('stg'),
        tag: 'Verse 1',
        enabled: true,
        blocks: [],
        customCue: '',
        lyrics: part.trim(),
      });
    }
  }
  return stages.length > 0 ? stages : createEmptyComposition().stages;
}

export function libraryEntryToModular(
  entry: LibraryEntry,
  locale: Locale,
  catalog?: MusicianCatalog,
): ModularComposition {
  // Respect original project construction format (Rift Frame principle):
  // if the case was authored with modular blocks + prompt, restore its original recipe safely.
  if (entry.recipe && typeof entry.recipe === 'object') {
    const base = createEmptyComposition();
    const rec = entry.recipe;
    const validKinds = new Set<BlockKind>([
      'ensemble',
      'instrument',
      'mode',
      'motif',
      'emotion',
      'arc',
      'atmosphere',
      'mixing',
      'engine',
    ]);
    const validRoles = new Set<NonNullable<MusicBlock['role']>>([
      'lead',
      'harmony',
      'bass',
      'rhythm',
      'texture',
    ]);
    const sanitizeBlock = (raw: Partial<MusicBlock>): MusicBlock | null => {
      const value = String(raw?.value ?? '').trim();
      if (!value) return null;
      const kind: BlockKind = validKinds.has(raw.kind as BlockKind)
        ? (raw.kind as BlockKind)
        : 'instrument';
      const role = validRoles.has(raw.role as NonNullable<MusicBlock['role']>)
        ? (raw.role as NonNullable<MusicBlock['role']>)
        : undefined;
      return {
        uid: makeUid('blk'),
        kind,
        value,
        labelEn: String(raw.labelEn || value),
        labelZh: String(raw.labelZh || lookupZh(catalog, value) || value),
        role,
        enabled: raw.enabled !== false,
        accent:
          typeof raw.accent === 'string' && raw.accent.trim()
            ? raw.accent.trim()
            : BLOCK_KIND_COLORS[kind],
      };
    };
    const safeGlobalBlocks = Array.isArray(rec.globalBlocks)
      ? rec.globalBlocks
          .map(b => sanitizeBlock(b as Partial<MusicBlock>))
          .filter((b): b is MusicBlock => b !== null)
      : base.globalBlocks;
    const safeStages =
      Array.isArray(rec.stages) && rec.stages.length > 0
        ? rec.stages.map((s, idx) => ({
            id: makeUid('stg'),
            tag: String(s?.tag || `Section ${idx + 1}`),
            enabled: s?.enabled !== false,
            blocks: Array.isArray(s?.blocks)
              ? s.blocks
                  .map(b => sanitizeBlock(b as Partial<MusicBlock>))
                  .filter((b): b is MusicBlock => b !== null)
              : [],
            customCue: String(s?.customCue ?? ''),
            lyrics: String(s?.lyrics ?? ''),
          }))
        : base.stages;
    const freePrompt = String(rec.freePrompt ?? entry.prompt ?? '');
    return {
      ...base,
      ...rec,
      name: String(rec.name || pickLocalized(entry.title, locale)),
      accent: String(rec.accent || entry.accent || base.accent),
      freePrompt,
      autoPrompt: freePrompt || undefined,
      styleEn: String(rec.styleEn ?? ''),
      styleZh: String(rec.styleZh ?? ''),
      bpm: rec.bpm !== undefined ? rec.bpm : (entry.bpm ?? null),
      keyscale: String(rec.keyscale ?? entry.keyscale ?? ''),
      duration: rec.duration !== undefined ? rec.duration : (entry.duration || base.duration),
      vocalStyle: String(rec.vocalStyle ?? ''),
      language: String(rec.language ?? ''),
      seed: String(rec.seed ?? ''),
      score: String(rec.score ?? ''),
      draftLyrics: String(rec.draftLyrics ?? ''),
      globalBlocks: safeGlobalBlocks,
      stages: safeStages,
    };
  }
  const base = createEmptyComposition();
  const isSfx =
    entry.genre_key === 'sfx-cinema-film' ||
    entry.genre_key === 'sfx-game-film' ||
    entry.variant === 'sfx' ||
    (entry.duration != null && entry.duration <= 10);
  const isZh = /[\u4e00-\u9fff]/.test(entry.lyrics || '');
  const rawPresetId = entry.preset_id || entry.id;
  const presetMatch = findPresetAndVariant(catalog, rawPresetId);
  const presetId = presetMatch ? presetMatch.preset.id : rawPresetId;
  const matchingPreset = presetMatch?.resolved;
  const rawStrategy =
    entry.form_method || matchingPreset?.form_method || matchingPreset?.instrumental_strategy;
  const instrumentalStrategy: 'organic-arc' | 'vocal-score-transfer' =
    !isSfx && rawStrategy === 'vocal-score-transfer' ? 'vocal-score-transfer' : 'organic-arc';
  const loopMode =
    isSfx || instrumentalStrategy === 'vocal-score-transfer'
      ? false
      : Boolean(entry.loop_mode || entry.default_loop || matchingPreset?.loop_mode);
  const loopPenalty =
    entry.loop_penalty ?? matchingPreset?.loop_penalty ?? (loopMode ? 1.18 : isSfx ? 1.2 : 1.25);
  const draftTemplateId = entry.draft_lyrics_template_id || matchingPreset?.draft_lyrics_template_id;
  const draftLyrics = isSfx
    ? ''
    : entry.draft_lyrics ||
      matchingPreset?.draft_lyrics ||
      (draftTemplateId
        ? catalog?.draft_lyrics_templates?.find(tpl => tpl.id === draftTemplateId)?.lyrics || ''
        : '');
  const abc = isSfx ? false : Boolean(entry.abc ?? matchingPreset?.abc ?? false);
  const sampler = isSfx ? 'midpoint' : (matchingPreset?.sampler || 'midpoint');
  const steps = isSfx ? 16 : (matchingPreset?.steps ?? SAMPLER_DEFAULT_STEPS[sampler] ?? 16);
  const parsedStages = isSfx
    ? [{ id: makeUid('stg'), tag: 'SFX Impact', enabled: true, blocks: [], customCue: '', lyrics: '' }]
    : entry.lyrics?.trim()
      ? parseLyricsIntoStages(entry.lyrics)
      : base.stages;
  const parsedCues = isSfx ? [] : parsedStages.map(s => s.customCue).filter(Boolean);
  return {
    ...base,
    name: pickLocalized(entry.title, locale),
    basePresetId: presetId,
    baseVariantId: presetMatch?.resolved.active_variant_id,
    baseStageCues: parsedCues.length > 0 ? parsedCues : undefined,
    creationMode: isSfx ? 'sfx' : entry.instrumental ? 'instrumental' : 'vocal',
    accent: entry.accent || '#38bdf8',
    freePrompt: entry.prompt,
    autoPrompt: entry.prompt,
    bpm: isSfx ? null : entry.bpm ?? null,
    keyscale: isSfx ? '' : entry.keyscale || '',
    timesignature: entry.timesignature || 4,
    duration: entry.duration || (isSfx ? 3 : 75),
    instrumental: isSfx ? true : entry.instrumental,
    language: isSfx || entry.instrumental ? '' : isZh ? 'zh' : 'en',
    abc,
    lockPlanCaption: isSfx ? true : Boolean(matchingPreset?.lock_plan_caption),
    sampler,
    steps,
    hissyfilter: isSfx ? 0 : undefined,
    loopMode,
    loopPenalty,
    instrumentalStrategy,
    draftLyrics,
    keepVocalReference: isSfx ? false : Boolean(matchingPreset?.keep_vocal_reference),
    format: isSfx ? 'wav' : 'mp3',
    takeCount: isSfx ? 4 : 2,
    takeStrategy: isSfx || Boolean(matchingPreset?.lock_plan_caption) ? 'twin-seeds' : 'safe-vs-creative',
    stages: parsedStages,
  };
}

const SUPPORTED_MODULAR_FORMATS: ReadonlySet<AudioFormat> = new Set(['mp3', 'flac', 'wav', 'ogg']);

export function trackToModular(track: TrackRecord, lockSeed = false): ModularComposition {
  const base = createEmptyComposition();
  const isSfx =
    track.creation_mode === 'sfx' ||
    track.genre_key === 'sfx' ||
    (track.genre_key || '').startsWith('sfx-');
  const planLang = track.plan?.language;
  const validLang =
    planLang && planLang !== 'zxx' && planLang !== 'unknown' ? planLang : '';
  const rawFormat = (track.format || '').toLowerCase() as AudioFormat;
  const safeFormat: AudioFormat = SUPPORTED_MODULAR_FORMATS.has(rawFormat)
    ? rawFormat
    : isSfx
      ? 'wav'
      : 'mp3';
  return {
    ...base,
    name: lockSeed
      ? `${track.base_title || track.title} (Seed ${track.seed})`
      : `${track.base_title || track.title} (Remix)`,
    basePresetId: track.template_id || null,
    creationMode: isSfx ? 'sfx' : track.instrumental ? 'instrumental' : 'vocal',
    freePrompt: track.prompt,
    autoPrompt: track.prompt,
    bpm: isSfx ? null : track.bpm ?? null,
    keyscale: isSfx ? '' : track.keyscale || '',
    timesignature: track.timesignature || 4,
    duration: track.duration || (isSfx ? 4 : 30),
    instrumental: isSfx ? true : track.instrumental,
    language: isSfx || track.instrumental ? '' : validLang,
    seed: lockSeed && track.seed != null ? String(track.seed) : '',
    abc: isSfx ? false : Boolean(track.score_abc?.trim()),
    lockPlanCaption: isSfx,
    sampler: 'midpoint',
    steps: 16,
    hissyfilter: isSfx ? 0 : undefined,
    score: isSfx ? '' : track.score_abc || '',
    format: safeFormat,
    takeCount: isSfx ? 4 : 2,
    takeStrategy: isSfx ? 'twin-seeds' : 'safe-vs-creative',
    instrumentalStrategy:
      !isSfx && track.form_method === 'vocal-score-transfer' ? 'vocal-score-transfer' : 'organic-arc',
    loopMode: isSfx ? false : Boolean(track.loop_mode),
    loopPenalty: isSfx ? 1.2 : track.loop_mode ? 1.18 : 1.25,
    stages: isSfx
      ? [{ id: makeUid('stg'), tag: 'SFX Impact', enabled: true, blocks: [], customCue: '', lyrics: '' }]
      : track.lyrics?.trim()
        ? parseLyricsIntoStages(track.lyrics)
        : base.stages,
  };
}
