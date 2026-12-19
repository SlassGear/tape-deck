import React, { useEffect, useState } from 'react';
import {
  CheckCircle2,
  Cpu,
  Download,
  FolderOpen,
  HardDrive,
  Loader2,
  PackageCheck,
  Play,
  RefreshCw,
  Save,
  SearchCheck,
  Square,
  Terminal,
  TriangleAlert,
} from 'lucide-react';
import type { AppState, Locale, Preferences, StudioSettings, ThemeMode } from './types';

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
  const [logs, setLogs] = useState<string>('');
  const [loadingLogs, setLoadingLogs] = useState(false);

  useEffect(() => {
    setForm(state.settings);
  }, [state.settings]);

  const gpu = state.setup.hardware?.hardware?.gpus?.[0];
  const rec = state.setup.hardware?.recommended;
  const activeOps = state.jobs.find(
    j => (j.kind === 'deploy' || j.kind === 'service') && (j.status === 'running' || j.status === 'queued')
  );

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

  return (
    <div data-testid="settings-view" className="mx-auto w-full max-w-[1280px] flex-1 overflow-y-auto p-5">
      <div className="mb-5">
        <h1 className="text-xl font-bold text-slate-900 dark:text-slate-100">{t('settings.title')}</h1>
        <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">{t('settings.subtitle')}</p>
      </div>

      {activeOps && (
        <div className="mb-5 flex items-center gap-3 rounded-2xl border border-sky-400/40 bg-sky-500/10 p-4 text-xs">
          <Loader2 className="h-4 w-4 shrink-0 animate-spin text-sky-500" />
          <div>
            <div className="font-semibold text-slate-900 dark:text-slate-100">{activeOps.label}</div>
            <div className="mt-0.5 text-slate-600 dark:text-slate-300">{activeOps.message}</div>
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        {/* Left Column: Hardware + Checklist + Actions */}
        <div className="space-y-5">
          {/* Hardware Card */}
          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
            <div className="mb-3 flex items-center gap-2">
              <Cpu className="h-4 w-4 text-sky-500" />
              <h2 className="text-sm font-bold">{t('settings.hardwareTitle')}</h2>
            </div>
            {gpu ? (
              <div className="space-y-2 text-xs">
                <div className="flex items-center justify-between rounded-xl bg-slate-50 px-3 py-2 dark:bg-slate-950">
                  <span className="text-slate-500">{t('settings.gpuDetected')}</span>
                  <span className="font-semibold text-slate-900 dark:text-slate-100">
                    {gpu.name} ({gpu.total_bytes ? `${(gpu.total_bytes / 1024 ** 3).toFixed(1)} GB` : ''})
                  </span>
                </div>
                {rec && (
                  <div className="flex items-center justify-between rounded-xl bg-slate-50 px-3 py-2 dark:bg-slate-950">
                    <span className="text-slate-500">{t('settings.recommended')}</span>
                    <span className="font-mono font-semibold text-emerald-600 dark:text-emerald-400">
                      {rec.runtime} · {rec.precision?.toUpperCase()} · {rec.staged ? 'Staged' : 'Streamed'}
                    </span>
                  </div>
                )}
              </div>
            ) : (
              <p className="rounded-xl bg-slate-50 p-3 text-xs text-slate-500 dark:bg-slate-950 dark:text-slate-400">
                {t('settings.gpuNone')}
              </p>
            )}
          </section>

          {/* Local Components Checklist */}
          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
            <div className="mb-3 flex items-center gap-2">
              <HardDrive className="h-4 w-4 text-violet-500" />
              <h2 className="text-sm font-bold">{t('settings.checklistTitle')}</h2>
            </div>

            <div className="space-y-2.5">
              {checklist.map(item => (
                <div
                  key={item.label}
                  className="flex items-start justify-between gap-3 rounded-xl border border-slate-200/80 bg-slate-50/70 p-3 dark:border-slate-800 dark:bg-slate-950/60"
                >
                  <div className="min-w-0">
                    <div className="text-xs font-semibold text-slate-800 dark:text-slate-200">{item.label}</div>
                    <div className="mt-0.5 truncate font-mono text-[11px] text-slate-500 dark:text-slate-400" title={item.detail}>
                      {item.detail}
                    </div>
                  </div>
                  <span
                    className={`inline-flex shrink-0 items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                      item.ok
                        ? 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300'
                        : 'bg-amber-500/15 text-amber-700 dark:text-amber-300'
                    }`}
                  >
                    {item.ok ? <CheckCircle2 className="h-3 w-3" /> : <TriangleAlert className="h-3 w-3" />}
                    {item.ok ? t('settings.ready') : t('settings.missing')}
                  </span>
                </div>
              ))}
            </div>

            {/* Action buttons */}
            <div className="mt-4 grid grid-cols-1 gap-2 sm:grid-cols-2">
              <button
                type="button"
                data-testid="btn-deploy-oneclick"
                disabled={Boolean(activeOps)}
                onClick={onDeploy}
                className="flex items-center justify-center gap-1.5 rounded-xl bg-gradient-to-r from-sky-500 to-indigo-500 px-3 py-2.5 text-xs font-semibold text-white transition hover:brightness-110 disabled:opacity-45"
              >
                <Download className="h-3.5 w-3.5" />
                <span>{t('settings.deployOneClick')}</span>
              </button>

              <button
                type="button"
                data-testid="btn-import-offline"
                disabled={Boolean(activeOps)}
                onClick={onImportOffline}
                className="flex items-center justify-center gap-1.5 rounded-xl border border-violet-300 bg-violet-50 px-3 py-2.5 text-xs font-semibold text-violet-700 hover:bg-violet-100 disabled:opacity-45 dark:border-violet-500/40 dark:bg-violet-500/15 dark:text-violet-300 dark:hover:bg-violet-500/25"
              >
                <PackageCheck className="h-3.5 w-3.5" />
                <span>{t('settings.importOffline')}</span>
              </button>

              <button
                type="button"
                data-testid="btn-auto-detect"
                onClick={onAutoDetect}
                className="flex items-center justify-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-xs font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700 sm:col-span-2"
              >
                <SearchCheck className="h-3.5 w-3.5" />
                <span>{t('settings.autoDetect')}</span>
              </button>

              <button
                type="button"
                data-testid="btn-service-start"
                disabled={Boolean(activeOps) || state.setup.ready_to_generate || !state.setup.can_start}
                onClick={onStartService}
                className="flex items-center justify-center gap-1.5 rounded-xl bg-emerald-600 px-3 py-2.5 text-xs font-semibold text-white hover:bg-emerald-500 disabled:opacity-40"
              >
                <Play className="h-3.5 w-3.5" />
                <span>{t('settings.startService')}</span>
              </button>

              <button
                type="button"
                data-testid="btn-service-stop"
                disabled={!state.setup.service_running || Boolean(state.setup.fixture_mode)}
                onClick={onStopService}
                className="flex items-center justify-center gap-1.5 rounded-xl border border-rose-300 bg-rose-50 px-3 py-2.5 text-xs font-semibold text-rose-700 hover:bg-rose-100 disabled:opacity-40 dark:border-rose-500/40 dark:bg-rose-500/15 dark:text-rose-300"
              >
                <Square className="h-3.5 w-3.5" />
                <span>{t('settings.stopService')}</span>
              </button>
            </div>
          </section>
        </div>

        {/* Right Column: Deployment Config + Appearance + Logs */}
        <div className="space-y-5">
          {/* Deployment Configuration */}
          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
            <h2 className="mb-3 text-sm font-bold">{t('settings.configTitle')}</h2>
            <div className="space-y-3 text-xs">
              <div>
                <label className="mb-1 block font-medium text-slate-700 dark:text-slate-300">
                  {t('settings.modelsDir')}
                </label>
                <div className="flex gap-2">
                  <input
                    type="text"
                    value={form.models_dir}
                    onChange={e => setForm(prev => ({ ...prev, models_dir: e.target.value }))}
                    placeholder={state.setup.models.path}
                    className="flex-1 rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 font-mono text-xs dark:border-slate-700 dark:bg-slate-950"
                  />
                  <button
                    type="button"
                    onClick={browseModelsDir}
                    className="inline-flex items-center gap-1 rounded-xl border border-slate-200 px-3 py-2 font-medium hover:bg-slate-50 dark:border-slate-700 dark:hover:bg-slate-800"
                  >
                    <FolderOpen className="h-3.5 w-3.5" />
                    {t('settings.chooseDir')}
                  </button>
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="mb-1 block font-medium text-slate-700 dark:text-slate-300">
                    {t('settings.modelSource')}
                  </label>
                  <select
                    value={form.model_source}
                    onChange={e => setForm(prev => ({ ...prev, model_source: e.target.value as StudioSettings['model_source'] }))}
                    className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 dark:border-slate-700 dark:bg-slate-950"
                  >
                    <option value="huggingface">Hugging Face</option>
                    <option value="modelscope">ModelScope (国内推荐)</option>
                    <option value="auto">Auto</option>
                  </select>
                </div>

                <div>
                  <label className="mb-1 block font-medium text-slate-700 dark:text-slate-300">
                    {t('settings.pypiMirror')}
                  </label>
                  <select
                    value={form.pypi_mirror}
                    onChange={e => setForm(prev => ({ ...prev, pypi_mirror: e.target.value as StudioSettings['pypi_mirror'] }))}
                    className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 dark:border-slate-700 dark:bg-slate-950"
                  >
                    <option value="tsinghua">Tsinghua TUNA (国内推荐)</option>
                    <option value="aliyun">Aliyun Mirror</option>
                    <option value="default">Official PyPI</option>
                  </select>
                </div>
              </div>

              <div>
                <label className="mb-1 block font-medium text-slate-700 dark:text-slate-300">
                  {t('settings.precision')}
                </label>
                <select
                  value={form.precision}
                  onChange={e => setForm(prev => ({ ...prev, precision: e.target.value }))}
                  className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 dark:border-slate-700 dark:bg-slate-950"
                >
                  <option value="">{t('settings.precisionAuto')}</option>
                  <option value="int8">INT8 (10–20 GB VRAM)</option>
                  <option value="int4">INT4 (6–8 GB VRAM)</option>
                  <option value="fp8">FP8 (RTX 40 Series)</option>
                  <option value="bf16">BF16 (24 GB+ VRAM)</option>
                </select>
              </div>

              <label className="flex cursor-pointer items-center gap-2 text-slate-600 dark:text-slate-300">
                <input
                  type="checkbox"
                  checked={form.staged}
                  onChange={e => setForm(prev => ({ ...prev, staged: e.target.checked }))}
                  className="rounded accent-sky-500"
                />
                <span>{t('settings.stagedMode')}</span>
              </label>

              <button
                type="button"
                data-testid="btn-save-settings"
                onClick={() => onSaveSettings(form)}
                className="inline-flex items-center gap-1.5 rounded-xl bg-slate-900 px-4 py-2 text-xs font-semibold text-white hover:bg-sky-600 dark:bg-sky-500 dark:hover:bg-sky-400"
              >
                <Save className="h-3.5 w-3.5" />
                <span>{t('settings.saveConfig')}</span>
              </button>
            </div>
          </section>

          {/* Appearance & Language */}
          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
            <h2 className="mb-3 text-sm font-bold">{t('settings.appearanceTitle')}</h2>
            <div className="grid grid-cols-2 gap-3 text-xs">
              <div>
                <label className="mb-1 block font-medium text-slate-700 dark:text-slate-300">
                  {t('settings.language')}
                </label>
                <select
                  data-testid="select-locale"
                  value={prefs.locale}
                  onChange={e => onUpdatePrefs({ locale: e.target.value as Locale })}
                  className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 dark:border-slate-700 dark:bg-slate-950"
                >
                  <option value="zh-CN">简体中文</option>
                  <option value="en">English</option>
                </select>
              </div>
              <div>
                <label className="mb-1 block font-medium text-slate-700 dark:text-slate-300">
                  {t('settings.theme')}
                </label>
                <select
                  data-testid="select-theme"
                  value={prefs.theme}
                  onChange={e => onUpdatePrefs({ theme: e.target.value as ThemeMode })}
                  className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 dark:border-slate-700 dark:bg-slate-950"
                >
                  <option value="dark">{t('settings.themeDark')}</option>
                  <option value="light">{t('settings.themeLight')}</option>
                  <option value="system">{t('settings.themeSystem')}</option>
                </select>
              </div>
            </div>
          </section>

          {/* Service Logs */}
          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
            <div className="mb-2.5 flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Terminal className="h-4 w-4 text-slate-500" />
                <h2 className="text-sm font-bold">{t('settings.logsTitle')}</h2>
              </div>
              <button
                type="button"
                onClick={refreshLogs}
                className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1 text-[11px] font-medium hover:bg-slate-50 dark:border-slate-700 dark:hover:bg-slate-800"
              >
                <RefreshCw className={`h-3 w-3 ${loadingLogs ? 'animate-spin' : ''}`} />
                {t('settings.refreshLogs')}
              </button>
            </div>
            <pre className="max-h-40 overflow-auto rounded-xl bg-slate-950 p-3 font-mono text-[11px] leading-relaxed text-slate-300">
              {logs || t('settings.noLogs')}
            </pre>
          </section>
        </div>
      </div>
    </div>
  );
}
