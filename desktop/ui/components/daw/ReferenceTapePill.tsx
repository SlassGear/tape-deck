import React from 'react';
import { AudioLines, Pause, Play, Settings2, X } from 'lucide-react';
import type { ActiveReferenceTape } from '../../types';
import { Badge } from '../ui/Badge';
import { cn } from '../ui/cn';

export interface ReferenceTapePillProps {
  reference: ActiveReferenceTape;
  lang: 'zh-CN' | 'en';
  t: (key: string, vars?: Record<string, string | number>) => string;
  isPlaying?: boolean;
  onPlayReference?: (audioPath: string, filename: string) => void;
  onReopenReverse?: () => void;
  onClearReference?: () => void;
  className?: string;
}

export function ReferenceTapePill({
  reference,
  lang,
  t,
  isPlaying = false,
  onPlayReference,
  onReopenReverse,
  onClearReference,
  className,
}: ReferenceTapePillProps): React.ReactElement {
  const curve = Array.isArray(reference.energyCurve) ? reference.energyCurve.slice(0, 16) : [];

  return (
    <div
      data-testid="reference-tape-pill"
      data-lang={lang}
      data-mode={reference.mode}
      className={cn(
        'inline-flex flex-wrap items-center gap-2 rounded-lg border border-primary/35 bg-primary/8 px-2.5 py-1.5 text-xs text-foreground shadow-2xs',
        className,
      )}
    >
      <span className="inline-flex min-w-0 items-center gap-1.5">
        <AudioLines className="h-3.5 w-3.5 shrink-0 text-primary" />
        <span className="font-mono text-[10.5px] font-semibold uppercase tracking-tight text-muted-foreground">
          {t('reverse.refPillPrefix')}:
        </span>
        <span
          className="max-w-[150px] truncate font-medium text-foreground"
          title={reference.filename}
        >
          {reference.filename}
        </span>
      </span>

      <Badge variant="secondary" className="h-5 gap-1 px-1.5 text-[10px] font-medium">
        <span>{t(`reverse.mode.${reference.mode}`)}</span>
      </Badge>

      {curve.length > 0 && (
        <span
          aria-hidden="true"
          className="inline-flex h-4 items-end gap-[1.5px] rounded bg-background/70 px-1 py-0.5 border border-border/60"
        >
          {curve.map((val, idx) => {
            const pct = Math.max(16, Math.min(100, Math.round((Number(val) || 0) * 100)));
            return (
              <span
                key={idx}
                className={cn(
                  'w-[2px] rounded-full',
                  val >= 0.72 ? 'bg-primary' : 'bg-foreground/45',
                )}
                style={{ height: `${pct}%` }}
              />
            );
          })}
        </span>
      )}

      <div className="inline-flex items-center gap-0.5 border-l border-border/70 pl-1.5">
        {onPlayReference && reference.sourcePath && (
          <button
            type="button"
            data-testid="btn-ref-pill-play"
            onClick={() => onPlayReference(reference.sourcePath, reference.filename)}
            aria-label={isPlaying ? t('reverse.pauseOriginal') : t('reverse.refPillPlay')}
            title={isPlaying ? t('reverse.pauseOriginal') : t('reverse.refPillPlay')}
            className={cn(
              'inline-flex h-6 w-6 items-center justify-center rounded-md transition-colors cursor-pointer',
              isPlaying
                ? 'bg-primary text-primary-foreground'
                : 'text-foreground/80 hover:bg-background hover:text-foreground',
            )}
          >
            {isPlaying ? <Pause className="h-3 w-3" /> : <Play className="h-3 w-3 translate-x-[0.5px]" />}
          </button>
        )}

        {onReopenReverse && (
          <button
            type="button"
            data-testid="btn-ref-pill-reopen"
            onClick={onReopenReverse}
            aria-label={t('reverse.refPillReopen')}
            title={t('reverse.refPillReopen')}
            className="inline-flex h-6 w-6 items-center justify-center rounded-md text-foreground/80 hover:bg-background hover:text-foreground transition-colors cursor-pointer"
          >
            <Settings2 className="h-3 w-3" />
          </button>
        )}

        {onClearReference && (
          <button
            type="button"
            data-testid="btn-ref-pill-clear"
            onClick={onClearReference}
            aria-label={t('reverse.refPillClear')}
            title={t('reverse.refPillClear')}
            className="inline-flex h-6 w-6 items-center justify-center rounded-md text-muted-foreground hover:bg-destructive/10 hover:text-destructive transition-colors cursor-pointer"
          >
            <X className="h-3 w-3" />
          </button>
        )}
      </div>
    </div>
  );
}
