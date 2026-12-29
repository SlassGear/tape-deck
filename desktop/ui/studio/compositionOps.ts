import {
  BLOCK_KIND_COLORS,
  createEmptyComposition,
  findPresetAndVariant,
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
      abc: false,
      sampler: 'midpoint',
      steps: 16,
      loopPenalty: 1.2,
      hissyfilter: 0,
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
    baseStageCues: Array.isArray(raw.baseStageCues)
      ? raw.baseStageCues.filter((c): c is string => typeof c === 'string')
      : undefined,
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

export const VOCAL_STYLE = /\b(?:vocals?|singer|sung)\b|人声|女声|男声/i;

/**
 * Strip vocal descriptors from a style string (e.g. "with bright expressive female lead vocal", "女声")
 * without discarding the underlying genre or instrumental blocks.
 */
export function sanitizeStyleForInstrumental(text: string): string {
  const trimmed = text.trim();
  if (!trimmed || !VOCAL_STYLE.test(trimmed)) return trimmed;
  const cleaned = trimmed
    .replace(/\s*,?\s*\b(?:with|featuring|feat\.?)\b[^,.;]*\b(?:vocals?|singer|sung)\b[^,.;]*/gi, '')
    .replace(
      /\b(?:(?:bright|clear|tender|warm|soft|expressive|emotional|soaring|powerful|airy|intimate|mandarin|english|chinese|japanese|korean|pop|lead|backing|stacked|female|male)\s+)*(?:vocals?|singer|sung)\b/gi,
      '',
    )
    .replace(/(?:人声(?:浅唱|演唱|主唱)?|女声|男声)/g, '')
    .replace(/\s{2,}/g, ' ')
    .replace(/^[\s,;，；、-]+|[\s,;，；、-]+$/g, '')
    .trim();
  return VOCAL_STYLE.test(cleaned) ? '' : cleaned;
}

function sanitizeCueForInstrumental(cue: string): string {
  if (!cue.trim() || !VOCAL_STYLE.test(cue)) return cue;
  return cue
    .split(/[,，;；]/)
    .map(part => part.trim())
    .filter(part => part && !VOCAL_STYLE.test(part))
    .join(', ');
}

function sanitizeBlockForInstrumental(block: MusicBlock): MusicBlock | null {
  if (block.kind === 'ensemble' || block.kind === 'mode' || block.kind === 'engine') return block;
  const hasVocalValue = VOCAL_STYLE.test(block.value);
  const nextValue = hasVocalValue ? sanitizeStyleForInstrumental(block.value) : block.value;
  if (hasVocalValue && !nextValue) return null;
  const nextLabelEn = VOCAL_STYLE.test(block.labelEn) ? sanitizeStyleForInstrumental(block.labelEn) : block.labelEn;
  const nextLabelZh = VOCAL_STYLE.test(block.labelZh) ? sanitizeStyleForInstrumental(block.labelZh) : block.labelZh;
  if (nextValue === block.value && nextLabelEn === block.labelEn && nextLabelZh === block.labelZh) return block;
  return { ...block, value: nextValue, labelEn: nextLabelEn, labelZh: nextLabelZh };
}

/**
 * Convert a composition to Instrumental after transferring V: Vocal melody into V: Ins.
 * Preserves instrumental globalBlocks while clearing vocalStyle, lyrics, and vocal style descriptors.
 */
export function convertCompositionToInstrumental(
  comp: ModularComposition,
  nextAbc: string,
  resetTranspose: boolean,
): ModularComposition {
  const nextGlobalBlocks = comp.globalBlocks
    .map(sanitizeBlockForInstrumental)
    .filter((b): b is MusicBlock => b !== null);
  return {
    ...comp,
    creationMode: 'instrumental',
    instrumental: true,
    language: '',
    vocalStyle: '',
    styleEn: sanitizeStyleForInstrumental(comp.styleEn),
    styleZh: sanitizeStyleForInstrumental(comp.styleZh),
    globalBlocks: nextGlobalBlocks,
    abc: false,
    score: nextAbc,
    ...(resetTranspose ? { scoreSemitones: 0, scoreOctaves: 0 } : { scoreOctaves: 0 }),
    stages: comp.stages.map(s => {
      const nextCue = sanitizeCueForInstrumental(s.customCue);
      const nextBlocks = s.blocks
        .map(sanitizeBlockForInstrumental)
        .filter((b): b is MusicBlock => b !== null);
      const blocksChanged =
        nextBlocks.length !== s.blocks.length || nextBlocks.some((b, i) => b !== s.blocks[i]);
      if (!s.lyrics && nextCue === s.customCue && !blocksChanged) return s;
      return { ...s, lyrics: '', customCue: nextCue, blocks: nextBlocks };
    }),
  };
}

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
    return { ...emptyComposition(next), freePrompt: comp.freePrompt, autoPrompt: comp.autoPrompt, language };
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
/** Quick create shows these next to the style: they are the user's, whatever style comes or goes. */
function howToMake(comp: ModularComposition): Partial<ModularComposition> {
  const { abc, takeCount, takeStrategy, format, score, scoreSemitones, scoreOctaves } = comp;
  return { abc, takeCount, takeStrategy, format, ...(score.trim() ? { score, scoreSemitones, scoreOctaves } : {}) };
}

export function clearStyle(comp: ModularComposition): ModularComposition {
  const mode = creationModeOf(comp);
  const fresh = emptyComposition(mode);
  return {
    ...fresh,
    baseStageCues: undefined,
    freePrompt: comp.freePrompt,
    autoPrompt: comp.autoPrompt,
    duration: comp.duration,
    language: comp.language,
    vocalStyle: comp.vocalStyle,
    ...howToMake(comp),
    stages: mode === 'vocal' ? comp.stages.map(s => ({ ...s, blocks: [] })) : fresh.stages,
  };
}

/**
 * Load a preset as the style: a description the user wrote stays, and so do lyrics already being
 * written and a length the user picked. A description Tape Deck wrote for the previous style goes with
 * that style. A preset's own seed is not kept, or every generation would sound the same.
 */
export function applyPresetStyle(
  comp: ModularComposition,
  preset: MusicianPreset,
  catalog: MusicianCatalog | undefined,
  locale: Locale,
): ModularComposition {
  return withStyle(comp, { ...presetToModular(preset, catalog, locale), seed: '' }, catalog, locale);
}

/** For Quick create: a style on top of what the user already wrote and picked there. */
export function quickStyle(
  comp: ModularComposition,
  style: ModularComposition,
  catalog: MusicianCatalog | undefined,
  locale: Locale,
): ModularComposition {
  const next = withStyle(comp, style, catalog, locale);
  // Sound effects are made another way: nothing of a song goes with them, or the other way round.
  if (creationModeOf(next) === 'sfx' || creationModeOf(comp) === 'sfx') return next;
  const kept = howToMake(comp);
  if (next.lockPlanCaption) {
    return { ...next, ...kept, takeStrategy: 'twin-seeds' };
  }
  if (comp.lockPlanCaption) {
    return { ...next, ...kept, takeStrategy: next.takeStrategy };
  }
  return { ...next, ...kept };
}

function withStyle(
  comp: ModularComposition,
  style: ModularComposition,
  catalog: MusicianCatalog | undefined,
  locale: Locale,
): ModularComposition {
  const mode = creationModeOf(comp);
  let next = style;
  const sameFamily = (creationModeOf(next) === 'sfx') === (mode === 'sfx');
  if (mode === 'vocal' && sameFamily) {
    next = { ...switchCreationMode(next, 'vocal', locale), language: comp.language || next.language };
    if (comp.stages.some(s => s.lyrics.trim())) {
      next = { ...next, baseStageCues: undefined, stages: comp.stages.map(s => ({ ...s, blocks: [] })) };
    }
  }
  const written = comp.freePrompt.trim();
  const keepsDescription = Boolean(written) && written !== comp.autoPrompt?.trim();
  const previous = findPresetAndVariant(catalog, comp.basePresetId, comp.baseVariantId)?.resolved;
  const untouched = comp.duration === (previous ? previous.duration : emptyComposition(mode).duration);
  return {
    ...next,
    ...(keepsDescription ? { freePrompt: comp.freePrompt, autoPrompt: undefined } : {}),
    duration: sameFamily && !untouched ? comp.duration : next.duration,
  };
}

/** Same seed as a finished take, with the settings that take was rendered with. */
export function withTakeSeed(comp: ModularComposition, track: TrackRecord): ModularComposition {
  const next = { ...comp, seed: track.seed == null ? '' : String(track.seed) };
  if (track.take_variant !== 'safe' && track.take_variant !== 'creative') return next;
  const safe = track.take_variant === 'safe';
  return {
    ...next,
    takeStrategy: 'twin-seeds',
    musicTemperature: safe ? 0.95 : 1.1,
    lockPlanCaption: safe ? comp.lockPlanCaption : false,
  };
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

/** A lane holds each module once: false when moving or adding would only make two into one. */
export function canPlace(comp: ModularComposition, block: Pick<MusicBlock, 'kind' | 'value'>, lane: LaneId): boolean {
  return !laneBlocks(comp, lane).some(b => sameBlock(b, block));
}

export type NudgeKey = 'ArrowLeft' | 'ArrowRight' | 'ArrowUp' | 'ArrowDown';

/**
 * Keyboard move that follows the picture: the whole-song lane is a row above the sections, and each
 * section is a column. Returns the same object when there is nowhere to go.
 */
export function nudgeBlock(comp: ModularComposition, uid: string, key: NudgeKey): ModularComposition {
  const found = findBlock(comp, uid);
  if (!found) return comp;
  const { block, lane, index } = found;
  const step = (by: -1 | 1) => {
    if (index + by < 0 || index + by >= laneBlocks(comp, lane).length) return comp;
    return moveBlock(comp, uid, lane, by < 0 ? index - 1 : index + 2);
  };
  const to = (target: LaneId | undefined, at?: number) =>
    target && canPlace(comp, block, target) ? moveBlock(comp, uid, target, at) : comp;

  if (lane === 'global') {
    if (key === 'ArrowLeft') return step(-1);
    if (key === 'ArrowRight') return step(1);
    return key === 'ArrowDown' && comp.stages[0] ? to({ stageId: comp.stages[0].id }, 0) : comp;
  }
  if (key === 'ArrowUp') return index === 0 ? to('global') : step(-1);
  if (key === 'ArrowDown') return step(1);
  const at = comp.stages.findIndex(s => s.id === lane.stageId) + (key === 'ArrowLeft' ? -1 : 1);
  const next = comp.stages[at];
  return next ? to({ stageId: next.id }) : comp;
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
  return { ...comp, baseStageCues: undefined, creationMode: 'vocal', instrumental: false, stages };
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

// ---- Modules named by the engine ----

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
