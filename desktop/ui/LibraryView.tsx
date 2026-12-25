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
  HardDrive,
  Loader2,
  Pause,
  Play,
  RefreshCw,
  Repeat,
  Sparkles,
} from 'lucide-react';
import { Badge, Button, Card, SegmentedTabs, cn } from './components/ui';
import { pickLocalized } from './i18n';
import { QaScoreBadge, TrackTimelineView } from './player/TrackTimelineView';
import type { AppState, LibraryEntry, Locale, PlayableItem } from './types';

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
    const map = new Map<string, { key: string; index: number; label: string; accent: string }>();
    for (const e of entries) {
      if (!map.has(e.genre_key)) {
        map.set(e.genre_key, {
          key: e.genre_key,
          index: e.genre_index,
          label: pickLocalized(e.genre, locale),
          accent: e.accent,
        });
      }
    }
    return Array.from(map.values()).sort((a, b) => a.index - b.index);
  }, [entries, locale]);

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
      if (selectedGenre !== 'all' && e.genre_key !== selectedGenre) continue;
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
  }, [entries, locale, selectedGenre]);

  const extraTemplates = useMemo(
    () =>
      entries.filter(
        e =>
          (e.kind === 'template' || (e.kind === 'showcase' && e.variant === 'vocal')) &&
          e.genre_key !== 'sfx-cinema-film' &&
          e.genre_key !== 'sfx-game-film' &&
          (selectedGenre === 'all' || e.genre_key === selectedGenre)
      ),
    [entries, selectedGenre]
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

    const badgeAccentClass =
      entry.variant === 'generic'
        ? 'border-sky-500/30 bg-sky-500/10 text-sky-700 dark:text-sky-400'
        : entry.variant === 'ambient'
          ? 'border-violet-500/30 bg-violet-500/10 text-violet-700 dark:text-violet-400'
          : entry.variant === 'sfx'
            ? 'border-amber-500/30 bg-amber-500/10 text-amber-700 dark:text-amber-400'
            : entry.variant === 'vocal'
              ? 'border-rose-500/30 bg-rose-500/10 text-rose-700 dark:text-rose-400'
              : 'border-emerald-500/30 bg-emerald-500/10 text-emerald-700 dark:text-emerald-400';

    const dur = entry.duration_seconds ?? entry.duration;
    const rtf =
      entry.elapsed_seconds && dur
        ? `${(dur / entry.elapsed_seconds).toFixed(2)}x`
        : null;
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
          'group flex flex-col gap-3 p-4 transition-all',
          isSelected
            ? 'border-primary bg-accent/40 ring-1 ring-primary/15'
            : 'hover:border-foreground/25 hover:shadow-sm'
        )}
      >
        <div className="flex items-start justify-between gap-2">
          <div className="flex flex-wrap items-center gap-1.5">
            <Badge variant="outline" className={cn('font-semibold', badgeAccentClass)}>
              {badgeLabel}
            </Badge>
            {entry.qa && <QaScoreBadge qa={entry.qa} />}
            {(entry.loop_mode || entry.default_loop) && (
              <Badge variant="secondary" className="font-mono text-[10px]">
                <Repeat className="h-3 w-3" />
                <span>{t('library.badgeLoop')}</span>
              </Badge>
            )}
            {entry.audio && (
              <Badge variant={entry.audio_ready ? 'success' : 'secondary'}>
                {entry.audio_ready ? (
                  <HardDrive className="h-3 w-3" />
                ) : (
                  <CloudDownload className="h-3 w-3" />
                )}
                <span>
                  {entry.audio_ready
                    ? t('library.badgeAudioReady')
                    : t('library.badgeDownloadAudio')}
                </span>
              </Badge>
            )}
          </div>

          <div className="flex shrink-0 items-center gap-1">
            {partner && partner.audio && (
              <Button
                variant="outline"
                size="xs"
                data-testid={`btn-swap-${entry.id}`}
                onClick={() => onPlayEntry(partner, isSelected ? -1 : 0)}
                className="h-7 px-2 text-[11px]"
              >
                <ArrowLeftRight className="h-3 w-3" />
                <span>A/B</span>
              </Button>
            )}
            <Button
              variant="outline"
              size="icon"
              onClick={() => copyPrompt(entry)}
              className="h-7 w-7 text-muted-foreground hover:text-foreground"
              title={t('library.copyPrompt')}
            >
              {copiedId === entry.id ? (
                <Check className="h-3.5 w-3.5 text-foreground" />
              ) : (
                <Copy className="h-3.5 w-3.5" />
              )}
            </Button>
          </div>
        </div>

        {/* Title & Audio play row */}
        <div className="flex items-center gap-3">
          {entry.audio ? (
            <button
              type="button"
              data-testid={`btn-play-lib-${entry.id}`}
              onClick={() => onPlayEntry(entry)}
              className="flex h-11 w-11 shrink-0 items-center justify-center rounded-lg text-white shadow-xs transition-all hover:brightness-110 active:scale-[0.98] cursor-pointer"
              style={{ backgroundColor: entry.accent }}
            >
              {isThisPlaying ? <Pause className="h-4 w-4" /> : <Play className="ml-0.5 h-4 w-4" />}
            </button>
          ) : (
            <div
              className="flex h-11 w-11 shrink-0 items-center justify-center rounded-lg text-white/95 shadow-xs"
              style={{ backgroundColor: entry.accent }}
            >
              <Sparkles className="h-4 w-4" />
            </div>
          )}

          <div className="min-w-0 flex-1">
            <h3 className="truncate text-sm font-semibold tracking-tight text-foreground">
              {pickLocalized(entry.title, locale)}
            </h3>
            <p className="mt-0.5 line-clamp-2 text-xs text-muted-foreground">
              {pickLocalized(entry.summary, locale)}
            </p>
          </div>
        </div>

        {/* Prompt preview */}
        <div className="rounded-lg border border-border bg-muted/45 p-2.5 text-xs leading-relaxed text-foreground/90">
          {entry.prompt}
        </div>

        {/* Metadata chips */}
        <div className="flex flex-wrap items-center gap-1.5">
          {entry.bpm && (
            <Badge variant="secondary" className="font-mono text-[11px]">
              {entry.bpm} BPM
            </Badge>
          )}
          {entry.keyscale && (
            <Badge variant="secondary" className="font-mono text-[11px]">
              {entry.keyscale}
            </Badge>
          )}
          <Badge variant="secondary" className="font-mono text-[11px]">
            {dur}s
          </Badge>
          {entry.elapsed_seconds != null && (
            <Badge variant="success" className="font-mono text-[11px]">
              {t('library.genTime')} {entry.elapsed_seconds}s {rtf ? `(${rtf})` : ''}
            </Badge>
          )}
        </div>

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

        {/* Collapsible AI Plan */}
        {entry.plan?.caption && (
          <details className="rounded-lg border border-border bg-muted/30 px-2.5 py-1.5 text-[11.5px] text-muted-foreground">
            <summary className="cursor-pointer select-none font-medium text-muted-foreground transition-colors hover:text-foreground">
              {t('library.modelPlan')}
            </summary>
            <p className="mt-1.5 leading-relaxed text-foreground/90">{entry.plan.caption}</p>
          </details>
        )}

        {/* Primary Apply Template + Style Ref buttons */}
        <div className="mt-auto flex items-center gap-2">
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
      className="mx-auto w-full max-w-[1440px] flex-1 overflow-y-auto p-5"
    >
      {/* Hero header */}
      <Card className="mb-5 flex flex-wrap items-end justify-between gap-4 p-5">
        <div className="max-w-2xl">
          <div className="mb-2 flex flex-wrap items-center gap-2">
            <Badge variant="outline">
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
            </Badge>
            <span className="font-mono text-[11px] text-muted-foreground">
              {t('library.countLabel', {
                total: entries.length,
                audio: entries.filter(e => Boolean(e.audio)).length,
              })}
            </span>
          </div>
          <h1 className="text-xl font-semibold tracking-tight text-foreground">
            {t('library.title')}
          </h1>
          <p className="mt-1 text-xs leading-relaxed text-muted-foreground">
            {t('library.subtitle')}
          </p>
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
      </Card>

      {/* Genre filter bar */}
      <div className="mb-5 flex flex-wrap gap-1.5">
        <button
          type="button"
          onClick={() => setSelectedGenre('all')}
          className={cn(
            'rounded-md border px-3 py-1 text-xs font-medium transition-colors cursor-pointer',
            selectedGenre === 'all'
              ? 'border-selected-border bg-selected font-medium text-selected-foreground'
              : 'border-border bg-card text-muted-foreground hover:bg-accent hover:text-foreground'
          )}
        >
          {t('library.genreAll')} ({entries.length})
        </button>
        {genres.map(g => {
          const active = selectedGenre === g.key;
          return (
            <button
              key={g.key}
              type="button"
              data-testid={`filter-genre-${g.key}`}
              onClick={() => setSelectedGenre(g.key)}
              className={cn(
                'inline-flex items-center gap-1.5 rounded-md border px-3 py-1 text-xs font-medium transition-colors cursor-pointer',
                active
                  ? 'border-selected-border bg-selected font-medium text-selected-foreground'
                  : 'border-border bg-card text-muted-foreground hover:bg-accent hover:text-foreground'
              )}
            >
              <span
                className="h-1.5 w-1.5 rounded-full"
                style={{ backgroundColor: active ? 'currentColor' : g.accent }}
              />
              <span>{g.label}</span>
            </button>
          );
        })}
      </div>

      {/* Content */}
      {viewMode === 'compare' ? (
        <div className="space-y-6">
          {showcasePairs.map(pair => (
            <Card
              key={pair.genre_key}
              className="relative overflow-hidden bg-muted/30 p-4"
            >
              <div
                className="absolute inset-y-0 left-0 w-1"
                style={{ backgroundColor: pair.accent }}
              />
              <div className="mb-3 flex items-baseline gap-2.5 pl-2">
                <span
                  className="rounded-md px-2 py-0.5 font-mono text-[11px] font-semibold text-white"
                  style={{ backgroundColor: pair.accent }}
                >
                  #{String(pair.genre_index).padStart(2, '0')}
                </span>
                <h2 className="text-base font-semibold tracking-tight text-foreground">
                  {pair.genre_label}
                </h2>
                <span className="text-xs text-muted-foreground">{pair.genre_sub}</span>
              </div>
              <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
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
