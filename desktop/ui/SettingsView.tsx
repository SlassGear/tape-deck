import React, { useEffect, useRef, useState } from 'react';
import {
  AudioLines,
  CheckCircle2,
  Cpu,
  Download,
  FileMusic,
  FolderOpen,
  HardDrive,
  Loader2,
  PackageCheck,
  Play,
  RefreshCw,
  Save,
  SearchCheck,
  SlidersHorizontal,
  Square,
  Terminal,
  TriangleAlert,
} from 'lucide-react';
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  CollapsibleSection,
  SegmentedTabs,
  Separator,
  cn,
} from './components/ui';
import { TapeDeckLoading } from './components/brand';
import type {
  AppState,
  CoverStatus,
  Locale,
  Preferences,
  StudioSettings,
  ThemeMode,
} from './types';

interface SettingsViewProps {
  state: AppState;
  prefs: Preferences;
  t: (key: string, values?: Record<string, string | number>) => string;
  onUpdatePrefs: (change: Partial<Preferences>) => void;
  onSaveSettings: (patch: Partial<StudioSettings>) => Promise<void>;
  onDeploy: () => Promise<void>;
  onImportOffline: () => Promise<void>;
  onAutoDetect: () => Promise<void>;
  onStartService: () => Promise<void>;
  onStopService: () => Promise<void>;
}

export function SettingsView({
  state,
  prefs,
  t,
  onUpdatePrefs,
  onSaveSettings,
  onDeploy,
  onImportOffline,
  onAutoDetect,
  onStartService,
  onStopService,
}: SettingsViewProps) {
  const [form, setForm] = useState<StudioSettings>(state.settings);
  const lastSyncedSettingsRef = useRef<string>(JSON.stringify(state.settings));
  const [logs, setLogs] = useState<string>('');
  const [loadingLogs, setLoadingLogs] = useState(false);
  const [extensionsOpen, setExtensionsOpen] = useState(false);
  const [coverStatus, setCoverStatus] = useState<CoverStatus | null>(null);
  const [checkingCover, setCheckingCover] = useState(false);
  const [coverError, setCoverError] = useState<string | null>(null);

  useEffect(() => {
    const serialized = JSON.stringify(state.settings);
    if (serialized !== lastSyncedSettingsRef.current) {
      lastSyncedSettingsRef.current = serialized;
      setForm(state.settings);
    }
  }, [state.settings]);

  const gpu = state.setup.hardware?.hardware?.gpus?.[0];
  const rec = state.setup.hardware?.recommended;
  const activeOps = state.jobs.find(
    j => (j.kind === 'deploy' || j.kind === 'service') && (j.status === 'running' || j.status === 'queued')
  );
  const latestFailedOp = !activeOps && !state.setup.ready_to_generate
    ? state.jobs.find(j => (j.kind === 'deploy' || j.kind === 'service') && j.status === 'failed')
    : undefined;
  const isWarming = !activeOps && state.setup.service_readiness === 'warming';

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

  const reverseProvider: 'local-mir' | 'openai-compatible' =
    form.style_reverse_provider === 'openai-compatible' ? 'openai-compatible' : 'local-mir';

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
              : 'border-[#4ADE80]/35 bg-muted/60'
          )}
        >
          <TapeDeckLoading
            scale={1.5}
            mode={latestFailedOp ? 'error' : 'boot'}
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
                  variant="default"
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
                  className="h-9 bg-emerald-600 text-white hover:bg-emerald-600/90 dark:bg-emerald-600 dark:text-white dark:hover:bg-emerald-500"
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
                  onClick={() => onSaveSettings(form)}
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
      <div className="mt-5">
        <CollapsibleSection
          title={t('cover.settingsTitle')}
          subtitle={t('cover.settingsSubtitle')}
          open={extensionsOpen}
          onOpenChange={setExtensionsOpen}
          testId="settings-extensions-toggle"
          badge={
            <Badge variant={reverseProvider === 'openai-compatible' ? 'success' : 'secondary'}>
              {reverseProvider === 'openai-compatible'
                ? t('reverse.badgeMultimodal')
                : t('reverse.badgeLocal')}
            </Badge>
          }
        >
          <div data-testid="settings-extensions-panel" className="space-y-5 text-xs">
            {/* Style Reverse Engine */}
            <div className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2 font-semibold text-foreground">
                  <AudioLines className="h-4 w-4 text-muted-foreground" />
                  <span>{t('cover.providerLabel')}</span>
                </div>
                <SegmentedTabs<'local-mir' | 'openai-compatible'>
                  value={reverseProvider}
                  onValueChange={val =>
                    setForm(prev => ({ ...prev, style_reverse_provider: val }))
                  }
                  items={[
                    {
                      value: 'local-mir',
                      label: t('cover.providerLocal'),
                      testId: 'provider-local-mir',
                    },
                    {
                      value: 'openai-compatible',
                      label: t('cover.providerMultimodal'),
                      testId: 'provider-openai-compatible',
                    },
                  ]}
                />
              </div>

              {reverseProvider === 'openai-compatible' && (
                <div className="grid grid-cols-1 gap-3 rounded-lg border border-border bg-muted/35 p-3.5 md:grid-cols-3">
                  <div>
                    <label className="mb-1.5 block font-medium text-foreground">
                      {t('cover.apiBaseLabel')}
                    </label>
                    <input
                      type="text"
                      data-testid="input-reverse-api-base"
                      value={form.style_reverse_api_base || ''}
                      onChange={e =>
                        setForm(prev => ({ ...prev, style_reverse_api_base: e.target.value }))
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
                            void onSaveSettings({
                              ...form,
                              style_reverse_api_key: '',
                              style_reverse_api_key_clear: true,
                            });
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
                        setForm(prev => ({ ...prev, style_reverse_api_key: e.target.value }))
                      }
                      placeholder={
                        state.settings.style_reverse_api_key_set && !form.style_reverse_api_key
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
                        setForm(prev => ({ ...prev, style_reverse_model: e.target.value }))
                      }
                      placeholder={t('cover.modelPlaceholder')}
                      className={cn(inputClass, 'font-mono')}
                    />
                  </div>
                </div>
              )}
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
                      ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300'
                      : 'border-amber-500/30 bg-amber-500/10 text-amber-800 dark:text-amber-300',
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
                onClick={() => onSaveSettings(form)}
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
