import React, { useEffect, useMemo, useRef, useState } from 'react';
import { TapeDeckLoading } from './components/brand';
import { Button, Card, cn } from './components/ui';
import { jobText } from './i18n';
import { AddonsTab } from './settings/AddonsTab';
import { EngineTab } from './settings/EngineTab';
import { EnvironmentTab } from './settings/EnvironmentTab';
import { GeneralTab } from './settings/GeneralTab';
import { LogsTab } from './settings/LogsTab';
import { ReverseTab } from './settings/ReverseTab';
import { SettingsTabs } from './settings/SettingsTabs';
import {
  computeSettingsDirty,
  getPrimaryEnabledEngine,
  normalizeReverseCli,
  normalizeReverseEnabled,
  normalizeReversePriority,
  rememberSettingsTab,
  storedSettingsTab,
  type SettingsTab,
} from './settings/types';
import type { AppState, Preferences, StudioSettings } from './types';

export interface SettingsViewProps {
  state: AppState;
  prefs: Preferences;
  t: (key: string, values?: Record<string, string | number>) => string;
  initialTab?: SettingsTab | null;
  onConsumeInitialTab?: () => void;
  onUpdatePrefs: (change: Partial<Preferences>) => void;
  onSaveSettings: (patch: Partial<StudioSettings>) => Promise<void>;
  onDeploy: () => Promise<void>;
  onAutoDetect: () => Promise<void>;
  onStartService: () => Promise<void>;
  onStopService: () => Promise<void>;
  onApplyState?: (next: AppState) => void;
  onNotice?: (message: string) => void;
  onOpenExternal: (url: string) => void;
}

function settingsValueEqual(a: unknown, b: unknown): boolean {
  if (Object.is(a, b)) return true;
  if (a == null || b == null) return false;
  if (typeof a === 'object' && typeof b === 'object') {
    return JSON.stringify(a) === JSON.stringify(b);
  }
  return false;
}

export function SettingsView({
  state,
  prefs,
  t,
  initialTab = null,
  onConsumeInitialTab,
  onUpdatePrefs,
  onSaveSettings,
  onDeploy,
  onAutoDetect,
  onStartService,
  onStopService,
  onApplyState,
  onNotice,
  onOpenExternal,
}: SettingsViewProps) {
  const [activeTab, setActiveTab] = useState<SettingsTab>(() => initialTab || storedSettingsTab());
  const [focusBundleToken, setFocusBundleToken] = useState(0);
  const [form, setForm] = useState<StudioSettings>(state.settings);
  const [saving, setSaving] = useState(false);
  const savingRef = useRef(false);
  const prevSavedRef = useRef<StudioSettings>(state.settings);

  useEffect(() => {
    const prevSaved = prevSavedRef.current;
    const nextSaved = state.settings;
    if (prevSaved === nextSaved) return;
    setForm(current => {
      let changed = false;
      const merged: StudioSettings = { ...current };
      const keys = new Set<keyof StudioSettings>([
        ...(Object.keys(prevSaved) as Array<keyof StudioSettings>),
        ...(Object.keys(nextSaved) as Array<keyof StudioSettings>),
      ]);
      const mergedRecord = merged as unknown as Record<string, unknown>;
      for (const k of keys) {
        const curVal = current[k];
        const prevVal = prevSaved[k];
        const nextVal = nextSaved[k];
        if (settingsValueEqual(curVal, prevVal) && !settingsValueEqual(curVal, nextVal)) {
          mergedRecord[k] = nextVal;
          changed = true;
        }
      }
      return changed ? merged : current;
    });
    prevSavedRef.current = nextSaved;
  }, [state.settings]);

  useEffect(() => {
    if (!initialTab) return;
    setActiveTab(initialTab);
    rememberSettingsTab(initialTab);
    onConsumeInitialTab?.();
  }, [initialTab, onConsumeInitialTab]);

  function handleSelectTab(next: SettingsTab) {
    setActiveTab(next);
    rememberSettingsTab(next);
  }

  const dirty = useMemo(() => computeSettingsDirty(form, state.settings), [form, state.settings]);

  const activeOps = state.jobs.find(
    j =>
      (j.kind === 'deploy' ||
        j.kind === 'runtime' ||
        j.kind === 'service' ||
        j.kind === 'upgrade' ||
        j.kind === 'addon' ||
        j.kind === 'stems') &&
      (j.status === 'running' || j.status === 'queued'),
  );
  const latestFailedOp =
    !activeOps && !state.setup.ready_to_generate
      ? state.jobs.find(j => (j.kind === 'deploy' || j.kind === 'service') && j.status === 'failed')
      : undefined;
  const isWarming = !activeOps && state.setup.service_readiness === 'warming';

  async function buildSavePayload(extra?: Partial<StudioSettings>): Promise<void> {
    if (savingRef.current) return;
    savingRef.current = true;
    setSaving(true);
    try {
      const merged: Partial<StudioSettings> = { ...form, ...extra };
      const priority = normalizeReversePriority(merged.style_reverse_priority);
      const enabled = normalizeReverseEnabled(merged.style_reverse_enabled);
      const provider = getPrimaryEnabledEngine(priority, enabled);
      const cli = normalizeReverseCli(merged.style_reverse_cli);
      const payload: Partial<StudioSettings> = {
        ...merged,
        style_reverse_priority: priority,
        style_reverse_enabled: enabled,
        style_reverse_provider: provider,
        style_reverse_cli: cli,
      };
      await onSaveSettings(payload);
      setForm(prev => ({
        ...prev,
        ...extra,
        style_reverse_priority: priority,
        style_reverse_enabled: enabled,
        style_reverse_provider: provider,
        style_reverse_cli: cli,
        style_reverse_api_key: '',
        style_reverse_api_key_clear: undefined,
      }));
    } catch {
      // Error feedback is handled by App.tsx; preserve unsaved edits (including plaintext key) for retry.
    } finally {
      savingRef.current = false;
      setSaving(false);
    }
  }

  return (
    <div
      data-testid="settings-view"
      className="mx-auto w-full max-w-3xl flex-1 overflow-y-auto px-5 py-6"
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
              : 'border-action/35 bg-muted/60',
          )}
        >
          <TapeDeckLoading
            size={60}
            error={Boolean(latestFailedOp)}
            label={
              latestFailedOp
                ? t('settings.serviceErrorTitle')
                : jobText(t, activeOps, 'label') || t('status.warming')
            }
          />
          <div className="min-w-0 flex-1">
            <div className="font-semibold text-foreground">
              {latestFailedOp
                ? t('settings.serviceErrorTitle')
                : jobText(t, activeOps, 'label') || t('status.warming')}
            </div>
            <div className="mt-0.5 text-muted-foreground">
              {latestFailedOp
                ? jobText(t, latestFailedOp, 'error') || latestFailedOp.message
                : jobText(t, activeOps, 'message') || t('status.warming')}
            </div>
          </div>
          {latestFailedOp && (
            <Button
              type="button"
              variant="outline"
              size="xs"
              data-testid="btn-error-view-logs"
              onClick={() => handleSelectTab('logs')}
              className="shrink-0"
            >
              {t('settings.viewLogsBtn')}
            </Button>
          )}
        </Card>
      )}

      <SettingsTabs
        tab={activeTab}
        dirty={dirty}
        engineAttention={!state.setup.ready_to_generate}
        onSelect={handleSelectTab}
        t={t}
      />

      <div
        role="tabpanel"
        id="settings-panel-engine"
        data-testid="settings-panel-engine"
        aria-labelledby="settings-tab-engine"
        hidden={activeTab !== 'engine'}
      >
        <EngineTab
          state={state}
          form={form}
          setForm={setForm}
          dirty={Boolean(dirty.engine)}
          busy={Boolean(activeOps)}
          saving={saving}
          onDeploy={onDeploy}
          onOpenEnvironment={() => {
            handleSelectTab('environment');
            setFocusBundleToken(n => n + 1);
          }}
          onAutoDetect={onAutoDetect}
          onStartService={onStartService}
          onStopService={onStopService}
          onSave={() => buildSavePayload()}
          onOpenExternal={onOpenExternal}
          t={t}
        />
      </div>

      <div
        role="tabpanel"
        id="settings-panel-environment"
        data-testid="settings-panel-environment"
        aria-labelledby="settings-tab-environment"
        hidden={activeTab !== 'environment'}
      >
        <EnvironmentTab
          state={state}
          locale={prefs.locale}
          active={activeTab === 'environment'}
          busy={state.busy}
          focusBundleToken={focusBundleToken}
          onApplyState={onApplyState}
          t={t}
        />
      </div>

      <div
        role="tabpanel"
        id="settings-panel-addons"
        data-testid="settings-panel-addons"
        aria-labelledby="settings-tab-addons"
        hidden={activeTab !== 'addons'}
      >
        <AddonsTab
          state={state}
          form={form}
          setForm={setForm}
          dirty={Boolean(dirty.addons)}
          activeOpsBusy={Boolean(activeOps)}
          saving={saving}
          onSave={() => buildSavePayload()}
          onApplyState={onApplyState}
          onNotice={onNotice}
          t={t}
        />
      </div>

      <div
        role="tabpanel"
        id="settings-panel-reverse"
        data-testid="settings-panel-reverse"
        aria-labelledby="settings-tab-reverse"
        hidden={activeTab !== 'reverse'}
      >
        <ReverseTab
          state={state}
          active={activeTab === 'reverse'}
          form={form}
          setForm={setForm}
          dirty={Boolean(dirty.reverse)}
          saving={saving}
          onSave={extra => buildSavePayload(extra)}
          t={t}
        />
      </div>

      <div
        role="tabpanel"
        id="settings-panel-general"
        data-testid="settings-panel-general"
        aria-labelledby="settings-tab-general"
        hidden={activeTab !== 'general'}
      >
        <GeneralTab prefs={prefs} version={state.app_version} onUpdatePrefs={onUpdatePrefs} t={t} />
      </div>

      <div
        role="tabpanel"
        id="settings-panel-logs"
        data-testid="settings-panel-logs"
        aria-labelledby="settings-tab-logs"
        hidden={activeTab !== 'logs'}
      >
        <LogsTab
          state={state}
          active={activeTab === 'logs'}
          onNotice={onNotice}
          t={t}
        />
      </div>
    </div>
  );
}
