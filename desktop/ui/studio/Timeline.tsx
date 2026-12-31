import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertTriangle,
  ChevronDown,
  Copy,
  CopyPlus,
  Dice5,
  Eye,
  EyeOff,
  FileMusic,
  GripVertical,
  Plus,
  Repeat,
  Sparkles,
  Trash2,
  X,
} from 'lucide-react';
import { Badge, Button, InfoPopover, Menu, QuietDisclosure, SegmentedTabs, cn } from '../components/ui';
import { pickLocalized } from '../i18n';
import { BLOCK_KIND_COLORS } from '../modularUtils';
import type { DraftLyricsTemplate, Locale, ModularComposition, ModularStage, MusicBlock, MusicianCatalog } from '../types';
import {
  addBlock,
  canPlace,
  creationModeOf,
  duplicateStage,
  findBlock,
  insertStage,
  laneBlocks,
  makeBlock,
  moveBlock,
  moveStage,
  newStage,
  nudgeBlock,
  removeBlock,
  updateStage,
  type LaneId,
  type NewBlockTemplate,
  type NudgeKey,
} from './compositionOps';
import {
  SECTION_TYPES,
  SONG,
  insertionIndex,
  isCopyDrag,
  laneName,
  nextSectionTag,
  sectionLabel,
  sectionWeight,
  type Selection,
  type StudioDrag,
  type Translate,
} from './musicianModel';
import { blockLabel, blockPromptText, copyTextToClipboard, countAbcBars, parseAbcSections } from './recipeInfo';
import { SlotQuickAddPopover } from './SlotQuickAddPopover';
import type { SetComposition } from './useCompositionHistory';

export interface TimelineProps {
  composition: ModularComposition;
  setComposition: SetComposition;
  catalog?: MusicianCatalog;
  locale: Locale;
  t: Translate;
  selection: Selection;
  onSelect: (selection: Selection) => void;
  drag: StudioDrag;
  showSections: boolean;
  onAddBlock: (tpl: NewBlockTemplate, lane: LaneId) => void;
  onRemoveStage: (id: string) => void;
  onSurprise?: () => void;
  /** Unified template/style picker rendered directly underneath the music description input. */
  stylePickerSlot?: React.ReactNode;
  /** Render the unified ComposerBox with the Global Building Blocks drop-zone embedded as its footer extension. */
  renderComposer?: (globalBlocksNode: React.ReactNode) => React.ReactNode;
  /** Optional contextual strip placed right below the Whole Song card (e.g. empty quick-starts). */
  afterSongSlot?: React.ReactNode;
  arrangementArc?: string;
  draftLyricsTemplates?: DraftLyricsTemplate[];
  onOpenScore?: () => void;
  onClearLockedScore?: () => void;
  onReplaced?: (message: string) => void;
  onNotice?: (message: string) => void;
}

const FALLBACK_DRAFT_LYRICS_TEMPLATES: DraftLyricsTemplate[] = [
  {
    id: 'guofeng-battle-6',
    name: { 'zh-CN': '国风高燃战斗 6 段 · 中文', en: 'Guofeng Epic Battle (6-Stage · ZH)' },
    summary: { 'zh-CN': '前奏 → 主歌1 → 副歌1 → 桥段 → 最终副歌 → 尾奏', en: 'Intro → Verse 1 → Chorus 1 → Bridge → Final Chorus → Outro' },
    language: 'zh',
    recommended_duration: 100,
    lyrics:
      '[Intro]\n\n[Verse 1]\n黑云压城铁马破霜来\n残阳如血孤旗迎风开\n长枪直指千军列阵前\n一声战鼓震落九重天\n\n[Chorus 1]\n破阵长风万里卷尘沙\n烈火焚天踏碎旧山河\n此去横刀纵马不回头\n誓以孤锋斩尽千重魔\n\n[Bridge]\n刀光未冷杀气凝霜雪\n鼓声急骤天地暗无光\n蓄势一击风云皆变色\n\n[Final Chorus]\n破阵长风万里卷尘沙\n烈火焚天踏碎旧山河\n此去横刀纵马不回头\n誓以孤锋斩尽千重魔\n\n[Outro]',
  },
  {
    id: 'guofeng-wuxia-6',
    name: { 'zh-CN': '国风武侠江湖 6 段 · 中文', en: 'Guofeng Wuxia Jianghu (6-Stage · ZH)' },
    summary: { 'zh-CN': '引子 → 主歌 → 副歌 → 间奏转折 → 高潮收束', en: 'Intro → Verse → Chorus → Bridge → Final Chorus → Outro' },
    language: 'zh',
    recommended_duration: 105,
    lyrics:
      '[Intro]\n\n[Verse 1]\n青衫仗剑独行古道边\n竹林风起落叶映寒天\n一壶烈酒敬过旧山川\n少年意气从未负流年\n\n[Chorus 1]\n笑傲江湖纵马踏云烟\n长剑如虹照破万里关\n纵使风雨漫天路难行\n一腔孤勇不改少年心\n\n[Bridge]\n月落霜桥谁在听萧声\n故人远去星河仍长明\n回首尘烟轻叹再启程\n\n[Final Chorus]\n笑傲江湖纵马踏云烟\n长剑如虹照破万里关\n纵使风雨漫天路难行\n一腔孤勇不改少年心\n\n[Outro]',
  },
  {
    id: 'synthpop-modern-6',
    name: { 'zh-CN': '现代流行 / Synthwave 6 段 · English', en: 'Modern Synthpop / Outrun (6-Stage · EN)' },
    summary: { 'zh-CN': '铺陈 → 推进 → 副歌 → 转调桥段 → 宏大终章', en: 'Intro → Verse 1 → Chorus 1 → Bridge → Final Chorus → Outro' },
    language: 'en',
    recommended_duration: 105,
    lyrics:
      '[Intro]\n\n[Verse 1]\nNeon reflections burning on the midnight lane\nHeadlights cutting through the silver coastal rain\nRadio waves are pulling us beyond the dark\nEvery distant skyline lighting up a spark\n\n[Chorus 1]\nDrive into the horizon till the shadows break\nChasing every golden memory we make\nFeel the electric heartbeat rising in the night\nWe are racing forward in the neon light\n\n[Bridge]\nHold the quiet moment as the city glows\nRiding on the signal where the ocean flows\nTurn the fire higher till the morning comes\n\n[Final Chorus]\nDrive into the horizon till the shadows break\nChasing every golden memory we make\nFeel the electric heartbeat rising in the night\nWe are racing forward in the neon light\n\n[Outro]',
  },
  {
    id: 'epic-adventure-6',
    name: { 'zh-CN': '史诗冒险 / 幻想 6 段 · English', en: 'Epic Adventure & Fantasy (6-Stage · EN)' },
    summary: { 'zh-CN': '疾走主歌 → 爆发副歌 → 过门桥段 → 最终高潮', en: 'Intro → Verse 1 → Chorus 1 → Bridge → Final Chorus → Outro' },
    language: 'en',
    recommended_duration: 100,
    lyrics:
      '[Intro]\n\n[Verse 1]\nBeyond the sunlit valley lies an open sky\nAncient banners calling where the eagles fly\nFootsteps on the mountain crossing every tide\nCourage burning steady as our stars align\n\n[Chorus 1]\nRise above the tempest into endless dawn\nCarry every promise till the night is gone\nSound the golden trumpet over land and sea\nThis is where our legend finally breaks free\n\n[Bridge]\nEven in the silence when the clouds grow tall\nHear the distant echo answering the call\nEvery flame awakens ready for the climb\n\n[Final Chorus]\nRise above the tempest into endless dawn\nCarry every promise till the night is gone\nSound the golden trumpet over land and sea\nThis is where our legend finally breaks free\n\n[Outro]',
  },
];

/** Drop target under the pointer. */
type Over =
  | { type: 'lane'; lane: string; index: number; copy: boolean; surface?: 'strip' | 'panel' }
  | { type: 'gap'; index: number; copy: boolean }
  | { type: 'trash' };

const laneKey = (lane: LaneId) => (lane === 'global' ? 'global' : lane.stageId);
const isNudge = (key: string): key is NudgeKey => /^Arrow(Left|Right|Up|Down)$/.test(key);

export function Timeline({
  composition,
  setComposition,
  catalog,
  locale,
  t,
  selection,
  onSelect,
  drag,
  showSections,
  onAddBlock,
  onRemoveStage,
  onSurprise,
  stylePickerSlot,
  renderComposer,
  afterSongSlot,
  arrangementArc,
  draftLyricsTemplates,
  onOpenScore,
  onClearLockedScore,
  onReplaced,
  onNotice,
}: TimelineProps): React.ReactElement {
  const rootRef = useRef<HTMLDivElement | null>(null);
  const [over, setOver] = useState<Over | null>(null);
  const [arcExpanded, setArcExpanded] = useState(false);
  /** Remember pre-loop loopPenalty so toggling Loop Mode OFF restores preset values (e.g. 1.25). */
  const preLoopPenaltyRef = useRef<number | null>(null);
  /** Moving something mounts it elsewhere; the keyboard focus goes along. */
  const focusNext = useRef<string | null>(null);

  useEffect(() => {
    preLoopPenaltyRef.current = null;
  }, [composition.basePresetId]);

  const { item } = drag;
  const dragged = item?.kind === 'block' ? findBlock(composition, item.uid) : null;
  const block = item?.kind === 'template' ? item.block : dragged?.block;
  const movesStage = item?.kind === 'stage' || item?.kind === 'new-stage';
  const canTrash = item?.kind === 'block' || (item?.kind === 'stage' && composition.stages.length > 1);

  useEffect(() => {
    if (!item) setOver(null);
  }, [item]);

  useEffect(() => {
    if (!focusNext.current) return;
    rootRef.current?.querySelector<HTMLElement>(`[data-focus-id="${focusNext.current}"]`)?.focus();
    focusNext.current = null;
  }, [composition]);

  function hover(next: Over) {
    setOver(prev => (JSON.stringify(prev) === JSON.stringify(next) ? prev : next));
  }

  function accepts(lane: LaneId): boolean {
    if (!block) return false;
    return (dragged && laneKey(dragged.lane) === laneKey(lane)) || canPlace(composition, block, lane);
  }

  function laneHandlers(
    lane: LaneId,
    layout: 'wrap' | 'y' = 'wrap',
    opts?: { appendOnly?: boolean; selectStageOnDrop?: boolean },
  ) {
    return {
      onDragOver: (e: React.DragEvent) => {
        if (!accepts(lane)) return;
        e.preventDefault();
        const copy = Boolean(dragged) && isCopyDrag(e);
        e.dataTransfer.dropEffect = !dragged || copy ? 'copy' : 'move';
        const index = opts?.appendOnly
          ? laneBlocks(composition, lane).length
          : insertionIndex(e, e.currentTarget, '[data-block]', layout);
        hover({
          type: 'lane',
          lane: laneKey(lane),
          index,
          copy,
          surface: opts?.appendOnly ? 'strip' : 'panel',
        });
      },
      onDragLeave: leave,
      onDrop: (e: React.DragEvent) => {
        if (!accepts(lane)) return;
        e.preventDefault();
        const index = opts?.appendOnly
          ? undefined
          : insertionIndex(e, e.currentTarget, '[data-block]', layout);
        if (item?.kind === 'template') {
          const added = makeBlock(item.block);
          setComposition(prev => addBlock(prev, added, lane, index));
          onSelect({ type: 'block', uid: added.uid });
        } else if (item?.kind === 'block') {
          const copy = isCopyDrag(e);
          setComposition(prev => moveBlock(prev, item.uid, lane, index, copy));
          if (opts?.selectStageOnDrop && lane !== 'global') {
            onSelect({ type: 'stage', id: lane.stageId });
          }
        }
      },
    };
  }

  function leave(e: React.DragEvent) {
    if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setOver(null);
  }

  function addSection(tag: string, index?: number) {
    const stage = newStage(nextSectionTag(composition, tag));
    setComposition(prev => insertStage(prev, stage, index));
    onSelect({ type: 'stage', id: stage.id });
  }

  function dropOnGap(e: React.DragEvent) {
    if (!movesStage) return;
    e.preventDefault();
    const index = insertionIndex(e, e.currentTarget, '[data-stage]', 'wrap');
    if (item?.kind === 'new-stage') addSection(item.tag, index);
    else if (item?.kind === 'stage') {
      if (!isCopyDrag(e)) setComposition(prev => moveStage(prev, item.id, index));
      else {
        setComposition(prev => {
          const copied = duplicateStage(prev, item.id);
          const from = prev.stages.findIndex(s => s.id === item.id);
          return moveStage(copied, copied.stages[from + 1].id, index > from ? index + 1 : index);
        });
      }
    }
  }

  function dropOnTrash(e: React.DragEvent) {
    e.preventDefault();
    if (item?.kind === 'block') setComposition(prev => removeBlock(prev, item.uid));
    if (item?.kind === 'stage') onRemoveStage(item.id);
  }

  function onBlockKey(e: React.KeyboardEvent, uid: string) {
    if (e.key === 'Delete' || e.key === 'Backspace') {
      e.preventDefault();
      const found = findBlock(composition, uid);
      if (!found) return;
      const rest = laneBlocks(composition, found.lane).filter(b => b.uid !== uid);
      focusNext.current = rest[Math.min(found.index, rest.length - 1)]?.uid || laneKey(found.lane);
      setComposition(prev => removeBlock(prev, uid));
    } else if (e.altKey && isNudge(e.key)) {
      e.preventDefault();
      focusNext.current = uid;
      const key = e.key;
      setComposition(prev => nudgeBlock(prev, uid, key));
    }
  }

  function onStageKey(e: React.KeyboardEvent, index: number) {
    const { id } = composition.stages[index];
    if (e.key === 'Delete' || e.key === 'Backspace') {
      e.preventDefault();
      if (composition.stages.length < 2) return;
      focusNext.current = (composition.stages[index + 1] || composition.stages[index - 1]).id;
      onRemoveStage(id);
    } else if (e.altKey && (e.key === 'ArrowLeft' || e.key === 'ArrowRight')) {
      e.preventDefault();
      const to = e.key === 'ArrowLeft' ? index - 1 : index + 2;
      if (to < 0 || to > composition.stages.length) return;
      focusNext.current = id;
      setComposition(prev => moveStage(prev, id, to));
    }
  }

  /** What a release here does; also why it is not possible. */
  function laneHint(lane: LaneId): string | null {
    if (!block) return null;
    if (!accepts(lane)) return t('pro.drop.already');
    const here = over?.type === 'lane' && over.lane === laneKey(lane);
    if (here && over.copy) return t('pro.drop.copy');
    if (dragged) return t(laneKey(dragged.lane) === laneKey(lane) ? 'pro.drop.sort' : 'pro.drop.move');
    return t('pro.drop.add');
  }

  function renderBlocks(blocks: MusicBlock[], lane: LaneId, column = false) {
    const at =
      over?.type === 'lane' && over.lane === laneKey(lane) && over.surface !== 'strip'
        ? over.index
        : -1;
    return blocks.map((b, i) => {
      const color = b.accent || BLOCK_KIND_COLORS[b.kind];
      const selected = selection.type === 'block' && selection.uid === b.uid;
      const label = blockLabel(b, locale);
      return (
        <button
          key={b.uid}
          type="button"
          draggable
          data-block
          data-focus-id={b.uid}
          data-testid={`canvas-block-${b.uid}`}
          aria-pressed={selected}
          aria-label={b.enabled ? label : `${label} (${t('pro.off')})`}
          title={`${label}\n${t('pro.blockKeys')}`}
          onClick={() => onSelect({ type: 'block', uid: b.uid })}
          onKeyDown={e => onBlockKey(e, b.uid)}
          onDragStart={e => drag.start(e, { kind: 'block', uid: b.uid })}
          className={cn(
            'relative inline-flex max-w-full items-center gap-1.5 rounded-md border px-2 py-1 text-left text-xs cursor-grab active:cursor-grabbing',
            'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
            column && 'w-full',
            !b.enabled && 'daw-block-muted border-border bg-muted text-muted-foreground line-through',
            selected && 'ring-2 ring-ring',
            item?.kind === 'block' && item.uid === b.uid && 'opacity-40',
          )}
          style={b.enabled ? { backgroundColor: `${color}1f`, borderColor: `${color}66` } : undefined}
        >
          {(at === i || (at === blocks.length && i === blocks.length - 1)) && (
            <span
              data-testid="insert-marker"
              className={cn(
                'pointer-events-none absolute rounded-full bg-primary',
                column ? 'inset-x-0 h-0.5' : 'inset-y-0 w-0.5',
                column ? (at === i ? '-top-1' : '-bottom-1') : at === i ? '-left-1' : '-right-1',
              )}
            />
          )}
          <span className="h-2 w-2 shrink-0 rounded-full" style={{ backgroundColor: b.enabled ? color : '#71717a' }} />
          <span className="truncate">{label}</span>
        </button>
      );
    });
  }

  function laneClass(lane: LaneId, surface?: 'strip' | 'panel'): string {
    if (!block) return '';
    if (!accepts(lane)) return 'opacity-45';
    const here =
      over?.type === 'lane' &&
      over.lane === laneKey(lane) &&
      (!surface || over.surface === surface);
    return here ? 'daw-drop-active border-dashed' : 'border-dashed border-ring';
  }

  const total = composition.stages.reduce((sum, s) => sum + (s.enabled ? sectionWeight(s) : 0), 0);
  const seconds = (s: ModularStage) =>
    s.enabled && composition.duration && total ? Math.round((composition.duration * sectionWeight(s)) / total) : null;
  const gap = over?.type === 'gap' ? over.index : -1;
  const mode = creationModeOf(composition);
  const vocal = mode === 'vocal';
  const isInstrumental = mode === 'instrumental';
  const hasLockedScore = Boolean((composition.score || '').trim());
  const isHintOnly = isInstrumental && !hasLockedScore;
  const strategy = composition.instrumentalStrategy || 'organic-arc';
  const templates =
    draftLyricsTemplates && draftLyricsTemplates.length > 0
      ? draftLyricsTemplates
      : FALLBACK_DRAFT_LYRICS_TEMPLATES;
  const activeDraftTemplateId = useMemo(() => {
    const trimmed = (composition.draftLyrics || '').trim();
    if (!trimmed) return '';
    return templates.find(tpl => tpl.lyrics.trim() === trimmed)?.id || '';
  }, [composition.draftLyrics, templates]);
  const draftLyricsEmpty = !(composition.draftLyrics || '').trim();
  const showStageTiming = vocal && !hasLockedScore;
  const lockedSections = useMemo(
    () => (hasLockedScore ? parseAbcSections(composition.score, composition.duration) : []),
    [hasLockedScore, composition.score, composition.duration],
  );
  const lockedBars = useMemo(
    () => (hasLockedScore && lockedSections.length === 0 ? countAbcBars(composition.score) : 0),
    [hasLockedScore, lockedSections.length, composition.score],
  );
  const customizedStages = useMemo(
    () => composition.stages.filter(s => s.blocks.length > 0 || s.customCue.trim().length > 0).length,
    [composition.stages],
  );

  function applyDraftTemplate(tpl: DraftLyricsTemplate) {
    const rec = tpl.recommended_duration;
    const willSync =
      typeof rec === 'number' &&
      rec > 0 &&
      composition.duration !== null &&
      (composition.duration < 75 || composition.duration > 140);
    setComposition(
      prev => {
        const shouldSync =
          typeof rec === 'number' &&
          rec > 0 &&
          prev.duration !== null &&
          (prev.duration < 75 || prev.duration > 140);
        return {
          ...prev,
          draftLyrics: tpl.lyrics,
          ...(shouldSync ? { duration: rec } : {}),
        };
      },
      { merge: false },
    );
    if (willSync) {
      const msg = t('timeline.draftDurationSynced', { sec: rec });
      if (onReplaced) onReplaced(msg);
      else onNotice?.(msg);
    }
  }

  const globalHint = laneHint('global');

  const [lastActiveStageId, setLastActiveStageId] = useState<string | null>(null);

  const selectedStageId = useMemo<string | null>(() => {
    if (selection.type === 'stage') {
      return composition.stages.some(s => s.id === selection.id) ? selection.id : null;
    }
    if (selection.type === 'block') {
      const found = findBlock(composition, selection.uid);
      if (found && found.lane !== 'global') {
        const { stageId } = found.lane;
        return composition.stages.some(s => s.id === stageId) ? stageId : null;
      }
    }
    return null;
  }, [composition, selection]);

  useEffect(() => {
    if (selectedStageId) setLastActiveStageId(selectedStageId);
  }, [selectedStageId]);

  const activeStage = useMemo<ModularStage | null>(() => {
    if (selectedStageId) {
      const found = composition.stages.find(s => s.id === selectedStageId);
      if (found) return found;
    }
    if (lastActiveStageId) {
      const remembered = composition.stages.find(s => s.id === lastActiveStageId);
      if (remembered) return remembered;
    }
    return composition.stages.find(s => s.enabled) || composition.stages[0] || null;
  }, [composition.stages, selectedStageId, lastActiveStageId]);

  const activeStageLane: LaneId | null = activeStage ? { stageId: activeStage.id } : null;
  const activeStageHint = activeStageLane ? laneHint(activeStageLane) : null;
  const copyableActiveStagePrompt = activeStage
    ? activeStage.blocks
        .filter(b => b.enabled)
        .map(b => blockPromptText(b, catalog))
        .filter(Boolean)
        .join(', ')
    : '';

  const inStageDisclosure = isHintOnly && strategy === 'vocal-score-transfer';

  const stageRowNode = (
    <div>
      {/* Top Strip: Compact horizontal stage selector + DnD reorder + drop-on-stage */}
      <div
        data-testid="stage-row"
        onDragOver={e => {
          if (!movesStage) return;
          e.preventDefault();
          const copy = item?.kind === 'stage' && isCopyDrag(e);
          e.dataTransfer.dropEffect = item?.kind === 'new-stage' || copy ? 'copy' : 'move';
          hover({ type: 'gap', index: insertionIndex(e, e.currentTarget, '[data-stage]', 'wrap'), copy });
        }}
        onDragLeave={e => {
          if (movesStage) leave(e);
        }}
        onDrop={dropOnGap}
        className={cn(
          'flex flex-wrap items-center gap-1.5 transition-colors',
          activeStage && 'border-b border-border/60',
          inStageDisclosure ? 'bg-transparent px-3 py-2' : 'bg-muted/20 px-4 py-2.5',
          movesStage && 'outline-1 -outline-offset-2 outline-dashed outline-ring',
        )}
      >
        {composition.stages.map((stage, i) => {
          const lane: LaneId = { stageId: stage.id };
          const isActive = activeStage?.id === stage.id;
          const secs = showStageTiming ? seconds(stage) : null;
          const count = stage.blocks.length;
          return (
            <section
              key={stage.id}
              data-stage
              data-testid={`stage-drop-zone-${i}`}
              aria-label={laneName(composition, lane, locale, t)}
              {...laneHandlers(lane, 'wrap', { appendOnly: true, selectStageOnDrop: true })}
              onClick={() => onSelect({ type: 'stage', id: stage.id })}
              className={cn(
                'group relative flex min-w-20 max-w-full flex-auto items-center rounded-lg border transition-colors cursor-pointer',
                isActive
                  ? 'border-selected-border bg-selected text-selected-foreground font-semibold shadow-2xs'
                  : 'border-border bg-background/80 text-foreground hover:bg-accent/70',
                !stage.enabled && 'opacity-55',
                item?.kind === 'stage' && item.id === stage.id && 'opacity-40',
                laneClass(lane, 'strip'),
              )}
            >
              {(gap === i || (gap === composition.stages.length && i === gap - 1)) && (
                <span
                  data-testid="insert-marker"
                  className={cn(
                    'pointer-events-none absolute inset-y-0 w-1 rounded-full bg-primary',
                    gap === i ? '-left-1.5' : '-right-1.5',
                  )}
                />
              )}
              <button
                type="button"
                draggable
                data-focus-id={stage.id}
                data-testid={`stage-header-${i}`}
                aria-pressed={isActive}
                title={`${stage.tag}\n${t('pro.stageKeys')}`}
                onDragStart={e => drag.start(e, { kind: 'stage', id: stage.id })}
                onKeyDown={e => onStageKey(e, i)}
                className="flex min-w-0 flex-1 items-center justify-between gap-1.5 rounded-lg px-2 py-1.5 text-left cursor-grab active:cursor-grabbing focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              >
                <span className="flex min-w-0 items-center gap-1">
                  <GripVertical
                    data-testid={`stage-drag-handle-${i}`}
                    aria-hidden="true"
                    className={cn(
                      'h-3.5 w-3.5 shrink-0 transition-colors',
                      isActive
                        ? 'text-selected-foreground/70 group-hover:text-selected-foreground'
                        : 'text-muted-foreground/60 group-hover:text-foreground',
                    )}
                  />
                  <span
                    className={cn(
                      'truncate text-xs',
                      isActive ? 'font-semibold' : 'font-medium',
                      !stage.enabled && 'line-through text-muted-foreground',
                    )}
                  >
                    {sectionLabel(stage.tag, locale)}
                  </span>
                </span>
                <span className="flex shrink-0 items-center gap-1">
                  <span
                    data-testid={`stage-block-count-${i}`}
                    aria-label={t('statusBar.blocksCount', { count })}
                    title={t('statusBar.blocksCount', { count })}
                    className={cn(
                      'inline-flex h-4 min-w-4 items-center justify-center rounded-full border px-1.5 font-mono text-[10px] leading-none tabular-nums',
                      count > 0
                        ? isActive
                          ? 'border-selected-border/80 bg-background/85 font-semibold text-selected-foreground'
                          : 'border-selected-border/70 bg-selected font-semibold text-selected-foreground'
                        : isActive
                          ? 'border-selected-border/50 bg-background/50 text-selected-foreground/75'
                          : 'border-border/80 bg-muted/70 text-muted-foreground',
                    )}
                  >
                    {count}
                  </span>
                  {secs !== null && (
                    <span className="font-mono text-[10px] opacity-75">≈{secs}s</span>
                  )}
                </span>
              </button>
            </section>
          );
        })}
      </div>

      {/* Active Stage Detail Panel (integrated directly inside the same unified Sections Card) */}
      {activeStage && activeStageLane && (
        <div
          data-testid="active-stage-panel"
          data-stage-id={activeStage.id}
          aria-label={laneName(composition, activeStageLane, locale, t)}
          {...laneHandlers(activeStageLane, 'wrap')}
          onClick={e => {
            if (!(e.target as Element).closest('[data-block], button, input, select, textarea')) {
              onSelect({ type: 'stage', id: activeStage.id });
            }
          }}
          className={cn(
            'border border-transparent transition-colors',
            inStageDisclosure ? 'rounded-b-lg bg-card px-3 py-2.5' : 'rounded-b-2xl px-4 py-3',
            !activeStage.enabled && 'opacity-70',
            laneClass(activeStageLane, 'panel'),
          )}
        >
          <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
            <div className="flex min-w-0 items-center gap-2">
              <span className="text-[11px] font-medium text-muted-foreground">
                {t('timeline.activeStageLabel')}
              </span>
              <span
                className={cn(
                  'inline-flex items-center rounded-md border border-selected-border bg-selected px-1.5 py-0.5 text-[11px] font-semibold text-selected-foreground',
                  !activeStage.enabled && 'line-through opacity-75',
                )}
              >
                {sectionLabel(activeStage.tag, locale)}
              </span>
              {activeStageHint && (
                <span className="truncate text-[11px] text-muted-foreground" aria-live="polite">
                  {activeStageHint}
                </span>
              )}
            </div>
            <div className="flex items-center gap-1" onClick={e => e.stopPropagation()}>
              {copyableActiveStagePrompt && (
                <Button
                  type="button"
                  variant="ghost"
                  size="xs"
                  data-testid="btn-copy-stage-blocks-prompt"
                  title={t('templates.copyBlocksPrompt')}
                  onClick={() => {
                    void copyTextToClipboard(copyableActiveStagePrompt).then(ok => {
                      if (ok) onNotice?.(t('templates.copiedBlockPrompt'));
                    });
                  }}
                  className="h-6 px-1.5 text-[11px] text-muted-foreground hover:text-foreground"
                >
                  <Copy className="h-3 w-3" />
                  <span>{t('templates.copyBlocksPrompt')}</span>
                </Button>
              )}
              <Button
                type="button"
                variant="ghost"
                size="icon"
                className="h-6 w-6 text-muted-foreground hover:text-foreground"
                data-testid="btn-active-stage-toggle"
                aria-label={t(activeStage.enabled ? 'pro.turnOff' : 'pro.turnOn')}
                title={t(activeStage.enabled ? 'pro.turnOff' : 'pro.turnOn')}
                onClick={() =>
                  setComposition(prev => updateStage(prev, activeStage.id, { enabled: !activeStage.enabled }))
                }
              >
                {activeStage.enabled ? <EyeOff className="h-3.5 w-3.5" /> : <Eye className="h-3.5 w-3.5" />}
              </Button>
              <Button
                type="button"
                variant="ghost"
                size="icon"
                className="h-6 w-6 text-muted-foreground hover:text-foreground"
                data-testid="btn-active-stage-duplicate"
                aria-label={t('pro.duplicate')}
                title={t('pro.duplicate')}
                onClick={() => setComposition(prev => duplicateStage(prev, activeStage.id))}
              >
                <CopyPlus className="h-3.5 w-3.5" />
              </Button>
              <Button
                type="button"
                variant="ghost"
                size="icon"
                className="h-6 w-6 text-muted-foreground hover:text-destructive"
                data-testid="btn-active-stage-remove"
                aria-label={t('pro.remove')}
                title={t('pro.remove')}
                disabled={composition.stages.length < 2}
                onClick={() => {
                  onSelect(SONG);
                  onRemoveStage(activeStage.id);
                }}
              >
                <Trash2 className="h-3.5 w-3.5" />
              </Button>
              <SlotQuickAddPopover
                catalog={catalog}
                composition={composition}
                lane={activeStageLane}
                locale={locale}
                t={t}
                onAddBlock={onAddBlock}
                testId="btn-quick-add-active-stage"
              />
            </div>
          </div>

          <div className="flex min-h-7 flex-wrap items-center gap-2">
            {activeStage.blocks.length === 0 ? (
              <SlotQuickAddPopover
                triggerVariant="empty-card"
                catalog={catalog}
                composition={composition}
                lane={activeStageLane}
                locale={locale}
                t={t}
                onAddBlock={onAddBlock}
                testId="active-stage-empty-cta"
                triggerTitle={t('blocks.stageActiveEmptyTitle')}
                triggerSubtitle={t('blocks.stageActiveEmptySubtitle')}
              />
            ) : (
              <>
                {renderBlocks(activeStage.blocks, activeStageLane, false)}
                <SlotQuickAddPopover
                  triggerVariant="ghost-chip"
                  catalog={catalog}
                  composition={composition}
                  lane={activeStageLane}
                  locale={locale}
                  t={t}
                  onAddBlock={onAddBlock}
                  testId="btn-ghost-add-active-stage"
                  triggerTitle={t('blocks.ghostAdd')}
                />
              </>
            )}
          </div>

          {((vocal && activeStage.lyrics.trim()) || activeStage.customCue.trim()) && (
            <button
              type="button"
              data-testid="active-stage-cue-preview"
              onClick={() => onSelect({ type: 'stage', id: activeStage.id })}
              className="mt-2.5 block w-full cursor-pointer border-t border-border/60 pt-2 text-left text-[11px] text-muted-foreground hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring rounded-xs"
            >
              <span className="line-clamp-3 whitespace-pre-line">
                {(vocal && activeStage.lyrics.trim()) || activeStage.customCue}
              </span>
            </button>
          )}
        </div>
      )}
    </div>
  );

  const copyableGlobalPrompt = composition.globalBlocks
    .filter(b => b.enabled)
    .map(b => blockPromptText(b, catalog))
    .filter(Boolean)
    .join(', ');

  const globalBlocksInner = (
    <>
      <div className="mb-2 flex items-center justify-between gap-2">
        <div className="flex min-w-0 items-center gap-2">
          {renderComposer ? (
            <button
              type="button"
              data-testid="select-song"
              data-focus-id="global"
              aria-pressed={selection.type === 'song'}
              onClick={() => onSelect(SONG)}
              className="rounded text-[11px] font-medium text-muted-foreground hover:text-foreground cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              {t('pro.songBlocks')}
            </button>
          ) : (
            <span className="text-[11px] font-medium text-muted-foreground">{t('pro.songBlocks')}</span>
          )}
          {globalHint && (
            <span className="truncate text-[11px] text-muted-foreground" aria-live="polite">
              {globalHint}
            </span>
          )}
        </div>
        <div className="flex items-center gap-1.5" onClick={e => e.stopPropagation()}>
          {copyableGlobalPrompt && (
            <Button
              type="button"
              variant="ghost"
              size="xs"
              data-testid="btn-copy-blocks-prompt"
              title={t('templates.copyBlocksPrompt')}
              onClick={() => {
                void copyTextToClipboard(copyableGlobalPrompt).then(ok => {
                  if (ok) onNotice?.(t('templates.copiedBlockPrompt'));
                });
              }}
              className="h-6 px-1.5 text-[11px] text-muted-foreground hover:text-foreground"
            >
              <Copy className="h-3 w-3" />
              <span>{t('templates.copyBlocksPrompt')}</span>
            </Button>
          )}
          <SlotQuickAddPopover
            catalog={catalog}
            composition={composition}
            lane="global"
            locale={locale}
            t={t}
            onAddBlock={onAddBlock}
            testId="btn-quick-add-global"
          />
        </div>
      </div>
      <div className="flex min-h-7 flex-wrap items-center gap-2">
        {composition.globalBlocks.length === 0 ? (
          <SlotQuickAddPopover
            triggerVariant="empty-card"
            catalog={catalog}
            composition={composition}
            lane="global"
            locale={locale}
            t={t}
            onAddBlock={onAddBlock}
            testId="global-blocks-empty-cta"
            triggerTitle={t('blocks.emptyTitle')}
            triggerSubtitle={t('blocks.emptySubtitle')}
          />
        ) : (
          <>
            {renderBlocks(composition.globalBlocks, 'global')}
            <SlotQuickAddPopover
              triggerVariant="ghost-chip"
              catalog={catalog}
              composition={composition}
              lane="global"
              locale={locale}
              t={t}
              onAddBlock={onAddBlock}
              testId="btn-ghost-add-global"
              triggerTitle={t('blocks.ghostAdd')}
            />
          </>
        )}
      </div>
    </>
  );

  const globalBlocksNode = (
    <div
      data-testid="global-drop-zone"
      {...laneHandlers('global')}
      onClick={e => {
        if (!(e.target as Element).closest('[data-block], textarea, button, input, select')) onSelect(SONG);
      }}
      className={cn(
        'rounded-b-2xl border border-transparent px-4 py-3 transition-colors',
        laneClass('global'),
      )}
    >
      {globalBlocksInner}
    </div>
  );

  return (
    <div ref={rootRef} className="relative select-none space-y-3" data-testid="musician-timeline" data-dragging={item?.kind}>
      {renderComposer ? (
        renderComposer(globalBlocksNode)
      ) : (
        /* Standalone fallback card: live Music Description + Global Building Blocks */
        <div
          data-testid="global-drop-zone"
          {...laneHandlers('global')}
          onClick={e => {
            if (!(e.target as Element).closest('[data-block], textarea, button, input, select')) onSelect(SONG);
          }}
          className={cn(
            'rounded-xl border bg-card p-3',
            selection.type === 'song' ? 'border-foreground/40' : 'border-border',
            laneClass('global'),
          )}
        >
          {/* Top Half: Elevated T0 Music Description */}
          <div className="mb-1.5 flex items-center justify-between gap-2">
            <button
              type="button"
              data-testid="select-song"
              data-focus-id="global"
              aria-pressed={selection.type === 'song'}
              onClick={() => onSelect(SONG)}
              className="rounded text-xs font-semibold cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              {t('pro.song')}
            </button>
            {onSurprise && (
              <Button
                type="button"
                variant="ghost"
                size="xs"
                data-testid="btn-pro-surprise"
                onClick={e => {
                  e.stopPropagation();
                  onSurprise();
                }}
                className="h-6 px-2 text-[11px] text-muted-foreground hover:text-foreground"
              >
                <Dice5 className="h-3 w-3" />
                <span>{t('simple.surpriseMe')}</span>
              </Button>
            )}
          </div>
          <textarea
            id="song-prompt"
            data-field="freePrompt"
            data-testid="input-prompt"
            aria-label={t('recipe.description')}
            rows={2}
            value={composition.freePrompt}
            onChange={e => setComposition(prev => ({ ...prev, freePrompt: e.target.value }))}
            onClick={e => e.stopPropagation()}
            placeholder={t('pro.promptPlaceholder')}
            className="w-full select-text resize-y rounded-md border border-input bg-background px-2.5 py-2 text-xs leading-relaxed text-foreground placeholder:text-muted-foreground outline-none focus:ring-2 focus:ring-ring"
          />

          {/* Unified Template Picker directly below music description */}
          {stylePickerSlot && <div className="mt-2.5">{stylePickerSlot}</div>}

          {/* Bottom Half: Global Building Blocks + Copy Block Prompt + In-Slot Quick Add */}
          <div className="mt-2.5 border-t border-border/60 pt-2.5">{globalBlocksInner}</div>
        </div>
      )}

      {afterSongSlot}

      {/* Sections — Unified single-card container for strong Gestalt affinity */}
      {(showSections || movesStage) && (
        <div
          data-testid="sections-card"
          className="composer-card-surface rounded-2xl"
        >
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border/60 px-4 py-2.5">
            <div className="flex flex-wrap items-center gap-1.5">
              <h3 className="text-xs font-semibold text-foreground">{t('pro.sections')}</h3>
              {isHintOnly && strategy === 'organic-arc' && (
                <InfoPopover
                  label={t('info.helpLabel')}
                  testId="info-sections-hints"
                  align="left"
                >
                  {t('pro.sectionsAreHints')}
                </InfoPopover>
              )}
              {hasLockedScore && (
                <>
                  <Badge
                    variant="secondary"
                    data-testid="timeline-score-locked-badge"
                    className="gap-1 border-selected-border bg-selected text-selected-foreground"
                  >
                    <FileMusic className="h-3 w-3" />
                    <span>{t('timeline.scoreLocked')}</span>
                  </Badge>
                  <InfoPopover
                    label={t('info.helpLabel')}
                    testId="timeline-locked-stage-note"
                    align="left"
                  >
                    {t('timeline.lockedStageCardsNote')}
                  </InfoPopover>
                </>
              )}
            </div>
            <span className="flex items-center gap-2 text-[11px] text-muted-foreground">
              {movesStage ? t('pro.drop.gap') : showStageTiming ? t('pro.estimated') : null}
              <Menu
                label={t('pro.addSection')}
                testId="btn-add-stage"
                items={SECTION_TYPES.map(tag => ({
                  id: tag,
                  label: sectionLabel(tag, locale),
                  testId: `add-stage-${tag.toLowerCase()}`,
                  onSelect: () => addSection(tag),
                }))}
                className="w-auto gap-1 border border-input bg-background px-2 text-xs text-foreground"
              >
                <Plus className="h-3 w-3" />
                <span>{t('pro.addSection')}</span>
              </Menu>
            </span>
          </div>
          {isHintOnly && (
            <div
              data-testid="timeline-mode-banner"
              data-mode={strategy === 'vocal-score-transfer' ? 'vocal-score-transfer' : 'instrumental-hints'}
              className="space-y-2.5 border-b border-border/60 bg-muted/35 px-4 py-2.5 text-xs leading-relaxed text-muted-foreground"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="inline-flex flex-wrap items-center gap-1.5">
                  <SegmentedTabs<'organic-arc' | 'vocal-score-transfer'>
                    testId="instrumental-strategy-tabs"
                    value={strategy}
                    onValueChange={next =>
                      setComposition(prev => {
                        if (next === 'vocal-score-transfer') {
                          const restoredPenalty =
                            prev.loopMode && prev.loopPenalty === 1.18
                              ? (preLoopPenaltyRef.current ?? 1.25)
                              : prev.loopPenalty;
                          if (prev.loopMode) preLoopPenaltyRef.current = null;
                          return {
                            ...prev,
                            instrumentalStrategy: next,
                            loopMode: false,
                            loopPenalty: restoredPenalty,
                          };
                        }
                        return {
                          ...prev,
                          instrumentalStrategy: next,
                        };
                      })
                    }
                    items={[
                      {
                        value: 'organic-arc',
                        label: t('timeline.strategyOrganic'),
                        title: t('help.strategyOrganic'),
                        testId: 'strategy-tab-organic',
                      },
                      {
                        value: 'vocal-score-transfer',
                        label: t('timeline.strategyTransfer'),
                        title: t('help.strategyTransfer'),
                        testId: 'strategy-tab-transfer',
                      },
                    ]}
                  />
                  <InfoPopover
                    label={t('help.strategyTitle')}
                    testId="info-instrumental-strategy"
                    align="left"
                  >
                    <p className="font-semibold text-popover-foreground">{t('help.strategyTitle')}</p>
                    <ul className="mt-1.5 space-y-1 text-popover-foreground/90">
                      <li>• {t('help.strategyOrganic')}</li>
                      <li>• {t('help.strategyTransfer')}</li>
                    </ul>
                  </InfoPopover>
                </span>

                {strategy === 'organic-arc' && (
                  <span className="inline-flex items-center gap-1">
                    <button
                      type="button"
                      data-testid="btn-toggle-loop-mode"
                      aria-pressed={Boolean(composition.loopMode)}
                      onClick={() =>
                        setComposition(prev => {
                          const nextLoop = !prev.loopMode;
                          if (nextLoop) {
                            preLoopPenaltyRef.current = prev.loopPenalty;
                            return {
                              ...prev,
                              loopMode: true,
                              loopPenalty: 1.18,
                            };
                          }
                          const restoredPenalty =
                            prev.loopPenalty === 1.18
                              ? (preLoopPenaltyRef.current ?? 1.25)
                              : prev.loopPenalty;
                          preLoopPenaltyRef.current = null;
                          return {
                            ...prev,
                            loopMode: false,
                            loopPenalty: restoredPenalty,
                          };
                        })
                      }
                      className={cn(
                        'inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 text-xs font-medium transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
                        composition.loopMode
                          ? 'border-action/40 bg-card dark:bg-action/10 text-action-text'
                          : 'border-border bg-card text-muted-foreground hover:bg-accent hover:text-foreground',
                      )}
                    >
                      <Repeat className="h-3.5 w-3.5" />
                      <span>{t('timeline.loopModeToggle')}</span>
                    </button>
                    <InfoPopover
                      label={t('info.helpLabel')}
                      testId="info-loop-mode"
                      align="right"
                    >
                      {t('help.loopMode')}
                    </InfoPopover>
                  </span>
                )}
              </div>

              {strategy === 'organic-arc' ? (
                arrangementArc?.trim() ? (
                  <button
                    type="button"
                    data-testid="timeline-arrangement-arc"
                    aria-expanded={arcExpanded}
                    onClick={() => setArcExpanded(v => !v)}
                    className="flex w-full min-w-0 items-start gap-2 rounded-md border border-selected-border/60 bg-selected/40 px-2.5 py-1.5 text-left text-xs text-foreground transition-colors hover:bg-selected/60 cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                  >
                    <span className="shrink-0 font-semibold text-selected-foreground">
                      {t('pro.arrangementArcLabel')}
                    </span>
                    <span className={cn('min-w-0 flex-1 leading-relaxed', arcExpanded ? 'break-words' : 'truncate')}>
                      {arrangementArc.trim()}
                    </span>
                    <ChevronDown
                      className={cn(
                        'mt-0.5 h-3.5 w-3.5 shrink-0 text-muted-foreground transition-transform',
                        !arcExpanded && '-rotate-90',
                      )}
                      aria-hidden="true"
                    />
                  </button>
                ) : null
              ) : (
                <div
                  data-testid="draft-lyrics-panel"
                  className="space-y-2 rounded-md border border-border bg-card p-2.5 text-foreground"
                >
                  <div className="flex flex-wrap items-center gap-1.5 text-xs font-medium text-foreground">
                    <Sparkles className="h-3.5 w-3.5 shrink-0 text-muted-foreground" />
                    <span>{t('timeline.draftLyricsTitle')}</span>
                    <InfoPopover
                      label={t('info.helpLabel')}
                      testId="info-draft-lyrics"
                      align="left"
                    >
                      {t('timeline.draftLyricsDesc')}
                    </InfoPopover>
                  </div>

                  {draftLyricsEmpty && (
                    <div
                      role="alert"
                      data-testid="draft-lyrics-empty-warning"
                      className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-warning/40 bg-warning/10 px-2.5 py-1.5 text-[11px] text-warning-foreground"
                    >
                      <span className="flex items-center gap-1.5">
                        <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
                        <span>{t('timeline.draftLyricsRequired')}</span>
                      </span>
                      {templates[0] && (
                        <Button
                          type="button"
                          variant="outline"
                          size="xs"
                          data-testid="btn-quick-fill-draft-lyrics"
                          onClick={() => applyDraftTemplate(templates[0])}
                        >
                          <span>{t('timeline.draftLyricsQuickFill')}</span>
                        </Button>
                      )}
                    </div>
                  )}

                  <div className="flex flex-wrap gap-1.5">
                    {templates.map(tpl => {
                      const active = activeDraftTemplateId === tpl.id;
                      return (
                        <button
                          key={tpl.id}
                          type="button"
                          data-testid={`btn-draft-tpl-${tpl.id}`}
                          aria-pressed={active}
                          onClick={() => applyDraftTemplate(tpl)}
                          title={pickLocalized(tpl.summary, locale)}
                          className={cn(
                            'rounded-md border px-2 py-0.5 text-[11px] transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
                            active
                              ? 'border-selected-border bg-selected font-medium text-selected-foreground'
                              : 'border-border bg-muted/60 text-muted-foreground hover:bg-accent hover:text-foreground',
                          )}
                        >
                          {pickLocalized(tpl.name, locale)}
                        </button>
                      );
                    })}
                  </div>

                  <textarea
                    data-testid="input-draft-lyrics"
                    aria-label={t('timeline.draftLyricsTitle')}
                    rows={5}
                    value={composition.draftLyrics || ''}
                    onChange={e =>
                      setComposition(prev => ({
                        ...prev,
                        draftLyrics: e.target.value,
                      }))
                    }
                    placeholder={t('timeline.draftLyricsPlaceholder')}
                    className="w-full select-text resize-y rounded-md border border-input bg-background p-2 font-mono text-xs leading-relaxed text-foreground outline-none focus:ring-2 focus:ring-ring"
                  />

                  <label className="flex cursor-pointer items-center gap-2 text-[11px] text-muted-foreground">
                    <input
                      type="checkbox"
                      data-testid="check-keep-vocal-ref"
                      checked={Boolean(composition.keepVocalReference)}
                      onChange={e =>
                        setComposition(prev => ({
                          ...prev,
                          keepVocalReference: e.target.checked,
                        }))
                      }
                      className="h-3.5 w-3.5 accent-foreground"
                    />
                    <span>{t('timeline.keepVocalRefLabel')}</span>
                  </label>
                </div>
              )}
            </div>
          )}
          {hasLockedScore && (
            <div
              data-testid="timeline-locked-sections"
              className="flex flex-wrap items-center justify-between gap-2 border-b border-border/60 bg-selected/35 px-4 py-2 text-xs text-foreground"
            >
              <div className="min-w-0 flex-1">
                {lockedSections.length > 0 ? (
                  <div className="flex flex-wrap items-center gap-y-1">
                    {lockedSections.map((sec, idx) => (
                      <span key={`${sec.name}-${idx}`} className="inline-flex items-center">
                        {idx > 0 && <span className="mx-1.5 text-muted-foreground">→</span>}
                        <span className="font-medium">{sectionLabel(sec.name, locale)}</span>
                        {sec.bars > 0 && (
                          <span className="ml-1 font-mono text-[11px] text-muted-foreground">
                            ({t('timeline.bars', { count: sec.bars })})
                          </span>
                        )}
                      </span>
                    ))}
                  </div>
                ) : (
                  <span className="text-muted-foreground">
                    {t('timeline.scoreLockedHint')}
                    {lockedBars > 0 && ` · ${t('timeline.bars', { count: lockedBars })}`}
                  </span>
                )}
              </div>
              <div className="flex shrink-0 items-center gap-1.5">
                {onOpenScore && (
                  <Button variant="outline" size="xs" data-testid="btn-timeline-open-score" onClick={onOpenScore}>
                    <FileMusic className="h-3 w-3" />
                    <span>{t('score.open')}</span>
                  </Button>
                )}
                {onClearLockedScore && (
                  <Button
                    variant="ghost"
                    size="xs"
                    data-testid="btn-clear-locked-score"
                    onClick={onClearLockedScore}
                  >
                    <X className="h-3 w-3" />
                    <span>{t('timeline.clearLockedScore')}</span>
                  </Button>
                )}
              </div>
            </div>
          )}
          {inStageDisclosure ? (
            <div className="p-3">
              <QuietDisclosure
                compact
                testId="toggle-transfer-stage-tuning"
                title={t('timeline.transferStageTuning')}
                note={
                  customizedStages > 0
                    ? t('timeline.transferStageNoteCustom', { count: customizedStages })
                    : t('timeline.transferStageNoteEmpty')
                }
                defaultOpen={false}
                force={Boolean(block || movesStage || selection.type === 'stage')}
                bodyClassName="p-0! overflow-hidden rounded-b-lg"
              >
                {stageRowNode}
              </QuietDisclosure>
            </div>
          ) : (
            stageRowNode
          )}
        </div>
      )}

      {canTrash && (
        <div
          data-testid="block-trash-zone"
          onDragOver={e => {
            e.preventDefault();
            e.dataTransfer.dropEffect = 'move';
            hover({ type: 'trash' });
          }}
          onDragLeave={leave}
          onDrop={dropOnTrash}
          className={cn(
            'sticky bottom-2 z-40 mx-auto mt-3 flex w-fit items-center gap-2 rounded-xl border-2 border-dashed border-destructive bg-card px-6 py-2 text-xs font-semibold text-destructive shadow-lg',
            over?.type === 'trash' && 'ring-2 ring-destructive',
          )}
        >
          <Trash2 className="h-4 w-4" />
          <span>{t('pro.drop.remove')}</span>
        </div>
      )}
    </div>
  );
}
