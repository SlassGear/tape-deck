import React, { useEffect, useRef, useState } from 'react';
import {
  Activity,
  AlertTriangle,
  AudioWaveform,
  CheckCircle2,
  Film,
  FolderOpen,
  Loader2,
  Square,
  X,
} from 'lucide-react';
import type { ExportVideoResult, TrackRecord } from '../../types';
import { Button } from '../ui/Button';
import { SegmentedTabs } from '../ui/Tabs';
import { cn } from '../ui/cn';

export interface ExportVideoDialogProps {
  open: boolean;
  track: TrackRecord | null;
  t: (key: string, vars?: Record<string, string | number>) => string;
  onClose: () => void;
  onExported?: (result: ExportVideoResult) => void;
}

type VideoStyle = 'waveform' | 'spectrum' | 'black';
type VideoResolution = '1280x720' | '1920x1080';

function formatBytes(bytes?: number): string {
  if (!bytes || !Number.isFinite(bytes)) return '';
  if (bytes >= 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  return `${Math.max(1, Math.round(bytes / 1024))} KB`;
}

export function ExportVideoDialog({
  open,
  track,
  t,
  onClose,
  onExported,
}: ExportVideoDialogProps): React.ReactElement | null {
  const panelRef = useRef<HTMLDivElement | null>(null);
  const previousActiveRef = useRef<HTMLElement | null>(null);
  const [style, setStyle] = useState<VideoStyle>('waveform');
  const [resolution, setResolution] = useState<VideoResolution>('1280x720');
  const [outputPath, setOutputPath] = useState<string>('');
  const [exporting, setExporting] = useState(false);
  const [result, setResult] = useState<ExportVideoResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  const exportingRef = useRef(exporting);
  const onCloseRef = useRef(onClose);
  exportingRef.current = exporting;
  onCloseRef.current = onClose;

  useEffect(() => {
    if (!open || !track) return;
    setStyle('waveform');
    setResolution('1280x720');
    setOutputPath('');
    setResult(null);
    setError(null);
  }, [open, track?.id]);

  const isDialogActive = Boolean(open && track);

  useEffect(() => {
    if (!isDialogActive) return;
    previousActiveRef.current = document.activeElement as HTMLElement | null;

    const getFocusable = (): HTMLElement[] => {
      const root = panelRef.current;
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
        panelRef.current?.focus();
      }
    });

    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !exportingRef.current) {
        e.preventDefault();
        onCloseRef.current();
        return;
      }
      if (e.key === 'Tab') {
        const focusables = getFocusable();
        if (focusables.length === 0) {
          e.preventDefault();
          panelRef.current?.focus();
          return;
        }
        const first = focusables[0];
        const last = focusables[focusables.length - 1];
        const active = document.activeElement as HTMLElement | null;
        const inside = active ? Boolean(panelRef.current?.contains(active)) : false;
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
  }, [isDialogActive]);

  if (!open || !track) return null;

  const styles: Array<{ id: VideoStyle; icon: typeof AudioWaveform; titleKey: string; descKey: string }> = [
    {
      id: 'waveform',
      icon: AudioWaveform,
      titleKey: 'video.style.waveform',
      descKey: 'video.style.waveformDesc',
    },
    {
      id: 'spectrum',
      icon: Activity,
      titleKey: 'video.style.spectrum',
      descKey: 'video.style.spectrumDesc',
    },
    {
      id: 'black',
      icon: Square,
      titleKey: 'video.style.black',
      descKey: 'video.style.blackDesc',
    },
  ];

  const handleChooseOutput = async () => {
    const base = (track.filename || track.title || 'track').replace(/\.[^.]+$/, '');
    const picked = await window.aceStudio.choose('saveVideo', { defaultName: `${base}.mp4` });
    if (picked) setOutputPath(picked);
  };

  const handleExport = async () => {
    if (exporting) return;
    setExporting(true);
    setResult(null);
    setError(null);
    try {
      const res = await window.aceStudio.call<ExportVideoResult>('track.exportVideo', {
        track_id: track.id,
        output_path: outputPath.trim() || undefined,
        style,
        resolution,
      });
      setResult(res);
      onExported?.(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setExporting(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="export-video-dialog-title"
      data-testid="export-video-dialog"
    >
      <div
        className="fixed inset-0 bg-black/55 backdrop-blur-[1px]"
        onClick={() => {
          if (!exporting) onClose();
        }}
        aria-hidden="true"
      />

      <div
        ref={panelRef}
        tabIndex={-1}
        className="daw-rack-panel daw-stage-enter relative z-10 w-full max-w-lg overflow-hidden rounded-xl border border-border bg-card text-card-foreground shadow-2xl outline-none"
      >
        {/* Header */}
        <div className="flex items-start justify-between gap-3 border-b border-border px-5 py-4">
          <div className="flex min-w-0 items-start gap-2.5">
            <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-border bg-secondary text-foreground">
              <Film className="h-4 w-4" />
            </div>
            <div className="min-w-0">
              <h2 id="export-video-dialog-title" className="text-sm font-semibold tracking-tight text-foreground">
                {t('video.dialogTitle')}
              </h2>
              <p className="mt-0.5 truncate text-xs text-muted-foreground" title={track.title}>
                {track.title} · {t('video.dialogSubtitle')}
              </p>
            </div>
          </div>
          <button
            type="button"
            disabled={exporting}
            aria-label={t('retake.cancelBtn')}
            onClick={() => {
              if (!exporting) onClose();
            }}
            className="inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-md text-muted-foreground transition-colors hover:bg-accent hover:text-foreground cursor-pointer disabled:opacity-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Body */}
        <div className="space-y-4 p-5">
          {/* Style Picker */}
          <div className="space-y-2">
            <span className="block text-xs font-medium text-foreground">{t('video.styleLabel')}</span>
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
              {styles.map(({ id, icon: Icon, titleKey, descKey }) => {
                const active = style === id;
                return (
                  <button
                    key={id}
                    type="button"
                    data-testid={`video-style-${id}`}
                    aria-pressed={active}
                    disabled={exporting}
                    onClick={() => setStyle(id)}
                    className={cn(
                      'flex flex-col items-start gap-1 rounded-lg border p-3 text-left transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
                      active
                        ? 'border-selected-border bg-selected text-selected-foreground'
                        : 'border-border bg-background text-foreground hover:bg-accent/60',
                    )}
                  >
                    <Icon className="h-4 w-4 shrink-0" />
                    <span className="text-xs font-semibold">{t(titleKey)}</span>
                    <span
                      className={cn(
                        'text-[11px] leading-snug',
                        active ? 'opacity-85' : 'text-muted-foreground',
                      )}
                    >
                      {t(descKey)}
                    </span>
                  </button>
                );
              })}
            </div>
          </div>

          {/* Resolution Picker */}
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-xs font-medium text-foreground">{t('video.resolutionLabel')}</span>
            <SegmentedTabs<VideoResolution>
              value={resolution}
              onValueChange={v => {
                if (!exporting) setResolution(v);
              }}
              items={[
                { value: '1280x720', label: '1280×720 (720p)', testId: 'video-res-720p' },
                { value: '1920x1080', label: '1920×1080 (1080p)', testId: 'video-res-1080p' },
              ]}
            />
          </div>

          {/* Optional Output Path */}
          <div className="space-y-1.5">
            <div className="flex items-center justify-between gap-2">
              <span className="text-xs font-medium text-foreground">{t('video.outputLabel')}</span>
              <Button
                type="button"
                variant="outline"
                size="xs"
                data-testid="btn-choose-video-path"
                disabled={exporting}
                onClick={() => void handleChooseOutput()}
              >
                <FolderOpen className="h-3 w-3" />
                <span>{t('video.choosePathBtn')}</span>
              </Button>
            </div>
            <p className="truncate rounded-md border border-border/80 bg-muted/40 px-2.5 py-1.5 font-mono text-[11px] text-muted-foreground">
              {outputPath || t('video.outputAutoHint')}
            </p>
          </div>

          {/* Success Result */}
          {result && (
            <div
              data-testid="export-video-result"
              className="space-y-2 rounded-lg border border-action/40 bg-action/10 p-3 text-xs"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="inline-flex items-center gap-1.5 font-semibold text-foreground">
                  <CheckCircle2 className="h-4 w-4 text-action-text" />
                  <span>{t('video.exportedTitle')}</span>
                </span>
                <span className="font-mono text-[11px] text-muted-foreground">
                  {[result.resolution, formatBytes(result.size_bytes)].filter(Boolean).join(' · ')}
                </span>
              </div>
              <p className="break-all font-mono text-[11px] text-foreground/90">
                {result.video_path}
              </p>
              <Button
                type="button"
                variant="outline"
                size="xs"
                data-testid="btn-reveal-exported-video"
                onClick={() => void window.aceStudio.reveal(result.video_path)}
              >
                <FolderOpen className="h-3 w-3" />
                <span>{t('video.openFolderBtn')}</span>
              </Button>
            </div>
          )}

          {error && (
            <div
              role="alert"
              data-testid="export-video-error"
              className="flex items-start gap-2 rounded-lg border border-destructive/35 bg-destructive/10 px-3 py-2 text-xs text-destructive"
            >
              <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
              <span>{error}</span>
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="flex items-center justify-end gap-2 border-t border-border bg-muted/25 px-5 py-3.5">
          <Button type="button" variant="outline" size="sm" disabled={exporting} onClick={onClose}>
            {t('retake.cancelBtn')}
          </Button>
          <Button
            type="button"
            variant="action"
            size="sm"
            data-testid="btn-confirm-export-video"
            disabled={exporting}
            onClick={() => void handleExport()}
          >
            {exporting ? (
              <>
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
                <span>{t('video.exportingBtn')}</span>
              </>
            ) : (
              <>
                <Film className="h-3.5 w-3.5" />
                <span>{t('video.exportBtn')}</span>
              </>
            )}
          </Button>
        </div>
      </div>
    </div>
  );
}
