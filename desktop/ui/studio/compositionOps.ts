import {
  BLOCK_KIND_COLORS,
  createEmptyComposition,
  makeUid,
  parseLyricsIntoStages,
  presetToModular,
} from '../modularUtils';
import type {
  BlockKind,
  CreationMode,
  Locale,
  ModularComposition,
  ModularStage,
  MusicBlock,
  MusicianCatalog,
  MusicianPreset,
  StyleReverseInstrumentRole,
  StyleReverseResult,
  StyleReverseVariationResult,
  TrackRecord,
} from '../types';

export type InstrumentRole = NonNullable<MusicBlock['role']>;
export type NewBlockTemplate = Omit<MusicBlock, 'uid' | 'enabled'>;
/** Where a block lives: the whole-song lane, or one section. */
export type LaneId = 'global' | { stageId: string };

export const INSTRUMENT_ROLES: InstrumentRole[] = ['lead', 'harmony', 'bass', 'rhythm', 'texture'];

export const KEY_OPTIONS = [
  '',
  'C major', 'C# major', 'D major', 'E♭ major', 'E major', 'F major',
  'F# major', 'G major', 'A♭ major', 'A major', 'B♭ major', 'B major',
  'C minor', 'C# minor', 'D minor', 'E♭ minor', 'E minor', 'F minor',
  'F# minor', 'G minor', 'A♭ minor', 'A minor', 'B♭ minor', 'B minor',
];

export function normalizeKeyLabel(raw?: string | null): string {
  const normalized = (raw || '')
    .trim()
    .replace(/♯/g, '#')
    .replace(/\bBb\b/i, 'B♭')
    .replace(/\bEb\b/i, 'E♭')
    .replace(/\bAb\b/i, 'A♭')
    .replace(/\bDb\b/i, 'C#')
    .replace(/\bGb\b/i, 'F#')
    .replace(/\bD#(?=\s|$)/i, 'E♭')
    .replace(/\bG#(?=\s|$)/i, 'A♭')
    .replace(/\bA#(?=\s|$)/i, 'B♭')
    .toLowerCase();
  return KEY_OPTIONS.find(k => k.toLowerCase() === normalized) || '';
}

export function creationModeOf(comp: ModularComposition): CreationMode {
  return comp.creationMode || (comp.instrumental ? 'instrumental' : 'vocal');
}

export function sfxStage(): ModularStage {
  return {
    id: makeUid('stg'),
    tag: 'SFX Impact',
    enabled: true,
    blocks: [],
    customCue: 'single crisp one-shot sound effect burst with clean decay',
    lyrics: '',
  };
}

/** Empty composition of one kind, with that kind's output defaults. */
export function emptyComposition(mode: CreationMode = 'instrumental'): ModularComposition {
  const base = createEmptyComposition();
  if (mode === 'sfx') {
    return {
      ...base,
      creationMode: 'sfx',
      duration: 4,
      lockPlanCaption: true,
      format: 'wav',
      takeCount: 4,
      takeStrategy: 'twin-seeds',
      stages: [sfxStage()],
    };
  }
  return { ...base, duration: 60, creationMode: mode, instrumental: mode === 'instrumental' };
}

/** Fill fields a saved composition may lack (older presets, older app versions). */
export function normalizeComposition(raw: ModularComposition): ModularComposition {
  const base = createEmptyComposition();
  return {
    ...base,
    ...raw,
    globalBlocks: Array.isArray(raw.globalBlocks) ? raw.globalBlocks : [],
    stages:
      Array.isArray(raw.stages) && raw.stages.length > 0
        ? raw.stages.map(s => ({ ...s, blocks: Array.isArray(s.blocks) ? s.blocks : [] }))
        : base.stages,
  };
}

export function hasStyle(comp: ModularComposition): boolean {
  return Boolean(
    comp.basePresetId ||
      comp.styleEn.trim() ||
      comp.globalBlocks.length > 0 ||
      comp.stages.some(s => s.blocks.length > 0),
  );
}

export function hasContent(comp: ModularComposition): boolean {
  return Boolean(comp.freePrompt.trim()) || hasStyle(comp);
}

const VOCAL_STYLE = /\b(?:vocals?|singer|sung)\b|人声|女声|男声/i;

export function switchCreationMode(
  comp: ModularComposition,
  next: CreationMode,
  locale: Locale,
): ModularComposition {
  const prev = creationModeOf(comp);
  if (next === prev) return comp;
  const language = next === 'vocal' ? comp.language || (locale === 'zh-CN' ? 'zh' : 'en') : '';

  // Music blocks mean nothing to a sound effect and the other way round.
  if (next === 'sfx' || prev === 'sfx') {
    return { ...emptyComposition(next), freePrompt: comp.freePrompt, language };
  }

  // A style written for the other kind would contradict the request sent to the model.
  if (next === 'instrumental' && VOCAL_STYLE.test(`${comp.styleEn} ${comp.styleZh}`)) {
    return {
      ...clearStyle(comp),
      creationMode: next,
      instrumental: true,
      language,
      vocalStyle: '',
    };
  }
  const forVocals = (text: string) =>
    text.replace(/\s*\binstrumental\b/gi, '').replace(/纯音乐|器乐/g, '').trim();
  return {
    ...comp,
    creationMode: next,
    instrumental: next !== 'vocal',
    language,
    styleEn: next === 'vocal' ? forVocals(comp.styleEn) : comp.styleEn,
    styleZh: next === 'vocal' ? forVocals(comp.styleZh) : comp.styleZh,
  };
}

/** Drop the style and its modules; keep the description, type, length and lyrics. */
export function clearStyle(comp: ModularComposition): ModularComposition {
  const mode = creationModeOf(comp);
  const fresh = emptyComposition(mode);
  return {
    ...fresh,
    freePrompt: comp.freePrompt,
    duration: comp.duration,
    language: comp.language,
    vocalStyle: comp.vocalStyle,
    stages: mode === 'vocal' ? comp.stages.map(s => ({ ...s, blocks: [] })) : fresh.stages,
  };
}

/**
 * Load a preset as the style: the description stays, and so do lyrics already being written and a
 * length the user picked. A preset's own seed is not kept, or every generation would sound the same.
 */
export function applyPresetStyle(
  comp: ModularComposition,
  preset: MusicianPreset,
  catalog: MusicianCatalog | undefined,
  locale: Locale,
): ModularComposition {
  const mode = creationModeOf(comp);
  let next: ModularComposition = { ...presetToModular(preset, catalog, locale), seed: '' };
  const sameFamily = (creationModeOf(next) === 'sfx') === (mode === 'sfx');
  if (mode === 'vocal' && sameFamily) {
    next = { ...switchCreationMode(next, 'vocal', locale), language: comp.language || next.language };
    if (comp.stages.some(s => s.lyrics.trim())) {
      next = { ...next, stages: comp.stages.map(s => ({ ...s, blocks: [] })) };
    }
  }
  const previous = catalog?.presets.find(p => p.id === comp.basePresetId);
  const untouched = comp.duration === (previous ? previous.duration : emptyComposition(mode).duration);
  return {
    ...next,
    freePrompt: comp.freePrompt.trim() ? comp.freePrompt : next.freePrompt,
    duration: sameFamily && !untouched ? comp.duration : next.duration,
  };
}

/** Same seed as a finished take, with the settings that take was rendered with. */
export function withTakeSeed(comp: ModularComposition, track: TrackRecord): ModularComposition {
  const next = { ...comp, seed: track.seed == null ? '' : String(track.seed) };
  if (track.take_variant !== 'safe' && track.take_variant !== 'creative') return next;
  const safe = track.take_variant === 'safe';
  return { ...next, takeStrategy: 'twin-seeds', musicTemperature: safe ? 0.85 : 1.15, lockPlanCaption: safe };
}

// ---- Modules ----

export function sameBlock(a: Pick<MusicBlock, 'kind' | 'value'>, b: Pick<MusicBlock, 'kind' | 'value'>): boolean {
  return a.kind === b.kind && a.value.toLowerCase() === b.value.toLowerCase();
}

export function makeBlock(tpl: NewBlockTemplate): MusicBlock {
  return { ...tpl, uid: makeUid('blk'), enabled: true, accent: tpl.accent || BLOCK_KIND_COLORS[tpl.kind] };
}

export function laneBlocks(comp: ModularComposition, lane: LaneId): MusicBlock[] {
  if (lane === 'global') return comp.globalBlocks;
  return comp.stages.find(s => s.id === lane.stageId)?.blocks || [];
}

function sameLane(a: LaneId, b: LaneId): boolean {
  if (a === 'global' || b === 'global') return a === b;
  return a.stageId === b.stageId;
}

function withLane(comp: ModularComposition, lane: LaneId, blocks: MusicBlock[]): ModularComposition {
  if (lane === 'global') return { ...comp, globalBlocks: blocks };
  return { ...comp, stages: comp.stages.map(s => (s.id === lane.stageId ? { ...s, blocks } : s)) };
}

export function findBlock(comp: ModularComposition, uid: string): { block: MusicBlock; lane: LaneId; index: number } | null {
  const index = comp.globalBlocks.findIndex(b => b.uid === uid);
  if (index >= 0) return { block: comp.globalBlocks[index], lane: 'global', index };
  for (const stage of comp.stages) {
    const i = stage.blocks.findIndex(b => b.uid === uid);
    if (i >= 0) return { block: stage.blocks[i], lane: { stageId: stage.id }, index: i };
  }
  return null;
}

function insertAt<T>(items: T[], item: T, index?: number): T[] {
  const at = index === undefined ? items.length : Math.max(0, Math.min(items.length, index));
  return [...items.slice(0, at), item, ...items.slice(at)];
}

/** Returns the same object when the lane already has the block. */
export function addBlock(comp: ModularComposition, block: MusicBlock, lane: LaneId, index?: number): ModularComposition {
  const blocks = laneBlocks(comp, lane);
  if (blocks.some(b => sameBlock(b, block))) return comp;
  return withLane(comp, lane, insertAt(blocks, block, index));
}

export function removeBlock(comp: ModularComposition, uid: string): ModularComposition {
  const found = findBlock(comp, uid);
  if (!found) return comp;
  return withLane(comp, found.lane, laneBlocks(comp, found.lane).filter(b => b.uid !== uid));
}

export function toggleBlock(comp: ModularComposition, uid: string): ModularComposition {
  const found = findBlock(comp, uid);
  if (!found) return comp;
  return withLane(
    comp,
    found.lane,
    laneBlocks(comp, found.lane).map(b => (b.uid === uid ? { ...b, enabled: !b.enabled } : b)),
  );
}

/** `index` is an insertion point in the target lane as shown, before the block is taken out. */
export function moveBlock(
  comp: ModularComposition,
  uid: string,
  lane: LaneId,
  index?: number,
  copy = false,
): ModularComposition {
  const found = findBlock(comp, uid);
  if (!found) return comp;
  if (copy) {
    if (sameLane(found.lane, lane)) return comp;
    return addBlock(comp, { ...found.block, uid: makeUid('blk') }, lane, index);
  }
  const without = removeBlock(comp, uid);
  let at = index;
  if (at !== undefined && sameLane(found.lane, lane) && at > found.index) at -= 1;
  if (sameLane(found.lane, lane) && (at === undefined || at === found.index)) return comp;
  // When the target already has the same module the two become one.
  return addBlock(without, found.block, lane, at);
}

// ---- Sections ----

export function newStage(tag = 'Bridge'): ModularStage {
  return { id: makeUid('stg'), tag, enabled: true, blocks: [], customCue: '', lyrics: '' };
}

export function insertStage(comp: ModularComposition, stage: ModularStage, index?: number): ModularComposition {
  return { ...comp, stages: insertAt(comp.stages, stage, index) };
}

export function updateStage(comp: ModularComposition, id: string, patch: Partial<ModularStage>): ModularComposition {
  return { ...comp, stages: comp.stages.map(s => (s.id === id ? { ...s, ...patch } : s)) };
}

export function removeStage(comp: ModularComposition, id: string): ModularComposition {
  if (comp.stages.length <= 1) return comp;
  return { ...comp, stages: comp.stages.filter(s => s.id !== id) };
}

export function duplicateStage(comp: ModularComposition, id: string): ModularComposition {
  const index = comp.stages.findIndex(s => s.id === id);
  if (index < 0) return comp;
  const src = comp.stages[index];
  const copy = { ...src, id: makeUid('stg'), blocks: src.blocks.map(b => ({ ...b, uid: makeUid('blk') })) };
  return insertStage(comp, copy, index + 1);
}

/** `index` is an insertion point in the list as shown, before the section is taken out. */
export function moveStage(comp: ModularComposition, id: string, index: number): ModularComposition {
  const from = comp.stages.findIndex(s => s.id === id);
  if (from < 0) return comp;
  const at = index > from ? index - 1 : index;
  if (at === from) return comp;
  const stages = comp.stages.filter(s => s.id !== id);
  return { ...comp, stages: insertAt(stages, comp.stages[from], at) };
}

// ---- Lyrics ----

export function stagesToLyricsText(stages: ModularStage[]): string {
  if (!stages.some(s => s.lyrics.trim())) return '';
  return stages
    .filter(s => s.enabled !== false)
    .map(s => {
      const header = s.customCue.trim() ? `[${s.tag} - ${s.customCue.trim()}]` : `[${s.tag}]`;
      return s.lyrics.trim() ? `${header}\n${s.lyrics.trim()}` : header;
    })
    .join('\n\n');
}

export function stripLrcTimestamps(raw: string): string {
  return raw
    .split(/\r?\n/)
    .map(line => line.replace(/\[\d{1,2}:\d{2}(?:[.:]\d{1,3})?\]/g, '').trimEnd())
    .filter(line => !/^\[(ti|ar|al|by|offset):/i.test(line.trim()))
    .join('\n')
    .trim();
}

/** Replace the lyrics, keeping modules of sections that stay at the same place with the same name. */
export function setLyrics(comp: ModularComposition, text: string): ModularComposition {
  // The lyrics text leaves out sections that are switched off.
  const shown = comp.stages.filter(s => s.enabled !== false);
  const stages = parseLyricsIntoStages(text).map((stage, i) => {
    const old = shown[i];
    return old && old.tag.toLowerCase() === stage.tag.toLowerCase()
      ? { ...stage, id: old.id, enabled: old.enabled, blocks: old.blocks }
      : stage;
  });
  return { ...comp, creationMode: 'vocal', instrumental: false, stages };
}

export function importLyrics(
  comp: ModularComposition,
  file: { ext: string; text: string },
  locale: Locale,
): ModularComposition {
  const text = file.ext === '.lrc' ? stripLrcTimestamps(file.text) : file.text.trim();
  const language = /[\u3040-\u30ff]/.test(text)
    ? 'ja'
    : /[\uac00-\ud7af]/.test(text)
      ? 'ko'
      : /[\u4e00-\u9fff]/.test(text)
        ? 'zh'
        : 'en';
  return { ...setLyrics(switchCreationMode(comp, 'vocal', locale), text), language };
}

// ---- Melody score ----

export function applyScore(comp: ModularComposition, abc: string, locale: Locale): ModularComposition {
  const base = creationModeOf(comp) === 'sfx' ? switchCreationMode(comp, 'instrumental', locale) : comp;
  return { ...base, score: abc, abc: true };
}

// ---- Style reverse ----

export function resolveSuggestedBlock(catalog: MusicianCatalog | undefined, rawValue: string): MusicBlock | null {
  const low = rawValue.trim().toLowerCase();
  if (!low || !catalog) return null;

  const ens = catalog.ensembles?.find(e => e.id.toLowerCase() === low);
  if (ens) {
    return makeBlock({
      kind: 'ensemble',
      value: ens.id,
      labelZh: ens.name['zh-CN'],
      labelEn: ens.name.en,
      accent: ens.accent,
    });
  }
  const mode = catalog.palettes.mode_flavors?.find(m => m.id.toLowerCase() === low);
  if (mode) return makeBlock({ kind: 'mode', value: mode.id, labelZh: mode['zh-CN'], labelEn: mode.en });

  for (const role of INSTRUMENT_ROLES) {
    const inst = catalog.palettes.instruments?.[role]?.find(x => x.en.toLowerCase() === low);
    if (inst) {
      return makeBlock({ kind: 'instrument', value: inst.en, labelZh: inst['zh-CN'], labelEn: inst.en, role });
    }
  }
  const groups: Array<[BlockKind, Array<{ en: string; 'zh-CN': string }> | undefined]> = [
    ['mixing', catalog.palettes.mixing_post],
    ['motif', catalog.palettes.motifs],
    ['emotion', catalog.palettes.emotions],
    ['arc', catalog.palettes.dynamic_arcs],
    ['atmosphere', catalog.palettes.atmospheres],
  ];
  for (const [kind, items] of groups) {
    const hit = items?.find(x => x.en.toLowerCase() === low);
    if (hit) return makeBlock({ kind, value: hit.en, labelZh: hit['zh-CN'], labelEn: hit.en });
  }
  return null;
}

export function buildInstrumentBlock(
  catalog: MusicianCatalog | undefined,
  name: string,
  role: InstrumentRole,
): MusicBlock {
  const known = resolveSuggestedBlock(catalog, name);
  if (known?.kind === 'instrument') return { ...known, role };
  const value = name.trim();
  return makeBlock({ kind: 'instrument', value, labelZh: value, labelEn: value, role });
}

/** Which findings of the analysis go into the composition. */
export interface ReverseKeep {
  bpm: boolean;
  key: boolean;
  sections: boolean;
  instruments: boolean;
}

export const KEEP_ALL: ReverseKeep = { bpm: true, key: true, sections: true, instruments: true };

export interface ReverseChoice {
  presetId: string;
  prompt: string;
  result: StyleReverseResult;
  variation?: StyleReverseVariationResult | null;
  keep?: ReverseKeep;
}

function positive(...values: Array<number | null | undefined>): number | null {
  for (const v of values) {
    if (typeof v === 'number' && Number.isFinite(v) && v > 0) return v;
  }
  return null;
}

export function applyReverseStyle(
  { presetId, prompt, result, variation, keep = KEEP_ALL }: ReverseChoice,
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
      seed: '',
      duration: Math.min(10, Math.max(1.5, Math.round(seconds * 2) / 2)),
    };
  }

  // Modules of the whole song
  let blocks = [...base.globalBlocks];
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
  const flavor = keep.key ? catalog?.palettes.mode_flavors?.find(m => m.id === (result.suggested_mode || '').toLowerCase()) : undefined;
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
    : base.stages;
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
      if (keep.key) blocks = [...blocks.filter(b => b.kind !== 'mode'), block];
      continue;
    }
    if (block.kind === 'ensemble' && (!keep.instruments || blocks.some(b => b.kind === 'ensemble'))) continue;
    if (blocks.some(b => sameBlock(b, block)) || stages.some(s => s.blocks.some(b => sameBlock(b, block)))) continue;
    blocks.push(block);
  }

  const recommended = positive(variation?.recommended_duration, result.recommended_duration);
  const bpm = positive(result.bpm);
  const mashupStyle = mode === 'mashup';
  return {
    ...base,
    name,
    creationMode: 'instrumental',
    instrumental: true,
    language: '',
    vocalStyle: '',
    seed: '',
    freePrompt: prompt,
    styleEn: (mashupStyle && variation?.prompt_en) || base.styleEn || variation?.prompt_en || result.prompt_en || '',
    styleZh: (mashupStyle && variation?.prompt_zh) || base.styleZh || variation?.prompt_zh || result.prompt_zh || '',
    globalBlocks: blocks,
    stages,
    bpm: keep.bpm ? (bpm ? Math.round(bpm) : base.bpm) : null,
    keyscale: keep.key ? normalizeKeyLabel(result.key_label) || base.keyscale : '',
    duration: recommended && recommended >= 15 ? Math.round(recommended) : base.duration,
    abc: Boolean(variation?.recommended_abc ?? result.recommended_abc ?? base.abc),
    takeStrategy: variation?.take_strategy || (mode === 'faithful' ? 'twin-seeds' : 'safe-vs-creative'),
    loopPenalty:
      positive(variation?.loop_penalty) ||
      (stages.length >= 4 ? Math.max(base.loopPenalty || 1.15, 1.25) : base.loopPenalty),
  };
}
