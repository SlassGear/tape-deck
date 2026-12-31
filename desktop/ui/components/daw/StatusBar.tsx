import React, { useEffect, useId, useLayoutEffect, useMemo, useRef, useState } from 'react';
import {
  AudioLines,
  Cloud,
  CloudOff,
  Cpu,
  FileMusic,
  Loader2,
  Mic2,
  Music,
  Play,
  RefreshCw,
  Repeat,
  Settings2,
  SlidersHorizontal,
  TriangleAlert,
  X,
  Zap,
} from 'lucide-react';
import { jobText, pickLocalized } from '../../i18n';
import { creationModeOf } from '../../studio/compositionOps';
import { classifyEngineStatus, formatMissingEngineParts } from '../../studio/EngineStatusBanner';
import { durationLabel, keyLabel } from '../../studio/recipeInfo';
import type { AppState, JobRecord, Locale, ModularComposition } from '../../types';
import { cn } from '../ui/cn';

export interface StatusBarProps {
  state: AppState;
  locale: Locale;
  t: (key: string, vars?: Record<string, string | number>) => string;
  activeTab: 'studio' | 'works' | 'library' | 'settings';
  studioMode: 'simple' | 'pro' | 'reverse';
  composition: ModularComposition;
  runningJob?: JobRecord;
  waitingJobs: number;
  warningsCount?: number;
  modifiedCount?: number;
  startingEngine?: boolean;
  onStartEngine?: () => void | Promise<void>;
  onOpenEngineSettings: () => void;
  onCancelJob?: (jobId: string) => void;
  onRefreshLibrary?: () => void;
  onOpenWarnings?: () => void;
  onOpenModifiedSettings?: () => void;
}

interface StatusPopoverProps {
  align?: 'left' | 'right' | 'center';
  flushLeft?: boolean;
  triggerTestId?: string;
  triggerLabel: string;
  triggerTitle?: string;
  triggerClassName?: string;
  trigger: (open: boolean) => React.ReactNode;
  children: (close: () => void) => React.ReactNode;
  panelWidthClass?: string;
}

/**
 * Self-contained fixed viewport-clamped popover that opens UPWARD above the docked status bar.
 * Coordinates with InfoPopover via the shared `tape-deck:info-popover-open` window event.
 */
function StatusPopover({
  align = 'left',
  flushLeft = false,
  triggerTestId,
  triggerLabel,
  triggerTitle,
  triggerClassName,
  trigger,
  children,
  panelWidthClass = 'w-68',
}: StatusPopoverProps): React.ReactElement {
  const [open, setOpen] = useState(false);
  const [pos, setPos] = useState<{ left: number; top: number }>({ left: -9999, top: -9999 });
  const rootRef = useRef<HTMLSpanElement | null>(null);
  const triggerRef = useRef<HTMLButtonElement | null>(null);
  const panelRef = useRef<HTMLDivElement | null>(null);
  const panelId = useId();

  useLayoutEffect(() => {
    if (!open) return;
    const trEl = triggerRef.current;
    const panelEl = panelRef.current;
    if (!trEl || !panelEl) return;

    const tr = trEl.getBoundingClientRect();
    const pr = panelEl.getBoundingClientRect();
    const pad = 8;
    const gap = 6;

    let left =
      align === 'left'
        ? tr.left
        : align === 'center'
          ? tr.left + tr.width / 2 - pr.width / 2
          : tr.right - pr.width;
    left = Math.max(pad, Math.min(left, window.innerWidth - pr.width - pad));

    const above = tr.top - pr.height - gap;
    const below = tr.bottom + gap;
    const top =
      above >= pad
        ? above
        : below + pr.height <= window.innerHeight - pad
          ? below
          : Math.max(pad, window.innerHeight - pr.height - pad);

    setPos({ left, top });
  }, [open, align]);

  useEffect(() => {
    if (!open) return;
    function onPointerDown(e: MouseEvent) {
      const target = e.target as Node;
      if (
        rootRef.current &&
        !rootRef.current.contains(target) &&
        (!panelRef.current || !panelRef.current.contains(target))
      ) {
        setOpen(false);
      }
    }
    function onKeyDown(e: KeyboardEvent) {
      if (e.key === 'Escape') {
        e.preventDefault();
        e.stopPropagation();
        e.stopImmediatePropagation();
        setOpen(false);
        triggerRef.current?.focus();
      }
    }
    function onOtherOpen(e: Event) {
      const detail = (e as CustomEvent<string>).detail;
      if (detail !== panelId) setOpen(false);
    }
    function onResize() {
      setOpen(false);
    }
    function onScroll(e: Event) {
      if (panelRef.current?.contains(e.target as Node)) return;
      setOpen(false);
    }
    document.addEventListener('mousedown', onPointerDown, true);
    document.addEventListener('keydown', onKeyDown, true);
    window.addEventListener('tape-deck:info-popover-open', onOtherOpen);
    window.addEventListener('resize', onResize);
    window.addEventListener('scroll', onScroll, true);
    return () => {
      document.removeEventListener('mousedown', onPointerDown, true);
      document.removeEventListener('keydown', onKeyDown, true);
      window.removeEventListener('tape-deck:info-popover-open', onOtherOpen);
      window.removeEventListener('resize', onResize);
      window.removeEventListener('scroll', onScroll, true);
    };
  }, [open, panelId]);

  function toggle(e: React.MouseEvent) {
    e.stopPropagation();
    const next = !open;
    setOpen(next);
    if (next) {
      window.dispatchEvent(new CustomEvent('tape-deck:info-popover-open', { detail: panelId }));
    }
  }

  return (
    <span ref={rootRef} className="relative inline-flex items-center">
      <button
        ref={triggerRef}
        type="button"
        data-testid={triggerTestId}
        aria-label={triggerLabel}
        aria-expanded={open}
        aria-controls={open ? panelId : undefined}
        title={triggerTitle || triggerLabel}
        onClick={toggle}
        className={cn(
          'inline-flex h-5 items-center gap-1.5 rounded text-[11px] leading-none transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
          flushLeft ? 'pl-0 pr-1.5' : 'px-1.5',
          open ? 'bg-accent text-foreground' : 'text-muted-foreground hover:bg-accent/80 hover:text-foreground',
          triggerClassName,
        )}
      >
        {trigger(open)}
      </button>
      {open && (
        <div
          ref={panelRef}
          id={panelId}
          role="dialog"
          aria-label={triggerLabel}
          data-testid={triggerTestId ? `${triggerTestId}-popover` : undefined}
          style={{ left: pos.left, top: pos.top }}
          onClick={e => e.stopPropagation()}
          className={cn(
            'fixed z-50 max-w-[min(20rem,calc(100vw-1rem))] rounded-lg border border-border bg-popover p-3 text-xs text-popover-foreground shadow-xl',
            panelWidthClass,
          )}
        >
          {children(() => setOpen(false))}
        </div>
      )}
    </span>
  );
}

interface NormalizedGpu {
  name: string;
  usedMb: number;
  totalMb: number;
  pct: number;
  all: Array<{ name: string; usedMb: number; totalMb: number }>;
}

function resolveGpu(state: AppState): NormalizedGpu | null {
  const mem = state.gpu_memory;
  if (Array.isArray(mem) && mem.length > 0) {
    const primary = mem.reduce((a, b) => (b.used_mib > a.used_mib ? b : a), mem[0]);
    const totalMb = Math.max(0, primary.total_mib || 0);
    const usedMb = Math.max(0, primary.used_mib || 0);
    const pct = totalMb > 0 ? Math.min(100, Math.round((usedMb / totalMb) * 100)) : 0;
    return {
      name: primary.name,
      usedMb,
      totalMb,
      pct,
      all: mem.map(g => ({ name: g.name, usedMb: g.used_mib, totalMb: g.total_mib })),
    };
  }
  return null;
}

function extractHost(url?: string | null): string {
  if (!url) return '—';
  try {
    return new URL(url).host || url;
  } catch {
    return url;
  }
}

function computeJobPercent(job: JobRecord): number | null {
  const p = job.progress as (NonNullable<JobRecord['progress']> & { percent?: number }) | undefined;
  if (typeof p?.percent === 'number' && Number.isFinite(p.percent)) {
    return Math.max(0, Math.min(100, Math.round(p.percent)));
  }
  const done = p?.rendered_seconds;
  const total = p?.target_seconds;
  if (typeof done === 'number' && typeof total === 'number' && total > 0 && done > 0) {
    return Math.max(0, Math.min(100, Math.round((done / total) * 100)));
  }
  return null;
}

export function StatusBar({
  state,
  locale,
  t,
  activeTab,
  studioMode,
  composition,
  runningJob,
  waitingJobs,
  warningsCount = 0,
  modifiedCount = 0,
  startingEngine = false,
  onStartEngine,
  onOpenEngineSettings,
  onCancelJob,
  onRefreshLibrary,
  onOpenWarnings,
  onOpenModifiedSettings,
}: StatusBarProps): React.ReactElement {
  // --- Left Zone Data ---
  const engineLifecycle = classifyEngineStatus(state, startingEngine);
  const engineReady = engineLifecycle.kind === 'ready';
  const engineFailed = engineLifecycle.kind === 'failed';
  const engineStarting = engineLifecycle.kind === 'starting';
  const engineDeploying = engineLifecycle.kind === 'deploying';
  const canStartEngine = Boolean(
    (engineLifecycle.kind === 'stopped' || engineLifecycle.kind === 'failed' || engineLifecycle.kind === 'starting') &&
      state.setup.can_start &&
      onStartEngine,
  );
  const needsEngineSetup =
    engineLifecycle.kind === 'partial' ||
    engineLifecycle.kind === 'not-deployed' ||
    engineDeploying;
  const setupHintText =
    engineLifecycle.kind === 'partial'
      ? t('statusBar.setupPartialHint', {
          missing: formatMissingEngineParts(engineLifecycle.missing, t),
        })
      : engineDeploying
        ? t('engineStatus.deploying')
        : t('statusBar.setupNeededHint');
  const engineStatusLabel = state.setup.fixture_mode
    ? t('status.fixture')
    : engineReady
      ? t('status.ready')
      : engineDeploying
        ? t('status.deploying')
        : engineStarting
          ? t('status.warming')
          : engineFailed
            ? t('status.failed')
            : engineLifecycle.kind === 'stopped'
              ? t('status.stopped')
              : t('status.notConfigured');

  const engineEndpoint =
    state.setup.service_host || `http://127.0.0.1:${state.settings.port || 8001}`;
  const recommended = state.setup.hardware?.recommended;

  const gpu = useMemo(() => resolveGpu(state), [state]);
  const vramCritical = Boolean(gpu && gpu.pct > 92);
  const fmtGb = (mb: number) => (mb / 1024).toFixed(1);
  const gpuBarColor = vramCritical
    ? 'bg-destructive'
    : gpu && gpu.pct > 80
      ? 'bg-amber-500'
      : 'bg-emerald-500';

  function renderEngineIcon(inPopover = false): React.ReactNode {
    if (engineStarting || engineDeploying) {
      return (
        <>
          <span aria-hidden="true" className="h-2 w-2 shrink-0 rounded-full bg-amber-500 animate-pulse" />
          {!inPopover && (
            <Loader2 className="h-3 w-3 shrink-0 animate-spin text-warning-foreground" aria-hidden="true" />
          )}
        </>
      );
    }
    if (engineFailed) {
      return (
        <TriangleAlert
          data-testid={inPopover ? undefined : 'status-engine-error-icon'}
          className="h-3.5 w-3.5 shrink-0 text-destructive"
          aria-hidden="true"
        />
      );
    }
    if (!engineReady) {
      return (
        <TriangleAlert
          data-testid={inPopover ? undefined : 'status-engine-alert-icon'}
          className="h-3.5 w-3.5 shrink-0 text-warning-foreground"
          aria-hidden="true"
        />
      );
    }
    if (!inPopover && vramCritical) {
      return (
        <TriangleAlert
          data-testid="status-vram-alert-icon"
          className="h-3.5 w-3.5 shrink-0 text-destructive"
          aria-hidden="true"
        />
      );
    }
    return (
      <>
        <span
          aria-hidden="true"
          className="h-2 w-2 shrink-0 rounded-full bg-emerald-500 shadow-[0_0_5px_rgba(16,185,129,0.55)]"
        />
        {!inPopover && <Cpu className="h-3 w-3 shrink-0 text-foreground/85" aria-hidden="true" />}
      </>
    );
  }

  const libraryStatus = state.library?.status || 'idle';
  const libraryOnlineEnabled = state.settings?.online_library_enabled !== false;
  const libraryRefreshing = libraryStatus === 'refreshing';
  const libraryOffline = !libraryOnlineEnabled || libraryStatus === 'offline';
  const libraryLabel = libraryRefreshing
    ? t('statusBar.libraryRefreshing')
    : libraryOffline
      ? t('statusBar.libraryOffline')
      : t('statusBar.librarySynced');
  const libraryOriginHost = extractHost(state.library?.origin || state.settings?.library_origin);
  const libraryEntriesCount = state.library?.entries?.length ?? 0;

  // --- Center Zone Data ---
  const jobPercent = runningJob ? computeJobPercent(runningJob) : null;
  const jobStage = runningJob?.progress?.stage;
  const jobStageLabel = (() => {
    if (!runningJob) return '';
    if (jobStage) {
      const k = `job.stage.${jobStage}`;
      const translated = t(k);
      if (translated !== k) return translated;
    }
    return jobText(t, runningJob, 'label') || t('status.running');
  })();

  const mode = creationModeOf(composition);
  const freestyleLabel = t('statusBar.freestyle');
  const presetName = useMemo(() => {
    if (composition.basePresetId && state.musician?.presets) {
      const found = state.musician.presets.find(p => p.id === composition.basePresetId);
      if (found) return pickLocalized(found.name, locale);
    }
    if (composition.name.trim()) return composition.name.trim();
    return freestyleLabel;
  }, [composition.basePresetId, composition.name, state.musician?.presets, locale, freestyleLabel]);

  const enabledBlocksCount = useMemo(() => {
    const globalEnabled = composition.globalBlocks.filter(b => b.enabled).length;
    const stageEnabled = composition.stages
      .filter(s => s.enabled !== false)
      .reduce((sum, s) => sum + s.blocks.filter(b => b.enabled).length, 0);
    return globalEnabled + stageEnabled;
  }, [composition.globalBlocks, composition.stages]);

  const enabledStagesCount = useMemo(
    () => composition.stages.filter(s => s.enabled !== false).length,
    [composition.stages],
  );

  const ModeIcon =
    studioMode === 'reverse'
      ? AudioLines
      : mode === 'vocal'
        ? Mic2
        : mode === 'sfx'
          ? Zap
          : Music;

  // --- Right Zone Data ---
  const hasLoop = Boolean(composition.loopMode);
  const hasScore = Boolean(composition.score?.trim());

  return (
    <aside
      aria-label={t('statusBar.ariaLabel')}
      data-testid="status-bar"
      className="flex h-7 shrink-0 items-center justify-between gap-2 border-t border-border bg-muted/75 px-5 text-[11px] text-muted-foreground select-none"
    >
      {/* 1. LEFT ZONE: Unified Engine + GPU VRAM Status · Online Library */}
      <div className="flex min-w-0 shrink-0 items-center gap-1">
        {/* Unified Engine + GPU VRAM Pill (no "ACE-Music" text on bar or hover; details & VRAM live in the same upward popup) */}
        <StatusPopover
          align="left"
          flushLeft
          panelWidthClass="w-72"
          triggerTestId="status-engine-btn"
          triggerLabel={
            gpu
              ? `${engineStatusLabel} · GPU ${gpu.name}: ${fmtGb(gpu.usedMb)}/${Math.round(gpu.totalMb / 1024)}G`
              : engineStatusLabel
          }
          triggerTitle={
            gpu
              ? `${engineStatusLabel} · ${gpu.name} ${fmtGb(gpu.usedMb)} / ${fmtGb(gpu.totalMb)} GB (${gpu.pct}%)`
              : engineStatusLabel
          }
          triggerClassName={
            engineFailed || vramCritical
              ? 'text-destructive'
              : !engineReady
                ? 'text-warning-foreground'
                : undefined
          }
          trigger={() => (
            <>
              {renderEngineIcon(false)}
              {gpu && (
                <>
                  <span
                    aria-hidden="true"
                    className="inline-flex h-1.5 w-9 overflow-hidden rounded-full border border-border/70 bg-muted"
                  >
                    <span
                      className={cn('h-full rounded-full transition-all duration-300', gpuBarColor)}
                      style={{ width: `${Math.max(4, gpu.pct)}%` }}
                    />
                  </span>
                  <span
                    className={cn(
                      'font-mono text-[10px] tabular-nums',
                      vramCritical ? 'font-semibold text-destructive' : 'text-foreground/90',
                    )}
                  >
                    {fmtGb(gpu.usedMb)}/{Math.round(gpu.totalMb / 1024)}G
                  </span>
                </>
              )}
            </>
          )}
        >
          {close => (
            <div className="space-y-2.5">
              {/* Engine Status */}
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2 font-semibold text-foreground">
                  {renderEngineIcon(true)}
                  <span>{t('statusBar.engineDetailTitle')}</span>
                </div>
                <span
                  className={cn(
                    'rounded-full px-1.5 py-0.5 text-[10px] font-medium',
                    engineReady
                      ? 'bg-action/15 text-action-text'
                      : engineFailed
                        ? 'bg-destructive/15 text-destructive'
                        : 'bg-warning/15 text-warning-foreground',
                  )}
                >
                  {engineStatusLabel}
                </span>
              </div>

              <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-[11px]">
                <dt className="text-muted-foreground">{t('statusBar.service')}</dt>
                <dd className="truncate text-right font-mono text-foreground">
                  {state.setup.service_readiness || (state.setup.service_running ? 'running' : 'stopped')}
                </dd>

                <dt className="text-muted-foreground">{t('statusBar.endpoint')}</dt>
                <dd className="truncate text-right font-mono text-foreground" title={engineEndpoint}>
                  {engineEndpoint}
                </dd>

                <dt className="text-muted-foreground">{t('statusBar.precision')}</dt>
                <dd className="truncate text-right font-mono text-foreground">
                  {state.settings.precision || recommended?.precision || 'auto'}
                  {state.settings.staged ? ` · ${t('statusBar.staged')}` : ''}
                </dd>

                {recommended?.runtime && (
                  <>
                    <dt className="text-muted-foreground">{t('statusBar.runtime')}</dt>
                    <dd className="truncate text-right font-mono text-foreground">{recommended.runtime}</dd>
                  </>
                )}

                {state.engine_capabilities?.version && (
                  <>
                    <dt className="text-muted-foreground">{t('statusBar.version')}</dt>
                    <dd className="truncate text-right font-mono text-foreground">
                      {state.engine_capabilities.version}
                    </dd>
                  </>
                )}
              </dl>

              {/* GPU VRAM Telemetry (merged inside the same popup) */}
              {gpu && (
                <div className="space-y-2 border-t border-border/70 pt-2.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="flex items-center gap-1.5 font-semibold text-foreground">
                      <Cpu className="h-3.5 w-3.5 text-muted-foreground" />
                      <span className="truncate">{t('statusBar.gpuDetailTitle')}</span>
                    </span>
                    <span className="shrink-0 font-mono text-[11px] font-medium tabular-nums text-foreground">
                      {gpu.pct}%
                    </span>
                  </div>

                  <div className="truncate text-[11px] text-muted-foreground" title={gpu.name}>
                    {gpu.name}
                  </div>

                  <div className="space-y-1">
                    <div className="h-2 w-full overflow-hidden rounded-full border border-border/70 bg-muted">
                      <div
                        className={cn('h-full rounded-full transition-all duration-300', gpuBarColor)}
                        style={{ width: `${Math.max(2, gpu.pct)}%` }}
                      />
                    </div>
                    <div className="flex items-center justify-between font-mono text-[10px] text-muted-foreground tabular-nums">
                      <span>
                        {t('statusBar.vramUsage', {
                          used: fmtGb(gpu.usedMb),
                          total: fmtGb(gpu.totalMb),
                        })}
                      </span>
                    </div>
                  </div>

                  {gpu.all.length > 1 && (
                    <div className="space-y-1 border-t border-border/70 pt-2">
                      {gpu.all.map((g, idx) => (
                        <div key={`${g.name}-${idx}`} className="flex items-center justify-between gap-2 text-[10px]">
                          <span className="truncate text-muted-foreground">{g.name}</span>
                          <span className="shrink-0 font-mono tabular-nums text-foreground">
                            {fmtGb(g.usedMb)}/{fmtGb(g.totalMb)}G
                          </span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}

              {canStartEngine ? (
                <div className="space-y-1.5">
                  <button
                    type="button"
                    data-testid="status-engine-start-btn"
                    disabled={engineStarting}
                    onClick={() => {
                      void onStartEngine?.();
                    }}
                    className="flex w-full items-center justify-center gap-1.5 rounded-md bg-action px-2.5 py-1.5 text-[11px] font-medium text-action-foreground transition-colors hover:bg-action/90 disabled:opacity-60 cursor-pointer disabled:cursor-not-allowed"
                  >
                    {engineStarting ? (
                      <>
                        <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                        <span>{t('statusBar.startingEngine')}</span>
                      </>
                    ) : (
                      <>
                        <Play className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>{engineFailed ? t('engineStatus.retryStartBtn') : t('statusBar.startEngine')}</span>
                      </>
                    )}
                  </button>
                  {engineFailed && (
                    <button
                      type="button"
                      data-testid="status-engine-open-settings"
                      onClick={() => {
                        close();
                        onOpenEngineSettings();
                      }}
                      className="flex w-full items-center justify-center gap-1.5 rounded-md border border-border bg-secondary px-2.5 py-1.5 text-[11px] font-medium text-secondary-foreground transition-colors hover:bg-accent hover:text-accent-foreground cursor-pointer"
                    >
                      <Settings2 className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>{t('engineStatus.checkLogsBtn')}</span>
                    </button>
                  )}
                </div>
              ) : needsEngineSetup ? (
                <div className="space-y-2">
                  <p
                    data-testid="status-engine-setup-hint"
                    className="rounded-md border border-warning/35 bg-warning/10 px-2.5 py-1.5 text-[11px] leading-snug text-warning-foreground"
                  >
                    {setupHintText}
                  </p>
                  <button
                    type="button"
                    data-testid="status-engine-open-settings"
                    onClick={() => {
                      close();
                      onOpenEngineSettings();
                    }}
                    className="flex w-full items-center justify-center gap-1.5 rounded-md border border-border bg-secondary px-2.5 py-1.5 text-[11px] font-medium text-secondary-foreground transition-colors hover:bg-accent hover:text-accent-foreground cursor-pointer"
                  >
                    <Settings2 className="h-3.5 w-3.5" />
                    <span>{t('statusBar.setupEngine')}</span>
                  </button>
                </div>
              ) : (
                <button
                  type="button"
                  data-testid="status-engine-open-settings"
                  onClick={() => {
                    close();
                    onOpenEngineSettings();
                  }}
                  className="flex w-full items-center justify-center gap-1.5 rounded-md border border-border bg-secondary px-2.5 py-1.5 text-[11px] font-medium text-secondary-foreground transition-colors hover:bg-accent hover:text-accent-foreground cursor-pointer"
                >
                  <Settings2 className="h-3.5 w-3.5" />
                  <span>{t('statusBar.openEngine')}</span>
                </button>
              )}
            </div>
          )}
        </StatusPopover>

        <span aria-hidden="true" className="h-3 w-px bg-border/80" />

        {/* Online Library Cloud Indicator */}
        <StatusPopover
          align="left"
          triggerTestId="status-library-btn"
          triggerLabel={libraryLabel}
          triggerTitle={`${libraryLabel} · ${libraryOriginHost}`}
          trigger={() => (
            <>
              <span className="relative inline-flex items-center">
                {libraryRefreshing ? (
                  <Loader2 className="h-3 w-3 animate-spin text-foreground" aria-hidden="true" />
                ) : libraryOffline ? (
                  <CloudOff className="h-3 w-3 text-muted-foreground" aria-hidden="true" />
                ) : (
                  <Cloud className="h-3 w-3 text-foreground/85" aria-hidden="true" />
                )}
                <span
                  aria-hidden="true"
                  className={cn(
                    'ml-1 h-1.5 w-1.5 rounded-full',
                    libraryRefreshing
                      ? 'bg-amber-500 animate-pulse'
                      : libraryOffline
                        ? 'bg-muted-foreground/60'
                        : 'bg-emerald-500',
                  )}
                />
              </span>
              <span className="hidden sm:inline">{libraryLabel}</span>
            </>
          )}
        >
          {close => (
            <div className="space-y-2.5">
              <div className="flex items-center justify-between gap-2">
                <span className="flex items-center gap-1.5 font-semibold text-foreground">
                  {libraryOffline ? (
                    <CloudOff className="h-3.5 w-3.5 text-muted-foreground" />
                  ) : (
                    <Cloud className="h-3.5 w-3.5 text-action-text" />
                  )}
                  <span>{t('statusBar.libraryDetailTitle')}</span>
                </span>
                <span className="rounded-full bg-muted px-1.5 py-0.5 text-[10px] font-medium text-foreground">
                  {libraryLabel}
                </span>
              </div>

              <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-[11px]">
                <dt className="text-muted-foreground">{t('statusBar.origin')}</dt>
                <dd className="truncate text-right font-mono text-foreground" title={state.library?.origin}>
                  {libraryOriginHost}
                </dd>

                <dt className="text-muted-foreground">{t('statusBar.entries')}</dt>
                <dd className="text-right font-mono tabular-nums text-foreground">
                  {libraryEntriesCount}
                  <span className="ml-1 text-[10px] text-muted-foreground">
                    (
                    {t('statusBar.entriesBreakdown', {
                      online: state.library?.online_count ?? 0,
                      bundled: state.library?.bundled_count ?? 0,
                    })}
                    )
                  </span>
                </dd>

                <dt className="text-muted-foreground">{t('statusBar.connectionStatus')}</dt>
                <dd className="text-right font-mono text-foreground">{libraryStatus}</dd>
              </dl>

              {state.library?.last_error && (
                <p className="rounded-md border border-warning/35 bg-warning/10 px-2 py-1 text-[10px] text-warning-foreground">
                  {state.library.last_error}
                </p>
              )}

              {onRefreshLibrary && (
                <button
                  type="button"
                  disabled={libraryRefreshing}
                  onClick={() => {
                    onRefreshLibrary();
                    close();
                  }}
                  className="flex w-full items-center justify-center gap-1.5 rounded-md border border-border bg-secondary px-2.5 py-1.5 text-[11px] font-medium text-secondary-foreground transition-colors hover:bg-accent hover:text-accent-foreground disabled:opacity-50 cursor-pointer"
                >
                  <RefreshCw className={cn('h-3.5 w-3.5', libraryRefreshing && 'animate-spin')} />
                  <span>{t('statusBar.refreshLibrary')}</span>
                </button>
              )}
            </div>
          )}
        </StatusPopover>
      </div>

      {/* 2. CENTER ZONE: Live Job Progress OR Studio Recipe Pulse + Warnings */}
      <div className="flex min-w-0 flex-1 items-center justify-center gap-2 overflow-hidden">
        {runningJob ? (
          <div
            data-testid="status-job-progress"
            className="inline-flex min-w-0 max-w-full items-center gap-2 rounded-full border border-action/35 bg-card/85 px-2.5 py-0.5 text-foreground"
          >
            <Loader2 className="h-3 w-3 shrink-0 animate-spin text-action-text" aria-hidden="true" />
            <span className="truncate font-medium" title={jobText(t, runningJob, 'message') || jobStageLabel}>
              {jobStageLabel}
            </span>

            {/* Graphical Mini Progress Bar */}
            <span
              aria-hidden="true"
              className="inline-flex h-1.5 w-16 shrink-0 overflow-hidden rounded-full bg-muted sm:w-24"
            >
              {jobPercent !== null ? (
                <span
                  className="h-full rounded-full bg-action transition-all duration-300"
                  style={{ width: `${Math.max(5, jobPercent)}%` }}
                />
              ) : (
                <span className="h-full w-2/5 animate-pulse rounded-full bg-action/80" />
              )}
            </span>

            {jobPercent !== null && (
              <span className="shrink-0 font-mono text-[10px] tabular-nums text-muted-foreground">
                {jobPercent}%
              </span>
            )}

            {waitingJobs > 0 && (
              <span className="shrink-0 rounded bg-muted px-1 py-0.25 font-mono text-[10px] text-muted-foreground">
                {t('statusBar.queueCount', { count: waitingJobs })}
              </span>
            )}

            {onCancelJob && (
              <button
                type="button"
                onClick={() => onCancelJob(runningJob.id)}
                title={t('status.cancel')}
                aria-label={t('status.cancel')}
                className="inline-flex h-4 w-4 shrink-0 items-center justify-center rounded-full text-muted-foreground transition-colors hover:bg-destructive/15 hover:text-destructive cursor-pointer"
              >
                <X className="h-3 w-3" />
              </button>
            )}
          </div>
        ) : activeTab === 'studio' ? (
          <div
            data-testid="status-recipe-summary"
            className="flex min-w-0 items-center gap-1.5 overflow-hidden text-[11px]"
          >
            <ModeIcon className="h-3 w-3 shrink-0 text-foreground/80" aria-hidden="true" />
            <span
              className="max-w-36 truncate font-medium text-foreground"
              title={presetName}
            >
              {presetName}
            </span>

            {mode !== 'sfx' && composition.bpm && (
              <span className="hidden shrink-0 rounded bg-card/80 px-1.5 py-0.25 font-mono text-[10px] text-foreground/90 border border-border/60 sm:inline">
                {composition.bpm} BPM
              </span>
            )}

            {mode !== 'sfx' && composition.keyscale && (
              <span className="hidden shrink-0 rounded bg-card/80 px-1.5 py-0.25 text-[10px] text-foreground/90 border border-border/60 md:inline">
                {keyLabel(composition.keyscale, locale, t)}
              </span>
            )}

            <span className="shrink-0 rounded bg-card/80 px-1.5 py-0.25 font-mono text-[10px] text-foreground/90 border border-border/60">
              {durationLabel(composition.duration, t)}
            </span>

            {studioMode === 'pro' && (
              <>
                <span className="hidden shrink-0 text-[10px] text-muted-foreground lg:inline">
                  {t('statusBar.blocksCount', { count: enabledBlocksCount })}
                </span>
                <span aria-hidden="true" className="hidden text-muted-foreground/50 lg:inline">
                  ·
                </span>
                <span className="hidden shrink-0 text-[10px] text-muted-foreground lg:inline">
                  {t('statusBar.stagesCount', { count: enabledStagesCount })}
                </span>
              </>
            )}
          </div>
        ) : null}

        {/* Warnings Badge */}
        {warningsCount > 0 && (
          <button
            type="button"
            data-testid="status-warnings-btn"
            onClick={onOpenWarnings}
            title={t('statusBar.warningsTitle', { count: warningsCount })}
            className="inline-flex h-5 shrink-0 items-center gap-1 rounded-full border border-warning/40 bg-warning/15 px-1.5 text-[10px] font-medium text-warning-foreground transition-colors hover:bg-warning/25 cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            <TriangleAlert className="h-3 w-3 shrink-0" aria-hidden="true" />
            <span className="font-mono tabular-nums">{warningsCount}</span>
          </button>
        )}
      </div>

      {/* 3. RIGHT ZONE: Modified * · Loop / Score Badges · Shortcut */}
      <div className="flex shrink-0 items-center gap-1.5">
        {modifiedCount > 0 && (
          <StatusPopover
            align="right"
            triggerTestId="status-modified-indicator"
            triggerLabel={t('statusBar.modifiedSummary', { count: modifiedCount })}
            triggerTitle={t('statusBar.modifiedSummary', { count: modifiedCount })}
            triggerClassName="gap-1 border border-destructive/30 bg-destructive/10 text-foreground hover:bg-destructive/15"
            trigger={() => (
              <>
                <span aria-hidden="true" className="modified-star text-xs font-bold leading-none">
                  *
                </span>
                <SlidersHorizontal className="h-3 w-3 shrink-0 text-foreground/85" aria-hidden="true" />
                <span className="font-mono text-[10px] tabular-nums text-foreground">{modifiedCount}</span>
              </>
            )}
          >
            {close => (
              <div className="space-y-2.5">
                <div className="flex items-center gap-1.5 font-semibold text-foreground">
                  <span className="modified-star text-sm font-bold leading-none">*</span>
                  <span>{t('statusBar.modifiedSummary', { count: modifiedCount })}</span>
                </div>
                <p className="text-[11px] leading-relaxed text-muted-foreground">
                  {t('statusBar.modifiedHint')}
                </p>
                {onOpenModifiedSettings && (
                  <button
                    type="button"
                    onClick={() => {
                      close();
                      onOpenModifiedSettings();
                    }}
                    className="flex w-full items-center justify-center gap-1.5 rounded-md border border-border bg-secondary px-2.5 py-1.5 text-[11px] font-medium text-secondary-foreground transition-colors hover:bg-accent hover:text-accent-foreground cursor-pointer"
                  >
                    <SlidersHorizontal className="h-3.5 w-3.5" />
                    <span>{t('statusBar.openOutput')}</span>
                  </button>
                )}
              </div>
            )}
          </StatusPopover>
        )}

        {hasLoop && (
          <span
            data-testid="status-loop-badge"
            className="inline-flex h-5 items-center gap-1 rounded border border-action/35 bg-action/10 px-1.5 text-[10px] font-medium text-action-text"
          >
            <Repeat className="h-2.5 w-2.5 shrink-0" aria-hidden="true" />
            <span>{t('statusBar.loopActive')}</span>
          </span>
        )}

        {hasScore && (
          <span
            data-testid="status-score-badge"
            className="inline-flex h-5 items-center gap-1 rounded border border-border bg-card/85 px-1.5 text-[10px] font-medium text-foreground"
          >
            <FileMusic className="h-2.5 w-2.5 shrink-0" aria-hidden="true" />
            <span>{t('statusBar.scoreActive')}</span>
          </span>
        )}

        <span
          className="hidden items-center pl-1 font-mono text-[10px] text-muted-foreground/90 md:inline-flex"
          title={t('statusBar.shortcut')}
        >
          {t('statusBar.shortcut')}
        </span>
      </div>
    </aside>
  );
}
