import React, { useMemo, useState } from 'react';
import {
  Activity,
  ArrowLeftRight,
  AudioLines,
  Check,
  ChevronDown,
  Cloud,
  CloudDownload,
  Copy,
  Globe,
  Loader2,
  Pause,
  Play,
  RefreshCw,
  Repeat,
  Sparkles,
} from 'lucide-react';
import {
  Badge,
  Button,
  Card,
  InfoPopover,
  QuietDisclosure,
  SegmentedTabs,
  cn,
} from './components/ui';
import { pickLocalized } from './i18n';
import { QaScoreBadge, TrackTimelineView } from './player/TrackTimelineView';
import type { AppState, LibraryEntry, Locale, PlayableItem } from './types';

function formatDuration(sec?: number | null): string | null {
  if (sec == null || !Number.isFinite(sec) || sec <= 0) return null;
  const rounded = Math.round(sec);
  const m = Math.floor(rounded / 60);
  const s = rounded % 60;
  return `${m}:${String(s).padStart(2, '0')}`;
}

interface LibraryViewProps {
  state: AppState;
  locale: Locale;
  t: (key: string, values?: Record<string, string | number>) => string;
  currentPlayable: PlayableItem | null;
  playing: boolean;
  currentTime?: number;
  playerDuration?: number;
  loop?: boolean;
  onToggleLoop?: () => void;
  onPlayEntry: (entry: LibraryEntry, seekSeconds?: number) => void;
  onUseTemplate: (entry: LibraryEntry) => void;
  onUseAsStyleRef?: (entry: LibraryEntry) => void;
  onRefreshLibrary: () => void;
  onCopyNotice: (msg: string) => void;
}

export function LibraryView({
  state,
  locale,
  t,
  currentPlayable,
  playing,
  currentTime = 0,
  playerDuration = 0,
  loop = false,
  onToggleLoop,
  onPlayEntry,
  onUseTemplate,
  onUseAsStyleRef,
  onRefreshLibrary,
  onCopyNotice,
}: LibraryViewProps) {
  const [viewMode, setViewMode] = useState<'compare' | 'v72' | 'sfx' | 'all'>('compare');
  const [selectedGenre, setSelectedGenre] = useState<string>('all');
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [expandedTimelines, setExpandedTimelines] = useState<Record<string, boolean>>({});

  const entries = state.library.entries;

  const genres = useMemo(() => {
    const map = new Map<
      string,
      { key: string; index: number; label: string; accent: string; count: number }
    >();
    for (const e of entries) {
      const existing = map.get(e.genre_key);
      if (existing) {
        existing.count += 1;
      } else {
        map.set(e.genre_key, {
          key: e.genre_key,
          index: e.genre_index,
          label: pickLocalized(e.genre, locale),
          accent: e.accent,
          count: 1,
        });
      }
    }
    return Array.from(map.values()).sort((a, b) => a.index - b.index);
  }, [entries, locale]);

  const visibleGenres = useMemo(
    () =>
      viewMode === 'compare'
        ? genres.filter(g => g.key !== 'sfx-cinema-film' && g.key !== 'sfx-game-film')
        : genres,
    [genres, viewMode],
  );

  const featuredGenres = useMemo(() => visibleGenres.slice(0, 5), [visibleGenres]);

  const effectiveSelectedGenre = useMemo(
    () =>
      selectedGenre === 'all' || visibleGenres.some(g => g.key === selectedGenre)
        ? selectedGenre
        : 'all',
    [selectedGenre, visibleGenres],
  );

  // 8-genre paired showcases (generic vs ambient)
  const showcasePairs = useMemo(() => {
    const byGenre = new Map<
      string,
      {
        genre_key: string;
        genre_index: number;
        genre_label: string;
        genre_sub: string;
        accent: string;
        generic?: LibraryEntry;
        ambient?: LibraryEntry;
      }
    >();
    for (const e of entries) {
      if (e.kind !== 'showcase') continue;
      if (e.variant !== 'generic' && e.variant !== 'ambient') continue;
      if (effectiveSelectedGenre !== 'all' && e.genre_key !== effectiveSelectedGenre) continue;
      let grp = byGenre.get(e.genre_key);
      if (!grp) {
        grp = {
          genre_key: e.genre_key,
          genre_index: e.genre_index,
          genre_label: pickLocalized(e.genre, locale),
          genre_sub: locale === 'zh-CN' ? e.genre.en : e.genre['zh-CN'],
          accent: e.accent,
        };
        byGenre.set(e.genre_key, grp);
      }
      if (e.variant === 'generic') grp.generic = e;
      if (e.variant === 'ambient') grp.ambient = e;
    }
    return Array.from(byGenre.values()).sort((a, b) => a.genre_index - b.genre_index);
  }, [entries, locale, effectiveSelectedGenre]);

  const extraTemplates = useMemo(
    () =>
      entries.filter(
        e =>
          (e.kind === 'template' || (e.kind === 'showcase' && e.variant === 'vocal')) &&
          e.genre_key !== 'sfx-cinema-film' &&
          e.genre_key !== 'sfx-game-film' &&
          (effectiveSelectedGenre === 'all' || e.genre_key === effectiveSelectedGenre)
      ),
    [entries, effectiveSelectedGenre]
  );

  const v72Entries = useMemo(
    () =>
      entries.filter(
        e =>
          Boolean(
            e.form_method ||
              e.loop_mode ||
              e.default_loop ||
              e.score_abc ||
              (e.stage_markers && e.stage_markers.length > 0) ||
              e.qa ||
              e.tags?.some(tag => /v7\.?2|loop|form|transfer/i.test(tag)),
          ),
      ),
    [entries],
  );

  const sfxEntries = useMemo(
    () =>
      entries.filter(
        e =>
          e.genre_key === 'sfx-cinema-film' ||
          e.genre_key === 'sfx-game-film' ||
          e.variant === 'sfx'
      ),
    [entries]
  );

  const filteredAll = useMemo(
    () => entries.filter(e => selectedGenre === 'all' || e.genre_key === selectedGenre),
    [entries, selectedGenre]
  );

  function copyPrompt(entry: LibraryEntry) {
    navigator.clipboard?.writeText(entry.prompt).then(() => {
      setCopiedId(entry.id);
      onCopyNotice(t('library.copiedPrompt'));
      setTimeout(() => setCopiedId(cur => (cur === entry.id ? null : cur)), 1500);
    });
  }

  function renderEntryCard(entry: LibraryEntry, partner?: LibraryEntry) {
    const playId = `lib:${entry.id}`;
    const isSelected = currentPlayable?.id === playId;
    const isThisPlaying = isSelected && playing;
    const badgeLabel =
      entry.variant === 'generic'
        ? t('library.badgeGeneric')
        : entry.variant === 'ambient'
          ? t('library.badgeAmbient')
          : entry.variant === 'vocal'
            ? t('library.badgeVocal')
            : entry.variant === 'sfx'
              ? 'SFX'
              : t('library.badgeCustom');

    const dur = entry.duration_seconds ?? entry.duration;
    const durFormatted = formatDuration(dur);
    const metaLine = [
      entry.bpm ? `${Math.round(entry.bpm)} BPM` : null,
      entry.keyscale || null,
      durFormatted,
    ]
      .filter(Boolean)
      .join(' · ');
    const rtfValue =
      entry.elapsed_seconds && dur
        ? (dur / entry.elapsed_seconds).toFixed(2)
        : null;
    const genTimeTooltip =
      entry.elapsed_seconds != null
        ? rtfValue
          ? t('library.genTimeTooltip', { sec: entry.elapsed_seconds, rtf: rtfValue })
          : `${t('library.genTime')} ${entry.elapsed_seconds}s`
        : undefined;
    const hasTimelineData = Boolean(
      entry.score_abc ||
        (entry.stage_markers && entry.stage_markers.length > 0) ||
        entry.qa,
    );
    const timelineExpanded = Boolean(expandedTimelines[entry.id]);

    return (
      <Card
        key={entry.id}
        data-testid={`library-card-${entry.id}`}
        className={cn(
          'group flex flex-col gap-2.5 p-3.5 transition-all',
          isSelected
            ? 'border-primary bg-accent/40 ring-1 ring-primary/15'
            : 'hover:border-foreground/25 hover:shadow-sm'
        )}
      >
        <div className="flex items-center justify-between gap-2">
          <div className="flex min-w-0 flex-wrap items-center gap-1.5">
            <span className="truncate text-[11px] font-medium text-muted-foreground">
              {badgeLabel}
            </span>
            {entry.qa && <QaScoreBadge qa={entry.qa} />}
            {(entry.loop_mode || entry.default_loop) && (
              <Badge variant="secondary" className="font-mono text-[10px]">
                <Repeat className="h-3 w-3" />
                <span>{t('library.badgeLoop')}</span>
              </Badge>
            )}
            {entry.audio && !entry.audio_ready && (
              <span
                className="inline-flex h-5 w-5 items-center justify-center rounded text-muted-foreground"
                title={t('library.cloudDownload')}
                aria-label={t('library.cloudDownload')}
              >
                <CloudDownload className="h-3.5 w-3.5" />
              </span>
            )}
          </div>

          <div className="flex shrink-0 items-center gap-1">
            {partner && partner.audio && (
              <Button
                variant="outline"
                size="xs"
                data-testid={`btn-swap-${entry.id}`}
                onClick={() => onPlayEntry(partner, isSelected ? -1 : 0)}
                className="h-6 px-2 text-[11px]"
              >
                <ArrowLeftRight className="h-3 w-3" />
                <span>A/B</span>
              </Button>
            )}
          </div>
        </div>

        {/* Title, single-line metadata & audio play row */}
        <div className="flex items-center gap-3">
          {entry.audio ? (
            <button
              type="button"
              data-testid={`btn-play-lib-${entry.id}`}
              onClick={() => onPlayEntry(entry)}
              aria-label={`${t(isThisPlaying ? 'takes.pause' : 'takes.play')} ${pickLocalized(entry.title, locale)}`}
              className={cn(
                'flex h-10 w-10 shrink-0 items-center justify-center rounded-lg transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
                isThisPlaying
                  ? 'bg-action text-action-foreground'
                  : 'bg-secondary text-secondary-foreground hover:bg-action hover:text-action-foreground',
              )}
            >
              {isThisPlaying ? <Pause className="h-4 w-4" /> : <Play className="ml-0.5 h-4 w-4" />}
            </button>
          ) : (
            <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-secondary text-secondary-foreground">
              <Sparkles className="h-4 w-4" />
            </div>
          )}

          <div className="min-w-0 flex-1">
            <h3 className="truncate text-sm font-semibold tracking-tight text-foreground">
              {pickLocalized(entry.title, locale)}
            </h3>
            {metaLine && (
              <div
                className="mt-0.5 truncate font-mono text-[11px] tabular-nums text-muted-foreground"
                title={genTimeTooltip}
              >
                {metaLine}
              </div>
            )}
          </div>
        </div>

        {/* 2-line clamped prompt preview */}
        <p className="line-clamp-2 text-xs leading-relaxed text-foreground/85">
          {entry.prompt}
        </p>

        {/* Unified Prompt & Model Auto-Plan disclosure */}
        <QuietDisclosure
          compact
          title={t('library.promptAndPlan')}
          testId={`disclosure-lib-prompt-${entry.id}`}
          actions={
            <Button
              type="button"
              variant="ghost"
              size="xs"
              onClick={() => copyPrompt(entry)}
              className="h-6 px-1.5 text-[11px] text-muted-foreground hover:text-foreground"
              title={t('library.copyPrompt')}
            >
              {copiedId === entry.id ? (
                <Check className="h-3 w-3 text-foreground" />
              ) : (
                <Copy className="h-3 w-3" />
              )}
              <span>{t('library.copyPrompt')}</span>
            </Button>
          }
        >
          <div className="space-y-2 text-[11.5px] leading-relaxed">
            <p className="select-text text-foreground/90">{entry.prompt}</p>
            {entry.plan?.caption && (
              <div className="border-t border-border/60 pt-2">
                <div className="mb-1 text-[10.5px] font-medium text-muted-foreground">
                  {t('library.modelPlan')}
                </div>
                <p className="select-text text-muted-foreground">{entry.plan.caption}</p>
              </div>
            )}
          </div>
        </QuietDisclosure>

        {/* Expandable Timeline & QA Details */}
        {hasTimelineData && (
          <div className="space-y-2">
            <Button
              type="button"
              variant="outline"
              size="xs"
              data-testid={`btn-lib-timeline-${entry.id}`}
              aria-expanded={timelineExpanded}
              onClick={() =>
                setExpandedTimelines(prev => ({ ...prev, [entry.id]: !prev[entry.id] }))
              }
              className="w-full justify-between"
            >
              <span className="inline-flex items-center gap-1.5">
                <Activity className="h-3.5 w-3.5 text-muted-foreground" />
                <span>{t('library.timelineQaBtn')}</span>
              </span>
              <ChevronDown
                className={cn(
                  'h-3.5 w-3.5 text-muted-foreground transition-transform',
                  !timelineExpanded && '-rotate-90',
                )}
              />
            </Button>
            {timelineExpanded && (
              <TrackTimelineView
                title={pickLocalized(entry.title, locale)}
                audioPath={entry.audio_local_path}
                duration={isSelected && playerDuration > 0 ? playerDuration : dur || 30}
                currentTime={isSelected ? currentTime : 0}
                isCurrent={isSelected}
                playing={isThisPlaying}
                loop={loop}
                onTogglePlay={() => onPlayEntry(entry)}
                onSeek={sec => onPlayEntry(entry, sec)}
                onToggleLoop={onToggleLoop}
                onSwapAB={
                  partner && partner.audio
                    ? () => onPlayEntry(partner, isSelected ? -1 : 0)
                    : undefined
                }
                scoreAbc={entry.score_abc}
                stageMarkers={entry.stage_markers}
                qa={entry.qa}
                transferStats={entry.transfer_stats}
                locale={locale}
                t={t}
              />
            )}
          </div>
        )}

        {/* Primary Apply Template + Style Ref buttons */}
        <div className="mt-auto flex items-center gap-2 pt-0.5">
          <Button
            variant="default"
            size="sm"
            data-testid={`btn-use-template-${entry.id}`}
            onClick={() => onUseTemplate(entry)}
            className="flex-1"
          >
            <Sparkles className="h-3.5 w-3.5" />
            <span>{t('library.useTemplate')}</span>
          </Button>
          {onUseAsStyleRef &&
            entry.audio_local_path &&
            entry.variant !== 'sfx' &&
            entry.genre_key !== 'sfx-cinema-film' &&
            entry.genre_key !== 'sfx-game-film' && (
              <Button
                variant="outline"
                size="sm"
                data-testid={`btn-library-style-ref-${entry.id}`}
                onClick={() => onUseAsStyleRef(entry)}
                title={t('reverse.useAsStyleRef')}
                className="shrink-0"
              >
                <AudioLines className="h-3.5 w-3.5" />
                <span>{t('reverse.useAsStyleRef')}</span>
              </Button>
            )}
        </div>
      </Card>
    );
  }

  return (
    <div
      data-testid="library-view"
      className="mx-auto w-full max-w-[1440px] flex-1 overflow-y-auto px-5 py-4"
    >
      {/* Slim single-row page header */}
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex min-w-0 flex-wrap items-center gap-2">
          <h1 className="text-lg font-semibold tracking-tight text-foreground">
            {t('library.title')}
          </h1>
          <span className="font-mono text-xs text-muted-foreground">
            {t('library.countLabel', {
              total: entries.length,
              audio: entries.filter(e => Boolean(e.audio)).length,
            })}
          </span>
          <InfoPopover
            label={t('info.helpLabel')}
            align="left"
            testId="library-header-info"
          >
            <div className="space-y-1.5">
              <p>{t('library.subtitle')}</p>
              <p className="flex items-center gap-1.5 font-mono text-[10px] text-muted-foreground">
                {state.library.status === 'refreshing' ? (
                  <Loader2 className="h-3 w-3 animate-spin" />
                ) : state.library.status === 'ready' ? (
                  <Globe className="h-3 w-3" />
                ) : (
                  <Cloud className="h-3 w-3" />
                )}
                <span>
                  {state.library.status === 'refreshing'
                    ? t('library.sourceRefreshing')
                    : state.library.status === 'ready'
                      ? `${t('library.sourceOnline')} · ${state.library.origin.replace(/^https?:\/\//, '')}`
                      : t('library.sourceOffline')}
                </span>
              </p>
            </div>
          </InfoPopover>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <SegmentedTabs
            value={viewMode}
            onValueChange={setViewMode}
            items={[
              {
                value: 'compare',
                label: t('library.viewCompare'),
                testId: 'btn-view-compare',
              },
              {
                value: 'v72',
                label: t('library.viewV72'),
                testId: 'btn-view-v72',
                badge:
                  v72Entries.length > 0 ? (
                    <Badge variant="secondary" className="px-1.5 py-0 font-mono text-[11px]">
                      {v72Entries.length}
                    </Badge>
                  ) : undefined,
              },
              {
                value: 'sfx',
                label: t('library.viewSfx'),
                testId: 'btn-view-sfx',
                badge: (
                  <Badge variant="secondary" className="px-1.5 py-0 font-mono text-[11px]">
                    {sfxEntries.length}
                  </Badge>
                ),
              },
              {
                value: 'all',
                label: t('library.viewAll'),
                testId: 'btn-view-all',
              },
            ]}
          />
          <Button
            variant="outline"
            size="sm"
            data-testid="btn-refresh-library"
            onClick={onRefreshLibrary}
          >
            <RefreshCw
              className={cn(
                'h-3.5 w-3.5',
                state.library.status === 'refreshing' && 'animate-spin'
              )}
            />
            <span>{t('library.refresh')}</span>
          </Button>
        </div>
      </div>

      {/* Contextual single-row genre filter (hidden for v72 & sfx where genre filter has no effect) */}
      {(viewMode === 'compare' || viewMode === 'all') && (
        <div
          data-testid="library-genre-filter"
          className="mb-4 flex flex-wrap items-center gap-2"
        >
          <select
            data-testid="select-library-genre"
            aria-label={t('library.allGenres')}
            value={effectiveSelectedGenre}
            onChange={e => setSelectedGenre(e.target.value)}
            className="h-8 rounded-md border border-input bg-background px-2.5 text-xs text-foreground outline-none focus:ring-2 focus:ring-ring"
          >
            <option value="all">
              {t('library.allGenres')} ({visibleGenres.reduce((sum, g) => sum + g.count, 0)})
            </option>
            {visibleGenres.map(g => (
              <option key={g.key} value={g.key}>
                {g.label} ({g.count})
              </option>
            ))}
          </select>

          <div className="flex flex-wrap items-center gap-1.5">
            {featuredGenres.map(g => {
              const active = effectiveSelectedGenre === g.key;
              return (
                <button
                  key={g.key}
                  type="button"
                  data-testid={`filter-genre-${g.key}`}
                  aria-pressed={active}
                  onClick={() => setSelectedGenre(active ? 'all' : g.key)}
                  className={cn(
                    'rounded-md border px-2.5 py-1 text-xs font-medium transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
                    active
                      ? 'border-selected-border bg-selected text-selected-foreground'
                      : 'border-border bg-card text-muted-foreground hover:bg-accent hover:text-foreground',
                  )}
                >
                  {g.label}
                </button>
              );
            })}
            {effectiveSelectedGenre !== 'all' && !featuredGenres.some(g => g.key === effectiveSelectedGenre) && (
              <button
                type="button"
                onClick={() => setSelectedGenre('all')}
                className="rounded-md border border-selected-border bg-selected px-2.5 py-1 text-xs font-medium text-selected-foreground transition-colors cursor-pointer hover:opacity-90"
              >
                {visibleGenres.find(g => g.key === effectiveSelectedGenre)?.label} ×
              </button>
            )}
          </div>
        </div>
      )}

      {/* Content */}
      {viewMode === 'compare' ? (
        <div className="space-y-5">
          {showcasePairs.map(pair => (
            <Card
              key={pair.genre_key}
              className="relative overflow-hidden bg-muted/30 p-3.5"
            >
              <div
                className="absolute inset-y-0 left-0 w-1"
                style={{ backgroundColor: pair.accent }}
              />
              <div className="mb-3 flex items-baseline gap-2 pl-2">
                <span className="rounded-md bg-secondary px-1.5 py-0.5 font-mono text-[11px] font-semibold text-secondary-foreground">
                  #{String(pair.genre_index).padStart(2, '0')}
                </span>
                <h2 className="text-sm font-semibold tracking-tight text-foreground">
                  {pair.genre_label}
                </h2>
                <span className="text-xs text-muted-foreground">{pair.genre_sub}</span>
              </div>
              <div className="grid grid-cols-1 gap-3.5 lg:grid-cols-2">
                {pair.generic && renderEntryCard(pair.generic, pair.ambient)}
                {pair.ambient && renderEntryCard(pair.ambient, pair.generic)}
              </div>
            </Card>
          ))}

          {extraTemplates.length > 0 && (
            <section className="pt-2">
              <h2 className="mb-3 text-base font-semibold tracking-tight text-foreground">
                {locale === 'zh-CN'
                  ? '更多精选提示词模板（含人声歌词示例）'
                  : 'More Curated Prompt Templates (Including Vocals)'}
              </h2>
              <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
                {extraTemplates.map(e => renderEntryCard(e))}
              </div>
            </section>
          )}
        </div>
      ) : viewMode === 'v72' ? (
        <div
          className="grid grid-cols-1 gap-4 md:grid-cols-2"
          data-testid="library-v72-grid"
        >
          {v72Entries.map(e => renderEntryCard(e))}
        </div>
      ) : viewMode === 'sfx' ? (
        <div
          className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3"
          data-testid="library-sfx-grid"
        >
          {sfxEntries.map(e => renderEntryCard(e))}
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
          {filteredAll.map(e => renderEntryCard(e))}
        </div>
      )}
    </div>
  );
}
