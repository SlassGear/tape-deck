import React from 'react';
import {
  CheckCircle2,
  Cpu,
  Download,
  ExternalLink,
  FolderOpen,
  HardDrive,
  PackageCheck,
  Play,
  Save,
  SearchCheck,
  SlidersHorizontal,
  Square,
  TriangleAlert,
} from 'lucide-react';
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  QuietDisclosure,
  Separator,
  cn,
} from '../components/ui';
import type { AppState, StudioSettings } from '../types';
import { SETTINGS_INPUT_CLASS } from './types';

export interface EngineTabProps {
  state: AppState;
  form: StudioSettings;
  setForm: React.Dispatch<React.SetStateAction<StudioSettings>>;
  dirty: boolean;
  busy: boolean;
  saving?: boolean;
  onDeploy: () => Promise<void>;
  onImportOffline: () => Promise<void>;
  onAutoDetect: () => Promise<void>;
  onStartService: () => Promise<void>;
  onStopService: () => Promise<void>;
  onSave: () => Promise<void> | void;
  onOpenExternal: (url: string) => void;
  t: (key: string, values?: Record<string, string | number>) => string;
}

export function EngineTab({
  state,
  form,
  setForm,
  dirty,
  busy,
  saving = false,
  onDeploy,
  onImportOffline,
  onAutoDetect,
  onStartService,
  onStopService,
  onSave,
  onOpenExternal,
  t,
}: EngineTabProps) {
  const gpu = state.setup.hardware?.hardware?.gpus?.[0];
  const rec = state.setup.hardware?.recommended;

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

  async function browseModelsDir() {
    const picked = await window.aceStudio.choose('modelsDir');
    if (picked) {
      setForm(prev => ({ ...prev, models_dir: picked }));
    }
  }

  return (
    <div className="space-y-5">
      {/* 1. Engine Source & Hardware Card */}
      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="flex items-center gap-2">
            <Cpu className="h-4 w-4 text-muted-foreground" />
            <span>{t('settings.hardwareTitle')}</span>
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-2 text-xs">
          {gpu ? (
            <>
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
            </>
          ) : (
            <p className="rounded-lg border border-border bg-muted/40 p-3 text-xs text-muted-foreground">
              {t('settings.gpuNone')}
            </p>
          )}

          {/* ACE Music Attribution Row */}
          <div className="flex items-center justify-between gap-3 rounded-lg border border-border bg-muted/40 px-3 py-2.5">
            <span className="text-muted-foreground">{t('settings.enginePoweredBy')}</span>
            <button
              type="button"
              data-testid="link-ace-music"
              onClick={() => onOpenExternal('https://acemusic.ai')}
              title="https://acemusic.ai"
              className="inline-flex items-center gap-1 text-xs font-medium text-foreground underline underline-offset-2 transition-colors hover:text-action-text cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring rounded-xs"
            >
              <span>ACE Music</span>
              <ExternalLink className="h-3 w-3 text-muted-foreground" aria-hidden="true" />
            </button>
          </div>
        </CardContent>
      </Card>

      {/* 2. Local Components Checklist & Service Controls Card */}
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

          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
            <Button
              type="button"
              variant="default"
              size="sm"
              data-testid="btn-service-start"
              disabled={busy || state.setup.ready_to_generate || !state.setup.can_start}
              onClick={() => void onStartService()}
              className="h-9"
            >
              <Play className="h-3.5 w-3.5" />
              <span>{t('settings.startService')}</span>
            </Button>

            <Button
              type="button"
              variant="outline"
              size="sm"
              data-testid="btn-service-stop"
              disabled={!state.setup.service_running || Boolean(state.setup.fixture_mode)}
              onClick={() => void onStopService()}
              className="h-9 border-destructive/40 text-destructive hover:bg-destructive/10 hover:text-destructive"
            >
              <Square className="h-3.5 w-3.5" />
              <span>{t('settings.stopService')}</span>
            </Button>
          </div>
        </CardContent>
      </Card>

      {/* 3. Low-frequency Maintenance & Download Mirrors (collapsed when engine is ready, forced open when setup is needed) */}
      <QuietDisclosure
        persistId="settings-engine-maintenance"
        testId="settings-engine-maintenance-disclosure"
        title={t('settings.engineMaintenance')}
        note={t('settings.engineMaintenanceNote')}
        defaultOpen={false}
        force={!state.setup.ready_to_generate}
        className="rounded-xl shadow-xs"
        bodyClassName="space-y-4 p-4 text-xs"
      >
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
          <Button
            type="button"
            variant={state.setup.can_start ? 'outline' : 'default'}
            size="sm"
            data-testid="btn-deploy-oneclick"
            disabled={busy}
            onClick={() => void onDeploy()}
            className="h-9"
          >
            <Download className="h-3.5 w-3.5" />
            <span>{t('settings.deployOneClick')}</span>
          </Button>

          <Button
            type="button"
            variant="secondary"
            size="sm"
            data-testid="btn-import-offline"
            disabled={busy}
            onClick={() => void onImportOffline()}
            className="h-9"
          >
            <PackageCheck className="h-3.5 w-3.5" />
            <span>{t('settings.importOffline')}</span>
          </Button>

          <Button
            type="button"
            variant="outline"
            size="sm"
            data-testid="btn-auto-detect"
            onClick={() => void onAutoDetect()}
            className="h-9 sm:col-span-2"
          >
            <SearchCheck className="h-3.5 w-3.5" />
            <span>{t('settings.autoDetect')}</span>
          </Button>
        </div>

        <Separator />

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div>
            <label
              htmlFor="settings-model-source"
              className="mb-1.5 block font-medium text-foreground"
            >
              {t('settings.modelSource')}
            </label>
            <select
              id="settings-model-source"
              value={form.model_source}
              onChange={e =>
                setForm(prev => ({
                  ...prev,
                  model_source: e.target.value as StudioSettings['model_source'],
                }))
              }
              className={SETTINGS_INPUT_CLASS}
            >
              <option value="huggingface">Hugging Face</option>
              <option value="modelscope">ModelScope (国内推荐)</option>
              <option value="auto">Auto</option>
            </select>
          </div>

          <div>
            <label
              htmlFor="settings-pypi-mirror"
              className="mb-1.5 block font-medium text-foreground"
            >
              {t('settings.pypiMirror')}
            </label>
            <select
              id="settings-pypi-mirror"
              value={form.pypi_mirror}
              onChange={e =>
                setForm(prev => ({
                  ...prev,
                  pypi_mirror: e.target.value as StudioSettings['pypi_mirror'],
                }))
              }
              className={SETTINGS_INPUT_CLASS}
            >
              <option value="tsinghua">Tsinghua TUNA (国内推荐)</option>
              <option value="aliyun">Aliyun Mirror</option>
              <option value="default">Official PyPI</option>
            </select>
          </div>
        </div>
      </QuietDisclosure>

      {/* 4. Deployment & Inference Configuration Card */}
      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="flex items-center gap-2">
            <SlidersHorizontal className="h-4 w-4 text-muted-foreground" />
            <span>{t('settings.configTitle')}</span>
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-3.5 text-xs">
          <div>
            <label
              htmlFor="settings-models-dir"
              className="mb-1.5 block font-medium text-foreground"
            >
              {t('settings.modelsDir')}
            </label>
            <div className="flex gap-2">
              <input
                id="settings-models-dir"
                type="text"
                value={form.models_dir}
                onChange={e => setForm(prev => ({ ...prev, models_dir: e.target.value }))}
                placeholder={state.setup.models.path}
                className={cn(SETTINGS_INPUT_CLASS, 'flex-1 font-mono')}
              />
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => void browseModelsDir()}
                className="h-[34px] shrink-0"
              >
                <FolderOpen className="h-3.5 w-3.5" />
                <span>{t('settings.chooseDir')}</span>
              </Button>
            </div>
          </div>

          <div>
            <label
              htmlFor="settings-precision"
              className="mb-1.5 block font-medium text-foreground"
            >
              {t('settings.precision')}
            </label>
            <select
              id="settings-precision"
              value={form.precision}
              onChange={e => setForm(prev => ({ ...prev, precision: e.target.value }))}
              className={SETTINGS_INPUT_CLASS}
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

          <div className="flex flex-wrap items-center justify-end gap-3 pt-1">
            {dirty && (
              <span
                data-testid="settings-engine-dirty"
                className="text-[11px] font-medium text-warning-foreground"
              >
                {t('settings.unsavedChanges')}
              </span>
            )}
            <Button
              type="button"
              variant="default"
              size="sm"
              data-testid="btn-save-settings"
              disabled={saving}
              onClick={() => void onSave()}
            >
              <Save className="h-3.5 w-3.5" />
              <span>{t('settings.saveConfig')}</span>
            </Button>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
