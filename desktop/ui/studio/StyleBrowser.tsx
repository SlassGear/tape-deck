import React, { useMemo, useState } from 'react';
import { ArrowRight, Pause, Play, Search } from 'lucide-react';
import { Button, cn } from '../components/ui';
import { DND_MIME_SHOWCASE, DND_MIME_VIBE, writeDndPayload } from '../dndUtils';
import { pickLocalized } from '../i18n';
import { DawIcon } from '../icons';
import type { CustomModularPreset, LibraryEntry, Locale, MusicianCatalog, MusicianPreset, PlayableItem } from '../types';
import type { Translate } from './musicianModel';
import { curatedOf, matchesQuery, presetCategories, presetMatches, presetMeta, presetPlayback } from './presetCatalog';
import { CURATED_VIBES } from './quickContent';

export interface StyleBrowserProps {
  catalog?: MusicianCatalog;
  examples: LibraryEntry[];
  locale: Locale;
  t: Translate;
  selectedId?: string | null;
  playingId: string | null;
  onChoose: (preset: MusicianPreset) => void;
  /** A second click on the style in use takes it out again. */
  onClear: () => void;
  onChooseCustom: (preset: CustomModularPreset) => void;
  onChooseExample: (entry: LibraryEntry) => void;
  onPlay: (item: PlayableItem, queue: PlayableItem[]) => void;
  onPlayExample: (entry: LibraryEntry) => void;
  onOpenLibrary: () => void;
}

const CARD =
  'flex w-full min-w-0 items-center gap-2 rounded-lg border border-border bg-background px-2.5 py-2 text-left hover:border-foreground/30 hover:bg-accent/50 aria-pressed:border-selected-border aria-pressed:bg-selected aria-pressed:text-selected-foreground cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring';
const FILTER =
  'rounded-md border border-border px-2 py-0.5 text-[11px] text-muted-foreground hover:text-foreground aria-pressed:border-selected-border aria-pressed:bg-selected aria-pressed:font-medium aria-pressed:text-selected-foreground cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring';

type StyleTab = 'style' | 'all' | 'mine' | 'example';

/** Arrow keys go from card to card the way the grid looks; Tab still reaches every button. */
function moveFocus(e: React.KeyboardEvent<HTMLElement>) {
  if (!/^Arrow(Left|Right|Up|Down)$/.test(e.key)) return;
  const cards = [...e.currentTarget.querySelectorAll<HTMLElement>('[data-card]')];
  const at = cards.indexOf(document.activeElement as HTMLElement);
  if (at < 0) return;
  e.preventDefault();
  const top = cards[0].getBoundingClientRect().top;
  const columns = Math.max(1, cards.filter(c => Math.abs(c.getBoundingClientRect().top - top) < 2).length);
  const by = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -columns, ArrowDown: columns }[e.key]!;
  cards[at + by]?.focus();
}

export function StyleBrowser({
  catalog,
  examples,
  locale,
  t,
  selectedId,
  playingId,
  onChoose,
  onClear,
  onChooseCustom,
  onChooseExample,
  onPlay,
  onPlayExample,
  onOpenLibrary,
}: StyleBrowserProps): React.ReactElement {
  const [filter, setFilter] = useState<StyleTab>('style');
  const [genre, setGenre] = useState('all');
  const [query, setQuery] = useState('');
  const searching = Boolean(query.trim());

  const curated = useMemo(
    () => CURATED_VIBES.flatMap(v => catalog?.presets.find(p => p.id === v.presetId) || []),
    [catalog?.presets],
  );
  const customs = catalog?.custom_presets || [];
  const all = catalog?.presets || [];
  const categories = useMemo(() => (catalog ? presetCategories(catalog, locale) : []), [catalog, locale]);

  // If custom presets were deleted while viewing 'mine', fall back cleanly to 'style'.
  const activeTab: StyleTab = filter === 'mine' && customs.length === 0 ? 'style' : filter;

  // A search looks everywhere: the user should not have to know which group has it.
  const presets = searching
    ? all.filter(p => presetMatches(p, query))
    : activeTab === 'style'
      ? curated
      : activeTab === 'all'
        ? genre === 'all'
          ? all
          : all.filter(p => p.category === genre)
        : [];
  const mine = searching
    ? customs.filter(p => matchesQuery(query, p.name, p.summary))
    : activeTab === 'mine' || (activeTab === 'all' && genre === 'all')
      ? customs
      : [];
  const shownExamples = searching
    ? examples.filter(e => matchesQuery(query, e.title['zh-CN'], e.title.en, e.genre['zh-CN'], e.genre.en))
    : activeTab === 'example'
      ? examples
      : [];
  const nothing = !presets.length && !mine.length && !shownExamples.length;

  const filters: Array<{ id: StyleTab; label: string }> = [
    { id: 'style', label: t('quick.source.style') },
    { id: 'all', label: `${t('modules.all')} (${all.length + customs.length})` },
    ...(customs.length > 0 ? [{ id: 'mine' as const, label: t('modules.mine') }] : []),
    { id: 'example', label: t('quick.source.example') },
  ];

  return (
    <div className="space-y-2" data-testid="quick-style-picker">
      <div className="flex flex-wrap items-center gap-2">
        <h3 className="text-xs font-semibold">{t('quick.style')}</h3>
        <div role="group" aria-label={t('quick.style')} className={cn('flex items-center gap-1', searching && 'opacity-50')}>
          {filters.map(f => (
            <button
              key={f.id}
              type="button"
              data-testid={`quick-source-${f.id}`}
              aria-pressed={!searching && activeTab === f.id}
              onClick={() => {
                setQuery('');
                setFilter(f.id);
                setGenre('all');
              }}
              className={FILTER}
            >
              {f.label}
            </button>
          ))}
        </div>
        <div className="ml-auto flex items-center gap-1.5">
          {categories.length > 0 && activeTab !== 'example' && activeTab !== 'mine' && (
            <select
              data-testid="style-genre-select"
              aria-label={t('library.allGenres')}
              value={searching ? 'all' : activeTab === 'all' ? genre : 'all'}
              onChange={e => {
                const next = e.target.value;
                setQuery('');
                setFilter('all');
                setGenre(next);
              }}
              className={cn(
                'h-7 max-w-36 rounded-md border border-input bg-background px-2 text-xs text-foreground outline-none focus:ring-2 focus:ring-ring',
                searching && 'opacity-50',
              )}
            >
              <option value="all">{t('library.allGenres')}</option>
              {categories.map(c => (
                <option key={c.id} value={c.id}>
                  {c.label}
                </option>
              ))}
            </select>
          )}
          <div className="relative">
            <Search className="pointer-events-none absolute left-2 top-2 h-3 w-3 text-muted-foreground" />
            <input
              type="search"
              data-testid="quick-style-search"
              aria-label={t('quick.styleSearch')}
              value={query}
              onChange={e => setQuery(e.target.value)}
              placeholder={t('quick.styleSearch')}
              className="h-7 w-40 rounded-md border border-input bg-background pl-6 pr-2 text-xs outline-none focus:ring-2 focus:ring-ring"
            />
          </div>
        </div>
      </div>

      <div className="max-h-[38vh] overflow-y-auto p-0.5" data-testid="quick-style-grid" onKeyDown={moveFocus}>
        {nothing && (
          <p className="py-6 text-center text-xs text-muted-foreground">{t(!searching && activeTab === 'mine' ? 'quick.mineEmpty' : 'modules.none')}</p>
        )}
        <div className="grid grid-cols-2 gap-2 lg:grid-cols-3 xl:grid-cols-4">
          {mine.map(p => (
            <button
              key={p.id}
              type="button"
              data-card
              data-testid={`simple-custom-${p.id}`}
              title={p.summary || p.name}
              onClick={() => onChooseCustom(p)}
              className={CARD}
            >
              <DawIcon name={p.icon || 'sparkles'} className="h-4 w-4 shrink-0 text-muted-foreground" />
              <span className="min-w-0">
                <span className="block truncate text-xs font-medium">{p.name}</span>
                <span className="block truncate text-[11px] text-muted-foreground">{t('modules.mine')}</span>
              </span>
            </button>
          ))}
          {presets.map(p => {
            const meta = curatedOf(p.id);
            const friendly = !searching && activeTab === 'style' && meta;
            const name = friendly ? (locale === 'zh-CN' ? meta.labelZh : meta.labelEn) : pickLocalized(p.name, locale);
            const isPlaying = playingId === `musician:${p.id}`;
            const chosen = selectedId === p.id;
            return (
              <div key={p.id} className="group relative min-w-0">
                <button
                  type="button"
                  draggable
                  data-card
                  data-testid={`simple-vibe-${p.id}`}
                  aria-pressed={chosen}
                  title={`${pickLocalized(p.name, locale)}\n${pickLocalized(p.summary, locale)}${chosen ? `\n${t('quick.styleAgain')}` : ''}`}
                  onDragStart={e => writeDndPayload(e, DND_MIME_VIBE, { type: 'vibe', presetId: p.id })}
                  onClick={() => (chosen ? onClear() : onChoose(p))}
                  className={cn(CARD, p.sample_audio_path ? 'pr-8' : undefined)}
                >
                  <DawIcon
                    name={meta?.icon || p.icon}
                    className={cn('h-4 w-4 shrink-0', chosen ? 'text-selected-foreground/85' : 'text-muted-foreground')}
                  />
                  <span className="min-w-0">
                    <span className="block truncate text-xs font-medium">{name}</span>
                    <span className={cn('block truncate text-[11px]', chosen ? 'text-selected-foreground/85' : 'text-muted-foreground')}>
                      {presetMeta(p, locale, t)}
                    </span>
                  </span>
                </button>
                {p.sample_audio_path && catalog && (
                  <button
                    type="button"
                    data-testid={`btn-play-style-${p.id}`}
                    aria-label={`${t(isPlaying ? 'takes.pause' : 'takes.play')} ${name}`}
                    onClick={() => onPlay(...presetPlayback(p, catalog, locale, t))}
                    className={cn(
                      'absolute right-1 top-1/2 -translate-y-1/2 rounded p-1.5 text-muted-foreground hover:text-action-text transition-opacity cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
                      isPlaying
                        ? 'opacity-100 text-action-text'
                        : 'opacity-0 group-hover:opacity-100 group-focus-within:opacity-100 focus:opacity-100',
                    )}
                  >
                    {isPlaying ? <Pause className="h-3 w-3 text-action-text" /> : <Play className="h-3 w-3" />}
                  </button>
                )}
              </div>
            );
          })}
        </div>
        {shownExamples.length > 0 && (
          <div className="mt-2 grid grid-cols-1 gap-2 first:mt-0 lg:grid-cols-2">
            {shownExamples.map(entry => {
              const isPlaying = playingId === `lib:${entry.id}`;
              const title = pickLocalized(entry.title, locale);
              return (
                <div
                  key={entry.id}
                  draggable
                  data-testid={`inspiration-card-${entry.id}`}
                  onDragStart={e => writeDndPayload(e, DND_MIME_SHOWCASE, { type: 'showcase', entryId: entry.id })}
                  className="flex min-w-0 items-center gap-2 rounded-lg border border-border bg-background px-2 py-1.5"
                >
                  <Button
                    variant={isPlaying ? 'action' : 'secondary'}
                    size="icon"
                    className="shrink-0"
                    aria-label={`${t(isPlaying ? 'takes.pause' : 'takes.play')} ${title}`}
                    onClick={() => onPlayExample(entry)}
                  >
                    {isPlaying ? <Pause className="h-3 w-3" /> : <Play className="h-3 w-3" />}
                  </Button>
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-xs font-medium">{title}</span>
                    <span className="block truncate text-[11px] text-muted-foreground">{pickLocalized(entry.genre, locale)}</span>
                  </span>
                  <Button variant="outline" size="xs" data-card onClick={() => onChooseExample(entry)}>
                    {t('quick.useExample')}
                  </Button>
                </div>
              );
            })}
          </div>
        )}
        {!searching && activeTab === 'example' && (
          <Button variant="ghost" size="xs" className="mt-1" onClick={onOpenLibrary}>
            <span>{t('simple.browseAllLibrary')}</span>
            <ArrowRight className="h-3 w-3" />
          </Button>
        )}
      </div>
    </div>
  );
}
