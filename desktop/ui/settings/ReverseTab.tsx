import React, { useEffect, useState } from 'react';
import {
  Activity,
  ArrowDown,
  ArrowUp,
  AudioLines,
  CheckCircle2,
  Cpu,
  Download,
  GripVertical,
  Loader2,
  RefreshCw,
  Save,
  Sparkles,
  Terminal,
  TriangleAlert,
  Zap,
} from 'lucide-react';
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  cn,
} from '../components/ui';
import { reorderList } from '../dndUtils';
import type {
  AppState,
  ReverseCapabilities,
  ReverseEngineId,
  StudioSettings,
  StyleReverseTestResult,
} from '../types';
import {
  API_GATEWAY_PRESETS,
  DND_MIME_REVERSE_ENGINE,
  SETTINGS_INPUT_CLASS,
  getPrimaryEnabledEngine,
  isReverseEngineId,
  normalizeReverseCli,
  normalizeReverseEnabled,
  normalizeReversePriority,
  type ReverseCliPreference,
} from './types';

export interface ReverseTabProps {
  state: AppState;
  active: boolean;
  form: StudioSettings;
  setForm: React.Dispatch<React.SetStateAction<StudioSettings>>;
  dirty: boolean;
  saving?: boolean;
  onSave: (extra?: Partial<StudioSettings>) => Promise<void> | void;
  t: (key: string, values?: Record<string, string | number>) => string;
}

export function ReverseTab({
  state,
  active,
  form,
  setForm,
  dirty,
  saving = false,
  onSave,
  t,
}: ReverseTabProps) {
  const [capabilities, setCapabilities] = useState<ReverseCapabilities | null>(
    state.setup.reverse_capabilities ?? null,
  );
  const [detectingCapabilities, setDetectingCapabilities] = useState(false);
  const [installingTagger, setInstallingTagger] = useState(false);
  const [taggerError, setTaggerError] = useState<string | null>(null);
  const [testingProvider, setTestingProvider] = useState(false);
  const [providerTestResult, setProviderTestResult] = useState<StyleReverseTestResult | null>(null);
  const [draggingEngineId, setDraggingEngineId] = useState<ReverseEngineId | null>(null);
  const [dragOverEngineId, setDragOverEngineId] = useState<ReverseEngineId | null>(null);
  const [dragBlockedEngineId, setDragBlockedEngineId] = useState<ReverseEngineId | null>(null);

  useEffect(() => {
    if (state.setup.reverse_capabilities) {
      setCapabilities(state.setup.reverse_capabilities);
    }
  }, [state.setup.reverse_capabilities]);

  useEffect(() => {
    if (!active || capabilities) return;
    let cancelled = false;
    window.aceStudio
      .call<ReverseCapabilities>('style.capabilities')
      .then(res => {
        if (!cancelled && res && res.cli && res.tagger) {
          setCapabilities(res);
        }
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [active, capabilities]);

  async function redetectCapabilities() {
    setDetectingCapabilities(true);
    setTaggerError(null);
    try {
      const res = await window.aceStudio.call<ReverseCapabilities>('style.capabilities');
      if (res && res.cli && res.tagger) {
        setCapabilities(res);
      }
    } catch {
      // Keep previous capability state if worker cannot re-scan right now
    } finally {
      setDetectingCapabilities(false);
    }
  }

  async function installOnnxTagger() {
    setInstallingTagger(true);
    setTaggerError(null);
    try {
      const res = await window.aceStudio.call<
        ReverseCapabilities['tagger'] | { tagger: ReverseCapabilities['tagger'] }
      >('style.installTagger');
      const nextTagger =
        res && typeof res === 'object' && 'tagger' in res && res.tagger
          ? res.tagger
          : (res as ReverseCapabilities['tagger']);
      if (nextTagger && typeof nextTagger === 'object') {
        setCapabilities(prev => ({
          cli: prev?.cli || { available: [], preferred: null, checked: ['agy', 'claude', 'codex'] },
          tagger: nextTagger,
        }));
      } else {
        await redetectCapabilities();
      }
    } catch (err) {
      setTaggerError(err instanceof Error ? err.message : String(err));
    } finally {
      setInstallingTagger(false);
    }
  }

  async function testReverseProvider() {
    setTestingProvider(true);
    setProviderTestResult(null);
    try {
      const res = await window.aceStudio.call<StyleReverseTestResult>('style.testProvider', {
        provider: 'openai-compatible',
        api_base: (form.style_reverse_api_base || '').trim(),
        api_key: (form.style_reverse_api_key || '').trim() || undefined,
        model: (form.style_reverse_model || '').trim(),
      });
      setProviderTestResult(res);
    } catch (err) {
      setProviderTestResult({
        ok: false,
        message: err instanceof Error ? err.message : String(err),
      });
    } finally {
      setTestingProvider(false);
    }
  }

  const reversePriority = normalizeReversePriority(form.style_reverse_priority);
  const reverseEnabled = normalizeReverseEnabled(form.style_reverse_enabled);
  const primaryEngine = getPrimaryEnabledEngine(reversePriority, reverseEnabled);
  const reverseCli: ReverseCliPreference = normalizeReverseCli(form.style_reverse_cli);

  const availableClis = capabilities?.cli?.available || [];
  const preferredCliId =
    reverseCli !== 'auto' && availableClis.some(c => c.id === reverseCli)
      ? reverseCli
      : capabilities?.cli?.preferred || availableClis[0]?.id || null;
  const taggerInfo = capabilities?.tagger || null;
  const taggerSizeMb = taggerInfo?.model_size_mb || 20;
  const onnxFullyReady = Boolean(taggerInfo?.onnx_ready && taggerInfo?.runtime_ready);
  const taggerIndex = reversePriority.indexOf('local-tagger');

  const headerBadge =
    primaryEngine === 'openai-compatible'
      ? { variant: 'success' as const, label: t('cover.engineOpenaiShort') }
      : primaryEngine === 'local-cli'
        ? { variant: 'success' as const, label: t('cover.engineLocalCliShort') }
        : {
            variant: onnxFullyReady ? ('success' as const) : ('secondary' as const),
            label: t('cover.engineLocalTaggerShort'),
          };

  function updateReversePipeline(
    nextPriority: ReverseEngineId[],
    nextEnabled: Record<ReverseEngineId, boolean>,
  ) {
    const normalizedPriority = normalizeReversePriority(nextPriority);
    const normalizedEnabled = normalizeReverseEnabled(nextEnabled);
    const nextPrimary = getPrimaryEnabledEngine(normalizedPriority, normalizedEnabled);
    setForm(prev => ({
      ...prev,
      style_reverse_priority: normalizedPriority,
      style_reverse_enabled: normalizedEnabled,
      style_reverse_provider: nextPrimary,
    }));
  }

  function moveReverseEngine(fromIdx: number, toIdx: number) {
    if (
      fromIdx < 0 ||
      toIdx < 0 ||
      fromIdx >= reversePriority.length ||
      toIdx >= reversePriority.length ||
      fromIdx === toIdx
    ) {
      return;
    }
    updateReversePipeline(reorderList(reversePriority, fromIdx, toIdx), reverseEnabled);
  }

  function toggleReverseEngine(engineId: ReverseEngineId) {
    if (engineId === 'local-tagger') return;
    const nextEnabled: Record<ReverseEngineId, boolean> = {
      ...reverseEnabled,
      [engineId]: !reverseEnabled[engineId],
    };
    updateReversePipeline(reversePriority, nextEnabled);
    if (engineId === 'openai-compatible') {
      setProviderTestResult(null);
    }
  }

  return (
    <Card>
      <CardHeader className="pb-3">
        <CardTitle className="flex flex-wrap items-center justify-between gap-2">
          <span className="flex items-center gap-2">
            <AudioLines className="h-4 w-4 text-muted-foreground" />
            <span>{t('cover.providerLabel')}</span>
          </span>
          <Badge variant={headerBadge.variant}>{headerBadge.label}</Badge>
        </CardTitle>
        <CardDescription>{t('settings.reverseSubtitle')}</CardDescription>
      </CardHeader>

      <CardContent>
        <div data-testid="settings-extensions-panel" className="space-y-4 text-xs">
          <p className="flex items-center gap-1.5 text-[11px] leading-relaxed text-muted-foreground">
            <GripVertical className="h-3.5 w-3.5 shrink-0 text-muted-foreground/70" />
            <span>{t('cover.priorityHint')}</span>
          </p>

          {/* Style Reverse Engine: Drag-and-Drop Priority Pipeline Rack */}
          <div data-testid="reverse-priority-list" className="space-y-2.5">
            {reversePriority.map((engineId, idx) => {
              const isEnabled = reverseEnabled[engineId];
              const isPrimary = engineId === primaryEngine;
              const isDragging = draggingEngineId === engineId;
              const isDropTarget =
                dragOverEngineId === engineId && draggingEngineId !== engineId;
              const isAlwaysOn = engineId === 'local-tagger';

              const engineTitle =
                engineId === 'local-tagger'
                  ? t('cover.engineLocalTagger')
                  : engineId === 'local-cli'
                    ? t('cover.engineLocalCli')
                    : t('cover.engineOpenai');

              const engineDesc =
                engineId === 'local-tagger'
                  ? t('cover.engineLocalTaggerDesc')
                  : engineId === 'local-cli'
                    ? t('cover.engineLocalCliDesc')
                    : t('cover.engineOpenaiDesc');

              const isBelowLocalTagger =
                engineId !== 'local-tagger' && isEnabled && taggerIndex >= 0 && idx > taggerIndex;
              const isInteractiveDragBlocked = dragBlockedEngineId === engineId;

              const isReverseDragEvent = (e: React.DragEvent): boolean =>
                draggingEngineId !== null ||
                Array.from(e.dataTransfer?.types || []).includes(DND_MIME_REVERSE_ENGINE);

              return (
                <div
                  key={engineId}
                  data-testid={`reverse-engine-item-${engineId}`}
                  data-engine-enabled={isEnabled ? 'true' : 'false'}
                  data-rank={idx + 1}
                  draggable={!isInteractiveDragBlocked}
                  onPointerDown={e => {
                    const target = e.target as HTMLElement | null;
                    if (target?.closest('input, textarea, select, button, a, label')) {
                      setDragBlockedEngineId(engineId);
                    } else if (dragBlockedEngineId !== null) {
                      setDragBlockedEngineId(null);
                    }
                  }}
                  onPointerUp={() => {
                    if (dragBlockedEngineId !== null) setDragBlockedEngineId(null);
                  }}
                  onDragStart={e => {
                    if (isInteractiveDragBlocked) {
                      e.preventDefault();
                      return;
                    }
                    e.dataTransfer.effectAllowed = 'move';
                    try {
                      e.dataTransfer.setData(DND_MIME_REVERSE_ENGINE, engineId);
                    } catch {
                      // Ignore restricted MIME
                    }
                    try {
                      e.dataTransfer.setData('text/plain', engineId);
                    } catch {
                      // Ignore
                    }
                    setDraggingEngineId(engineId);
                  }}
                  onDragEnter={e => {
                    if (!isReverseDragEvent(e)) return;
                    e.preventDefault();
                    if (dragOverEngineId !== engineId) {
                      setDragOverEngineId(engineId);
                    }
                  }}
                  onDragOver={e => {
                    if (!isReverseDragEvent(e)) return;
                    e.preventDefault();
                    e.dataTransfer.dropEffect = 'move';
                    if (dragOverEngineId !== engineId) {
                      setDragOverEngineId(engineId);
                    }
                  }}
                  onDragLeave={e => {
                    if (!e.currentTarget.contains(e.relatedTarget as Node | null)) {
                      setDragOverEngineId(curr => (curr === engineId ? null : curr));
                    }
                  }}
                  onDrop={e => {
                    if (!isReverseDragEvent(e)) return;
                    e.preventDefault();
                    const rawSrc =
                      e.dataTransfer.getData(DND_MIME_REVERSE_ENGINE) ||
                      e.dataTransfer.getData('text/plain') ||
                      draggingEngineId ||
                      '';
                    const srcId = rawSrc.trim();
                    if (isReverseEngineId(srcId) && srcId !== engineId) {
                      const fromIdx = reversePriority.indexOf(srcId);
                      const toIdx = reversePriority.indexOf(engineId);
                      if (fromIdx >= 0 && toIdx >= 0 && fromIdx !== toIdx) {
                        moveReverseEngine(fromIdx, toIdx);
                      }
                    }
                    setDraggingEngineId(null);
                    setDragOverEngineId(null);
                  }}
                  onDragEnd={() => {
                    setDraggingEngineId(null);
                    setDragOverEngineId(null);
                    setDragBlockedEngineId(null);
                  }}
                  className={cn(
                    'rounded-xl border transition-all',
                    isPrimary
                      ? 'border-primary/45 bg-card shadow-2xs'
                      : isEnabled
                        ? 'border-border bg-card'
                        : 'border-border/70 bg-muted/25',
                    isDragging && 'opacity-60',
                    isDropTarget && 'ring-2 ring-primary/60 border-primary/60 bg-primary/5',
                  )}
                >
                  {/* Rack Item Header */}
                  <div className="flex flex-wrap items-center justify-between gap-2.5 px-3 py-2.5 select-none">
                    <div className="flex min-w-0 flex-1 items-center gap-2">
                      {/* Left Drag Handle */}
                      <span
                        title={t('dnd.dragToReorder')}
                        className="inline-flex h-7 w-5 shrink-0 items-center justify-center rounded text-muted-foreground/70 hover:bg-accent hover:text-foreground cursor-grab active:cursor-grabbing"
                      >
                        <GripVertical className="h-4 w-4" />
                      </span>

                      {/* Priority Rank Badge (#1, #2, #3) */}
                      <span
                        data-testid={`reverse-engine-rank-${engineId}`}
                        className={cn(
                          'inline-flex h-6 min-w-[28px] shrink-0 items-center justify-center rounded-md border px-1.5 font-mono text-[11px] font-bold tabular-nums',
                          isPrimary
                            ? 'border-selected-border bg-selected font-medium text-selected-foreground shadow-2xs'
                            : isEnabled
                              ? 'border-border bg-secondary text-foreground'
                              : 'border-border/70 bg-muted text-muted-foreground',
                        )}
                      >
                        #{idx + 1}
                      </span>

                      {/* ↑ / ↓ Reorder Micro-Buttons */}
                      <div className="inline-flex shrink-0 items-center gap-0.5">
                        <button
                          type="button"
                          data-testid={`btn-move-up-${engineId}`}
                          disabled={idx === 0}
                          onClick={() => moveReverseEngine(idx, idx - 1)}
                          aria-label={t('cover.moveUp')}
                          title={t('cover.moveUp')}
                          className="inline-flex h-6 w-6 items-center justify-center rounded border border-border/80 bg-background text-muted-foreground transition-colors hover:bg-accent hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:pointer-events-none disabled:opacity-35 cursor-pointer"
                        >
                          <ArrowUp className="h-3 w-3" />
                        </button>
                        <button
                          type="button"
                          data-testid={`btn-move-down-${engineId}`}
                          disabled={idx === reversePriority.length - 1}
                          onClick={() => moveReverseEngine(idx, idx + 1)}
                          aria-label={t('cover.moveDown')}
                          title={t('cover.moveDown')}
                          className="inline-flex h-6 w-6 items-center justify-center rounded border border-border/80 bg-background text-muted-foreground transition-colors hover:bg-accent hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:pointer-events-none disabled:opacity-35 cursor-pointer"
                        >
                          <ArrowDown className="h-3 w-3" />
                        </button>
                      </div>

                      {/* Engine Icon + Title + Tagline */}
                      <div className="min-w-0 flex-1 pl-0.5">
                        <div className="flex flex-wrap items-center gap-1.5">
                          {engineId === 'local-tagger' && (
                            <Cpu className="h-3.5 w-3.5 shrink-0 text-muted-foreground" />
                          )}
                          {engineId === 'local-cli' && (
                            <Terminal className="h-3.5 w-3.5 shrink-0 text-muted-foreground" />
                          )}
                          {engineId === 'openai-compatible' && (
                            <Zap className="h-3.5 w-3.5 shrink-0 text-muted-foreground" />
                          )}
                          <span
                            className={cn(
                              'text-xs font-semibold',
                              isEnabled ? 'text-foreground' : 'text-muted-foreground',
                            )}
                          >
                            {engineTitle}
                          </span>
                          <span
                            className={cn(
                              'rounded px-1.5 py-0.5 text-[11px] font-medium',
                              isPrimary
                                ? 'bg-primary/15 text-primary'
                                : isEnabled
                                  ? 'bg-secondary text-muted-foreground'
                                  : 'bg-muted text-muted-foreground/75',
                            )}
                          >
                            {isPrimary
                              ? t('cover.rankPrimary')
                              : isEnabled
                                ? t('cover.rankFallback')
                                : t('cover.rankDisabled')}
                          </span>
                        </div>
                        <p className="mt-0.5 truncate text-[11px] text-muted-foreground">
                          {engineDesc}
                        </p>
                      </div>
                    </div>

                    {/* Right Controls: Status Badge + Enable Switch */}
                    <div className="flex shrink-0 items-center gap-2">
                      {engineId === 'local-tagger' && (
                        <Badge variant="secondary" className="text-[11px]">
                          {t('cover.alwaysOnFallback')}
                        </Badge>
                      )}

                      {engineId === 'local-cli' && (
                        <Badge
                          variant={availableClis.length > 0 ? 'success' : 'secondary'}
                          className="text-[11px]"
                        >
                          {availableClis.length > 0 ? (
                            <>
                              <CheckCircle2 className="h-2.5 w-2.5" />
                              <span>
                                {t('cover.cliStatusDetected', {
                                  cli: preferredCliId || availableClis[0].id,
                                })}
                              </span>
                            </>
                          ) : (
                            <span>{t('cover.cliStatusNone')}</span>
                          )}
                        </Badge>
                      )}

                      <button
                        type="button"
                        role="switch"
                        aria-checked={isEnabled}
                        aria-label={t('cover.toggleEngineAria', { engine: engineTitle })}
                        data-testid={`toggle-reverse-engine-${engineId}`}
                        disabled={isAlwaysOn}
                        onClick={() => toggleReverseEngine(engineId)}
                        className={cn(
                          'relative inline-flex h-5 w-9 shrink-0 items-center rounded-full border border-transparent transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
                          isEnabled ? 'bg-primary' : 'bg-input',
                          isAlwaysOn ? 'cursor-not-allowed opacity-70' : 'cursor-pointer',
                        )}
                      >
                        <span
                          aria-hidden="true"
                          className={cn(
                            'pointer-events-none block h-4 w-4 rounded-full bg-background shadow-xs ring-0 transition-transform',
                            isEnabled ? 'translate-x-4' : 'translate-x-0',
                          )}
                        />
                      </button>
                    </div>
                  </div>

                  {/* Inline Detail Body: Local CPU Instrument Tagger */}
                  {engineId === 'local-tagger' && (
                    <div
                      data-testid="settings-tagger-panel"
                      className="space-y-2 border-t border-border/70 bg-muted/20 px-3.5 py-2.5"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2.5">
                        <div className="min-w-0 flex items-center gap-2">
                          {onnxFullyReady ? (
                            <Badge
                              variant="success"
                              title={taggerInfo?.model_path || undefined}
                              className="text-[11px]"
                            >
                              <CheckCircle2 className="h-3 w-3" />
                              <span>{t('cover.taggerOnnxReady', { size: taggerSizeMb })}</span>
                            </Badge>
                          ) : taggerInfo?.onnx_ready && !taggerInfo?.runtime_ready ? (
                            <Badge
                              variant="warning"
                              title={taggerInfo.model_path || undefined}
                              className="text-[11px]"
                            >
                              <TriangleAlert className="h-3 w-3" />
                              <span>{t('cover.taggerRuntimeMissing')}</span>
                            </Badge>
                          ) : (
                            <span className="inline-flex items-center gap-1.5 text-[11px] font-medium text-warning-foreground">
                              <TriangleAlert className="h-3 w-3 shrink-0" />
                              <span>{t('cover.taggerBuiltinNotice', { size: taggerSizeMb })}</span>
                            </span>
                          )}
                        </div>

                        {!taggerInfo?.onnx_ready && (
                          <Button
                            type="button"
                            variant="outline"
                            size="xs"
                            data-testid="btn-install-onnx-tagger"
                            disabled={installingTagger}
                            onClick={() => void installOnnxTagger()}
                            className="shrink-0"
                          >
                            {installingTagger ? (
                              <>
                                <Loader2 className="h-3 w-3 animate-spin" />
                                <span>{t('cover.taggerInstallingBtn')}</span>
                              </>
                            ) : (
                              <>
                                <Download className="h-3 w-3" />
                                <span>{t('cover.taggerInstallBtn', { size: taggerSizeMb })}</span>
                              </>
                            )}
                          </Button>
                        )}
                      </div>

                      {taggerError && (
                        <div className="rounded-md border border-destructive/30 bg-destructive/10 px-2.5 py-1.5 text-[11px] text-destructive">
                          {taggerError}
                        </div>
                      )}
                    </div>
                  )}

                  {/* Inline Detail Body: Local AI CLI (Expanded when enabled) */}
                  {engineId === 'local-cli' && isEnabled && (
                    <div
                      data-testid="settings-cli-panel"
                      className="space-y-2.5 border-t border-border/70 bg-muted/20 px-3.5 py-2.5"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        {availableClis.length > 0 ? (
                          <div className="flex flex-wrap items-center gap-1.5">
                            {availableClis.map(cli => (
                              <div
                                key={cli.id}
                                data-testid={`detected-cli-pill-${cli.id}`}
                                title={cli.binary}
                                className="inline-flex items-center gap-1.5 rounded-md border border-border bg-raised px-2 py-0.5 text-[11px] font-medium text-foreground"
                              >
                                <CheckCircle2 className="h-3 w-3 shrink-0" />
                                <span className="font-mono font-semibold">{cli.id}</span>
                                {cli.native_audio && (
                                  <span className="rounded bg-secondary px-1 py-0.5 text-[11px] font-semibold">
                                    {t('cover.cliNativeAudioTag')}
                                  </span>
                                )}
                              </div>
                            ))}
                          </div>
                        ) : (
                          <span className="text-[11px] text-muted-foreground">
                            {t('cover.cliNoneCompact')}
                          </span>
                        )}

                        <div className="flex flex-wrap items-center gap-2">
                          {(isEnabled || availableClis.length > 0) && (
                            <div className="flex items-center gap-1.5">
                              <label
                                htmlFor="select-reverse-cli"
                                className="shrink-0 text-[11px] font-medium text-muted-foreground"
                              >
                                {t('cover.cliPreferredLabel')}
                              </label>
                              <select
                                id="select-reverse-cli"
                                data-testid="select-reverse-cli"
                                value={reverseCli}
                                onChange={e =>
                                  setForm(prev => ({
                                    ...prev,
                                    style_reverse_cli: e.target.value as ReverseCliPreference,
                                  }))
                                }
                                className="h-7 rounded-md border border-input bg-background px-2 font-mono text-[11px] text-foreground outline-none focus-visible:ring-2 focus-visible:ring-ring/25"
                              >
                                <option value="auto">{t('cover.cliPreferredAuto')}</option>
                                <option value="agy">agy</option>
                                <option value="claude">claude</option>
                                <option value="codex">codex</option>
                              </select>
                            </div>
                          )}

                          <Button
                            type="button"
                            variant="outline"
                            size="xs"
                            data-testid="btn-redetect-cli"
                            disabled={detectingCapabilities}
                            onClick={() => void redetectCapabilities()}
                          >
                            <RefreshCw
                              className={cn('h-3 w-3', detectingCapabilities && 'animate-spin')}
                            />
                            <span>{t('cover.cliRedetectBtn')}</span>
                          </Button>
                        </div>
                      </div>

                      {isEnabled && availableClis.length === 0 && (
                        <div
                          data-testid="settings-cli-missing-banner"
                          className="flex items-start gap-2 rounded-lg border border-warning/35 bg-warning/10 px-2.5 py-1.5 text-[11px] leading-relaxed text-warning-foreground"
                        >
                          <TriangleAlert className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                          <span>{t('cover.cliMissingBanner')}</span>
                        </div>
                      )}

                      {isEnabled && preferredCliId && isPrimary && (
                        <div
                          data-testid="settings-cli-detected-banner"
                          className="flex items-center gap-1.5 rounded-lg border border-border bg-raised px-2.5 py-1.5 text-[11px] font-medium text-foreground"
                        >
                          <Sparkles className="h-3.5 w-3.5 shrink-0" />
                          <span>{t('cover.cliDetectedBanner', { cli: preferredCliId })}</span>
                        </div>
                      )}

                      {isBelowLocalTagger && (
                        <div className="flex items-center gap-1.5 rounded-lg border border-border/80 bg-background/70 px-2.5 py-1.5 text-[11px] text-muted-foreground">
                          <ArrowUp className="h-3 w-3 shrink-0" />
                          <span>{t('cover.dragAboveTaggerHint')}</span>
                        </div>
                      )}
                    </div>
                  )}

                  {/* Inline Detail Body: Custom OpenAI-Compatible API (Expanded when enabled) */}
                  {engineId === 'openai-compatible' && isEnabled && (
                    <div
                      data-testid="settings-api-panel"
                      className="space-y-3.5 border-t border-border/70 bg-muted/20 p-3.5"
                    >
                      {isBelowLocalTagger && (
                        <div className="flex items-center gap-1.5 rounded-lg border border-border/80 bg-background/70 px-2.5 py-1.5 text-[11px] text-muted-foreground">
                          <ArrowUp className="h-3 w-3 shrink-0" />
                          <span>{t('cover.dragAboveTaggerHint')}</span>
                        </div>
                      )}

                      {/* 4 One-Click Gateway Presets */}
                      <div className="space-y-1.5" data-testid="reverse-api-presets">
                        <div className="flex items-center gap-1.5 text-[11px] font-medium text-muted-foreground">
                          <Zap className="h-3 w-3" />
                          <span>{t('cover.apiPresetsLabel')}</span>
                        </div>
                        <div className="flex flex-wrap items-center gap-1.5">
                          {API_GATEWAY_PRESETS.map(preset => {
                            const isActive =
                              (form.style_reverse_api_base || '').trim() === preset.apiBase &&
                              (form.style_reverse_model || '').trim() === preset.model;
                            return (
                              <button
                                key={preset.id}
                                type="button"
                                data-testid={`btn-api-preset-${preset.id}`}
                                aria-pressed={isActive}
                                onClick={() => {
                                  setForm(prev => ({
                                    ...prev,
                                    style_reverse_api_base: preset.apiBase,
                                    style_reverse_model: preset.model,
                                  }));
                                  setProviderTestResult(null);
                                }}
                                className={cn(
                                  'rounded-md border px-2.5 py-1 text-[11px] font-medium transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
                                  isActive
                                    ? 'border-selected-border bg-selected font-medium text-selected-foreground shadow-2xs'
                                    : 'border-border bg-background text-foreground hover:border-foreground/35 hover:bg-accent/60',
                                )}
                              >
                                {t(preset.labelKey)}
                              </button>
                            );
                          })}
                        </div>
                      </div>

                      <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
                        <div>
                          <label
                            htmlFor="input-reverse-api-base"
                            className="mb-1.5 block font-medium text-foreground"
                          >
                            {t('cover.apiBaseLabel')}
                          </label>
                          <input
                            id="input-reverse-api-base"
                            type="text"
                            data-testid="input-reverse-api-base"
                            value={form.style_reverse_api_base || ''}
                            onChange={e =>
                              setForm(prev => ({
                                ...prev,
                                style_reverse_api_base: e.target.value,
                              }))
                            }
                            placeholder={t('cover.apiBasePlaceholder')}
                            className={cn(SETTINGS_INPUT_CLASS, 'font-mono')}
                          />
                        </div>
                        <div>
                          <div className="mb-1.5 flex items-center justify-between gap-2">
                            <label
                              htmlFor="input-reverse-api-key"
                              className="block font-medium text-foreground"
                            >
                              {t('cover.apiKeyLabel')}
                            </label>
                            {state.settings.style_reverse_api_key_set && (
                              <button
                                type="button"
                                data-testid="btn-clear-reverse-api-key"
                                disabled={saving}
                                onClick={() => {
                                  void onSave({
                                    style_reverse_api_key: '',
                                    style_reverse_api_key_clear: true,
                                  });
                                }}
                                className="rounded-xs text-[11px] font-medium text-destructive hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:pointer-events-none disabled:opacity-50 cursor-pointer"
                              >
                                {t('cover.clearApiKey')}
                              </button>
                            )}
                          </div>
                          <input
                            id="input-reverse-api-key"
                            type="password"
                            data-testid="input-reverse-api-key"
                            value={form.style_reverse_api_key || ''}
                            onChange={e =>
                              setForm(prev => ({
                                ...prev,
                                style_reverse_api_key: e.target.value,
                              }))
                            }
                            placeholder={
                              state.settings.style_reverse_api_key_set &&
                              !form.style_reverse_api_key
                                ? t('cover.apiKeySavedPlaceholder')
                                : t('cover.apiKeyPlaceholder')
                            }
                            className={cn(SETTINGS_INPUT_CLASS, 'font-mono')}
                          />
                        </div>
                        <div>
                          <label
                            htmlFor="input-reverse-model"
                            className="mb-1.5 block font-medium text-foreground"
                          >
                            {t('cover.modelLabel')}
                          </label>
                          <input
                            id="input-reverse-model"
                            type="text"
                            data-testid="input-reverse-model"
                            value={form.style_reverse_model || ''}
                            onChange={e =>
                              setForm(prev => ({
                                ...prev,
                                style_reverse_model: e.target.value,
                              }))
                            }
                            placeholder={t('cover.modelPlaceholder')}
                            className={cn(SETTINGS_INPUT_CLASS, 'font-mono')}
                          />
                        </div>
                      </div>

                      {/* Connectivity Test Button + Inline Status */}
                      <div className="flex flex-wrap items-center gap-2.5">
                        <Button
                          type="button"
                          variant="secondary"
                          size="xs"
                          data-testid="btn-test-reverse-provider"
                          disabled={testingProvider}
                          onClick={() => void testReverseProvider()}
                        >
                          {testingProvider ? (
                            <>
                              <Loader2 className="h-3 w-3 animate-spin" />
                              <span>{t('cover.testingProviderBtn')}</span>
                            </>
                          ) : (
                            <>
                              <Activity className="h-3 w-3" />
                              <span>{t('cover.testProviderBtn')}</span>
                            </>
                          )}
                        </Button>

                        {providerTestResult && (
                          <div
                            data-testid="reverse-provider-test-result"
                            className={cn(
                              'inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 text-[11px] font-medium',
                              providerTestResult.ok
                                ? 'border-border bg-raised text-foreground'
                                : 'border-destructive/35 bg-destructive/10 text-destructive',
                            )}
                          >
                            {providerTestResult.ok ? (
                              <CheckCircle2 className="h-3 w-3 shrink-0" />
                            ) : (
                              <TriangleAlert className="h-3 w-3 shrink-0" />
                            )}
                            <span>
                              {providerTestResult.message}
                              {providerTestResult.detail
                                ? ` (${providerTestResult.detail})`
                                : ''}
                            </span>
                          </div>
                        )}
                      </div>
                    </div>
                  )}
                </div>
              );
            })}
          </div>

          <div className="flex flex-wrap items-center justify-end gap-3 pt-1">
            {dirty && (
              <span
                data-testid="settings-reverse-dirty"
                className="text-[11px] font-medium text-warning-foreground"
              >
                {t('settings.unsavedChanges')}
              </span>
            )}
            <Button
              type="button"
              variant="default"
              size="sm"
              data-testid="btn-save-reverse"
              disabled={saving}
              onClick={() => void onSave()}
            >
              <Save className="h-3.5 w-3.5" />
              <span>{t('settings.saveConfig')}</span>
            </Button>
          </div>
        </div>
      </CardContent>
    </Card>
  );
}
