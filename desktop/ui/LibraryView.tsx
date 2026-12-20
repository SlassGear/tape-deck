import React, { useMemo, useState } from 'react';
import {
  ArrowLeftRight,
  Check,
  Cloud,
  CloudDownload,
  Copy,
  Globe,
  HardDrive,
  Loader2,
  Pause,
  Play,
  RefreshCw,
  Sparkles,
} from 'lucide-react';
import { pickLocalized } from './i18n';
import type { AppState, LibraryEntry, Locale, PlayableItem } from './types';

interface LibraryViewProps {
  state: AppState;
  locale: Locale;
  t: (key: string, values?: Record<string, string | number>) => string;
  currentPlayable: PlayableItem | null;
  playing: boolean;
  onPlayEntry: (entry: LibraryEntry, seekSeconds?: number) => void;
  onUseTemplate: (entry: LibraryEntry) => void;
  onRefreshLibrary: () => void;
  onCopyNotice: (msg: string) => void;
}

export function LibraryView({
  state,
  locale,
  t,
  currentPlayable,
  playing,
  onPlayEntry,
  onUseTemplate,
  onRefreshLibrary,
  onCopyNotice,
}: LibraryViewProps) {
  const [viewMode, setViewMode] = useState<'compare' | 'sfx' | 'all'>('compare');
  const [selectedGenre, setSelectedGenre] = useState<string>('all');
  const [copiedId, setCopiedId] = useState<string | null>(null);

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

  const sfxEntries = useMemo(
    () => entries.filter(e => e.genre_key === 'sfx-cinema-film' || e.genre_key === 'sfx-game-film' || e.variant === 'sfx'),
    [entries]
  );

  const filteredAll = useMemo(
    () =>
      entries.filter(e => selectedGenre === 'all' || e.genre_key === selectedGenre),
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

    const badgeStyle =
      entry.variant === 'generic'
        ? 'border-sky-400/40 bg-sky-500/15 text-sky-700 dark:text-sky-300'
        : entry.variant === 'ambient'
          ? 'border-violet-400/40 bg-violet-500/15 text-violet-700 dark:text-violet-300'
          : entry.variant === 'sfx'
            ? 'border-orange-400/40 bg-orange-500/15 text-orange-700 dark:text-orange-300'
            : entry.variant === 'vocal'
            ? 'border-rose-400/40 bg-rose-500/15 text-rose-700 dark:text-rose-300'
            : 'border-emerald-400/40 bg-emerald-500/15 text-emerald-700 dark:text-emerald-300';

    const dur = entry.duration_seconds ?? entry.duration;
    const rtf =
      entry.elapsed_seconds && dur
        ? `${(dur / entry.elapsed_seconds).toFixed(2)}x`
        : null;

    return (
      <article
        key={entry.id}
        data-testid={`library-card-${entry.id}`}
        className={`flex flex-col gap-3 rounded-2xl border p-4 transition ${
          isSelected
            ? 'border-sky-500/60 bg-sky-50/40 shadow-sm dark:border-sky-500/50 dark:bg-sky-500/10'
            : 'border-slate-200 bg-white hover:border-slate-300 dark:border-slate-800 dark:bg-slate-900 dark:hover:border-slate-700'
        }`}
      >
        <div className="flex items-start justify-between gap-2">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className={`rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${badgeStyle}`}>
              {badgeLabel}
            </span>
            {entry.audio && (
              <span className="inline-flex items-center gap-1 rounded-full bg-emerald-500/10 px-2 py-0.5 text-[10.5px] font-medium text-emerald-700 dark:text-emerald-300">
                {entry.audio_ready ? <HardDrive className="h-3 w-3" /> : <CloudDownload className="h-3 w-3" />}
                {entry.audio_ready ? t('library.badgeAudioReady') : t('library.badgeDownloadAudio')}
              </span>
            )}
          </div>

          <div className="flex shrink-0 items-center gap-1">
            {partner && partner.audio && (
              <button
                type="button"
                data-testid={`btn-swap-${entry.id}`}
                onClick={() => onPlayEntry(partner, -1)}
                className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2 py-1 text-[11px] font-medium text-slate-600 hover:bg-slate-100 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
              >
                <ArrowLeftRight className="h-3 w-3" />
                <span>A/B</span>
              </button>
            )}
            <button
              type="button"
              onClick={() => copyPrompt(entry)}
              className="rounded-lg border border-slate-200 p-1.5 text-slate-500 hover:bg-slate-100 dark:border-slate-700 dark:text-slate-400 dark:hover:bg-slate-800"
              title={t('library.copyPrompt')}
            >
              {copiedId === entry.id ? <Check className="h-3.5 w-3.5 text-emerald-500" /> : <Copy className="h-3.5 w-3.5" />}
            </button>
          </div>
        </div>

        {/* Title & Audio play row */}
        <div className="flex items-center gap-3">
          {entry.audio ? (
            <button
              type="button"
              data-testid={`btn-play-lib-${entry.id}`}
              onClick={() => onPlayEntry(entry)}
              className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl text-white shadow-sm transition hover:brightness-110"
              style={{ background: `linear-gradient(135deg, ${entry.accent}, #6366f1)` }}
            >
              {isThisPlaying ? <Pause className="h-4 w-4" /> : <Play className="ml-0.5 h-4 w-4" />}
            </button>
          ) : (
            <div
              className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl text-white/90"
              style={{ background: `linear-gradient(135deg, ${entry.accent}, #475569)` }}
            >
              <Sparkles className="h-4 w-4" />
            </div>
          )}

          <div className="min-w-0 flex-1">
            <h3 className="truncate text-sm font-bold text-slate-900 dark:text-slate-100">
              {pickLocalized(entry.title, locale)}
            </h3>
            <p className="mt-0.5 line-clamp-2 text-xs text-slate-500 dark:text-slate-400">
              {pickLocalized(entry.summary, locale)}
            </p>
          </div>
        </div>

        {/* Prompt preview */}
        <div className="rounded-xl border border-slate-200/80 bg-slate-50 p-2.5 text-xs leading-relaxed text-slate-700 dark:border-slate-800 dark:bg-slate-950/70 dark:text-slate-300">
          {entry.prompt}
        </div>

        {/* Chips */}
        <div className="flex flex-wrap items-center gap-1.5 font-mono text-[10.5px] text-slate-500 dark:text-slate-400">
          {entry.bpm && <span className="rounded bg-slate-100 px-1.5 py-0.5 dark:bg-slate-800">{entry.bpm} BPM</span>}
          {entry.keyscale && <span className="rounded bg-slate-100 px-1.5 py-0.5 dark:bg-slate-800">{entry.keyscale}</span>}
          <span className="rounded bg-slate-100 px-1.5 py-0.5 dark:bg-slate-800">{dur}s</span>
          {entry.elapsed_seconds != null && (
            <span className="rounded bg-emerald-500/15 px-1.5 py-0.5 text-emerald-700 dark:text-emerald-300">
              {t('library.genTime')} {entry.elapsed_seconds}s {rtf ? `(${rtf})` : ''}
            </span>
          )}
        </div>

        {/* Collapsible AI Plan */}
        {entry.plan?.caption && (
          <details className="rounded-lg border border-slate-200/70 bg-slate-50/70 px-2.5 py-1.5 text-[11.5px] text-slate-600 dark:border-slate-800 dark:bg-slate-950/50 dark:text-slate-400">
            <summary className="cursor-pointer select-none font-medium text-slate-500 hover:text-slate-800 dark:hover:text-slate-200">
              {t('library.modelPlan')}
            </summary>
            <p className="mt-1.5 leading-relaxed text-slate-700 dark:text-slate-300">{entry.plan.caption}</p>
          </details>
        )}

        {/* Primary Apply Template button */}
        <button
          type="button"
          data-testid={`btn-use-template-${entry.id}`}
          onClick={() => onUseTemplate(entry)}
          className="mt-auto flex w-full items-center justify-center gap-1.5 rounded-xl bg-slate-900 py-2 text-xs font-semibold text-white transition hover:bg-sky-600 dark:bg-slate-800 dark:hover:bg-sky-500"
        >
          <Sparkles className="h-3.5 w-3.5" />
          <span>{t('library.useTemplate')}</span>
        </button>
      </article>
    );
  }

  return (
    <div data-testid="library-view" className="mx-auto w-full max-w-[1440px] flex-1 overflow-y-auto p-5">
      {/* Hero header */}
      <div className="mb-5 flex flex-wrap items-end justify-between gap-4 rounded-2xl border border-slate-200 bg-gradient-to-r from-sky-500/10 via-violet-500/10 to-white p-5 dark:border-slate-800 dark:from-sky-500/15 dark:via-violet-500/10 dark:to-slate-900">
        <div className="max-w-2xl">
          <div className="mb-1.5 flex flex-wrap items-center gap-2">
            <span className="inline-flex items-center gap-1.5 rounded-full border border-sky-400/40 bg-sky-500/10 px-2.5 py-0.5 text-[11px] font-semibold text-sky-700 dark:text-sky-300">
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
            </span>
            <span className="font-mono text-[11px] text-slate-500 dark:text-slate-400">
              {t('library.countLabel', {
                total: entries.length,
                audio: entries.filter(e => Boolean(e.audio)).length,
              })}
            </span>
          </div>
          <h1 className="text-xl font-bold text-slate-900 dark:text-slate-100">{t('library.title')}</h1>
          <p className="mt-1 text-xs leading-relaxed text-slate-600 dark:text-slate-400">
            {t('library.subtitle')}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="flex rounded-xl border border-slate-200 bg-white p-1 dark:border-slate-700 dark:bg-slate-950">
            <button
              type="button"
              data-testid="btn-view-compare"
              onClick={() => setViewMode('compare')}
              className={`rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                viewMode === 'compare'
                  ? 'bg-sky-500 text-white shadow-xs'
                  : 'text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-white'
              }`}
            >
              {t('library.viewCompare')}
            </button>
            <button
              type="button"
              data-testid="btn-view-sfx"
              onClick={() => setViewMode('sfx')}
              className={`rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                viewMode === 'sfx'
                  ? 'bg-orange-500 text-white shadow-xs'
                  : 'text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-white'
              }`}
            >
              {t('library.viewSfx')} ({sfxEntries.length})
            </button>
            <button
              type="button"
              data-testid="btn-view-all"
              onClick={() => setViewMode('all')}
              className={`rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                viewMode === 'all'
                  ? 'bg-sky-500 text-white shadow-xs'
                  : 'text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-white'
              }`}
            >
              {t('library.viewAll')}
            </button>
          </div>
          <button
            type="button"
            data-testid="btn-refresh-library"
            onClick={onRefreshLibrary}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${state.library.status === 'refreshing' ? 'animate-spin' : ''}`} />
            <span>{t('library.refresh')}</span>
          </button>
        </div>
      </div>

      {/* Genre filter bar */}
      <div className="mb-5 flex flex-wrap gap-1.5">
        <button
          type="button"
          onClick={() => setSelectedGenre('all')}
          className={`rounded-full border px-3 py-1 text-xs font-medium transition ${
            selectedGenre === 'all'
              ? 'border-sky-500 bg-sky-500 text-white'
              : 'border-slate-200 bg-white text-slate-600 hover:border-slate-300 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-300'
          }`}
        >
          {t('library.genreAll')} ({entries.length})
        </button>
        {genres.map(g => (
          <button
            key={g.key}
            type="button"
            data-testid={`filter-genre-${g.key}`}
            onClick={() => setSelectedGenre(g.key)}
            className={`rounded-full border px-3 py-1 text-xs font-medium transition ${
              selectedGenre === g.key
                ? 'border-sky-500 bg-sky-500 text-white'
                : 'border-slate-200 bg-white text-slate-600 hover:border-slate-300 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-300'
            }`}
          >
            {g.label}
          </button>
        ))}
      </div>

      {/* Content */}
      {viewMode === 'compare' ? (
        <div className="space-y-6">
          {showcasePairs.map(pair => (
            <section
              key={pair.genre_key}
              className="relative overflow-hidden rounded-2xl border border-slate-200 bg-slate-50/70 p-4 dark:border-slate-800 dark:bg-slate-900/50"
            >
              <div
                className="absolute inset-y-0 left-0 w-1"
                style={{ backgroundColor: pair.accent }}
              />
              <div className="mb-3 flex items-baseline gap-2.5 pl-2">
                <span
                  className="rounded-md px-2 py-0.5 font-mono text-xs font-bold text-white"
                  style={{ backgroundColor: pair.accent }}
                >
                  #{String(pair.genre_index).padStart(2, '0')}
                </span>
                <h2 className="text-base font-bold text-slate-900 dark:text-slate-100">
                  {pair.genre_label}
                </h2>
                <span className="text-xs text-slate-500 dark:text-slate-400">{pair.genre_sub}</span>
              </div>
              <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                {pair.generic && renderEntryCard(pair.generic, pair.ambient)}
                {pair.ambient && renderEntryCard(pair.ambient, pair.generic)}
              </div>
            </section>
          ))}

          {extraTemplates.length > 0 && (
            <section className="pt-2">
              <h2 className="mb-3 text-base font-bold text-slate-900 dark:text-slate-100">
                {locale === 'zh-CN' ? '更多精选提示词模板（含人声歌词示例）' : 'More Curated Prompt Templates (Including Vocals)'}
              </h2>
              <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
                {extraTemplates.map(e => renderEntryCard(e))}
              </div>
            </section>
          )}
        </div>
      ) : viewMode === 'sfx' ? (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3" data-testid="library-sfx-grid">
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
