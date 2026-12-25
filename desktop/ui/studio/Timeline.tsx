import React, { useEffect, useMemo, useRef, useState } from 'react';
import { FileMusic, Info, Loader2, Plus, Trash2, Wand2, X } from 'lucide-react';
import { Badge, Button, Menu, cn } from '../components/ui';
import { BLOCK_KIND_COLORS } from '../modularUtils';
import type { Locale, ModularComposition, ModularStage, MusicBlock } from '../types';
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
  type LaneId,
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
import { blockLabel, countAbcBars, parseAbcSections } from './recipeInfo';
import type { SetComposition } from './useCompositionHistory';

export interface TimelineProps {
  composition: ModularComposition;
  setComposition: SetComposition;
  locale: Locale;
  t: Translate;
  selection: Selection;
  onSelect: (selection: Selection) => void;
  drag: StudioDrag;
  onRemoveStage: (id: string) => void;
  onOpenScore?: () => void;
  onGenerateSkeleton?: () => void;
  generatingSkeleton?: boolean;
  onClearLockedScore?: () => void;
}

/** Drop target under the pointer. */
type Over = { type: 'lane'; lane: string; index: number; copy: boolean } | { type: 'gap'; index: number; copy: boolean } | { type: 'trash' };

const laneKey = (lane: LaneId) => (lane === 'global' ? 'global' : lane.stageId);
const isNudge = (key: string): key is NudgeKey => /^Arrow(Left|Right|Up|Down)$/.test(key);

export function Timeline({
  composition,
  setComposition,
  locale,
  t,
  selection,
  onSelect,
  drag,
  onRemoveStage,
  onOpenScore,
  onGenerateSkeleton,
  generatingSkeleton = false,
  onClearLockedScore,
}: TimelineProps): React.ReactElement {
  const rootRef = useRef<HTMLDivElement | null>(null);
  const [over, setOver] = useState<Over | null>(null);
  /** Moving something mounts it elsewhere; the keyboard focus goes along. */
  const focusNext = useRef<string | null>(null);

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

  function laneHandlers(lane: LaneId) {
    return {
      onDragOver: (e: React.DragEvent) => {
        if (!accepts(lane)) return;
        e.preventDefault();
        const copy = Boolean(dragged) && isCopyDrag(e);
        e.dataTransfer.dropEffect = !dragged || copy ? 'copy' : 'move';
        const index = insertionIndex(e, e.currentTarget, '[data-block]', lane === 'global' ? 'wrap' : 'y');
        hover({ type: 'lane', lane: laneKey(lane), index, copy });
      },
      onDragLeave: leave,
      onDrop: (e: React.DragEvent) => {
        if (!accepts(lane)) return;
        e.preventDefault();
        const index = insertionIndex(e, e.currentTarget, '[data-block]', lane === 'global' ? 'wrap' : 'y');
        if (item?.kind === 'template') {
          const added = makeBlock(item.block);
          setComposition(prev => addBlock(prev, added, lane, index));
          onSelect({ type: 'block', uid: added.uid });
        } else if (item?.kind === 'block') {
          const copy = isCopyDrag(e);
          setComposition(prev => moveBlock(prev, item.uid, lane, index, copy));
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
    const index = insertionIndex(e, e.currentTarget, '[data-stage]', 'x');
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

  function renderBlocks(blocks: MusicBlock[], lane: LaneId) {
    const at = over?.type === 'lane' && over.lane === laneKey(lane) ? over.index : -1;
    const column = lane !== 'global';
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

  function laneClass(lane: LaneId): string {
    if (!block) return '';
    if (!accepts(lane)) return 'opacity-45';
    const here = over?.type === 'lane' && over.lane === laneKey(lane);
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
  const showStageTiming = vocal && !hasLockedScore;
  const lockedSections = useMemo(
    () => (hasLockedScore ? parseAbcSections(composition.score, composition.duration) : []),
    [hasLockedScore, composition.score, composition.duration],
  );
  const lockedBars = useMemo(
    () => (hasLockedScore && lockedSections.length === 0 ? countAbcBars(composition.score) : 0),
    [hasLockedScore, lockedSections.length, composition.score],
  );

  return (
    <div ref={rootRef} className="relative select-none space-y-3" data-testid="musician-timeline" data-dragging={item?.kind}>
      {/* Whole song */}
      <div
        data-testid="global-drop-zone"
        {...laneHandlers('global')}
        onClick={e => {
          if (!(e.target as Element).closest('[data-block]')) onSelect(SONG);
        }}
        className={cn(
          'rounded-xl border bg-card p-3',
          selection.type === 'song' ? 'border-foreground/40' : 'border-border',
          laneClass('global'),
        )}
      >
        <div className="mb-2 flex items-center justify-between gap-2">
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
          <span className="text-[11px] text-muted-foreground" aria-live="polite">
            {laneHint('global') || t('pro.songScope')}
          </span>
        </div>
        {composition.freePrompt.trim() && (
          <p className="mb-2 line-clamp-2 text-xs text-muted-foreground" data-testid="timeline-description">
            {composition.freePrompt}
          </p>
        )}
        <div className="flex min-h-7 flex-wrap items-center gap-2">
          {composition.globalBlocks.length === 0 ? (
            <span className="text-xs text-muted-foreground">{t('pro.songEmpty')}</span>
          ) : (
            renderBlocks(composition.globalBlocks, 'global')
          )}
        </div>
      </div>

      {/* Sections */}
      <div>
        <div className="mb-1.5 flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-xs font-semibold">{t('pro.sections')}</h3>
            {hasLockedScore && (
              <Badge
                variant="secondary"
                data-testid="timeline-score-locked-badge"
                className="gap-1 border-selected-border bg-selected text-selected-foreground"
              >
                <FileMusic className="h-3 w-3" />
                <span>{t('timeline.scoreLocked')}</span>
              </Badge>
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
            data-mode="instrumental-hints"
            className="mb-2 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border bg-muted/60 px-3 py-2 text-xs leading-relaxed text-muted-foreground"
          >
            <div className="flex min-w-0 flex-1 items-start gap-2">
              <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-foreground/80" />
              <span>{t('pro.sectionsAreHints')}</span>
            </div>
            {onGenerateSkeleton && (
              <Button
                variant="outline"
                size="xs"
                data-testid="btn-generate-abc-skeleton"
                disabled={generatingSkeleton}
                onClick={onGenerateSkeleton}
                className="shrink-0"
              >
                {generatingSkeleton ? <Loader2 className="h-3 w-3 animate-spin" /> : <Wand2 className="h-3 w-3" />}
                <span>{t(generatingSkeleton ? 'timeline.generatingSkeleton' : 'timeline.generateSkeleton')}</span>
              </Button>
            )}
          </div>
        )}
        {hasLockedScore && (
          <div
            data-testid="timeline-locked-sections"
            className="mb-2 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-selected-border/70 bg-selected/45 px-3 py-2 text-xs text-foreground"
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
        {hasLockedScore && (
          <p
            data-testid="timeline-locked-stage-note"
            className="mb-1.5 px-1 text-[11px] leading-snug text-muted-foreground"
          >
            {t('timeline.lockedStageCardsNote')}
          </p>
        )}
        <div
          data-testid="stage-row"
          onDragOver={e => {
            if (!movesStage) return;
            e.preventDefault();
            const copy = item?.kind === 'stage' && isCopyDrag(e);
            e.dataTransfer.dropEffect = item?.kind === 'new-stage' || copy ? 'copy' : 'move';
            hover({ type: 'gap', index: insertionIndex(e, e.currentTarget, '[data-stage]', 'x'), copy });
          }}
          onDragLeave={e => {
            if (movesStage) leave(e);
          }}
          onDrop={dropOnGap}
          className={cn('flex gap-2 overflow-x-auto rounded-xl p-1', movesStage && 'outline-1 outline-dashed outline-ring')}
        >
          {composition.stages.map((stage, i) => {
            const lane: LaneId = { stageId: stage.id };
            const selected = selection.type === 'stage' && selection.id === stage.id;
            const secs = showStageTiming ? seconds(stage) : null;
            const hint = laneHint(lane);
            return (
              <section
                key={stage.id}
                data-stage
                data-testid={`stage-drop-zone-${i}`}
                aria-label={laneName(composition, lane, locale, t)}
                {...laneHandlers(lane)}
                onClick={e => {
                  if (!(e.target as Element).closest('[data-block]')) onSelect({ type: 'stage', id: stage.id });
                }}
                style={showStageTiming ? { flexGrow: sectionWeight(stage), flexBasis: 0 } : { flexGrow: 1, flexBasis: 0 }}
                className={cn(
                  'relative flex min-w-28 flex-col gap-1.5 rounded-lg border bg-card p-2',
                  showStageTiming ? 'min-h-36' : 'min-h-28',
                  selected ? 'border-foreground/50 ring-1 ring-foreground/20' : 'border-border',
                  !stage.enabled && 'opacity-50',
                  item?.kind === 'stage' && item.id === stage.id && 'opacity-40',
                  laneClass(lane),
                )}
              >
                {(gap === i || (gap === composition.stages.length && i === gap - 1)) && (
                  <span
                    data-testid="insert-marker"
                    className={cn('pointer-events-none absolute inset-y-0 w-1 rounded-full bg-primary', gap === i ? '-left-1.5' : '-right-1.5')}
                  />
                )}
                <button
                  type="button"
                  draggable
                  data-focus-id={stage.id}
                  data-testid={`stage-header-${i}`}
                  aria-pressed={selected}
                  title={`${stage.tag}\n${t('pro.stageKeys')}`}
                  onDragStart={e => drag.start(e, { kind: 'stage', id: stage.id })}
                  onKeyDown={e => onStageKey(e, i)}
                  className="w-full rounded text-left cursor-grab active:cursor-grabbing focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                >
                  <span className={cn('line-clamp-2 text-xs font-semibold', !stage.enabled && 'line-through')}>
                    {sectionLabel(stage.tag, locale)}
                  </span>
                </button>
                {renderBlocks(stage.blocks, lane)}
                <p className="line-clamp-3 whitespace-pre-line text-[11px] text-muted-foreground">
                  {(vocal && stage.lyrics.trim()) || stage.customCue}
                </p>
                <span className="mt-auto text-[11px] text-muted-foreground">{hint || (secs !== null && `≈${secs}s`)}</span>
              </section>
            );
          })}
        </div>
      </div>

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
            'fixed bottom-36 left-1/2 z-40 flex -translate-x-1/2 items-center gap-2 rounded-xl border-2 border-dashed border-destructive bg-card px-8 py-3 text-xs font-semibold text-destructive shadow-lg',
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
