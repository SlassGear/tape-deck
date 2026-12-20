import React from 'react';
import { ArrowRight, GripVertical, Play, Sparkles, Square, Wand2 } from 'lucide-react';
import type { LibraryEntry, Locale } from '../../types';
import { DND_MIME_SHOWCASE, writeDndPayload } from '../../dndUtils';
import { Badge } from '../ui/Badge';
import { Button } from '../ui/Button';
import { cn } from '../ui/cn';

export interface InspirationBarProps {
  entries: LibraryEntry[];
  locale: Locale;
  playingId: string | null;
  onPlay: (entry: LibraryEntry) => void;
  onLoad: (entry: LibraryEntry) => void;
  title: string;
  subtitle?: string;
  dragHint?: string;
  loadLabel: string;
  listenLabel: string;
  stopLabel: string;
  browseAllLabel?: string;
  onBrowseAll?: () => void;
}

export function InspirationBar({
  entries,
  locale,
  playingId,
  onPlay,
  onLoad,
  title,
  subtitle,
  dragHint,
  loadLabel,
  listenLabel,
  stopLabel,
  browseAllLabel,
  onBrowseAll,
}: InspirationBarProps): React.ReactElement {
  return (
    <section className="rounded-xl border border-border bg-card/70 p-4 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <Sparkles className="h-4 w-4 text-muted-foreground shrink-0" />
            <h3 className="text-sm font-semibold tracking-tight text-foreground">{title}</h3>
            {dragHint && (
              <Badge variant="outline" className="text-[10px] text-muted-foreground font-normal">
                <GripVertical className="h-2.5 w-2.5" />
                {dragHint}
              </Badge>
            )}
          </div>
          {subtitle && <p className="mt-0.5 text-xs text-muted-foreground">{subtitle}</p>}
        </div>

        {onBrowseAll && browseAllLabel && (
          <Button variant="ghost" size="xs" onClick={onBrowseAll} className="text-muted-foreground hover:text-foreground">
            <span>{browseAllLabel}</span>
            <ArrowRight className="h-3 w-3" />
          </Button>
        )}
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2.5">
        {entries.map((entry) => {
          const isPlaying = playingId === entry.id;
          const localizedTitle = entry.title[locale] || entry.title.en;
          const localizedSummary = entry.summary[locale] || entry.summary.en;
          const localizedGenre = entry.genre[locale] || entry.genre.en;

          return (
            <div
              key={entry.id}
              data-testid={`inspiration-card-${entry.id}`}
              draggable
              onDragStart={(e) =>
                writeDndPayload(e, DND_MIME_SHOWCASE, { type: 'showcase', entryId: entry.id }, 'copy')
              }
              className={cn(
                'daw-card-hover group relative flex flex-col justify-between rounded-lg border bg-card p-3 transition-colors cursor-grab active:cursor-grabbing',
                isPlaying
                  ? 'border-foreground/50 ring-1 ring-foreground/15'
                  : 'border-border hover:border-foreground/30',
              )}
            >
              <div className="space-y-1.5">
                <div className="flex min-w-0 items-center gap-1.5">
                  <GripVertical
                    className="h-3.5 w-3.5 shrink-0 text-muted-foreground/55 group-hover:text-foreground transition-colors"
                    aria-hidden="true"
                  />
                  <span
                    className="min-w-0 flex-1 truncate text-xs font-semibold text-foreground"
                    title={localizedTitle}
                  >
                    {localizedTitle}
                  </span>
                </div>

                <div className="flex flex-wrap items-center gap-x-2 gap-y-1 pl-5">
                  <Badge variant="secondary" className="shrink-0 text-[10px]">
                    {localizedGenre}
                  </Badge>
                  <div className="flex flex-wrap items-center gap-1.5 font-mono text-[10px] text-muted-foreground tabular-nums">
                    {typeof entry.bpm === 'number' && entry.bpm > 0 && (
                      <span>{Math.round(entry.bpm)} BPM</span>
                    )}
                    {typeof entry.bpm === 'number' && entry.bpm > 0 && entry.duration > 0 && (
                      <span>·</span>
                    )}
                    {entry.duration > 0 && <span>{Math.round(entry.duration)}s</span>}
                    {entry.keyscale && (
                      <>
                        <span>·</span>
                        <span>{entry.keyscale}</span>
                      </>
                    )}
                  </div>
                </div>

                {localizedSummary && (
                  <p className="line-clamp-2 pl-5 text-[11px] leading-relaxed text-muted-foreground">
                    {localizedSummary}
                  </p>
                )}
              </div>

              <div className="mt-2.5 flex items-center justify-between gap-1.5 pl-5 pt-2 border-t border-border/60">
                <Button
                  variant={isPlaying ? 'default' : 'outline'}
                  size="xs"
                  onClick={() => onPlay(entry)}
                >
                  {isPlaying ? <Square className="h-2.5 w-2.5 fill-current" /> : <Play className="h-3 w-3" />}
                  <span>{isPlaying ? stopLabel : listenLabel}</span>
                </Button>

                <Button variant="secondary" size="xs" onClick={() => onLoad(entry)}>
                  <Wand2 className="h-3 w-3" />
                  <span>{loadLabel}</span>
                </Button>
              </div>
            </div>
          );
        })}
      </div>
    </section>
  );
}
