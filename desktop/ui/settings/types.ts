import type { ReverseEngineId, StudioSettings } from '../types';

export type SettingsTab = 'engine' | 'environment' | 'addons' | 'reverse' | 'general' | 'logs';

export type ReverseCliPreference = 'auto' | 'agy' | 'claude' | 'codex';

export type SettingsDirty = Partial<Record<SettingsTab, boolean>>;

export interface SettingsTabMeta {
  id: SettingsTab;
  labelKey: string;
}

export const SETTINGS_TABS: readonly SettingsTabMeta[] = [
  { id: 'engine', labelKey: 'settings.subtab.engine' },
  { id: 'environment', labelKey: 'settings.subtab.environment' },
  { id: 'addons', labelKey: 'settings.subtab.addons' },
  { id: 'reverse', labelKey: 'settings.subtab.reverse' },
  { id: 'general', labelKey: 'settings.subtab.general' },
  { id: 'logs', labelKey: 'settings.subtab.logs' },
];

export const SETTINGS_TAB_STORAGE_KEY = 'tape-deck:settings-tab';

export function isSettingsTab(value: unknown): value is SettingsTab {
  return (
    value === 'engine' ||
    value === 'environment' ||
    value === 'addons' ||
    value === 'reverse' ||
    value === 'general' ||
    value === 'logs'
  );
}

export function storedSettingsTab(): SettingsTab {
  try {
    const v = window.localStorage.getItem(SETTINGS_TAB_STORAGE_KEY);
    if (isSettingsTab(v)) return v;
  } catch {
    // Blocked or private storage: fall back to default tab.
  }
  return 'engine';
}

export function rememberSettingsTab(tab: SettingsTab): void {
  try {
    window.localStorage.setItem(SETTINGS_TAB_STORAGE_KEY, tab);
  } catch {
    // Remembered in memory only.
  }
}

export const DND_MIME_REVERSE_ENGINE = 'application/x-ace-reverse-engine';

export const DEFAULT_REVERSE_PRIORITY: ReverseEngineId[] = [
  'local-tagger',
  'local-cli',
  'openai-compatible',
];

export function isReverseEngineId(value: unknown): value is ReverseEngineId {
  return value === 'local-tagger' || value === 'local-cli' || value === 'openai-compatible';
}

export function normalizeReversePriority(raw?: ReverseEngineId[] | null): ReverseEngineId[] {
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

export function normalizeReverseEnabled(
  raw?: Partial<Record<ReverseEngineId, boolean>> | null,
): Record<ReverseEngineId, boolean> {
  return {
    'local-tagger': true,
    'local-cli': Boolean(raw?.['local-cli']),
    'openai-compatible': Boolean(raw?.['openai-compatible']),
  };
}

export function getPrimaryEnabledEngine(
  priority: ReverseEngineId[],
  enabled: Record<ReverseEngineId, boolean>,
): ReverseEngineId {
  return priority.find(id => enabled[id]) || 'local-tagger';
}

export function normalizeReverseCli(raw?: string | null): ReverseCliPreference {
  return raw === 'agy' || raw === 'claude' || raw === 'codex' ? raw : 'auto';
}

export const API_GATEWAY_PRESETS: ReadonlyArray<{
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

export const SETTINGS_INPUT_CLASS =
  'w-full rounded-md border border-input bg-background px-3 py-2 text-xs text-foreground placeholder:text-muted-foreground shadow-xs outline-none transition-colors focus-visible:border-ring focus-visible:ring-2 focus-visible:ring-ring/20';

export function computeSettingsDirty(
  form: StudioSettings,
  saved: StudioSettings,
): SettingsDirty {
  const engineDirty =
    (form.models_dir || '') !== (saved.models_dir || '') ||
    form.model_source !== saved.model_source ||
    form.pypi_mirror !== saved.pypi_mirror ||
    (form.precision || '') !== (saved.precision || '') ||
    Boolean(form.staged) !== Boolean(saved.staged);

  const addonsDirty = (form.sheetsage2_dir || '').trim() !== (saved.sheetsage2_dir || '').trim();

  const formPrio = normalizeReversePriority(form.style_reverse_priority).join(',');
  const savedPrio = normalizeReversePriority(saved.style_reverse_priority).join(',');
  const formEn = normalizeReverseEnabled(form.style_reverse_enabled);
  const savedEn = normalizeReverseEnabled(saved.style_reverse_enabled);
  const reverseDirty =
    formPrio !== savedPrio ||
    formEn['local-cli'] !== savedEn['local-cli'] ||
    formEn['openai-compatible'] !== savedEn['openai-compatible'] ||
    normalizeReverseCli(form.style_reverse_cli) !== normalizeReverseCli(saved.style_reverse_cli) ||
    (form.style_reverse_api_base || '').trim() !== (saved.style_reverse_api_base || '').trim() ||
    (form.style_reverse_model || '').trim() !== (saved.style_reverse_model || '').trim() ||
    (form.style_reverse_api_key || '').trim() !== (saved.style_reverse_api_key || '').trim();

  return {
    engine: engineDirty,
    addons: addonsDirty,
    reverse: reverseDirty,
  };
}
