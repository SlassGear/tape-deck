import React, { useState, useEffect } from 'react';
import {
  AudioLines,
  Check,
  Download,
  FileMusic,
  Pause,
  Pencil,
  Play,
  Scissors,
  SlidersHorizontal,
  Sparkles,
  Star,
  Trash2,
  X,
} from 'lucide-react';
import type { Locale, TrackRecord } from '../../types';
import { PixelSeedLock } from '../brand';
import { Badge } from '../ui/Badge';
import { Button } from '../ui/Button';
import { cn } from '../ui/cn';

export interface TakeCompareCardProps {
  track: TrackRecord;
  isPlaying: boolean;
  isActive: boolean;
  locale: Locale;
  t?: (key: string, vars?: Record<string, string | number>) => string;
  badgeLabel?: string;
  onPlay: () => void;
  onToggleFavorite: () => void;
  onRename: (title: string) => void;
  onExport: () => void;
  onDelete: () => void;
  onOpenInPro?: () => void;
  onRetake?: (track: TrackRecord) => void;
  onLockSeed?: (track: TrackRecord) => void;
  onUseAsStyleRef?: (track: TrackRecord) => void;
  seedLocked?: boolean;
  labels: {
    play: string;
    pause: string;
    export: string;
    delete: string;
    openInPro?: string;
    retake?: string;
    lockSeed?: string;
    useAsStyleRef?: string;
    renamePlaceholder?: string;
    sfxReady?: string;
    score?: string;
  };
}

function formatMmSs(sec?: number | null): string {
  if (sec == null || !Number.isFinite(sec) || sec < 0) return '0:00';
  const total = Math.round(sec);
  const m = Math.floor(total / 60);
  const s = total % 60;
  return `${m}:${String(s).padStart(2, '0')}`;
}

function formatTrackDuration(sec?: number | null): string {
  if (sec == null || !Number.isFinite(sec) || sec <= 0) return '0:00';
  return formatMmSs(sec);
}

export function TakeCompareCard({
  track,
  isPlaying,
  isActive,
  locale,
  t,
  badgeLabel,
  onPlay,
  onToggleFavorite,
  onRename,
  onExport,
  onDelete,
  onOpenInPro,
  onRetake,
  onLockSeed,
  onUseAsStyleRef,
  seedLocked = false,
  labels,
}: TakeCompareCardProps): React.ReactElement {
  const [editing, setEditing] = useState(false);
  const [draftTitle, setDraftTitle] = useState(track.title);

  useEffect(() => {
    setDraftTitle(track.title);
  }, [track.title]);

  const commitRename = () => {
    const trimmed = draftTitle.trim();
    if (trimmed && trimmed !== track.title) {
      onRename(trimmed);
    } else {
      setDraftTitle(track.title);
    }
    setEditing(false);
  };

  const cancelRename = () => {
    setDraftTitle(track.title);
    setEditing(false);
  };

  const displayBadge = badgeLabel ?? track.take_label ?? undefined;
  const durationVal = track.duration_seconds ?? track.duration;
  const isSfxTrack =
    track.creation_mode === 'sfx' ||
    track.genre_key === 'sfx' ||
    (track.genre_key || '').startsWith('sfx-');
  const subtitle = (track.user_direction || track.prompt || '').trim();
  const hasRetakeTimestamp =
    typeof track.retake_at_seconds === 'number' && Number.isFinite(track.retake_at_seconds);
  const retakeTimeLabel = hasRetakeTimestamp ? formatMmSs(track.retake_at_seconds) : '';
  const retakeBadgeLabel = hasRetakeTimestamp
    ? t
      ? t('retake.badge', { time: retakeTimeLabel })
      : `Retake @${retakeTimeLabel}`
    : null;
  const retakeButtonLabel =
    labels.retake || (t ? t('retake.button') : locale === 'zh-CN' ? '局部重做' : 'Retake');
  const confirmRenameLabel = t
    ? t('track.confirmRename')
    : locale === 'zh-CN'
      ? '确认重命名'
      : 'Confirm rename';
  const cancelRenameLabel = t
    ? t('track.cancelRename')
    : locale === 'zh-CN'
      ? '取消重命名'
      : 'Cancel rename';
  const renameLabel = t ? t('track.rename') : locale === 'zh-CN' ? '重命名' : 'Rename';
  const favoriteLabel = t ? t('track.favorite') : locale === 'zh-CN' ? '收藏' : 'Favorite';

  return (
    <div
      data-locale={locale}
      className={cn(
        'daw-rack-panel rounded-xl border bg-card text-card-foreground p-3.5 transition-all',
        isActive
          ? 'border-[#4ADE80]/60 ring-1 ring-[#4ADE80]/25 shadow-sm'
          : 'border-border hover:border-foreground/25',
      )}
    >
      {/* Top Row: Play + Title + Badges + Favorite */}
      <div className="flex items-start gap-3">
        <button
          type="button"
          onClick={onPlay}
          aria-label={isPlaying ? labels.pause : labels.play}
          className={cn(
            'mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border transition-colors cursor-pointer',
            'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
            isPlaying
              ? 'border-primary bg-primary text-primary-foreground'
              : 'border-border bg-secondary text-secondary-foreground hover:bg-primary hover:text-primary-foreground hover:border-primary',
          )}
        >
          {isPlaying ? <Pause className="h-4 w-4" /> : <Play className="h-4 w-4 translate-x-[1px]" />}
        </button>

        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-1.5 flex-wrap">
            {displayBadge && (
              <Badge
                variant={isActive ? 'success' : 'secondary'}
                className={cn(
                  'font-mono text-[10px]',
                  isActive && 'border-[#4ADE80]/50 bg-[#4ADE80]/15 text-[#15803d] dark:text-[#4ADE80]',
                )}
              >
                {displayBadge}
              </Badge>
            )}
            {retakeBadgeLabel && (
              <Badge
                variant="secondary"
                data-testid={`badge-retake-${track.id}`}
                className="border-primary/25 bg-primary/10 text-primary font-mono text-[10px] tabular-nums"
              >
                <Scissors className="h-2.5 w-2.5" />
                <span>{retakeBadgeLabel}</span>
              </Badge>
            )}
            {isSfxTrack && labels.sfxReady && (
              <Badge variant="success" className="text-[10px]">
                <Sparkles className="h-2.5 w-2.5" />
                {labels.sfxReady}
              </Badge>
            )}
            {track.score_abc && labels.score && (
              <Badge variant="outline" className="text-[10px]">
                <FileMusic className="h-2.5 w-2.5" />
                {labels.score}
              </Badge>
            )}
            {isPlaying && (
              <span className="ml-0.5 inline-flex h-3 items-end gap-0.5" aria-hidden="true">
                <span className="eq-bar w-0.5 h-full rounded-full bg-[#4ADE80]" style={{ animationDelay: '0ms' }} />
                <span className="eq-bar w-0.5 h-full rounded-full bg-[#4ADE80]" style={{ animationDelay: '140ms' }} />
                <span className="eq-bar w-0.5 h-full rounded-full bg-[#4ADE80]" style={{ animationDelay: '280ms' }} />
              </span>
            )}
          </div>

          <div className="mt-1 flex items-center gap-1.5">
            {editing ? (
              <div className="flex flex-1 items-center gap-1">
                <input
                  type="text"
                  value={draftTitle}
                  autoFocus
                  placeholder={labels.renamePlaceholder}
                  onChange={(e) => setDraftTitle(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') commitRename();
                    if (e.key === 'Escape') cancelRename();
                  }}
                  className="h-7 min-w-0 flex-1 rounded-md border border-input bg-background px-2 text-xs font-medium text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
                />
                <Button variant="ghost" size="icon" className="h-7 w-7" onClick={commitRename} aria-label={confirmRenameLabel}>
                  <Check className="h-3.5 w-3.5" />
                </Button>
                <Button variant="ghost" size="icon" className="h-7 w-7" onClick={cancelRename} aria-label={cancelRenameLabel}>
                  <X className="h-3.5 w-3.5" />
                </Button>
              </div>
            ) : (
              <>
                <h4
                  onDoubleClick={() => setEditing(true)}
                  className="truncate text-sm font-semibold tracking-tight text-foreground"
                  title={track.title}
                >
                  {track.title}
                </h4>
                <button
                  type="button"
                  onClick={() => setEditing(true)}
                  aria-label={renameLabel}
                  className="inline-flex h-5 w-5 shrink-0 items-center justify-center rounded text-muted-foreground hover:bg-accent hover:text-foreground transition-colors cursor-pointer"
                >
                  <Pencil className="h-3 w-3" />
                </button>
              </>
            )}
          </div>

          {/* Monospace Audio Metadata */}
          <div className="mt-1 flex flex-wrap items-center gap-x-2.5 gap-y-0.5 font-mono text-[11px] text-muted-foreground tabular-nums">
            <span>{formatTrackDuration(durationVal)}</span>
            {typeof track.bpm === 'number' && track.bpm > 0 && <span>{Math.round(track.bpm)} BPM</span>}
            {track.keyscale && <span>{track.keyscale}</span>}
            <span className="uppercase">{track.format}</span>
            {track.seed != null && <span>#{track.seed}</span>}
          </div>
        </div>

        <button
          type="button"
          onClick={onToggleFavorite}
          aria-pressed={Boolean(track.favorite)}
          aria-label={favoriteLabel}
          className={cn(
            'inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-md transition-colors cursor-pointer',
            track.favorite
              ? 'text-amber-500 hover:bg-amber-500/10'
              : 'text-muted-foreground hover:bg-accent hover:text-foreground',
          )}
        >
          <Star className={cn('h-4 w-4', track.favorite && 'fill-current')} />
        </button>
      </div>

      {subtitle && (
        <p className="mt-2 truncate text-xs text-muted-foreground" title={subtitle}>
          {subtitle}
        </p>
      )}

      {/* Action Footer */}
      <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-border/70 pt-2.5">
        <div className="flex flex-wrap items-center gap-1.5">
          <Button variant={isPlaying ? 'default' : 'secondary'} size="xs" onClick={onPlay}>
            {isPlaying ? <Pause className="h-3 w-3" /> : <Play className="h-3 w-3" />}
            <span>{isPlaying ? labels.pause : labels.play}</span>
          </Button>
          {onLockSeed && track.seed != null && (
            <Button
              variant="outline"
              size="xs"
              data-testid={`btn-lock-seed-${track.id}`}
              onClick={() => onLockSeed(track)}
              className={cn(
                seedLocked
                  ? 'border-[#4ADE80]/60 bg-[#4ADE80]/12 text-[#15803d] dark:text-[#4ADE80]'
                  : 'hover:border-[#4ADE80]/45',
              )}
            >
              <PixelSeedLock locked={seedLocked} size={11} />
              <span>{labels.lockSeed || (t ? t('studio.lockSeed') : 'Seed Lock')}</span>
            </Button>
          )}
          {onRetake && track.session_id && (
            <Button
              variant="outline"
              size="xs"
              data-testid={`btn-retake-track-${track.id}`}
              onClick={() => onRetake(track)}
            >
              <Scissors className="h-3 w-3" />
              <span>{retakeButtonLabel}</span>
            </Button>
          )}
          {onUseAsStyleRef && !isSfxTrack && track.audio_path && (
            <Button
              variant="outline"
              size="xs"
              data-testid="btn-track-style-ref"
              onClick={() => onUseAsStyleRef(track)}
            >
              <AudioLines className="h-3 w-3" />
              <span>
                {labels.useAsStyleRef ||
                  (t ? t('reverse.useAsStyleRef') : locale === 'zh-CN' ? '反推参考' : 'Style Ref')}
              </span>
            </Button>
          )}
          {onOpenInPro && labels.openInPro && (
            <Button variant="outline" size="xs" onClick={onOpenInPro}>
              <SlidersHorizontal className="h-3 w-3" />
              <span>{labels.openInPro}</span>
            </Button>
          )}
        </div>

        <div className="flex items-center gap-1">
          <Button variant="outline" size="xs" onClick={onExport}>
            <Download className="h-3 w-3" />
            <span>{labels.export}</span>
          </Button>
          <Button
            variant="ghost"
            size="icon"
            className="h-7 w-7 text-muted-foreground hover:bg-destructive/10 hover:text-destructive"
            onClick={onDelete}
            aria-label={labels.delete}
            title={labels.delete}
          >
            <Trash2 className="h-3.5 w-3.5" />
          </Button>
        </div>
      </div>
    </div>
  );
}
