import React, { useEffect, useMemo, useState } from 'react';
import {
  ArrowLeftRight,
  AudioLines,
  Check,
  ChevronDown,
  Download,
  FileMusic,
  Film,
  FolderOpen,
  Heart,
  Layers,
  Loader2,
  MoreHorizontal,
  Pause,
  Pencil,
  Play,
  Repeat,
  Scissors,
  Search,
  SlidersHorizontal,
  Trash2,
  X,
} from 'lucide-react';
import { PixelSeedLock, TapeDeckLoading } from '../components/brand';
import { Badge, Button, Menu, QuietDisclosure, cn, type MenuItem } from '../components/ui';
import { jobText } from '../i18n';
import { QaScoreBadge, TrackTimelineView } from '../player/TrackTimelineView';
import type {
  JobRecord,
  Locale,
  ModularComposition,
  NesDrumMode,
  PlayableItem,
  TrackRecipe,
  TrackRecord,
} from '../types';
import { compositionSummary, formatClock, recipeChanges } from './recipeInfo';

type Translate = (key: string, vars?: Record<string, string | number>) => string;

export interface TrackActions {
  play: (track: TrackRecord, keepPosition?: boolean) => void;
  seekTrack?: (track: TrackRecord, seconds: number) => void;
  favorite: (id: string) => void;
  rename: (id: string, title: string) => void;
  remove: (id: string) => void;
  exportAudio: (track: TrackRecord) => void;
  /** Load the recipe back into the editor. */
  continueEditing: (track: TrackRecord) => void;
  /** The recipe and the score that was written for this very track. */
  continueWithScore: (track: TrackRecord) => void;
  sameSeed: (track: TrackRecord) => void;
  retake: (track: TrackRecord) => void;
  openStems?: (track: TrackRecord) => void;
  exportVideo?: (track: TrackRecord) => void;
  useAsReference: (track: TrackRecord) => void;
  viewScore: (track: TrackRecord) => void;
  evaluateQa?: (track: TrackRecord) => void;
  evaluatingQaIds?: ReadonlySet<string>;
  renderNesHardware?: (track: TrackRecord, drumMode: NesDrumMode) => void | Promise<void>;
  nesRenderingIds?: ReadonlySet<string>;
}

export interface TakesPanelProps {
  tracks: TrackRecord[];
  /** Running and waiting ones, first to be made first. */
  jobs: JobRecord[];
  composition: ModularComposition;
  currentPlayable: PlayableItem | null;
  playing: boolean;
  currentTime?: number;
  playerDuration?: number;
  loop?: boolean;
  onToggleLoop?: () => void;
  hissyReady?: boolean;
  locale: Locale;
  t: Translate;
  actions: TrackActions;
  onOpenWorks: () => void;
  className?: string;
}

const PAGE = 12;

export function isSfxTrack(track: TrackRecord): boolean {
  return track.creation_mode === 'sfx' || (track.genre_key || '').startsWith('sfx');
}

export interface Group {
  key: string;
  items: Array<{ track: TrackRecord; index: number }>;
}

export function groupByBatch(tracks: TrackRecord[], match: (tr: TrackRecord) => boolean): Group[] {
  const groups = new Map<string, Group>();
  tracks.forEach((track, index) => {
    if (!match(track)) return;
    const key = track.batch_id ? `batch:${track.batch_id}` : `single:${track.id}`;
    const group = groups.get(key) || { key, items: [] };
    group.items.push({ track, index });
    groups.set(key, group);
  });
  return [...groups.values()];
}

const cancelJob = (id: string) => void window.aceStudio.call('job.cancel', { job_id: id }).catch(() => {});

/** The stage the engine is in, and only what it reported: no guessed percentage. */
export function JobProgress({ job, t }: { job: JobRecord; t: Translate }): React.ReactElement {
  const p = job.progress;
  const stage = p?.stage || 'starting';
  const steps = ['queued', 'planning', ...(p?.writes_score ? ['score'] : []), 'render'];
  const at = stage === 'starting' ? 0 : steps.indexOf(stage);
  const done = p?.rendered_seconds || 0;
  const total = p?.target_seconds || 0;
  const rendering = stage === 'render' && total > 0 && done > 0;
  const takes = job.take_count || 1;
  const detail = rendering
    ? t('job.rendered', { done: Math.round(done), total: Math.round(total) })
    : stage === 'score' && p?.bars
      ? t('job.bars', { count: p.bars })
      : null;
  return (
    <div data-testid="active-generation-card" className="rounded-xl border border-action/45 bg-card p-3">
      <div className="flex items-center gap-3">
        <TapeDeckLoading size={60} label={jobText(t, job, 'label')} />
        <div className="min-w-0 flex-1">
          <div className="flex items-center justify-between gap-2">
            <span className="truncate text-xs font-semibold" title={jobText(t, job, 'message') || undefined}>{jobText(t, job, 'label') || t('studio.activeJob')}</span>
            <Button variant="ghost" size="xs" onClick={() => cancelJob(job.id)}>
              {t('status.cancel')}
            </Button>
          </div>
          <ol data-testid="job-stages" data-stage={stage} className="mt-0.5 flex flex-wrap items-center gap-x-1.5 text-[11px]">
            {steps.map((step, i) => (
              <li
                key={step}
                aria-current={i === at ? 'step' : undefined}
                className={cn(
                  'flex items-center gap-1.5',
                  i === at ? 'font-semibold text-action-text' : i < at ? 'text-foreground' : 'text-muted-foreground',
                )}
              >
                {i > 0 && <span className="font-normal text-muted-foreground">→</span>}
                {t(step === 'queued' && stage === 'starting' ? 'job.stage.starting' : `job.stage.${step}`)}
              </li>
            ))}
          </ol>
          {(takes > 1 || detail) && (
            <p className="mt-0.5 text-[11px] tabular-nums text-muted-foreground">
              {[takes > 1 && t('job.take', { n: p?.take || 1, count: takes }), detail].filter(Boolean).join(' · ')}
            </p>
          )}
          {rendering && (
            <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-muted">
              <div className="h-full rounded-full bg-action transition-all" style={{ width: `${Math.min(100, Math.round((done / total) * 100))}%` }} />
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

/** What is being made, then what waits for it, in the order it will be made. */
export function JobList({ jobs, t }: { jobs: JobRecord[]; t: Translate }): React.ReactElement | null {
  if (!jobs.length) return null;
  const waiting = jobs.filter(j => j.status === 'queued');
  return (
    <div className="space-y-2">
      {jobs.filter(j => j.status === 'running').map(job => (
        <JobProgress key={job.id} job={job} t={t} />
      ))}
      {waiting.length > 0 && (
        <div data-testid="job-queue" className="rounded-xl border border-border bg-card px-3 py-2">
          <p className="text-[11px] font-medium text-muted-foreground">{t('job.waiting', { count: waiting.length })}</p>
          <ol className="mt-1 divide-y divide-border/70">
            {waiting.map((job, i) => (
              <li key={job.id} data-testid={`job-queued-${i}`} className="flex items-center gap-2 py-1 text-xs">
                <span className="font-mono text-[11px] text-muted-foreground">{i + 1}</span>
                <span className="min-w-0 flex-1 truncate">{jobText(t, job, 'label') || t('studio.activeJob')}</span>
                <Button
                  variant="ghost"
                  size="xs"
                  data-testid={`btn-cancel-queued-${i}`}
                  aria-label={`${t('status.cancel')} ${jobText(t, job, 'label')}`}
                  onClick={() => cancelJob(job.id)}
                >
                  <X className="h-3 w-3" />
                </Button>
              </li>
            ))}
          </ol>
        </div>
      )}
    </div>
  );
}

export function TakesPanel({
  tracks,
  jobs,
  composition,
  currentPlayable,
  playing,
  currentTime = 0,
  playerDuration = 0,
  loop = false,
  onToggleLoop,
  hissyReady = false,
  locale,
  t,
  actions,
  onOpenWorks,
  className,
}: TakesPanelProps): React.ReactElement {
  const [query, setQuery] = useState('');
  const [onlyFav, setOnlyFav] = useState(false);
  const [shown, setShown] = useState(PAGE);

  const groups = useMemo(() => {
    const q = query.trim().toLowerCase();
    return groupByBatch(
      tracks,
      tr =>
        (!onlyFav || Boolean(tr.favorite)) &&
        (!q || [tr.title, tr.prompt, tr.user_direction, tr.genre_key].some(v => (v || '').toLowerCase().includes(q))),
    );
  }, [tracks, query, onlyFav]);

  return (
    <section data-testid="takes-panel" aria-label={t('takes.title')} className={cn('space-y-3', className)}>
      <div className="flex items-center justify-between gap-2">
        <h2 className="text-sm font-semibold">
          {t('takes.recent')}
          <span className="ml-1.5 font-mono text-xs font-normal text-muted-foreground">{tracks.length}</span>
        </h2>
        {tracks.length > 0 && (
          <Button variant="ghost" size="xs" data-testid="btn-open-works" className="mr-auto" onClick={onOpenWorks}>
            {t('takes.seeAll')}
          </Button>
        )}
        {tracks.length > 2 && (
          <div className="flex min-w-0 items-center gap-1.5">
            <div className="relative min-w-0">
              <Search className="pointer-events-none absolute left-2 top-2 h-3 w-3 text-muted-foreground" />
              <input
                type="search"
                data-testid="input-search-tracks"
                value={query}
                onChange={e => setQuery(e.target.value)}
                placeholder={t('takes.search')}
                className="h-7 w-32 rounded-md border border-input bg-background pl-6 pr-2 text-xs outline-none focus:ring-2 focus:ring-ring"
              />
            </div>
            <Button
              variant={onlyFav ? 'secondary' : 'ghost'}
              size="icon"
              className="h-7 w-7"
              aria-pressed={onlyFav}
              aria-label={t('studio.filterFav')}
              title={t('studio.filterFav')}
              onClick={() => setOnlyFav(v => !v)}
            >
              <Heart className={cn('h-3.5 w-3.5', onlyFav && 'fill-current text-rose-500')} />
            </Button>
          </div>
        )}
      </div>

      <JobList jobs={jobs} t={t} />

      {groups.length === 0 && !jobs.length && (
        <div data-testid="takes-empty" className="rounded-xl border border-dashed border-border px-4 py-8 text-center">
          <p className="text-xs font-semibold">{t(tracks.length ? 'takes.noMatch' : 'takes.emptyTitle')}</p>
          {!tracks.length && <p className="mt-1 text-xs text-muted-foreground">{t('takes.emptyDesc')}</p>}
        </div>
      )}

      <div className="space-y-2.5">
        {groups.slice(0, shown).map(group => (
          <TakeGroup
            key={group.key}
            group={group}
            composition={composition}
            currentPlayable={currentPlayable}
            playing={playing}
            currentTime={currentTime}
            playerDuration={playerDuration}
            loop={loop}
            onToggleLoop={onToggleLoop}
            hissyReady={hissyReady}
            allTracks={tracks}
            locale={locale}
            t={t}
            actions={actions}
          />
        ))}
      </div>
      {groups.length > shown && (
        <Button variant="ghost" size="xs" className="w-full" onClick={() => setShown(n => n + PAGE)}>
          {t('takes.showMore', { count: groups.length - shown })}
        </Button>
      )}
    </section>
  );
}

export interface GroupProps {
  group: Group;
  composition: ModularComposition;
  currentPlayable: PlayableItem | null;
  playing: boolean;
  currentTime?: number;
  playerDuration?: number;
  loop?: boolean;
  onToggleLoop?: () => void;
  hissyReady?: boolean;
  allTracks?: TrackRecord[];
  locale: Locale;
  t: Translate;
  actions: TrackActions;
  /** Rows can be ticked. */
  selection?: { ids: Set<string>; toggle: (id: string) => void };
}

export function TakeGroup({ group, ...rest }: GroupProps): React.ReactElement {
  const { currentPlayable, t, actions } = rest;
  const first = group.items[0].track;
  const isBatch = group.items.length > 1;
  return (
    <div className="rounded-xl border border-border bg-card">
      {isBatch && (
        <div className="flex items-center justify-between gap-2 border-b border-border/70 px-3 py-1.5">
          <span className="truncate text-xs font-semibold" title={first.base_title || first.title}>
            {first.base_title || first.title}
          </span>
          <Button
            variant="ghost"
            size="xs"
            data-testid="btn-batch-swap-ab"
            title={t('takes.swapHint')}
            onClick={() => {
              const at = group.items.findIndex(({ track }) => currentPlayable?.id === `track:${track.id}`);
              actions.play(group.items[(at + 1) % group.items.length].track, at >= 0);
            }}
          >
            <ArrowLeftRight className="h-3 w-3" />
            <span>{t('takes.swap')}</span>
          </Button>
        </div>
      )}
      <div className="divide-y divide-border/70">
        {group.items.map(({ track, index }) => (
          <TakeRow key={track.id} track={track} index={index} inBatch={isBatch} {...rest} />
        ))}
      </div>
    </div>
  );
}

interface RowProps extends Omit<GroupProps, 'group'> {
  track: TrackRecord;
  index: number;
  inBatch: boolean;
}

function TakeRow({
  track,
  index,
  inBatch,
  composition,
  currentPlayable,
  playing,
  currentTime = 0,
  playerDuration = 0,
  loop = false,
  onToggleLoop,
  hissyReady = false,
  allTracks,
  locale,
  t,
  actions,
  selection,
}: RowProps): React.ReactElement {
  const [mode, setMode] = useState<'view' | 'rename' | 'delete'>('view');
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState(track.title);
  const isCurrent = currentPlayable?.id === `track:${track.id}`;
  const isPlaying = isCurrent && playing;
  const seconds = track.duration_seconds ?? track.duration;
  const seedLocked = track.seed != null && composition.seed.trim() === String(track.seed);

  const letter = track.take_label?.replace(/^Take\s+/i, '');
  const renamed = track.title !== `${track.base_title || ''} · ${track.take_label || ''}`;
  const variant =
    track.take_variant === 'safe' || track.take_variant === 'creative' ? t(`takes.variant.${track.take_variant}`) : null;
  const heading = inBatch && !renamed ? variant || t('takes.take', { letter: letter || String(index + 1) }) : track.title;

  function commitRename() {
    const title = draft.trim();
    if (title && title !== track.title) actions.rename(track.id, title);
    setMode('view');
  }

  const icon = 'h-3.5 w-3.5';
  const items: MenuItem[] = [
    {
      id: 'continue',
      label: t('takes.continue'),
      hint: t('takes.continueHint'),
      icon: <SlidersHorizontal className={icon} />,
      testId: `btn-menu-continue-track-${index}`,
      onSelect: () => actions.continueEditing(track),
    },
    {
      id: 'export',
      label: t('studio.export'),
      icon: <Download className={icon} />,
      testId: `btn-menu-export-track-${index}`,
      onSelect: () => actions.exportAudio(track),
    },
  ];
  if (track.seed != null) {
    items.push({
      id: 'seed',
      label: t('takes.sameSeed'),
      hint: t('takes.sameSeedHint'),
      icon: <PixelSeedLock locked={seedLocked} size={12} />,
      testId: `btn-lock-seed-${track.id}`,
      onSelect: () => actions.sameSeed(track),
    });
  }
  if (track.session_id && (seconds || 0) > 2) {
    items.push({
      id: 'retake',
      label: t('takes.retake'),
      hint: t('takes.retakeHint'),
      icon: <Scissors className={icon} />,
      testId: `btn-retake-track-${track.id}`,
      onSelect: () => actions.retake(track),
    });
  }
  if (actions.openStems && track.audio_path) {
    items.push({
      id: 'stems',
      label: t('takes.stems'),
      hint: t('takes.stemsHint'),
      icon: <Layers className={icon} />,
      testId: `btn-stems-track-${track.id}`,
      onSelect: () => actions.openStems?.(track),
    });
  }
  if (actions.exportVideo && track.audio_path) {
    items.push({
      id: 'export-video',
      label: t('takes.exportVideo'),
      hint: t('takes.exportVideoHint'),
      icon: <Film className={icon} />,
      testId: `btn-export-video-track-${track.id}`,
      onSelect: () => actions.exportVideo?.(track),
    });
  }
  if (!isSfxTrack(track)) {
    items.push({
      id: 'reference',
      label: t('takes.useAsReference'),
      icon: <AudioLines className={icon} />,
      testId: 'btn-track-style-ref',
      onSelect: () => actions.useAsReference(track),
    });
  }
  if (track.score_abc) {
    items.unshift({
      id: 'continue-score',
      label: t('takes.continueScore'),
      hint: t('takes.continueScoreHint'),
      icon: <SlidersHorizontal className={icon} />,
      testId: `btn-continue-score-${index}`,
      onSelect: () => actions.continueWithScore(track),
    });
    items.push({
      id: 'score',
      label: t('takes.viewScore'),
      icon: <FileMusic className={icon} />,
      testId: `btn-score-track-${index}`,
      onSelect: () => actions.viewScore(track),
    });
  }
  items.push(
    {
      id: 'reveal',
      label: t('studio.reveal'),
      icon: <FolderOpen className={icon} />,
      onSelect: () => void window.aceStudio.reveal(track.audio_path),
    },
    {
      id: 'rename',
      label: t('track.rename'),
      icon: <Pencil className={icon} />,
      testId: `btn-rename-track-${index}`,
      onSelect: () => {
        setDraft(track.title);
        setMode('rename');
      },
    },
    {
      id: 'delete',
      label: t('studio.delete'),
      icon: <Trash2 className={icon} />,
      danger: true,
      testId: `btn-delete-track-${index}`,
      onSelect: () => setMode('delete'),
    },
  );

  return (
    <div data-testid={`track-card-${index}`} className={cn('group px-3 py-2', isCurrent && 'bg-action/8')}>
      <div className="flex items-center gap-2.5">
        {selection && (
          <input
            type="checkbox"
            data-testid={`select-track-${index}`}
            aria-label={`${t('works.select')} ${track.title}`}
            checked={selection.ids.has(track.id)}
            onChange={() => selection.toggle(track.id)}
            className="h-4 w-4 shrink-0 cursor-pointer accent-foreground"
          />
        )}
        <button
          type="button"
          data-testid={`btn-play-track-${index}`}
          disabled={track.missing}
          onClick={() => actions.play(track)}
          aria-label={`${t(isPlaying ? 'takes.pause' : 'takes.play')} ${track.title}`}
          className={cn(
            'disabled:pointer-events-none disabled:opacity-40 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
            isPlaying ? 'bg-action text-action-foreground' : 'bg-secondary text-secondary-foreground hover:bg-action hover:text-action-foreground',
          )}
        >
          {isPlaying ? <Pause className="h-3.5 w-3.5" /> : <Play className="ml-0.5 h-3.5 w-3.5" />}
        </button>

        {mode === 'rename' ? (
          <div className="flex min-w-0 flex-1 items-center gap-1">
            <input
              autoFocus
              value={draft}
              data-testid="input-rename-track"
              aria-label={t('track.rename')}
              onChange={e => setDraft(e.target.value)}
              onKeyDown={e => {
                if (e.key === 'Enter') commitRename();
                if (e.key === 'Escape') setMode('view');
              }}
              className="h-7 min-w-0 flex-1 rounded-md border border-input bg-background px-2 text-xs outline-none focus:ring-2 focus:ring-ring"
            />
            <Button variant="ghost" size="icon" className="h-7 w-7" onClick={commitRename} aria-label={t('track.confirmRename')}>
              <Check className={icon} />
            </Button>
            <Button variant="ghost" size="icon" className="h-7 w-7" onClick={() => setMode('view')} aria-label={t('track.cancelRename')}>
              <X className={icon} />
            </Button>
          </div>
        ) : mode === 'delete' ? (
          <div role="alertdialog" className="flex min-w-0 flex-1 flex-wrap items-center justify-between gap-1.5 text-xs">
            <span className="min-w-0 text-destructive">{t('takes.deleteAsk')}</span>
            <span className="flex gap-1">
              <Button variant="destructive" size="xs" data-testid="btn-confirm-delete" onClick={() => actions.remove(track.id)}>
                {t('studio.delete')}
              </Button>
              <Button variant="outline" size="xs" autoFocus onClick={() => setMode('view')}>
                {t('takes.keep')}
              </Button>
            </span>
          </div>
        ) : (
          <>
            <button
              type="button"
              data-testid={`btn-details-track-${index}`}
              aria-expanded={open}
              onClick={() => setOpen(v => !v)}
              className="min-w-0 flex-1 rounded text-left cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              <span className="flex min-w-0 items-center gap-1.5">
                {inBatch && letter && (
                  <Badge variant={isCurrent ? 'action' : 'secondary'} className="shrink-0 px-1.5 font-mono text-[11px]">
                    {letter}
                  </Badge>
                )}
                <span className="truncate text-xs font-medium" title={track.title}>{heading}</span>
                {track.qa && <QaScoreBadge qa={track.qa} />}
                {track.loop_mode && (
                  <span
                    className="inline-flex shrink-0 items-center gap-0.5 rounded border border-border bg-secondary px-1 py-0.5 text-[10px] text-secondary-foreground"
                    title={t('timeline.loopModeBadge')}
                  >
                    <Repeat className="h-2.5 w-2.5" />
                  </span>
                )}
                <ChevronDown className={cn('h-3 w-3 shrink-0 text-muted-foreground transition-transform', !open && '-rotate-90')} />
              </span>
              <span className="mt-0.5 flex min-w-0 items-center gap-1.5 text-[11px] tabular-nums text-muted-foreground">
                <span className="font-mono">{formatClock(seconds)}</span>
                {track.missing && (
                  <span data-testid={`missing-track-${index}`} title={track.audio_path} className="truncate text-destructive">
                    {t('takes.missing')}
                  </span>
                )}
                {!isSfxTrack(track) && track.bpm ? <span className="truncate font-mono">{Math.round(track.bpm)} BPM</span> : null}
                {typeof track.retake_at_seconds === 'number' && (
                  <span data-testid={`badge-retake-${track.id}`} className="truncate">
                    {t('retake.badge', { time: formatClock(track.retake_at_seconds) })}
                  </span>
                )}
              </span>
            </button>
            <div className="relative flex shrink-0 items-center gap-0.5">
              <div className="absolute right-full top-1/2 mr-0.5 flex -translate-y-1/2 items-center gap-0.5 rounded-md border border-border/70 bg-card/95 px-0.5 py-0.5 opacity-0 shadow-xs backdrop-blur-xs transition-opacity group-hover:opacity-100 group-focus-within:opacity-100 focus-within:opacity-100 [@media(hover:none)]:hidden">
                <Button
                  variant="ghost"
                  size="icon"
                  className="h-6 w-6 text-muted-foreground hover:text-foreground focus:opacity-100"
                  data-testid={`btn-export-track-${index}`}
                  aria-label={t('studio.export')}
                  title={t('studio.export')}
                  onClick={() => actions.exportAudio(track)}
                >
                  <Download className="h-3.5 w-3.5" />
                </Button>
                <Button
                  variant="ghost"
                  size="icon"
                  className="h-6 w-6 text-muted-foreground hover:text-foreground focus:opacity-100"
                  data-testid={`btn-continue-track-${index}`}
                  aria-label={t('takes.continue')}
                  title={t('takes.continueHint')}
                  onClick={() => actions.continueEditing(track)}
                >
                  <SlidersHorizontal className="h-3.5 w-3.5" />
                </Button>
              </div>
              <Button
                variant="ghost"
                size="icon"
                className="h-7 w-7"
                data-testid={`btn-fav-track-${index}`}
                aria-pressed={Boolean(track.favorite)}
                aria-label={t('track.favorite')}
                title={t('track.favorite')}
                onClick={() => actions.favorite(track.id)}
              >
                <Heart className={cn(icon, track.favorite ? 'fill-current text-rose-500' : 'text-muted-foreground')} />
              </Button>
              <Menu items={items} label={t('takes.more')} testId={`btn-more-track-${index}`}>
                <MoreHorizontal className="h-4 w-4" />
              </Menu>
            </div>
          </>
        )}
      </div>
      {open && mode === 'view' && (
        <TakeDetails
          track={track}
          composition={composition}
          currentPlayable={currentPlayable}
          isCurrent={isCurrent}
          playing={isPlaying}
          currentTime={isCurrent ? currentTime : 0}
          playerDuration={playerDuration}
          loop={loop}
          onToggleLoop={onToggleLoop}
          hissyReady={hissyReady}
          allTracks={allTracks}
          locale={locale}
          t={t}
          actions={actions}
        />
      )}
    </div>
  );
}

function TakeDetails({
  track,
  composition,
  currentPlayable,
  isCurrent,
  playing,
  currentTime,
  playerDuration,
  loop,
  onToggleLoop,
  hissyReady = false,
  allTracks,
  locale,
  t,
  actions,
}: {
  track: TrackRecord;
  composition: ModularComposition;
  currentPlayable: PlayableItem | null;
  isCurrent: boolean;
  playing: boolean;
  currentTime: number;
  playerDuration: number;
  loop: boolean;
  onToggleLoop?: () => void;
  hissyReady?: boolean;
  allTracks?: TrackRecord[];
  locale: Locale;
  t: Translate;
  actions: TrackActions;
}): React.ReactElement {
  const [recipe, setRecipe] = useState<TrackRecipe | null | 'loading'>(track.has_recipe ? 'loading' : null);
  useEffect(() => {
    if (!track.has_recipe) return;
    let alive = true;
    window.aceStudio
      .call<{ recipe: TrackRecipe | null }>('track.recipe', { id: track.id })
      .then(res => alive && setRecipe(res.recipe))
      .catch(() => alive && setRecipe(null));
    return () => {
      alive = false;
    };
  }, [track.id, track.has_recipe]);

  const text = (track.user_direction || track.prompt || '').trim();
  const changes = recipe && recipe !== 'loading' ? recipeChanges(recipe.composition, composition, locale, t, hissyReady) : [];
  const planCaption = (track.plan?.caption || '').trim();
  const showPlanCaption = Boolean(planCaption && planCaption.toLowerCase() !== text.toLowerCase());
  const isPlainInstrumentalNoScore = Boolean(track.instrumental && !track.score_abc && !isSfxTrack(track));

  const abPartner = useMemo(() => {
    if (!allTracks || allTracks.length < 2) return null;
    if (track.source_vocal_track_id) {
      const vocal = allTracks.find(tr => tr.id === track.source_vocal_track_id);
      if (vocal) return { track: vocal, label: t('timeline.swapToVocal') };
    }
    const inst = allTracks.find(tr => tr.source_vocal_track_id === track.id);
    if (inst) return { track: inst, label: t('timeline.swapToInstrumental') };
    if (track.batch_id) {
      const twin = allTracks.find(tr => tr.batch_id === track.batch_id && tr.id !== track.id);
      if (twin) return { track: twin, label: t('player.swapAB') };
    }
    return null;
  }, [allTracks, track.id, track.source_vocal_track_id, track.batch_id, t]);

  const timelineDuration =
    isCurrent && playerDuration > 0 ? playerDuration : (track.duration_seconds ?? track.duration ?? 30);

  return (
    <div data-testid="track-details" className="mt-2 space-y-2 rounded-lg bg-muted/50 p-2.5 text-[11px]">
      <TrackTimelineView
        title={track.title}
        audioPath={track.audio_path}
        duration={timelineDuration}
        currentTime={currentTime}
        isCurrent={isCurrent}
        playing={playing}
        loop={loop}
        onTogglePlay={() => actions.play(track)}
        onSeek={sec => (actions.seekTrack ? actions.seekTrack(track, sec) : actions.play(track))}
        onToggleLoop={onToggleLoop}
        abLabel={abPartner?.label}
        onSwapAB={
          abPartner
            ? () => {
                const partnerIsCurrent = currentPlayable?.id === `track:${abPartner.track.id}`;
                if (partnerIsCurrent || isCurrent) {
                  actions.play(abPartner.track, true);
                } else if (actions.seekTrack) {
                  actions.seekTrack(abPartner.track, 0);
                } else {
                  actions.play(abPartner.track, false);
                }
              }
            : undefined
        }
        scoreAbc={track.score_abc}
        stages={recipe && recipe !== 'loading' ? recipe.composition.stages : null}
        stageMarkers={track.stage_markers}
        qa={track.qa}
        purityProfile={track.purity_profile}
        initialNesDrumMode={track.nes_drum_mode}
        onEvaluateQa={actions.evaluateQa ? () => actions.evaluateQa!(track) : undefined}
        evaluatingQa={Boolean(actions.evaluatingQaIds?.has(track.id))}
        onRenderNesHardware={
          actions.renderNesHardware && track.score_abc
            ? drumMode => actions.renderNesHardware!(track, drumMode)
            : undefined
        }
        nesRendering={Boolean(actions.nesRenderingIds?.has(track.id))}
        transferStats={track.transfer_stats}
        locale={locale}
        t={t}
        legacySectionTestIds
      />
      {isPlainInstrumentalNoScore && (
        <p data-testid="track-no-score-hint" className="text-muted-foreground">
          {t('takes.noScoreSectionsHint')}
        </p>
      )}
      {track.score_abc && (
        <div className="flex flex-wrap gap-1.5">
          <Button variant="outline" size="xs" data-testid="btn-details-view-score" onClick={() => actions.viewScore(track)}>
            <FileMusic className="h-3 w-3" />
            <span>{t('takes.viewScore')}</span>
          </Button>
          <Button variant="outline" size="xs" data-testid="btn-details-continue-score" title={t('takes.continueScoreHint')} onClick={() => actions.continueWithScore(track)}>
            <SlidersHorizontal className="h-3 w-3" />
            <span>{t('takes.continueScore')}</span>
          </Button>
        </div>
      )}
      <QuietDisclosure
        compact
        testId="track-details-tech-toggle"
        title={t('takes.detailsTech')}
        note={[
          track.format?.toUpperCase(),
          track.keyscale,
          track.seed != null ? `#${track.seed}` : null,
          changes.length > 0 ? t('pro.changed', { count: changes.length }) : null,
        ]
          .filter(Boolean)
          .join(' · ')}
        defaultOpen={false}
        bodyClassName="space-y-2"
      >
        {text && <p className="line-clamp-3 text-foreground">{text}</p>}
        {recipe === 'loading' && <Loader2 className="h-3 w-3 animate-spin text-muted-foreground" />}
        {recipe && recipe !== 'loading' && (
          <p data-testid="track-recipe-summary" className="text-muted-foreground">
            {compositionSummary(recipe.composition, locale, t)}
          </p>
        )}
        <p className="font-mono text-muted-foreground">
          {[track.format?.toUpperCase(), track.keyscale, track.seed != null ? `seed ${track.seed}` : null].filter(Boolean).join(' · ')}
        </p>
        {showPlanCaption && (
          <details data-testid="track-plan-caption" className="rounded-md border border-border/70 bg-background/60 px-2 py-1.5">
            <summary className="cursor-pointer select-none font-medium text-muted-foreground hover:text-foreground">
              {t('takes.planCaptionTitle')}
            </summary>
            <p className="mt-1 whitespace-pre-wrap leading-relaxed text-foreground/90">{planCaption}</p>
          </details>
        )}
        {recipe === null && <p className="text-muted-foreground">{t('takes.noRecipe')}</p>}
        {recipe && recipe !== 'loading' && (
          <div>
            <p className="font-medium">{t(changes.length ? 'takes.diffTitle' : 'takes.diffNone')}</p>
            {changes.length > 0 && (
              <ul data-testid="track-recipe-diff" className="mt-1 space-y-0.5">
                {changes.slice(0, 8).map(c => (
                  <li key={c.id} className="flex min-w-0 gap-1.5">
                    <span className="shrink-0 text-muted-foreground">{c.label}</span>
                    <span className="truncate" title={`${c.from} → ${c.to}`}>
                      {c.from} → {c.to}
                    </span>
                  </li>
                ))}
                {changes.length > 8 && <li className="text-muted-foreground">{t('takes.diffMore', { count: changes.length - 8 })}</li>}
              </ul>
            )}
          </div>
        )}
      </QuietDisclosure>
    </div>
  );
}
