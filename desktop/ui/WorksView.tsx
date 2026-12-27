import React, { useEffect, useMemo, useRef, useState } from 'react';
import { AlertTriangle, Download, FileAudio, Heart, HeartOff, Loader2, Search, Trash2, Upload, X } from 'lucide-react';
import { Button, QuietDisclosure, SegmentedTabs, cn } from './components/ui';
import { JobList, TakeGroup, groupByBatch, isSfxTrack, type TrackActions } from './studio/TakesPanel';
import type { CreationMode, EngineCapabilities, JobRecord, Locale, ModularComposition, PlayableItem, TrackRecord, WorksFilter } from './types';

type Translate = (key: string, vars?: Record<string, string | number>) => string;

export interface EncodeUploadInput {
  audioPath: string;
  title?: string;
  caption?: string;
  lyrics?: string;
}

export interface WorksViewProps {
  tracks: TrackRecord[];
  jobs: JobRecord[];
  filter: WorksFilter;
  onFilter: (next: WorksFilter) => void;
  composition: ModularComposition;
  currentPlayable: PlayableItem | null;
  playing: boolean;
  currentTime?: number;
  playerDuration?: number;
  loop?: boolean;
  onToggleLoop?: () => void;
  locale: Locale;
  t: Translate;
  actions: TrackActions;
  onFavoriteMany: (ids: string[], favorite: boolean) => void;
  exporting: boolean;
  onExportMany: (ids: string[]) => void;
  onDeleteMany: (ids: string[]) => void;
  engineCapabilities?: EngineCapabilities;
  hissyReady?: boolean;
  onEncodeUpload?: (payload: EncodeUploadInput) => Promise<void>;
}

const PAGE = 40;
const KINDS = ['all', 'instrumental', 'vocal', 'sfx'] as const;
const ORDERS = ['newest', 'oldest', 'title', 'longest'] as const;

function kindOf(track: TrackRecord): CreationMode {
  if (isSfxTrack(track)) return 'sfx';
  return track.creation_mode || (track.instrumental ? 'instrumental' : 'vocal');
}

const secondsOf = (track: TrackRecord) => track.duration_seconds ?? track.duration ?? 0;

/** Every track ever made, to find, sort and clear up. The studio shows the same rows for the latest ones. */
export function WorksView({
  tracks,
  jobs,
  filter,
  onFilter,
  composition,
  currentPlayable,
  playing,
  currentTime = 0,
  playerDuration = 0,
  loop = false,
  onToggleLoop,
  locale,
  t,
  actions,
  onFavoriteMany,
  exporting,
  onExportMany,
  onDeleteMany,
  engineCapabilities,
  hissyReady,
  onEncodeUpload,
}: WorksViewProps): React.ReactElement {
  const [query, setQuery] = useState('');
  const [shown, setShown] = useState(PAGE);
  const [ticked, setTicked] = useState<Set<string>>(new Set());
  const [confirming, setConfirming] = useState(false);

  // External Audio Upload & Encode modal state
  const encodeDialogRef = useRef<HTMLFormElement | null>(null);
  const previousActiveRef = useRef<HTMLElement | null>(null);
  const [encodeAudioPath, setEncodeAudioPath] = useState<string | null>(null);
  const [encodeTitle, setEncodeTitle] = useState('');
  const [encodeCaption, setEncodeCaption] = useState('');
  const [encodeLyrics, setEncodeLyrics] = useState('');
  const [encoding, setEncoding] = useState(false);
  const [encodeError, setEncodeError] = useState<string | null>(null);

  const encodingRef = useRef(encoding);
  encodingRef.current = encoding;

  const audioEncoderMissing = Boolean(
    engineCapabilities && engineCapabilities.audio_encoder_ready === false,
  );
  const isEncodeModalOpen = Boolean(encodeAudioPath);

  useEffect(() => {
    if (!isEncodeModalOpen) return;
    previousActiveRef.current = document.activeElement as HTMLElement | null;

    const getFocusable = (): HTMLElement[] => {
      const root = encodeDialogRef.current;
      if (!root) return [];
      const selector =
        'button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';
      return Array.from(root.querySelectorAll<HTMLElement>(selector)).filter(
        el => !el.matches(':disabled') && el.offsetParent !== null,
      );
    };

    const rafId = window.requestAnimationFrame(() => {
      const focusables = getFocusable();
      if (focusables.length > 0) {
        focusables[0].focus();
      } else {
        encodeDialogRef.current?.focus();
      }
    });

    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !encodingRef.current) {
        e.preventDefault();
        setEncodeAudioPath(null);
        return;
      }
      if (e.key === 'Tab') {
        const focusables = getFocusable();
        if (focusables.length === 0) {
          e.preventDefault();
          encodeDialogRef.current?.focus();
          return;
        }
        const first = focusables[0];
        const last = focusables[focusables.length - 1];
        const active = document.activeElement as HTMLElement | null;
        const inside = active ? Boolean(encodeDialogRef.current?.contains(active)) : false;
        if (e.shiftKey) {
          if (!inside || active === first) {
            e.preventDefault();
            last.focus();
          }
        } else if (!inside || active === last) {
          e.preventDefault();
          first.focus();
        }
      }
    };

    window.addEventListener('keydown', onKeyDown);
    return () => {
      window.cancelAnimationFrame(rafId);
      window.removeEventListener('keydown', onKeyDown);
      const prev = previousActiveRef.current;
      previousActiveRef.current = null;
      if (prev && prev.isConnected && typeof prev.focus === 'function') {
        prev.focus();
      }
    };
  }, [isEncodeModalOpen]);

  async function handleStartEncodeUpload() {
    const picked = await window.aceStudio.choose('audioFile');
    if (!picked) return;
    const baseName = picked.split(/[\\/]/).pop()?.replace(/\.[^.]+$/, '') || '';
    setEncodeAudioPath(picked);
    setEncodeTitle(baseName);
    setEncodeCaption('');
    setEncodeLyrics('');
    setEncodeError(null);
  }

  async function handleConfirmEncodeUpload(e: React.FormEvent) {
    e.preventDefault();
    if (!encodeAudioPath || !onEncodeUpload || encoding) return;
    setEncoding(true);
    setEncodeError(null);
    try {
      await onEncodeUpload({
        audioPath: encodeAudioPath,
        title: encodeTitle.trim() || undefined,
        caption: encodeCaption.trim() || undefined,
        lyrics: encodeLyrics.trim() || undefined,
      });
      setEncodeAudioPath(null);
    } catch (err) {
      setEncodeError(err instanceof Error ? err.message : String(err));
    } finally {
      setEncoding(false);
    }
  }

  const groups = useMemo(() => {
    const q = query.trim().toLowerCase();
    const found = groupByBatch(
      tracks,
      tr =>
        (!filter.favorites || Boolean(tr.favorite)) &&
        (filter.kind === 'all' || kindOf(tr) === filter.kind) &&
        (!q || [tr.title, tr.prompt, tr.user_direction, tr.genre_key].some(v => (v || '').toLowerCase().includes(q))),
    );
    // The takes of one run stay together, so whole runs are put in order.
    const name = (g: (typeof found)[number]) => g.items[0].track.base_title || g.items[0].track.title;
    const longest = (g: (typeof found)[number]) => Math.max(...g.items.map(i => secondsOf(i.track)));
    if (filter.order === 'oldest') found.reverse();
    if (filter.order === 'title') found.sort((a, b) => name(a).localeCompare(name(b), locale));
    if (filter.order === 'longest') found.sort((a, b) => longest(b) - longest(a));
    return found;
  }, [tracks, query, filter, locale]);

  // Only what is in the list counts: nothing out of sight is exported or deleted.
  const listed = useMemo(() => groups.flatMap(g => g.items.map(i => i.track)), [groups]);
  const chosen = listed.filter(tr => ticked.has(tr.id));
  const ids = chosen.map(tr => tr.id);
  const allTicked = listed.length > 0 && chosen.length === listed.length;

  function clear() {
    setTicked(new Set());
    setConfirming(false);
  }
  function toggle(id: string) {
    setConfirming(false);
    setTicked(prev => {
      const next = new Set(prev);
      if (!next.delete(id)) next.add(id);
      return next;
    });
  }

  return (
    <div data-testid="works-view" className="min-h-0 flex-1 overflow-y-auto px-5 py-4">
      <div className="mx-auto max-w-5xl space-y-3">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <h1 className="text-lg font-semibold tracking-tight">
            {t('takes.title')}
            <span className="ml-2 font-mono text-sm font-normal text-muted-foreground">
              {listed.length === tracks.length ? tracks.length : `${listed.length} / ${tracks.length}`}
            </span>
          </h1>
          <div className="flex flex-wrap items-center gap-2">
            {onEncodeUpload && (
              <Button
                type="button"
                variant="outline"
                size="sm"
                data-testid="btn-encode-upload"
                title={audioEncoderMissing ? t('works.encodeMissingWarning') : undefined}
                onClick={() => void handleStartEncodeUpload()}
              >
                <Upload className="h-3.5 w-3.5" />
                <span>{t('works.encodeUploadBtn')}</span>
              </Button>
            )}
            <div className="relative">
              <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-muted-foreground" />
              <input
                type="search"
                data-testid="works-search"
                aria-label={t('works.search')}
                value={query}
                onChange={e => setQuery(e.target.value)}
                placeholder={t('works.search')}
                className="h-8 w-64 max-w-full rounded-md border border-input bg-background pl-8 pr-2 text-xs outline-none focus:ring-2 focus:ring-ring"
              />
            </div>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <SegmentedTabs<WorksFilter['kind']>
            value={filter.kind}
            onValueChange={kind => onFilter({ ...filter, kind })}
            items={KINDS.map(kind => ({
              value: kind,
              label: kind === 'all' ? t('modules.all') : t(`recipe.mode.${kind}`),
              testId: `works-kind-${kind}`,
            }))}
          />
          <Button
            variant="outline"
            size="sm"
            data-testid="works-favorites"
            aria-pressed={filter.favorites}
            onClick={() => onFilter({ ...filter, favorites: !filter.favorites })}
            className="aria-pressed:border-selected-border aria-pressed:bg-selected aria-pressed:text-selected-foreground"
          >
            <Heart className={cn('h-3.5 w-3.5', filter.favorites && 'fill-current text-rose-500')} />
            <span>{t('works.favorites')}</span>
          </Button>
          {listed.length > 0 && (
            <label className="inline-flex h-8 cursor-pointer items-center gap-1.5 rounded-md border border-border bg-card px-2.5 text-xs font-medium text-muted-foreground transition-colors hover:bg-accent hover:text-foreground focus-within:ring-2 focus-within:ring-ring">
              <input
                type="checkbox"
                data-testid="works-select-all"
                className="h-3.5 w-3.5 cursor-pointer accent-foreground"
                checked={allTicked}
                ref={el => {
                  if (el) el.indeterminate = chosen.length > 0 && !allTicked;
                }}
                onChange={() => setTicked(allTicked ? new Set() : new Set(listed.map(tr => tr.id)))}
              />
              <span>
                {chosen.length > 0 ? t('works.chosen', { count: chosen.length }) : t('works.batchToggle')}
              </span>
            </label>
          )}
          <label className="ml-auto flex items-center gap-1.5 text-xs text-muted-foreground">
            <span>{t('works.order')}</span>
            <select
              data-testid="works-order"
              value={filter.order}
              onChange={e => onFilter({ ...filter, order: e.target.value as WorksFilter['order'] })}
              className="h-8 rounded-md border border-input bg-background px-2 text-xs text-foreground outline-none focus:ring-2 focus:ring-ring"
            >
              {ORDERS.map(order => (
                <option key={order} value={order}>
                  {t(`works.order.${order}`)}
                </option>
              ))}
            </select>
          </label>
        </div>

        <JobList jobs={jobs} t={t} />

        {listed.length > 0 && chosen.length > 0 && (
          <div
            data-testid="works-batch"
            className="sticky top-0 z-10 flex min-h-11 flex-wrap items-center gap-2 rounded-lg border border-border bg-raised px-3 py-1.5 text-xs"
          >
            {confirming ? (
              <div role="alertdialog" className="flex flex-1 flex-wrap items-center justify-between gap-2">
                <span className="text-destructive">{t('works.deleteAsk', { count: chosen.length })}</span>
                <span className="flex gap-1.5">
                  <Button
                    variant="destructive"
                    size="xs"
                    data-testid="btn-works-confirm-delete"
                    onClick={() => {
                      onDeleteMany(ids);
                      clear();
                    }}
                  >
                    {t('studio.delete')}
                  </Button>
                  <Button variant="outline" size="xs" autoFocus onClick={() => setConfirming(false)}>
                    {t('takes.keep')}
                  </Button>
                </span>
              </div>
            ) : (
              <>
                <span className="font-medium text-foreground">
                  {t('works.chosen', { count: chosen.length })}
                </span>
                <div className="ml-auto flex flex-wrap gap-1.5">
                  <Button variant="outline" size="xs" data-testid="btn-works-favorite" onClick={() => onFavoriteMany(ids, true)}>
                    <Heart className="h-3 w-3" />
                    <span>{t('track.favorite')}</span>
                  </Button>
                  <Button variant="outline" size="xs" data-testid="btn-works-unfavorite" onClick={() => onFavoriteMany(ids, false)}>
                    <HeartOff className="h-3 w-3" />
                    <span>{t('works.unfavorite')}</span>
                  </Button>
                  <Button variant="outline" size="xs" data-testid="btn-works-export" disabled={exporting} onClick={() => onExportMany(ids)}>
                    <Download className="h-3 w-3" />
                    <span>{t('works.export')}</span>
                  </Button>
                  <Button
                    variant="outline"
                    size="xs"
                    data-testid="btn-works-delete"
                    onClick={() => setConfirming(true)}
                    className="text-destructive"
                  >
                    <Trash2 className="h-3 w-3" />
                    <span>{t('studio.delete')}</span>
                  </Button>
                </div>
              </>
            )}
          </div>
        )}

        {groups.length === 0 && (
          <div data-testid="works-empty" className="rounded-xl border border-dashed border-border px-4 py-12 text-center">
            <p className="text-sm font-semibold">{t(tracks.length ? 'takes.noMatch' : 'takes.emptyTitle')}</p>
            {!tracks.length && <p className="mt-1 text-xs text-muted-foreground">{t('takes.emptyDesc')}</p>}
          </div>
        )}
        <div
          data-testid="works-list"
          data-selection-active={chosen.length > 0 ? 'true' : 'false'}
          className={cn(
            'space-y-2.5',
            '[&_[data-testid^="select-track-"]]:transition-opacity',
            chosen.length === 0
              ? '[&_[data-testid^="select-track-"]]:opacity-0 [&_[data-testid^="track-card-"]:hover_[data-testid^="select-track-"]]:opacity-100 [&_[data-testid^="track-card-"]:focus-within_[data-testid^="select-track-"]]:opacity-100 [&_[data-testid^="select-track-"]:focus]:opacity-100'
              : '[&_[data-testid^="select-track-"]]:opacity-100',
          )}
        >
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
              hissyReady={hissyReady ?? Boolean(engineCapabilities?.hissyfilter_ready)}
              allTracks={tracks}
              locale={locale}
              t={t}
              actions={actions}
              selection={{ ids: ticked, toggle }}
            />
          ))}
        </div>
        {groups.length > shown && (
          <Button variant="ghost" size="sm" className="w-full" onClick={() => setShown(n => n + PAGE)}>
            {t('takes.showMore', { count: groups.length - shown })}
          </Button>
        )}
      </div>

      {/* External Audio Upload & Encode Modal */}
      {encodeAudioPath && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center p-4"
          role="dialog"
          aria-modal="true"
          aria-labelledby="encode-upload-title"
          data-testid="encode-upload-dialog"
        >
          <div
            className="fixed inset-0 bg-black/55 backdrop-blur-[1px]"
            onClick={() => {
              if (!encoding) setEncodeAudioPath(null);
            }}
            aria-hidden="true"
          />
          <form
            ref={encodeDialogRef}
            tabIndex={-1}
            onSubmit={e => void handleConfirmEncodeUpload(e)}
            className="daw-rack-panel daw-stage-enter relative z-10 w-full max-w-md overflow-hidden rounded-xl border border-border bg-card text-card-foreground shadow-2xl outline-none"
          >
            <div className="flex items-start justify-between gap-3 border-b border-border px-5 py-4">
              <div className="flex min-w-0 items-start gap-2.5">
                <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-border bg-secondary text-foreground">
                  <FileAudio className="h-4 w-4" />
                </div>
                <div className="min-w-0">
                  <h2 id="encode-upload-title" className="text-sm font-semibold text-foreground">
                    {t('works.encodeDialogTitle')}
                  </h2>
                  <p className="mt-0.5 text-xs text-muted-foreground">
                    {t('works.encodeDialogSubtitle')}
                  </p>
                </div>
              </div>
              <button
                type="button"
                disabled={encoding}
                aria-label={t('retake.cancelBtn')}
                onClick={() => {
                  if (!encoding) setEncodeAudioPath(null);
                }}
                className="inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-md text-muted-foreground hover:bg-accent hover:text-foreground cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="space-y-3.5 p-5 text-xs">
              {audioEncoderMissing && (
                <div
                  role="status"
                  data-testid="encode-upload-capability-warning"
                  className="flex items-start gap-2 rounded-lg border border-warning/35 bg-warning/10 px-3 py-2 text-xs text-warning-foreground"
                >
                  <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                  <span>{t('works.encodeMissingWarning')}</span>
                </div>
              )}

              <div className="rounded-lg border border-border/80 bg-muted/40 px-3 py-2">
                <div className="text-[11px] text-muted-foreground">{t('works.encodeFileLabel')}</div>
                <div className="mt-0.5 truncate font-mono text-xs text-foreground" title={encodeAudioPath}>
                  {encodeAudioPath}
                </div>
              </div>

              <div className="space-y-1">
                <label htmlFor="encode-title-input" className="block font-medium text-foreground">
                  {t('pro.title')}
                </label>
                <input
                  id="encode-title-input"
                  type="text"
                  data-testid="input-encode-title"
                  value={encodeTitle}
                  disabled={encoding}
                  onChange={e => setEncodeTitle(e.target.value)}
                  placeholder={t('works.encodeTitlePlaceholder')}
                  className="h-8 w-full rounded-md border border-input bg-background px-2.5 text-xs text-foreground outline-none focus:ring-2 focus:ring-ring"
                />
              </div>

              <QuietDisclosure
                compact
                title={t('works.optionalMetadata')}
                note={
                  encodeCaption.trim() || encodeLyrics.trim()
                    ? t('setting.filled')
                    : undefined
                }
                defaultOpen={false}
                testId="works-encode-optional-disclosure"
              >
                <div className="space-y-3">
                  <div className="space-y-1">
                    <label htmlFor="encode-caption-input" className="block font-medium text-foreground">
                      {t('works.encodeCaptionLabel')}
                    </label>
                    <textarea
                      id="encode-caption-input"
                      data-testid="input-encode-caption"
                      rows={2}
                      value={encodeCaption}
                      disabled={encoding}
                      onChange={e => setEncodeCaption(e.target.value)}
                      placeholder={t('works.encodeCaptionPlaceholder')}
                      className="w-full resize-y rounded-md border border-input bg-background p-2 text-xs text-foreground outline-none focus:ring-2 focus:ring-ring"
                    />
                  </div>

                  <div className="space-y-1">
                    <label htmlFor="encode-lyrics-input" className="block font-medium text-foreground">
                      {t('works.encodeLyricsLabel')}
                    </label>
                    <textarea
                      id="encode-lyrics-input"
                      data-testid="input-encode-lyrics"
                      rows={2}
                      value={encodeLyrics}
                      disabled={encoding}
                      onChange={e => setEncodeLyrics(e.target.value)}
                      placeholder={t('works.encodeLyricsPlaceholder')}
                      className="w-full resize-y rounded-md border border-input bg-background p-2 text-xs text-foreground outline-none focus:ring-2 focus:ring-ring"
                    />
                  </div>
                </div>
              </QuietDisclosure>

              {encodeError && (
                <div
                  role="alert"
                  data-testid="encode-upload-error"
                  className="flex items-start gap-2 rounded-lg border border-destructive/35 bg-destructive/10 px-3 py-2 text-xs text-destructive"
                >
                  <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                  <span>{encodeError}</span>
                </div>
              )}
            </div>

            <div className="flex items-center justify-end gap-2 border-t border-border bg-muted/25 px-5 py-3.5">
              <Button
                type="button"
                variant="outline"
                size="sm"
                disabled={encoding}
                onClick={() => setEncodeAudioPath(null)}
              >
                {t('retake.cancelBtn')}
              </Button>
              <Button
                type="submit"
                variant="action"
                size="sm"
                data-testid="btn-confirm-encode-upload"
                disabled={encoding}
              >
                {encoding ? (
                  <>
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    <span>{t('works.encodingBtn')}</span>
                  </>
                ) : (
                  <>
                    <Upload className="h-3.5 w-3.5" />
                    <span>{t('works.encodeConfirmBtn')}</span>
                  </>
                )}
              </Button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
