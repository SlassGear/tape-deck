import React, { useMemo, useState } from 'react';
import { Download, Heart, HeartOff, Search, Trash2 } from 'lucide-react';
import { Button, SegmentedTabs, cn } from './components/ui';
import { JobList, TakeGroup, groupByBatch, isSfxTrack, type TrackActions } from './studio/TakesPanel';
import type { CreationMode, JobRecord, Locale, ModularComposition, PlayableItem, TrackRecord, WorksFilter } from './types';

type Translate = (key: string, vars?: Record<string, string | number>) => string;

export interface WorksViewProps {
  tracks: TrackRecord[];
  jobs: JobRecord[];
  filter: WorksFilter;
  onFilter: (next: WorksFilter) => void;
  composition: ModularComposition;
  currentPlayable: PlayableItem | null;
  playing: boolean;
  locale: Locale;
  t: Translate;
  actions: TrackActions;
  onFavoriteMany: (ids: string[], favorite: boolean) => void;
  exporting: boolean;
  onExportMany: (ids: string[]) => void;
  onDeleteMany: (ids: string[]) => void;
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
  locale,
  t,
  actions,
  onFavoriteMany,
  exporting,
  onExportMany,
  onDeleteMany,
}: WorksViewProps): React.ReactElement {
  const [query, setQuery] = useState('');
  const [shown, setShown] = useState(PAGE);
  const [ticked, setTicked] = useState<Set<string>>(new Set());
  const [confirming, setConfirming] = useState(false);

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

        {listed.length > 0 && (
          <div
            data-testid="works-batch"
            className="sticky top-0 z-10 flex min-h-11 flex-wrap items-center gap-2 rounded-lg border border-border bg-raised px-3 py-1.5 text-xs"
          >
            {confirming && chosen.length > 0 ? (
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
                <label className="flex cursor-pointer items-center gap-2">
                  <input
                    type="checkbox"
                    data-testid="works-select-all"
                    className="h-4 w-4 accent-foreground"
                    checked={allTicked}
                    ref={el => {
                      if (el) el.indeterminate = chosen.length > 0 && !allTicked;
                    }}
                    onChange={() => setTicked(allTicked ? new Set() : new Set(listed.map(tr => tr.id)))}
                  />
                  <span>{chosen.length ? t('works.chosen', { count: chosen.length }) : t('works.selectAll', { count: listed.length })}</span>
                </label>
                {chosen.length > 0 && (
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
                )}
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
        <div className="space-y-2.5">
          {groups.slice(0, shown).map(group => (
            <TakeGroup
              key={group.key}
              group={group}
              composition={composition}
              currentPlayable={currentPlayable}
              playing={playing}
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
    </div>
  );
}
