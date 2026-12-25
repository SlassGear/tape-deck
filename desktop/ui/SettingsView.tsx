import React, { useEffect, useRef, useState } from 'react';
import {
  Activity,
  ArrowDown,
  ArrowUp,
  AudioLines,
  CheckCircle2,
  Cpu,
  Download,
  FileMusic,
  FolderOpen,
  GripVertical,
  HardDrive,
  Layers,
  Loader2,
  PackageCheck,
  Play,
  RefreshCw,
  Save,
  SearchCheck,
  SlidersHorizontal,
  Sparkles,
  Square,
  Terminal,
  TriangleAlert,
  Zap,
} from 'lucide-react';
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  CollapsibleSection,
  Separator,
  cn,
} from './components/ui';
import { TapeDeckLoading } from './components/brand';
import { reorderList } from './dndUtils';
import type {
  AppState,
  CoverStatus,
  Locale,
  Preferences,
  ReverseCapabilities,
  ReverseEngineId,
  StudioSettings,
  StyleReverseTestResult,
  ThemeMode,
} from './types';

type ReverseCliPreference = 'auto' | 'agy' | 'claude' | 'codex';

const DND_MIME_REVERSE_ENGINE = 'application/x-ace-reverse-engine';
const DEFAULT_REVERSE_PRIORITY: ReverseEngineId[] = [
  'local-tagger',
  'local-cli',
  'openai-compatible',
];

function isReverseEngineId(value: unknown): value is ReverseEngineId {
  return value === 'local-tagger' || value === 'local-cli' || value === 'openai-compatible';
}

function normalizeReversePriority(raw?: ReverseEngineId[] | null): ReverseEngineId[] {
  const seen = new Set<ReverseEngineId>();
  const out: ReverseEngineId[] = [];
  if (Array.isArray(raw)) {
    for (const item of raw) {
      if (isReverseEngineId(item) && !seen.has(item)) {
        seen.add(item);
        out.push(item);
      }
    }
  }
  for (const fallback of DEFAULT_REVERSE_PRIORITY) {
    if (!seen.has(fallback)) {
      seen.add(fallback);
      out.push(fallback);
    }
  }
  return out;
}

function normalizeReverseEnabled(
  raw?: Partial<Record<ReverseEngineId, boolean>> | null,
): Record<ReverseEngineId, boolean> {
  return {
    'local-tagger': true,
    'local-cli': Boolean(raw?.['local-cli']),
    'openai-compatible': Boolean(raw?.['openai-compatible']),
  };
}

function getPrimaryEnabledEngine(
  priority: ReverseEngineId[],
  enabled: Record<ReverseEngineId, boolean>,
): ReverseEngineId {
  return priority.find(id => enabled[id]) || 'local-tagger';
}

const API_GATEWAY_PRESETS: ReadonlyArray<{
  id: 'gemini' | 'dashscope' | 'openai' | 'local-vllm';
  labelKey: string;
  apiBase: string;
  model: string;
}> = [
  {
    id: 'gemini',
    labelKey: 'cover.presetGemini',
    apiBase: 'https://generativelanguage.googleapis.com/v1beta/openai',
    model: 'gemini-2.5-flash',
  },
  {
    id: 'dashscope',
    labelKey: 'cover.presetDashscope',
    apiBase: 'https://dashscope.aliyuncs.com/compatible-mode/v1',
    model: 'qwen-omni-turbo',
  },
  {
    id: 'openai',
    labelKey: 'cover.presetOpenai',
    apiBase: 'https://api.openai.com/v1',
    model: 'gpt-4o-audio-preview',
  },
  {
    id: 'local-vllm',
    labelKey: 'cover.presetLocalVllm',
    apiBase: 'http://127.0.0.1:8000/v1',
    model: 'Qwen/Qwen2.5-Omni-7B',
  },
];

interface SettingsViewProps {
  state: AppState;
  prefs: Preferences;
  t: (key: string, values?: Record<string, string | number>) => string;
  initialOpenExtensions?: boolean;
  onConsumeInitialOpenExtensions?: () => void;
  onUpdatePrefs: (change: Partial<Preferences>) => void;
  onSaveSettings: (patch: Partial<StudioSettings>) => Promise<void>;
  onDeploy: () => Promise<void>;
  onImportOffline: () => Promise<void>;
  onAutoDetect: () => Promise<void>;
  onStartService: () => Promise<void>;
  onStopService: () => Promise<void>;
  onApplyState?: (next: AppState) => void;
  onNotice?: (message: string) => void;
}

export function SettingsView({
  state,
  prefs,
  t,
  initialOpenExtensions = false,
  onConsumeInitialOpenExtensions,
  onUpdatePrefs,
  onSaveSettings,
  onDeploy,
  onImportOffline,
  onAutoDetect,
  onStartService,
  onStopService,
  onApplyState,
  onNotice,
}: SettingsViewProps) {
  const [form, setForm] = useState<StudioSettings>(state.settings);
  const lastSyncedSettingsRef = useRef<string>(JSON.stringify(state.settings));
  const extensionsRef = useRef<HTMLDivElement | null>(null);
  const [logs, setLogs] = useState<string>('');
  const [loadingLogs, setLoadingLogs] = useState(false);
  const [extensionsOpen, setExtensionsOpen] = useState(Boolean(initialOpenExtensions));
  const [coverStatus, setCoverStatus] = useState<CoverStatus | null>(null);
  const [checkingCover, setCheckingCover] = useState(false);
  const [coverError, setCoverError] = useState<string | null>(null);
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

  // v0.4.1 engine addons state
  const [upgradingEngine, setUpgradingEngine] = useState(false);
  const [installingAudioEncoder, setInstallingAudioEncoder] = useState(false);
  const [installingStemsModel, setInstallingStemsModel] = useState(false);
  const [addonError, setAddonError] = useState<string | null>(null);

  const engineCaps = state.engine_capabilities;
  const installedStems = engineCaps?.installed_stem_models || [];
  const stemsReady = Boolean(engineCaps?.stems_engine_ready && installedStems.length > 0);

  const gpu = state.setup.hardware?.hardware?.gpus?.[0];
  const rec = state.setup.hardware?.recommended;
  const activeOps = state.jobs.find(
    j =>
      (j.kind === 'deploy' ||
        j.kind === 'service' ||
        j.kind === 'upgrade' ||
        j.kind === 'addon' ||
        j.kind === 'stems') &&
      (j.status === 'running' || j.status === 'queued'),
  );
  const latestFailedOp = !activeOps && !state.setup.ready_to_generate
    ? state.jobs.find(j => (j.kind === 'deploy' || j.kind === 'service') && j.status === 'failed')
    : undefined;
  const isWarming = !activeOps && state.setup.service_readiness === 'warming';
  const addonBusy =
    upgradingEngine || installingAudioEncoder || installingStemsModel || Boolean(activeOps);

  async function handleUpgradeEngine() {
    if (addonBusy) return;
    setUpgradingEngine(true);
    setAddonError(null);
    try {
      const res = await window.aceStudio.call<{ version?: string; state?: AppState }>(
        'engine.upgrade',
        {
          with_audio_encoder: false,
          pypi_mirror: form.pypi_mirror,
          source: form.model_source,
        },
      );
      if (res?.state) onApplyState?.(res.state);
      onNotice?.(t('settings.v041UpgradeSuccess', { version: res?.version || 'v0.4.1' }));
    } catch (err) {
      setAddonError(err instanceof Error ? err.message : String(err));
    } finally {
      setUpgradingEngine(false);
    }
  }

  async function handleInstallAudioEncoder() {
    if (addonBusy) return;
    setInstallingAudioEncoder(true);
    setAddonError(null);
    try {
      const res = await window.aceStudio.call<{
        addons?: {
          audio_encoder_ready?: boolean;
          hissyfilter_ready?: boolean;
          [key: string]: unknown;
        };
        state?: AppState;
      }>('engine.installAudioEncoder', { source: form.model_source });
      if (res?.state) onApplyState?.(res.state);
      const encoderReady =
        res?.addons?.audio_encoder_ready ??
        res?.state?.engine_capabilities?.audio_encoder_ready;
      if (encoderReady === false) {
        setAddonError(t('settings.missing'));
      } else {
        onNotice?.(t('settings.v041EncoderSuccess'));
      }
    } catch (err) {
      setAddonError(err instanceof Error ? err.message : String(err));
    } finally {
      setInstallingAudioEncoder(false);
    }
  }

  async function handleInstallStems6s() {
    if (addonBusy) return;
    setInstallingStemsModel(true);
    setAddonError(null);
    try {
      const res = await window.aceStudio.call<{
        engine_installed?: boolean;
        installed_models?: string[];
        state?: AppState;
      }>('stems.installModel', { model: 'htdemucs-6s', source: form.model_source });
      if (res?.state) onApplyState?.(res.state);
      onNotice?.(t('settings.v041StemsSuccess'));
    } catch (err) {
      setAddonError(err instanceof Error ? err.message : String(err));
    } finally {
      setInstallingStemsModel(false);
    }
  }

  useEffect(() => {
    const serialized = JSON.stringify(state.settings);
    if (serialized !== lastSyncedSettingsRef.current) {
      lastSyncedSettingsRef.current = serialized;
      setForm(state.settings);
    }
  }, [state.settings]);

  useEffect(() => {
    if (state.setup.reverse_capabilities) {
      setCapabilities(state.setup.reverse_capabilities);
    }
  }, [state.setup.reverse_capabilities]);

  useEffect(() => {
    if (!initialOpenExtensions) return;
    setExtensionsOpen(true);
    onConsumeInitialOpenExtensions?.();
    const timer = window.setTimeout(() => {
      extensionsRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }, 60);
    return () => window.clearTimeout(timer);
  }, [initialOpenExtensions, onConsumeInitialOpenExtensions]);

  useEffect(() => {
    if (!extensionsOpen || capabilities) return;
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
  }, [extensionsOpen, capabilities]);

  async function refreshLogs() {
    setLoadingLogs(true);
    try {
      const res = await window.aceStudio.call<{ text: string }>('setup.logs', { tail: 100 });
      setLogs(res.text || '');
    } finally {
      setLoadingLogs(false);
    }
  }

  async function browseModelsDir() {
    const picked = await window.aceStudio.choose('modelsDir');
    if (picked) {
      setForm(prev => ({ ...prev, models_dir: picked }));
    }
  }

  async function browseSheetSageDir() {
    const picked = await window.aceStudio?.choose('sheetsage2Dir');
    if (picked) {
      setForm(prev => ({ ...prev, sheetsage2_dir: picked }));
    }
  }

  async function checkSheetSageStatus() {
    setCheckingCover(true);
    setCoverError(null);
    try {
      const folder = (form.sheetsage2_dir || '').trim();
      const status = await window.aceStudio.call<CoverStatus>('cover.status', {
        folder: folder || undefined,
      });
      setCoverStatus(status);
    } catch (err) {
      setCoverStatus(null);
      setCoverError(err instanceof Error ? err.message : String(err));
    } finally {
      setCheckingCover(false);
    }
  }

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

  const reverseCli: ReverseCliPreference =
    form.style_reverse_cli === 'agy' ||
    form.style_reverse_cli === 'claude' ||
    form.style_reverse_cli === 'codex'
      ? form.style_reverse_cli
      : 'auto';

  const availableClis = capabilities?.cli?.available || [];
  const preferredCliId =
    reverseCli !== 'auto' && availableClis.some(c => c.id === reverseCli)
      ? reverseCli
      : capabilities?.cli?.preferred || availableClis[0]?.id || null;
  const taggerInfo = capabilities?.tagger || null;
  const taggerSizeMb = taggerInfo?.model_size_mb || 20;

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

  function buildSavePayload(extra?: Partial<StudioSettings>): Partial<StudioSettings> {
    return {
      ...form,
      ...extra,
      style_reverse_priority: reversePriority,
      style_reverse_enabled: reverseEnabled,
      style_reverse_provider: primaryEngine,
      style_reverse_cli: reverseCli,
    };
  }

  const onnxFullyReady = Boolean(taggerInfo?.onnx_ready && taggerInfo?.runtime_ready);
  const taggerIndex = reversePriority.indexOf('local-tagger');

  const extensionsHeaderBadge =
    primaryEngine === 'openai-compatible'
      ? { variant: 'success' as const, label: t('cover.engineOpenaiShort') }
      : primaryEngine === 'local-cli'
        ? { variant: 'success' as const, label: t('cover.engineLocalCliShort') }
        : {
            variant: onnxFullyReady ? ('success' as const) : ('secondary' as const),
            label: t('cover.engineLocalTaggerShort'),
          };

  const checklist = [
    {
      label: t('settings.compBinary'),
      ok: state.setup.binary_ready,
      detail: state.setup.binary_path || t('settings.missing'),
    },
    {
      label: t('settings.compRuntime'),
      ok: state.setup.runtime_ready,
      detail: state.setup.runtime_python || t('settings.missing'),
    },
    {
      label: t('settings.compModels'),
      ok: state.setup.models_ready,
      detail: state.setup.models_ready
        ? `${state.setup.models.lm_variants.join(', ')} + dit + decoder (${state.setup.models.path})`
        : state.setup.models.path,
    },
    {
      label: t('settings.compService'),
      ok: state.setup.ready_to_generate,
      detail: `${state.setup.service_readiness} (${state.setup.service_host || '127.0.0.1:23765'})`,
    },
  ];

  const inputClass =
    'w-full rounded-md border border-input bg-background px-3 py-2 text-xs text-foreground placeholder:text-muted-foreground shadow-xs outline-none transition-colors focus-visible:border-ring focus-visible:ring-2 focus-visible:ring-ring/20';

  return (
    <div
      data-testid="settings-view"
      className="mx-auto w-full max-w-[1280px] flex-1 overflow-y-auto p-5"
    >
      <div className="mb-5">
        <h1 className="text-xl font-semibold tracking-tight text-foreground">
          {t('settings.title')}
        </h1>
        <p className="mt-1 text-xs text-muted-foreground">{t('settings.subtitle')}</p>
      </div>

      {(activeOps || isWarming || latestFailedOp) && (
        <Card
          data-testid="settings-engine-cartridge-card"
          className={cn(
            'mb-5 flex items-center gap-4 p-4 text-xs',
            latestFailedOp
              ? 'border-destructive/40 bg-destructive/10'
              : 'border-action/35 bg-muted/60'
          )}
        >
          <TapeDeckLoading
            size={60}
            error={Boolean(latestFailedOp)}
            label={
              latestFailedOp
                ? t('settings.serviceErrorTitle')
                : activeOps?.label || t('status.warming')
            }
          />
          <div className="min-w-0 flex-1">
            <div className="font-semibold text-foreground">
              {latestFailedOp
                ? t('settings.serviceErrorTitle')
                : activeOps?.label || t('status.warming')}
            </div>
            <div className="mt-0.5 text-muted-foreground">
              {latestFailedOp
                ? latestFailedOp.error || latestFailedOp.message
                : activeOps?.message || t('status.warming')}
            </div>
          </div>
        </Card>
      )}

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        {/* Left Column: Hardware + Checklist + Actions */}
        <div className="space-y-5">
          {/* Hardware Card */}
          <Card>
            <CardHeader className="pb-3">
              <CardTitle className="flex items-center gap-2">
                <Cpu className="h-4 w-4 text-muted-foreground" />
                <span>{t('settings.hardwareTitle')}</span>
              </CardTitle>
            </CardHeader>
            <CardContent>
              {gpu ? (
                <div className="space-y-2 text-xs">
                  <div className="flex items-center justify-between gap-3 rounded-lg border border-border bg-muted/40 px-3 py-2.5">
                    <span className="text-muted-foreground">{t('settings.gpuDetected')}</span>
                    <span className="font-semibold text-foreground">
                      {gpu.name}
                      {gpu.total_bytes ? ` (${(gpu.total_bytes / 1024 ** 3).toFixed(1)} GB)` : ''}
                    </span>
                  </div>
                  {rec && (
                    <div className="flex items-center justify-between gap-3 rounded-lg border border-border bg-muted/40 px-3 py-2.5">
                      <span className="text-muted-foreground">{t('settings.recommended')}</span>
                      <Badge variant="success" className="font-mono text-[11px]">
                        {rec.runtime} · {rec.precision?.toUpperCase()} ·{' '}
                        {rec.staged ? 'Staged' : 'Streamed'}
                      </Badge>
                    </div>
                  )}
                </div>
              ) : (
                <p className="rounded-lg border border-border bg-muted/40 p-3 text-xs text-muted-foreground">
                  {t('settings.gpuNone')}
                </p>
              )}
            </CardContent>
          </Card>

          {/* Local Components Checklist */}
          <Card>
            <CardHeader className="pb-3">
              <CardTitle className="flex items-center gap-2">
                <HardDrive className="h-4 w-4 text-muted-foreground" />
                <span>{t('settings.checklistTitle')}</span>
              </CardTitle>
            </CardHeader>
            <CardContent>
              <div className="space-y-2">
                {checklist.map(item => (
                  <div
                    key={item.label}
                    className="flex items-start justify-between gap-3 rounded-lg border border-border bg-muted/35 p-3"
                  >
                    <div className="min-w-0">
                      <div className="text-xs font-semibold text-foreground">{item.label}</div>
                      <div
                        className="mt-0.5 truncate font-mono text-[11px] text-muted-foreground"
                        title={item.detail}
                      >
                        {item.detail}
                      </div>
                    </div>
                    <Badge variant={item.ok ? 'success' : 'warning'} className="shrink-0">
                      {item.ok ? (
                        <CheckCircle2 className="h-3 w-3" />
                      ) : (
                        <TriangleAlert className="h-3 w-3" />
                      )}
                      <span>{item.ok ? t('settings.ready') : t('settings.missing')}</span>
                    </Badge>
                  </div>
                ))}
              </div>

              <Separator className="my-4" />

              {/* Action buttons */}
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                <Button
                  variant={state.setup.can_start ? 'outline' : 'default'}
                  size="sm"
                  data-testid="btn-deploy-oneclick"
                  disabled={Boolean(activeOps)}
                  onClick={onDeploy}
                  className="h-9"
                >
                  <Download className="h-3.5 w-3.5" />
                  <span>{t('settings.deployOneClick')}</span>
                </Button>

                <Button
                  variant="secondary"
                  size="sm"
                  data-testid="btn-import-offline"
                  disabled={Boolean(activeOps)}
                  onClick={onImportOffline}
                  className="h-9"
                >
                  <PackageCheck className="h-3.5 w-3.5" />
                  <span>{t('settings.importOffline')}</span>
                </Button>

                <Button
                  variant="outline"
                  size="sm"
                  data-testid="btn-auto-detect"
                  onClick={onAutoDetect}
                  className="h-9 sm:col-span-2"
                >
                  <SearchCheck className="h-3.5 w-3.5" />
                  <span>{t('settings.autoDetect')}</span>
                </Button>

                <Button
                  variant="default"
                  size="sm"
                  data-testid="btn-service-start"
                  disabled={
                    Boolean(activeOps) ||
                    state.setup.ready_to_generate ||
                    !state.setup.can_start
                  }
                  onClick={onStartService}
                  className="h-9"
                >
                  <Play className="h-3.5 w-3.5" />
                  <span>{t('settings.startService')}</span>
                </Button>

                <Button
                  variant="outline"
                  size="sm"
                  data-testid="btn-service-stop"
                  disabled={!state.setup.service_running || Boolean(state.setup.fixture_mode)}
                  onClick={onStopService}
                  className="h-9 border-destructive/40 text-destructive hover:bg-destructive/10 hover:text-destructive"
                >
                  <Square className="h-3.5 w-3.5" />
                  <span>{t('settings.stopService')}</span>
                </Button>
              </div>
            </CardContent>
          </Card>

          {/* v0.4.1 Engine Extensions Card */}
          <Card data-testid="settings-v041-addons-card">
            <CardHeader className="pb-3">
              <CardTitle className="flex items-center justify-between gap-2">
                <span className="flex items-center gap-2">
                  <Sparkles className="h-4 w-4 text-muted-foreground" />
                  <span>{t('settings.v041CardTitle')}</span>
                </span>
                <Badge
                  variant={engineCaps?.supports_section_edit ? 'success' : 'secondary'}
                  className="font-mono text-[11px]"
                >
                  {engineCaps?.version || t('settings.missing')}
                </Badge>
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-2.5 text-xs">
              {/* Row 1: Engine Version & Upgrade */}
              <div className="flex flex-wrap items-center justify-between gap-2.5 rounded-lg border border-border bg-muted/35 p-3">
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-1.5 font-semibold text-foreground">
                    <span>{t('settings.v041EngineTitle')}</span>
                    <Badge
                      variant={engineCaps?.supports_section_edit ? 'success' : 'warning'}
                      className="text-[11px]"
                    >
                      {engineCaps?.supports_section_edit
                        ? engineCaps.version || t('settings.ready')
                        : t('settings.v041UpgradeNeeded')}
                    </Badge>
                  </div>
                  <p className="mt-0.5 text-[11px] text-muted-foreground">
                    {t('settings.v041EngineDesc')}
                  </p>
                </div>
                <Button
                  type="button"
                  variant="outline"
                  size="xs"
                  data-testid="btn-upgrade-engine"
                  disabled={addonBusy}
                  onClick={() => void handleUpgradeEngine()}
                  className="shrink-0"
                >
                  {upgradingEngine ? (
                    <Loader2 className="h-3 w-3 animate-spin" />
                  ) : (
                    <RefreshCw className="h-3 w-3" />
                  )}
                  <span>{t(upgradingEngine ? 'settings.v041UpgradingBtn' : 'settings.v041UpgradeBtn')}</span>
                </Button>
              </div>

              {/* Row 2: Audio Encoder & Hissyfilter */}
              <div className="flex flex-wrap items-center justify-between gap-2.5 rounded-lg border border-border bg-muted/35 p-3">
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-1.5 font-semibold text-foreground">
                    <span>{t('settings.v041EncoderTitle')}</span>
                    <Badge
                      variant={
                        engineCaps?.audio_encoder_ready && engineCaps?.hissyfilter_ready
                          ? 'success'
                          : 'warning'
                      }
                      className="text-[11px]"
                    >
                      {engineCaps?.audio_encoder_ready && engineCaps?.hissyfilter_ready
                        ? t('settings.ready')
                        : t('settings.missing')}
                    </Badge>
                  </div>
                  <p className="mt-0.5 text-[11px] text-muted-foreground">
                    {t('settings.v041EncoderDesc')}
                  </p>
                </div>
                <Button
                  type="button"
                  variant="outline"
                  size="xs"
                  data-testid="btn-install-audio-encoder"
                  disabled={addonBusy}
                  onClick={() => void handleInstallAudioEncoder()}
                  className="shrink-0"
                >
                  {installingAudioEncoder ? (
                    <Loader2 className="h-3 w-3 animate-spin" />
                  ) : (
                    <Download className="h-3 w-3" />
                  )}
                  <span>
                    {t(
                      installingAudioEncoder
                        ? 'settings.v041InstallingBtn'
                        : 'settings.v041InstallEncoderBtn',
                    )}
                  </span>
                </Button>
              </div>

              {/* Row 3: HTDemucs Stems */}
              <div className="flex flex-wrap items-center justify-between gap-2.5 rounded-lg border border-border bg-muted/35 p-3">
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-1.5 font-semibold text-foreground">
                    <Layers className="h-3.5 w-3.5 text-muted-foreground" />
                    <span>{t('settings.v041StemsTitle')}</span>
                    <Badge variant={stemsReady ? 'success' : 'secondary'} className="text-[11px]">
                      {stemsReady
                        ? installedStems.join(', ')
                        : t('settings.missing')}
                    </Badge>
                  </div>
                  <p className="mt-0.5 text-[11px] text-muted-foreground">
                    {t('settings.v041StemsDesc')}
                  </p>
                </div>
                <Button
                  type="button"
                  variant="outline"
                  size="xs"
                  data-testid="btn-settings-install-stems"
                  disabled={addonBusy}
                  onClick={() => void handleInstallStems6s()}
                  className="shrink-0"
                >
                  {installingStemsModel ? (
                    <Loader2 className="h-3 w-3 animate-spin" />
                  ) : (
                    <Download className="h-3 w-3" />
                  )}
                  <span>
                    {t(
                      installingStemsModel
                        ? 'settings.v041InstallingBtn'
                        : 'settings.v041InstallStemsBtn',
                    )}
                  </span>
                </Button>
              </div>

              {addonError && (
                <div
                  role="alert"
                  data-testid="settings-v041-addon-error"
                  className="flex items-start gap-2 rounded-lg border border-destructive/35 bg-destructive/10 px-3 py-2 text-[11px] text-destructive"
                >
                  <TriangleAlert className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                  <span>{addonError}</span>
                </div>
              )}
            </CardContent>
          </Card>
        </div>

        {/* Right Column: Deployment Config + Appearance + Logs */}
        <div className="space-y-5">
          {/* Deployment Configuration */}
          <Card>
            <CardHeader className="pb-3">
              <CardTitle className="flex items-center gap-2">
                <SlidersHorizontal className="h-4 w-4 text-muted-foreground" />
                <span>{t('settings.configTitle')}</span>
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-3.5 text-xs">
              <div>
                <label className="mb-1.5 block font-medium text-foreground">
                  {t('settings.modelsDir')}
                </label>
                <div className="flex gap-2">
                  <input
                    type="text"
                    value={form.models_dir}
                    onChange={e => setForm(prev => ({ ...prev, models_dir: e.target.value }))}
                    placeholder={state.setup.models.path}
                    className={cn(inputClass, 'flex-1 font-mono')}
                  />
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={browseModelsDir}
                    className="h-[34px] shrink-0"
                  >
                    <FolderOpen className="h-3.5 w-3.5" />
                    <span>{t('settings.chooseDir')}</span>
                  </Button>
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="mb-1.5 block font-medium text-foreground">
                    {t('settings.modelSource')}
                  </label>
                  <select
                    value={form.model_source}
                    onChange={e =>
                      setForm(prev => ({
                        ...prev,
                        model_source: e.target.value as StudioSettings['model_source'],
                      }))
                    }
                    className={inputClass}
                  >
                    <option value="huggingface">Hugging Face</option>
                    <option value="modelscope">ModelScope (国内推荐)</option>
                    <option value="auto">Auto</option>
                  </select>
                </div>

                <div>
                  <label className="mb-1.5 block font-medium text-foreground">
                    {t('settings.pypiMirror')}
                  </label>
                  <select
                    value={form.pypi_mirror}
                    onChange={e =>
                      setForm(prev => ({
                        ...prev,
                        pypi_mirror: e.target.value as StudioSettings['pypi_mirror'],
                      }))
                    }
                    className={inputClass}
                  >
                    <option value="tsinghua">Tsinghua TUNA (国内推荐)</option>
                    <option value="aliyun">Aliyun Mirror</option>
                    <option value="default">Official PyPI</option>
                  </select>
                </div>
              </div>

              <div>
                <label className="mb-1.5 block font-medium text-foreground">
                  {t('settings.precision')}
                </label>
                <select
                  value={form.precision}
                  onChange={e => setForm(prev => ({ ...prev, precision: e.target.value }))}
                  className={inputClass}
                >
                  <option value="">{t('settings.precisionAuto')}</option>
                  <option value="int8">INT8 (10–20 GB VRAM)</option>
                  <option value="int4">INT4 (6–8 GB VRAM)</option>
                  <option value="fp8">FP8 (RTX 40 Series)</option>
                  <option value="bf16">BF16 (24 GB+ VRAM)</option>
                </select>
              </div>

              <label className="flex cursor-pointer items-center gap-2 text-muted-foreground hover:text-foreground">
                <input
                  type="checkbox"
                  checked={form.staged}
                  onChange={e => setForm(prev => ({ ...prev, staged: e.target.checked }))}
                  className="rounded border-input accent-primary"
                />
                <span>{t('settings.stagedMode')}</span>
              </label>

              <div className="pt-1">
                <Button
                  variant="default"
                  size="sm"
                  data-testid="btn-save-settings"
                  onClick={() => onSaveSettings(buildSavePayload())}
                >
                  <Save className="h-3.5 w-3.5" />
                  <span>{t('settings.saveConfig')}</span>
                </Button>
              </div>
            </CardContent>
          </Card>

          {/* Appearance & Language */}
          <Card>
            <CardHeader className="pb-3">
              <CardTitle>{t('settings.appearanceTitle')}</CardTitle>
            </CardHeader>
            <CardContent className="grid grid-cols-2 gap-3 text-xs">
              <div>
                <label className="mb-1.5 block font-medium text-foreground">
                  {t('settings.language')}
                </label>
                <select
                  data-testid="select-locale"
                  value={prefs.locale}
                  onChange={e => onUpdatePrefs({ locale: e.target.value as Locale })}
                  className={inputClass}
                >
                  <option value="zh-CN">简体中文</option>
                  <option value="en">English</option>
                </select>
              </div>
              <div>
                <label className="mb-1.5 block font-medium text-foreground">
                  {t('settings.theme')}
                </label>
                <select
                  data-testid="select-theme"
                  value={prefs.theme}
                  onChange={e => onUpdatePrefs({ theme: e.target.value as ThemeMode })}
                  className={inputClass}
                >
                  <option value="dark">{t('settings.themeDark')}</option>
                  <option value="light">{t('settings.themeLight')}</option>
                  <option value="slassgear">{t('settings.themeSlassGear')}</option>
                  <option value="system">{t('settings.themeSystem')}</option>
                </select>
              </div>
              <div>
                <label htmlFor="settings-zoom" className="mb-1.5 block font-medium text-foreground">
                  {t('settings.zoom')}
                </label>
                <select
                  id="settings-zoom"
                  data-testid="select-zoom"
                  value={prefs.zoom}
                  onChange={e => onUpdatePrefs({ zoom: Number(e.target.value) })}
                  className={inputClass}
                >
                  {[0.9, 1, 1.1, 1.25, 1.5].map(zoom => (
                    <option key={zoom} value={zoom}>
                      {Math.round(zoom * 100)}%
                    </option>
                  ))}
                </select>
                <p className="mt-1 text-[11px] text-muted-foreground">{t('settings.zoomHint')}</p>
              </div>
            </CardContent>
          </Card>

          {/* Service Logs */}
          <Card>
            <CardHeader className="flex-row items-center justify-between space-y-0 pb-3">
              <CardTitle className="flex items-center gap-2">
                <Terminal className="h-4 w-4 text-muted-foreground" />
                <span>{t('settings.logsTitle')}</span>
              </CardTitle>
              <Button variant="outline" size="xs" onClick={refreshLogs}>
                <RefreshCw className={cn('h-3 w-3', loadingLogs && 'animate-spin')} />
                <span>{t('settings.refreshLogs')}</span>
              </Button>
            </CardHeader>
            <CardContent>
              <pre className="max-h-44 overflow-auto rounded-lg border border-border bg-zinc-950 p-3 font-mono text-[11px] leading-relaxed text-zinc-200 dark:bg-black/70">
                {logs || t('settings.noLogs')}
              </pre>
            </CardContent>
          </Card>
        </div>
      </div>

      {/* Optional Style Reverse & Audio Cover Extensions (Default Collapsed) */}
      <div ref={extensionsRef} className="mt-5">
        <CollapsibleSection
          title={t('cover.settingsTitle')}
          subtitle={t('cover.settingsSubtitle')}
          open={extensionsOpen}
          onOpenChange={setExtensionsOpen}
          testId="settings-extensions-toggle"
          badge={
            <Badge variant={extensionsHeaderBadge.variant}>
              {extensionsHeaderBadge.label}
            </Badge>
          }
        >
          <div data-testid="settings-extensions-panel" className="space-y-5 text-xs">
            {/* Style Reverse Engine: Drag-and-Drop Priority Pipeline Rack */}
            <div className="space-y-3">
              <div className="space-y-1">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2 font-semibold text-foreground">
                    <AudioLines className="h-4 w-4 text-muted-foreground" />
                    <span>{t('cover.providerLabel')}</span>
                  </div>
                </div>
                <p className="flex items-center gap-1.5 text-[11px] leading-relaxed text-muted-foreground">
                  <GripVertical className="h-3.5 w-3.5 shrink-0 text-muted-foreground/70" />
                  <span>{t('cover.priorityHint')}</span>
                </p>
              </div>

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
                              className="inline-flex h-6 w-6 items-center justify-center rounded border border-border/80 bg-background text-muted-foreground transition-colors hover:bg-accent hover:text-foreground disabled:pointer-events-none disabled:opacity-35 cursor-pointer"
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
                              className="inline-flex h-6 w-6 items-center justify-center rounded border border-border/80 bg-background text-muted-foreground transition-colors hover:bg-accent hover:text-foreground disabled:pointer-events-none disabled:opacity-35 cursor-pointer"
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
                              isAlwaysOn
                                ? 'cursor-not-allowed opacity-70'
                                : 'cursor-pointer',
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
                                <span className="text-[11px] text-muted-foreground">
                                  {t('cover.taggerBuiltinNotice', { size: taggerSizeMb })}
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
                                onClick={installOnnxTagger}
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
                                    <span>
                                      {t('cover.taggerInstallBtn', { size: taggerSizeMb })}
                                    </span>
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

                      {/* Inline Detail Body: Local AI CLI */}
                      {engineId === 'local-cli' && (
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
                                onClick={redetectCapabilities}
                              >
                                <RefreshCw
                                  className={cn(
                                    'h-3 w-3',
                                    detectingCapabilities && 'animate-spin',
                                  )}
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
                                      'rounded-md border px-2.5 py-1 text-[11px] font-medium transition-colors cursor-pointer',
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
                              <label className="mb-1.5 block font-medium text-foreground">
                                {t('cover.apiBaseLabel')}
                              </label>
                              <input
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
                                className={cn(inputClass, 'font-mono')}
                              />
                            </div>
                            <div>
                              <div className="mb-1.5 flex items-center justify-between gap-2">
                                <label className="block font-medium text-foreground">
                                  {t('cover.apiKeyLabel')}
                                </label>
                                {state.settings.style_reverse_api_key_set && (
                                  <button
                                    type="button"
                                    data-testid="btn-clear-reverse-api-key"
                                    onClick={() => {
                                      setForm(prev => ({ ...prev, style_reverse_api_key: '' }));
                                      void onSaveSettings(
                                        buildSavePayload({
                                          style_reverse_api_key: '',
                                          style_reverse_api_key_clear: true,
                                        }),
                                      );
                                    }}
                                    className="text-[11px] font-medium text-destructive hover:underline cursor-pointer"
                                  >
                                    {t('cover.clearApiKey')}
                                  </button>
                                )}
                              </div>
                              <input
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
                                className={cn(inputClass, 'font-mono')}
                              />
                            </div>
                            <div>
                              <label className="mb-1.5 block font-medium text-foreground">
                                {t('cover.modelLabel')}
                              </label>
                              <input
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
                                className={cn(inputClass, 'font-mono')}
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
                              onClick={testReverseProvider}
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
            </div>

            <Separator />

            {/* SheetSage2 Audio-to-ABC Cover */}
            <div className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2 font-semibold text-foreground">
                  <FileMusic className="h-4 w-4 text-muted-foreground" />
                  <span>{t('cover.sheetSageDirLabel')}</span>
                </div>
                {coverStatus && (
                  <Badge
                    data-testid="sheetsage2-status-badge"
                    variant={coverStatus.available ? 'success' : 'warning'}
                  >
                    {coverStatus.available ? (
                      <CheckCircle2 className="h-3 w-3" />
                    ) : (
                      <TriangleAlert className="h-3 w-3" />
                    )}
                    <span>
                      {coverStatus.available ? t('cover.statusReady') : t('cover.statusMissing')}
                    </span>
                  </Badge>
                )}
              </div>

              <div className="flex flex-wrap gap-2">
                <input
                  type="text"
                  data-testid="input-sheetsage2-dir"
                  value={form.sheetsage2_dir || ''}
                  onChange={e =>
                    setForm(prev => ({ ...prev, sheetsage2_dir: e.target.value }))
                  }
                  placeholder={t('cover.sheetSageDirPlaceholder')}
                  className={cn(inputClass, 'min-w-[220px] flex-1 font-mono')}
                />
                <Button
                  variant="outline"
                  size="sm"
                  data-testid="btn-browse-sheetsage2"
                  onClick={browseSheetSageDir}
                  className="h-[34px] shrink-0"
                >
                  <FolderOpen className="h-3.5 w-3.5" />
                  <span>{t('settings.chooseDir')}</span>
                </Button>
                <Button
                  variant="secondary"
                  size="sm"
                  data-testid="btn-check-sheetsage2"
                  disabled={checkingCover}
                  onClick={checkSheetSageStatus}
                  className="h-[34px] shrink-0"
                >
                  {checkingCover ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <SearchCheck className="h-3.5 w-3.5" />
                  )}
                  <span>{t('cover.checkStatusBtn')}</span>
                </Button>
              </div>

              {coverStatus?.message && (
                <div
                  data-testid="sheetsage2-status-message"
                  className={cn(
                    'rounded-lg border px-3 py-2 text-[11px] leading-relaxed',
                    coverStatus.available
                      ? 'border-border bg-raised text-foreground'
                      : 'border-warning/35 bg-warning/10 text-warning-foreground',
                  )}
                >
                  {coverStatus.message}
                </div>
              )}

              {coverError && (
                <div className="rounded-lg border border-destructive/30 bg-destructive/10 px-3 py-2 text-[11px] text-destructive">
                  {coverError}
                </div>
              )}
            </div>

            <div className="flex items-center justify-end pt-1">
              <Button
                variant="default"
                size="sm"
                data-testid="btn-save-extensions"
                onClick={() => onSaveSettings(buildSavePayload())}
              >
                <Save className="h-3.5 w-3.5" />
                <span>{t('settings.saveConfig')}</span>
              </Button>
            </div>
          </div>
        </CollapsibleSection>
      </div>
    </div>
  );
}
