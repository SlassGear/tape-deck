import React, { useRef, useState } from 'react';
import {
  CheckCircle2,
  Download,
  FileMusic,
  FolderOpen,
  Layers,
  Loader2,
  RefreshCw,
  Save,
  SearchCheck,
  Sparkles,
  TriangleAlert,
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
import type { AppState, CoverStatus, StudioSettings } from '../types';
import { SETTINGS_INPUT_CLASS } from './types';

export interface AddonsTabProps {
  state: AppState;
  form: StudioSettings;
  setForm: React.Dispatch<React.SetStateAction<StudioSettings>>;
  dirty: boolean;
  activeOpsBusy: boolean;
  saving?: boolean;
  onSave: () => Promise<void> | void;
  onApplyState?: (next: AppState) => void;
  onNotice?: (message: string) => void;
  t: (key: string, values?: Record<string, string | number>) => string;
}

export function AddonsTab({
  state,
  form,
  setForm,
  dirty,
  activeOpsBusy,
  saving = false,
  onSave,
  onApplyState,
  onNotice,
  t,
}: AddonsTabProps) {
  const [upgradingEngine, setUpgradingEngine] = useState(false);
  const [installingAudioEncoder, setInstallingAudioEncoder] = useState(false);
  const [installingStemsModel, setInstallingStemsModel] = useState(false);
  const [addonError, setAddonError] = useState<string | null>(null);
  const busyRef = useRef(false);

  const [coverStatus, setCoverStatus] = useState<CoverStatus | null>(null);
  const [checkingCover, setCheckingCover] = useState(false);
  const [coverError, setCoverError] = useState<string | null>(null);

  const engineCaps = state.engine_capabilities;
  const installedStems = engineCaps?.installed_stem_models || [];
  const stemsReady = Boolean(engineCaps?.stems_engine_ready && installedStems.length > 0);
  const addonBusy =
    upgradingEngine || installingAudioEncoder || installingStemsModel || activeOpsBusy;

  async function handleUpgradeEngine() {
    if (busyRef.current || addonBusy) return;
    busyRef.current = true;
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
      busyRef.current = false;
      setUpgradingEngine(false);
    }
  }

  async function handleInstallAudioEncoder() {
    if (busyRef.current || addonBusy) return;
    busyRef.current = true;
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
      busyRef.current = false;
      setInstallingAudioEncoder(false);
    }
  }

  async function handleInstallStems6s() {
    if (busyRef.current || addonBusy) return;
    busyRef.current = true;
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
      busyRef.current = false;
      setInstallingStemsModel(false);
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

  return (
    <div className="space-y-5">
      {/* v0.4.1 Engine Extensions & Stems Card */}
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
          <CardDescription>{t('settings.addonsSubtitle')}</CardDescription>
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
              <span>
                {t(upgradingEngine ? 'settings.v041UpgradingBtn' : 'settings.v041UpgradeBtn')}
              </span>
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
                  {stemsReady ? installedStems.join(', ') : t('settings.missing')}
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

      {/* SheetSage2 Audio-to-ABC Cover Card */}
      <Card data-testid="settings-sheetsage2-card">
        <CardHeader className="pb-3">
          <CardTitle className="flex items-center justify-between gap-2">
            <span className="flex items-center gap-2">
              <FileMusic className="h-4 w-4 text-muted-foreground" />
              <span>{t('cover.sheetSageDirLabel')}</span>
            </span>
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
          </CardTitle>
          <CardDescription>{t('settings.sheetSageSubtitle')}</CardDescription>
        </CardHeader>
        <CardContent className="space-y-3 text-xs">
          <div className="flex flex-wrap gap-2">
            <label htmlFor="input-sheetsage2-dir" className="sr-only">
              {t('cover.sheetSageDirLabel')}
            </label>
            <input
              id="input-sheetsage2-dir"
              type="text"
              data-testid="input-sheetsage2-dir"
              value={form.sheetsage2_dir || ''}
              onChange={e => setForm(prev => ({ ...prev, sheetsage2_dir: e.target.value }))}
              placeholder={t('cover.sheetSageDirPlaceholder')}
              className={cn(SETTINGS_INPUT_CLASS, 'min-w-[220px] flex-1 font-mono')}
            />
            <Button
              type="button"
              variant="outline"
              size="sm"
              data-testid="btn-browse-sheetsage2"
              onClick={() => void browseSheetSageDir()}
              className="h-[34px] shrink-0"
            >
              <FolderOpen className="h-3.5 w-3.5" />
              <span>{t('settings.chooseDir')}</span>
            </Button>
            <Button
              type="button"
              variant="secondary"
              size="sm"
              data-testid="btn-check-sheetsage2"
              disabled={checkingCover}
              onClick={() => void checkSheetSageStatus()}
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
            <div
              role="alert"
              className="rounded-lg border border-destructive/30 bg-destructive/10 px-3 py-2 text-[11px] text-destructive"
            >
              {coverError}
            </div>
          )}

          <div className="flex flex-wrap items-center justify-end gap-3 pt-1">
            {dirty && (
              <span
                data-testid="settings-addons-dirty"
                className="text-[11px] font-medium text-warning-foreground"
              >
                {t('settings.unsavedChanges')}
              </span>
            )}
            <Button
              type="button"
              variant="default"
              size="sm"
              data-testid="btn-save-addons"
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
