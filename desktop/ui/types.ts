export type Locale = 'zh-CN' | 'en';
export type ThemeMode = 'system' | 'light' | 'dark';

export interface Preferences {
  theme: ThemeMode;
  locale: Locale;
}

export interface LocalizedText {
  'zh-CN': string;
  en: string;
}

export interface PlanMetadata {
  bpm?: number | string;
  keyscale?: string;
  timesignature?: number | string;
  duration?: number;
  language?: string;
  caption?: string;
}

export interface TrackRecord {
  id: string;
  session_id?: string;
  title: string;
  prompt: string;
  lyrics: string;
  instrumental: boolean;
  genre_key: string;
  template_id?: string | null;
  audio_path: string;
  filename: string;
  format: string;
  duration: number;
  duration_seconds?: number | null;
  elapsed_seconds?: number | null;
  bpm?: number | null;
  keyscale?: string | null;
  timesignature?: number | null;
  seed?: number | null;
  plan?: PlanMetadata;
  score_abc?: string | null;
  score_path?: string | null;
  favorite?: boolean;
  created_at: string;
}

export interface LibraryEntry {
  id: string;
  revision: number;
  kind: 'showcase' | 'template';
  genre_index: number;
  genre_key: string;
  genre: LocalizedText;
  title: LocalizedText;
  summary: LocalizedText;
  accent: string;
  variant: 'generic' | 'ambient' | 'custom' | 'vocal';
  tags: string[];
  prompt: string;
  lyrics: string;
  instrumental: boolean;
  duration: number;
  bpm?: number | null;
  keyscale?: string | null;
  timesignature?: number;
  seed?: number | null;
  elapsed_seconds?: number | null;
  duration_seconds?: number | null;
  plan?: PlanMetadata;
  author: string;
  license: string;
  source: 'bundled' | 'online' | 'online+bundled';
  audio?: {
    sha256: string;
    size: number;
    format: string;
    path: string;
    filename: string;
  };
  audio_local_path?: string | null;
  audio_ready: boolean;
}

export interface LibraryState {
  origin: string;
  status: 'idle' | 'refreshing' | 'ready' | 'offline';
  last_checked: number;
  last_error?: string | null;
  online_count: number;
  bundled_count: number;
  entries: LibraryEntry[];
}

export interface SetupState {
  platform: string;
  arch: string;
  home_dir: string;
  binary_path?: string | null;
  binary_ready: boolean;
  runtime_python?: string | null;
  runtime_ready: boolean;
  models: {
    path: string;
    exists: boolean;
    lm_variants: string[];
    has_lm: boolean;
    has_dit: boolean;
    has_decoder: boolean;
    ready: boolean;
  };
  models_ready: boolean;
  service_running: boolean;
  service_readiness: string;
  service_host?: string | null;
  service_info?: Record<string, unknown> | null;
  service_launch?: Record<string, unknown> | null;
  hardware?: {
    hardware?: {
      os?: string;
      arch?: string;
      ram_bytes?: number;
      gpus?: Array<{
        index: number;
        vendor: string;
        name: string;
        total_bytes?: number;
        free_bytes?: number;
      }>;
    };
    recommended?: {
      runtime?: string;
      tier?: string;
      precision?: string;
      staged?: boolean;
      low_vram?: boolean;
    } | null;
  } | null;
  service_log: string;
  can_start: boolean;
  ready_to_generate: boolean;
  fixture_mode?: boolean;
}

export interface StudioSettings {
  models_dir: string;
  model_source: 'huggingface' | 'modelscope' | 'auto';
  pypi_mirror: 'default' | 'tsinghua' | 'aliyun';
  precision: string;
  staged: boolean;
  port: number;
  online_library_enabled: boolean;
  library_origin: string;
  check_updates: boolean;
}

export interface JobRecord {
  id: string;
  kind: 'generate' | 'deploy' | 'service';
  label: string;
  status: 'queued' | 'running' | 'complete' | 'failed';
  message: string;
  progress?: {
    rendered_seconds?: number;
    target_seconds?: number;
    stage?: string;
  };
  plan?: PlanMetadata | null;
  error?: string | null;
  track_id?: string;
  started_at: number;
  finished_at?: number | null;
}

export interface AppState {
  app_version: string;
  home_dir: string;
  busy: boolean;
  setup: SetupState;
  settings: StudioSettings;
  jobs: JobRecord[];
  tracks: TrackRecord[];
  library: LibraryState;
  update?: {
    version: string;
    notes: string;
    url: string;
  } | null;
}

export interface ComposerDraft {
  title: string;
  prompt: string;
  lyrics: string;
  instrumental: boolean;
  duration: number;
  bpm: string;
  keyscale: string;
  timesignature: number;
  format: 'mp3' | 'flac' | 'wav';
  seed: string;
  abc: boolean;
  genre_key: string;
  template_id?: string | null;
}

export interface PlayableItem {
  id: string;
  title: string;
  subtitle: string;
  audioPath: string;
  accent?: string;
  partnerId?: string;
}

declare global {
  interface Window {
    aceStudio: {
      call: <T = unknown>(method: string, params?: Record<string, unknown>) => Promise<T>;
      choose: (kind: 'modelsDir' | 'saveAudio' | 'offlineManifest', opts?: Record<string, unknown>) => Promise<string | null>;
      reveal: (target: string) => Promise<boolean>;
      openExternal: (url: string) => Promise<boolean>;
      preferences: (change?: Partial<Preferences>) => Promise<Preferences>;
      assetUrl: (filePath: string) => string;
    };
  }
}
