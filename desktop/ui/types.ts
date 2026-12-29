import type { Problem, Progress } from '@slassgear/libkakunouko-react';

export type Locale = 'zh-CN' | 'en';
export type ThemeMode = 'system' | 'light' | 'dark' | 'slassgear';
/** The mode remembered across restarts. */
export type StudioExperienceMode = 'simple' | 'pro';
export type StudioMode = StudioExperienceMode | 'reverse';

export interface Preferences {
  theme: ThemeMode;
  locale: Locale;
  studioMode: StudioExperienceMode;
  zoom: number;
  works: WorksFilter;
}

/** What the page of all works shows, and in which order. */
export interface WorksFilter {
  favorites: boolean;
  kind: 'all' | CreationMode;
  order: 'newest' | 'oldest' | 'title' | 'longest';
}

export interface LocalizedText {
  'zh-CN': string;
  en: string;
}

export interface LocalizedList {
  'zh-CN': string[];
  en: string[];
}

export interface KnowledgeQuickStartItem {
  step: number;
  title: LocalizedText;
  summary: LocalizedText;
  audience?: string;
}

export interface KnowledgeUserStory {
  id: string;
  tier?: string;
  persona: LocalizedText;
  goal: LocalizedText;
  steps: LocalizedList;
  recommended_mode: StudioMode;
  preset_id?: string | null;
}

export interface KnowledgeAceParam {
  key: string;
  label: LocalizedText;
  default_val: string | LocalizedText;
  range: string | LocalizedText;
  beginner_visible: boolean;
  effect: LocalizedText;
  tip: LocalizedText;
}

export interface KnowledgeModeGuide {
  key: string;
  name: LocalizedText;
  formula: string;
  mood: LocalizedText;
  genres: LocalizedText;
  prompt_tip: string;
}

export interface KnowledgeStructureGuide {
  id: string;
  name: LocalizedText;
  duration: string;
  sections: string;
  flow: string;
  best_for: LocalizedText;
}

export interface KnowledgeQaRule {
  id: string;
  title: LocalizedText;
  threshold: string;
  command: string;
  detail: LocalizedText;
}

export interface KnowledgeSource {
  id: string;
  category?: string;
  title: string;
  url: string;
  takeaway: LocalizedText;
}

export interface KnowledgeQaBenchmarks {
  version?: string;
  chiptune_hardware_baselines?: Array<Record<string, unknown>>;
  abc_corpus_reference?: Record<string, unknown>;
  domain_threshold_specs?: Record<string, Record<string, unknown> | Array<Record<string, unknown>>>;
}

export interface KnowledgePayload {
  version: string;
  quick_start: KnowledgeQuickStartItem[];
  user_stories: KnowledgeUserStory[];
  ace_params: KnowledgeAceParam[];
  modes_guide: KnowledgeModeGuide[];
  structure_guide: KnowledgeStructureGuide[];
  qa_rules: KnowledgeQaRule[];
  sources: KnowledgeSource[];
  qa_benchmarks?: KnowledgeQaBenchmarks;
}

export type NesDrumMode = 'full_5ch_dpcm' | 'lfsr_only' | 'none';
export type QaAnalyzerDomain = 'standard_music' | 'chiptune_hardware' | 'film_sfx';

export interface TrackQaRemediation {
  id: string;
  action: string;
  severity: 'fatal' | 'warning';
  label_en: string;
  label_zh: string;
}

export interface TrackQaCheckItem {
  id: string;
  group: 'hardware_purity' | 'abc_musicality' | 'engineering' | 'acoustic';
  label_zh: string;
  label_en: string;
  value: number | null;
  value_text: string;
  threshold_text_zh: string;
  threshold_text_en: string;
  reference_zh: string;
  reference_en: string;
  status: 'ok' | 'warning' | 'fail';
  is_advisory: boolean;
}

export interface TrackQaSpectralBar {
  id: string;
  label_zh: string;
  label_en: string;
  pct: number;
  ref_text_zh: string;
  ref_text_en: string;
  tone: 'ok' | 'warning' | 'fail' | 'neutral';
}

export interface TrackQaHardwarePurity {
  profile?: string;
  purity_profile?: string;
  severity: 'ok' | 'warning' | 'fatal';
  total_score: number;
  grade: string;
  metrics?: Record<string, number | boolean>;
  hf_noise_percussion?: {
    expected?: boolean;
    detected?: boolean;
    sfm_burst?: number;
    hi_spike?: number;
    hi_3k_10k_pct?: number;
  };
  onnx_watch?: Record<string, number>;
  warnings?: string[];
  fatal_issues?: string[];
}

export interface TrackQaDiagnostics {
  abc_melody?: {
    checked: boolean;
    collapsed: boolean;
    reason?: string | null;
    total_notes: number;
    unique_pitches: number;
    unique_pitch_classes: number;
    consecutive_repeat_ratio: number;
    max_same_pitch_run?: number;
    bar_count?: number;
    chord_count?: number;
    unique_chords?: number;
    dominant_chord_ratio?: number;
    unique_bar_ratio?: number;
    dead_air_rest_ratio?: number;
    max_2bar_loop_repeats?: number;
    warnings?: string[];
  };
  spectral_bands?: {
    low: number;
    mid: number;
    high: number;
    status: string;
  };
  onnx_audit?: {
    checked: boolean;
    engine: string;
    genres?: string[];
    has_vocals?: boolean | null;
    vocal_confidence?: number | null;
    mismatch?: string | null;
  };
  modal_fit?: {
    expected_mode?: string | null;
    scale_chroma_energy?: number | null;
    status: string;
  };
  hardware_purity?: TrackQaHardwarePurity | null;
}

export interface TrackQaScore {
  total_score: number;
  grade: 'S' | 'A' | 'B' | 'C';
  passed: boolean;
  kind: 'music' | 'sfx';
  analyzer_domain?: QaAnalyzerDomain;
  purity_profile?: string;
  breakdown: Record<string, number>;
  metrics: Record<string, number | null>;
  issues: string[];
  warnings?: string[];
  fatal_issues?: string[];
  remediations?: TrackQaRemediation[];
  diagnostics?: TrackQaDiagnostics | null;
  qa_checks?: TrackQaCheckItem[];
  spectral_bars?: TrackQaSpectralBar[];
}

export interface StageMarker {
  tag: string;
  instruments: string[];
  note?: string;
  start_s: number;
  end_s: number;
}

export interface DraftLyricsTemplate {
  id: string;
  name: LocalizedText;
  summary: LocalizedText;
  language: 'zh' | 'en';
  recommended_duration: number;
  lyrics: string;
}

export interface TransferStats {
  moved: number;
  trimmed?: number;
  dropped?: number;
  chords_kept: number;
  sections?: string[];
  post_has_vocal?: boolean;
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
  batch_id?: string | null;
  take_index?: number;
  take_count?: number;
  take_label?: string | null;
  take_variant?: 'twin' | 'safe' | 'creative' | string;
  take_strategy?: string | null;
  user_direction?: string | null;
  base_title?: string | null;
  session_id?: string;
  parent_track_id?: string | null;
  retake_at_seconds?: number | null;
  title: string;
  prompt: string;
  lyrics: string;
  instrumental: boolean;
  creation_mode?: CreationMode;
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
  has_recipe?: boolean;
  favorite?: boolean;
  qa?: TrackQaScore | null;
  render_engine?: string | null;
  nes_drum_mode?: string | null;
  purity_profile?: string | null;
  form_method?: 'organic-arc' | 'vocal-score-transfer' | string | null;
  transfer_stats?: TransferStats | null;
  loop_mode?: boolean;
  source_vocal_track_id?: string | null;
  stage_markers?: StageMarker[];
  created_at: string;
}

export interface MoodColor {
  id: string;
  name: LocalizedText;
  accent: string;
}

export interface LibraryEntry {
  id: string;
  revision: number;
  kind: 'showcase' | 'template';
  genre_index: number;
  genre_key: string;
  category_key?: string;
  mood_tags?: string[];
  genre: LocalizedText;
  title: LocalizedText;
  summary: LocalizedText;
  accent: string;
  variant: 'generic' | 'ambient' | 'custom' | 'vocal' | 'sfx' | 'featured' | 'v72-featured' | 'loop';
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
  preset_id?: string | null;
  purity_profile?: string | null;
  qa?: TrackQaScore | null;
  form_method?: 'organic-arc' | 'vocal-score-transfer' | string | null;
  draft_lyrics_template_id?: string | null;
  draft_lyrics?: string | null;
  transfer_stats?: TransferStats | null;
  loop_mode?: boolean;
  default_loop?: boolean;
  loop_penalty?: number | null;
  abc?: boolean;
  score_abc?: string | null;
  stage_markers?: StageMarker[];
  recipe?: Partial<ModularComposition> | null;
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

export interface DetectedAiCli {
  id: 'agy' | 'claude' | 'codex';
  binary: string;
  native_audio: boolean;
  label: string;
}

export interface ReverseCapabilities {
  cli: {
    available: DetectedAiCli[];
    preferred: 'agy' | 'claude' | 'codex' | null;
    checked: string[];
  };
  tagger: {
    onnx_ready: boolean;
    runtime_ready: boolean;
    model_path: string;
    provider: 'onnx-panns' | 'builtin-acoustic';
    model_size_mb: number;
  };
}

export type ReverseEngineId = 'local-tagger' | 'local-cli' | 'openai-compatible';

export interface StyleReverseAnalyzeOptions {
  useMultimodal?: boolean;
  providerOverride?:
    | 'auto'
    | 'cli'
    | 'local-cli'
    | 'local-tagger'
    | 'local-mir'
    | 'openai-compatible';
  cliOverride?: 'auto' | 'agy' | 'claude' | 'codex';
}

export interface StyleReverseTestResult {
  ok: boolean;
  message: string;
  detail?: string;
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
  reverse_capabilities?: ReverseCapabilities;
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
  style_reverse_priority?: ReverseEngineId[];
  style_reverse_enabled?: Record<ReverseEngineId, boolean>;
  style_reverse_provider?: 'auto' | 'local-tagger' | 'local-mir' | 'local-cli' | 'openai-compatible';
  style_reverse_cli?: 'auto' | 'agy' | 'claude' | 'codex';
  style_reverse_api_base?: string;
  style_reverse_api_key?: string;
  style_reverse_api_key_set?: boolean;
  style_reverse_api_key_clear?: boolean;
  style_reverse_model?: string;
  sheetsage2_dir?: string;
}

export interface StyleReverseMetrics {
  spectral_centroid_hz?: number;
  spectral_flatness?: number;
  low_band_ratio?: number;
  mid_band_ratio?: number;
  high_band_ratio?: number;
  onset_density_hz?: number;
  stereo_width?: number;
  rms_dbfs?: number;
  crest_factor_db?: number;
  dynamic_swell_db?: number;
  [key: string]: number | string | boolean | null | undefined;
}

export interface StyleReverseDescriptors {
  energy?: string;
  brightness?: string;
  rhythm?: string;
  texture?: string;
  dynamics?: string;
  mood?: string;
  tempo_feel?: string;
  space?: string;
  en?: string[];
  'zh-CN'?: string[];
  [key: string]: string | string[] | LocalizedText | null | undefined;
}

export interface StyleReversePresetMatch {
  preset_id?: string;
  id?: string;
  name?: LocalizedText | string;
  name_zh?: string;
  name_en?: string;
  category?: string;
  score?: number;
  similarity?: number;
  reason?: LocalizedText | string;
}

export interface StyleReverseSectionSuggestion {
  tag: string;
  cue: string;
  lyrics?: string;
}

export interface StyleReverseSegmentProfile {
  has_breakdown: boolean;
  breakdown_position: number;
  dynamic_contrast_db: number;
  arc_shape: string;
}

export interface StyleReverseInstrumentRole {
  name: string;
  role: 'lead' | 'harmony' | 'bass' | 'rhythm' | 'texture';
}

export type ReverseVariationMode = 'faithful' | 'fresh-twist' | 'mashup';

export interface StyleReverseVariationResult {
  variation_mode: ReverseVariationMode;
  prompt_en: string;
  prompt_zh: string;
  detected_instruments: string[];
  detected_instrument_roles: StyleReverseInstrumentRole[];
  suggested_sections: StyleReverseSectionSuggestion[];
  suggested_lyrics: string;
  recommended_duration: number;
  recommended_abc: boolean;
  take_strategy: 'twin-seeds' | 'safe-vs-creative';
  loop_penalty: number;
  bridge_solo?: string | null;
  target_ensemble_id?: string | null;
  suggested_blocks: string[];
}

export interface ActiveReferenceTape {
  sourcePath: string;
  filename: string;
  bpm: number;
  keyLabel: string;
  mode: ReverseVariationMode;
  durationSeconds: number;
  energyCurve?: number[];
  /** Missing when the reference was restored from a saved track: it has to be analysed again. */
  result?: StyleReverseResult;
}

/** What is saved with a track so it can be edited again. */
export interface TrackRecipe {
  version: number;
  composition: ModularComposition;
  reference?: ActiveReferenceTape;
}

export type VocalEnsembleKind =
  | 'choir'
  | 'rap-spoken'
  | 'child-treble'
  | 'female-solo'
  | 'male-solo'
  | 'solo-vocal';

export type VocalDeliveryKind =
  | 'rap-flow'
  | 'liturgical-chant'
  | 'operatic-ethereal'
  | 'gritty-shout-folk'
  | 'intimate-breathy'
  | 'wordless-vocalise'
  | 'soul-pop-lead';

export type VocalSpaceKind = 'wet-cathedral' | 'dry-upfront' | 'studio-balanced';

export interface StyleReverseVocalProfile {
  ensemble: VocalEnsembleKind;
  delivery: VocalDeliveryKind;
  space: VocalSpaceKind;
  prompt_en: string;
  prompt_zh: string;
  sub_scores?: Record<string, number>;
}

export interface StyleReverseVocalDetection {
  has_vocals: boolean;
  confidence: number;
  label?: string | null;
  profile?: StyleReverseVocalProfile | null;
}

export interface StyleReverseHybridTrait {
  id: string;
  en: string;
  'zh-CN': string;
}

export interface StyleReverseModalProfile {
  primary_mode: string;
  primary_label_en: string;
  primary_label_zh: string;
  in_scale_pct: number;
  lift_pct: number;
  secondary_mode?: string | null;
  secondary_label_en?: string | null;
  secondary_label_zh?: string | null;
  secondary_lift_pct?: number | null;
  characteristic_intervals?: string[];
  hybrid_traits?: StyleReverseHybridTrait[];
  intervals_pct?: Record<string, number>;
}

export interface StyleReverseSpectralProfile {
  low_pct: number;
  mid_pct: number;
  high_pct: number;
  balance_label: 'sub-heavy' | 'lead-forward' | 'bright-thin' | 'balanced';
  mono_hardware: boolean;
  stereo_width: number;
  onset_density_hz: number;
  note_density_label: 'blistering' | 'driving' | 'moderate' | 'sparse';
}

export interface StyleReverseGenreTag {
  key: string;
  name?: string;
  name_zh?: string;
  confidence?: number;
}

export interface StyleReverseResult {
  source_path: string;
  filename: string;
  analyzer: string;
  cli_used?: string | null;
  tagger_engine?: string | null;
  detected_clis?: DetectedAiCli[];
  detected_genres?: Array<StyleReverseGenreTag | string>;
  multimodal_error?: string | null;
  vocal_detection?: StyleReverseVocalDetection | null;
  modal_profile?: StyleReverseModalProfile | null;
  spectral_profile?: StyleReverseSpectralProfile | null;
  duration_seconds: number;
  recommended_mode: 'instrumental' | 'sfx';
  recommended_preset_id: string;
  recommended_duration?: number;
  recommended_abc?: boolean;
  bpm: number;
  bpm_confidence: number;
  key_root: string;
  key_scale: string;
  key_label: string;
  suggested_mode: string;
  key_confidence: number;
  metrics: StyleReverseMetrics;
  descriptors: StyleReverseDescriptors;
  top_presets: StyleReversePresetMatch[];
  detected_instruments?: string[];
  detected_instrument_roles?: StyleReverseInstrumentRole[];
  energy_curve?: number[];
  segment_profile?: StyleReverseSegmentProfile;
  suggested_blocks: string[];
  suggested_sections?: StyleReverseSectionSuggestion[];
  suggested_lyrics?: string;
  prompt_en: string;
  prompt_zh: string;
  multimodal_caption?: string | null;
}

export interface CoverStatus {
  available: boolean;
  configured_dir?: string | null;
  message?: string;
  binary_path?: string | null;
  python_path?: string | null;
  raw?: Record<string, unknown>;
}

export interface CoverTranscribeResult {
  session_id: string;
  abc: string;
  seconds: number;
  source?: string;
  filename?: string;
}

export type AudioFormat = 'mp3' | 'flac' | 'wav' | 'ogg';

export interface StemModelCatalogItem {
  id: 'htdemucs' | 'htdemucs-6s' | string;
  name?: string;
  stems?: string[];
  size_mb?: number;
  license?: string;
  installed?: boolean;
}

export interface EngineCapabilities {
  version?: string | null;
  supports_section_edit?: boolean;
  supports_rerender?: boolean;
  supports_encode?: boolean;
  hissyfilter_ready?: boolean;
  audio_encoder_ready?: boolean;
  stems_engine_ready?: boolean;
  installed_stem_models?: string[];
  stem_catalog?: StemModelCatalogItem[] | Record<string, StemModelCatalogItem>;
}

export interface StemTrackItem {
  name: string;
  audio_path: string;
  peak?: number;
  rms?: number;
}

export interface StemsStatusResult {
  engine_installed: boolean;
  installed_models: string[];
  catalog?: StemModelCatalogItem[] | Record<string, StemModelCatalogItem>;
  status?: 'idle' | 'ready' | 'running' | 'error' | string;
  model?: string | null;
  stems: StemTrackItem[];
  error?: string | null;
}

export interface ExportVideoResult {
  video_path: string;
  style: 'waveform' | 'spectrum' | 'black';
  resolution: '1280x720' | '1920x1080';
  duration_seconds?: number;
  size_bytes?: number;
}

export interface JobRecord {
  id: string;
  kind:
    | 'generate'
    | 'retake'
    | 'replace'
    | 'replace_section'
    | 'rerender'
    | 'deploy'
    | 'service'
    | 'upgrade'
    | 'addon'
    | 'stems'
    | string;
  label: string;
  status: 'queued' | 'running' | 'complete' | 'failed' | 'cancelled';
  message: string;
  progress?: {
    rendered_seconds?: number;
    target_seconds?: number;
    stage?: 'queued' | 'starting' | 'planning' | 'score' | 'render';
    /** Which song of the job, from 1. */
    take?: number;
    writes_score?: boolean;
    /** Finished bars of the score being written. */
    bars?: number | null;
  };
  take_count?: number;
  plan?: PlanMetadata | null;
  error?: string | null;
  /** Of the catalogs, for texts that are not only English. */
  label_key?: string;
  message_key?: string | null;
  message_values?: Record<string, string>;
  error_key?: string | null;
  error_values?: Record<string, string>;
  track_id?: string;
  started_at: number;
  finished_at?: number | null;
}

export interface MusicianPaletteOption {
  en: string;
  'zh-CN': string;
  ensembles?: string[];
  conflicts_with?: string[];
  family?: string;
}

export type CreationMode = 'instrumental' | 'vocal' | 'sfx';

export interface SfxPostOptions {
  trimSilence: boolean;
  fadeEdges: boolean;
  normalize: boolean;
}

export interface InstrumentFamily {
  id: string;
  icon: string;
  accent: string;
  name: LocalizedText;
}

export interface StructureBlueprint {
  id: string;
  mode: CreationMode;
  icon: string;
  accent: string;
  name: LocalizedText;
  summary: LocalizedText;
  recommended_duration: number;
  min_duration: number;
  max_duration: number;
  stages: Array<{ tag: string; cue: string; lyrics: string }>;
}

export interface StarterCombo {
  id: string;
  icon: string;
  accent: string;
  name: LocalizedText;
  summary: LocalizedText;
  base_preset_id: string;
  mashup_preset_id?: string | null;
  blueprint_id: string;
  duration: number;
}

export interface StructureHealth {
  status: 'ok' | 'too_long_for_structure' | 'too_short_for_structure' | 'sfx_too_long' | 'music_too_short' | 'too_long';
  severity?: 'ok' | 'advisory' | 'warning';
  structure_enforced?: boolean;
  recommended_min: number;
  recommended_max: number;
  recommended_duration: number;
  suggested_blueprint_id: string;
  'zh-CN': string;
  en: string;
}

export interface MusicianModeOption {
  id: string;
  en: string;
  'zh-CN': string;
}

export interface MusicianEnsembleKit {
  id: string;
  icon: string;
  accent: string;
  name: LocalizedText;
  desc: LocalizedText;
  channel_labels: {
    lead: LocalizedText;
    harmony: LocalizedText;
    bass: LocalizedText;
    rhythm: LocalizedText;
    texture: LocalizedText;
  };
  kit_instruments: {
    lead: string[];
    harmony: string[];
    bass: string[];
    rhythm: string[];
    texture: string[];
  };
  recommended_mixing: string[];
}

export interface MusicianWarning {
  code: string;
  severity: 'warn' | 'error';
  'zh-CN': string;
  en: string;
}

export interface MusicianSection {
  tag: string;
  cue: string;
  lyrics: string;
}

export interface MusicianVariationMacro {
  id: string;
  icon: string;
  accent: string;
  name: LocalizedText;
  desc: LocalizedText;
  bpm_delta: number;
  mode_flavor?: string;
  force_minor?: boolean;
  force_major?: boolean;
  emotion?: LocalizedText;
  dynamic_arc?: LocalizedText;
  atmosphere?: LocalizedText;
  add_mixing?: string[];
}

export interface PresetSampleAudio {
  sha256: string;
  size: number;
  format: string;
  path: string;
  filename: string;
}

export interface PresetVariant {
  id: string;
  tag: LocalizedText;
  is_default?: boolean;
  legacy_preset_id?: string;
  audio_key?: string;
  sample_audio?: PresetSampleAudio | null;
  sample_audio_path?: string | null;
  sample_audio_ready?: boolean;
  compiled?: {
    prompt_en: string;
    prompt_zh: string;
    compiled_lyrics: string;
  };
  overrides?: Partial<Omit<MusicianPreset, 'id' | 'variants'>>;
}

export interface MusicianPreset {
  id: string;
  category: string;
  creation_mode?: CreationMode;
  sfx_profile?: string;
  purity_profile?: string | null;
  icon?: string;
  ensemble_id?: string;
  name: LocalizedText;
  summary: LocalizedText;
  accent: string;
  style: LocalizedText;
  user_direction?: string;
  motif?: LocalizedText;
  mode_flavor?: string;
  music_temperature?: number;
  loop_penalty?: number;
  cfg_scale?: number;
  sampler?: string;
  steps?: number;
  score?: string;
  score_semitones?: number;
  score_octaves?: number;
  instruments: {
    lead: string[];
    harmony: string[];
    bass: string[];
    rhythm: string[];
    texture: string[];
  };
  emotion: LocalizedText;
  dynamic_arc: LocalizedText;
  atmosphere: LocalizedText;
  mixing_post: string[];
  instrumental: boolean;
  vocal_style: LocalizedText;
  language: string;
  bpm: number;
  keyscale: string;
  timesignature: number;
  duration: number;
  seed: number;
  abc: boolean;
  lock_plan_caption: boolean;
  sections: MusicianSection[];
  compiled?: {
    prompt_en: string;
    prompt_zh: string;
    compiled_lyrics: string;
  };
  sample_audio_path?: string | null;
  sample_audio_ready?: boolean;
  sample_audio?: PresetSampleAudio | null;
  variants?: PresetVariant[];
  active_variant_id?: string;
  mood_tags?: string[];
  qa_score?: number | null;
  qa_grade?: string | null;
  loop_mode?: boolean;
  form_method?: 'organic-arc' | 'vocal-score-transfer';
  instrumental_strategy?: 'organic-arc' | 'vocal-score-transfer';
  draft_lyrics_template_id?: string | null;
  draft_lyrics?: string | null;
  keep_vocal_reference?: boolean;
}

export interface MusicianCatalog {
  count: number;
  categories: Array<{
    key: string;
    icon?: string;
    daw_badge?: string;
    default_ensemble?: string;
    name: LocalizedText;
    subtitle?: LocalizedText;
    accent: string;
  }>;
  mood_colors?: MoodColor[];
  ensembles?: MusicianEnsembleKit[];
  families?: InstrumentFamily[];
  blueprints?: StructureBlueprint[];
  starter_combos?: StarterCombo[];
  macros?: MusicianVariationMacro[];
  custom_presets?: CustomModularPreset[];
  draft_lyrics_templates?: DraftLyricsTemplate[];
  palettes: {
    instruments: {
      lead: MusicianPaletteOption[];
      harmony: MusicianPaletteOption[];
      bass: MusicianPaletteOption[];
      rhythm: MusicianPaletteOption[];
      texture: MusicianPaletteOption[];
    };
    motifs?: MusicianPaletteOption[];
    mode_flavors?: MusicianModeOption[];
    emotions: MusicianPaletteOption[];
    dynamic_arcs: MusicianPaletteOption[];
    atmospheres: MusicianPaletteOption[];
    mixing_post: MusicianPaletteOption[];
  };
  presets: MusicianPreset[];
  preset_aliases?: Record<string, { preset_id: string; variant_id: string }>;
}

export type BlockKind =
  | 'ensemble'
  | 'instrument'
  | 'mode'
  | 'motif'
  | 'emotion'
  | 'arc'
  | 'atmosphere'
  | 'mixing'
  | 'engine';

export interface MusicBlock {
  uid: string;
  kind: BlockKind;
  value: string;
  labelZh: string;
  labelEn: string;
  role?: 'lead' | 'harmony' | 'bass' | 'rhythm' | 'texture';
  enabled: boolean;
  accent?: string;
  meta?: Record<string, unknown>;
}

export interface ModularStage {
  id: string;
  tag: string;
  enabled: boolean;
  blocks: MusicBlock[];
  customCue: string;
  lyrics: string;
}

export interface ModularComposition {
  id?: string;
  name: string;
  basePresetId?: string | null;
  baseVariantId?: string;
  creationMode?: CreationMode;
  icon?: string;
  accent?: string;
  freePrompt: string;
  /** The description as Tape Deck wrote it (reverse, example, old track). Unedited, it goes with the next style. */
  autoPrompt?: string;
  styleEn: string;
  styleZh: string;
  globalBlocks: MusicBlock[];
  stages: ModularStage[];
  bpm: number | null;
  keyscale: string;
  timesignature: number;
  duration: number | null;
  instrumental: boolean;
  vocalStyle: string;
  language: string;
  seed: string;
  abc: boolean;
  lockPlanCaption: boolean;
  musicTemperature: number;
  loopPenalty: number;
  cfgScale: number;
  sampler: string;
  steps: number;
  score: string;
  scoreSemitones: number;
  scoreOctaves: number;
  format: AudioFormat;
  hissyfilter?: number;
  takeCount: 1 | 2 | 4;
  takeStrategy: 'twin-seeds' | 'safe-vs-creative';
  sfxPost?: SfxPostOptions;
  /** Language of the compiled prompt sent to the model. */
  promptLang?: 'en' | 'zh-CN';
  /** Dual-method instrumental form strategy. */
  instrumentalStrategy?: 'organic-arc' | 'vocal-score-transfer';
  /** 6-section draft lyrics used when instrumentalStrategy === 'vocal-score-transfer'. */
  draftLyrics?: string;
  /** Also render the vocal reference track alongside transferred instrumental. */
  keepVocalReference?: boolean;
  /** Seamless game-BGM / earworm loop mode. */
  loopMode?: boolean;
  /** Original stage cues from an applied showcase entry so untouched cues are not re-appended as progression. */
  baseStageCues?: string[];
}

export interface CustomModularPreset {
  id: string;
  name: string;
  summary: string;
  icon: string;
  accent: string;
  composition: ModularComposition;
  updated_at: string;
}

export interface MusicianCompiledResult {
  prompt_en: string;
  prompt_zh: string;
  active_prompt: string;
  prompt_lang: 'en' | 'zh-CN';
  compiled_lyrics: string;
  warnings?: MusicianWarning[];
  structure_health?: StructureHealth;
  arrangement_arc?: {
    en: string;
    'zh-CN': string;
    active: string;
    stage_count: number;
  };
  engine_options: Record<string, unknown>;
}

export interface ScoreToInstrumentalResult {
  abc: string;
  moved: number;
  trimmed: number;
  dropped: number;
  chords_kept: number;
  vocal_notes_before: number;
  sections: string[];
  already_instrumental: boolean;
}

export interface AppState {
  app_version: string;
  home_dir: string;
  busy: boolean;
  setup: SetupState;
  engine_capabilities?: EngineCapabilities;
  settings: StudioSettings;
  jobs: JobRecord[];
  tracks: TrackRecord[];
  library: LibraryState;
  musician?: MusicianCatalog;
  /** Empty where it cannot be read. */
  gpu_memory?: Array<{ name: string; used_mib: number; total_mib: number }>;
  knowledge?: KnowledgePayload;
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
  language: string;
  duration: number;
  bpm: string;
  keyscale: string;
  timesignature: number;
  format: AudioFormat;
  seed: string;
  abc: boolean;
  take_count: 1 | 2 | 4;
  take_strategy: 'twin-seeds' | 'safe-vs-creative';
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
  defaultLoop?: boolean;
}

declare global {
  interface Window {
    aceStudio: {
      call: <T = unknown>(method: string, params?: Record<string, unknown>) => Promise<T>;
      choose: (
        kind: 'folder' | 'file' | 'saveFile' | 'modelsDir' | 'saveAudio' | 'saveVideo' | 'offlineManifest' | 'audioFile' | 'exportDir' | 'sheetsage2Dir',
        opts?: Record<string, unknown>,
      ) => Promise<string | null>;
      /** One call to kakunouko. It answers a problem instead of throwing. */
      kit: (
        call: number,
        method: string,
        params: object,
        onProgress: (step: Progress) => void,
      ) => Promise<{ result?: unknown; problem?: Problem }>;
      kitCancel: (call: number) => void;
      reveal: (target: string) => Promise<boolean>;
      openExternal: (url: string) => Promise<boolean>;
      preferences: (change?: Partial<Preferences>) => Promise<Preferences>;
      /** A preference changed outside the page (zoom keys). Returns how to stop listening. */
      onPreferences: (listener: (next: Preferences) => void) => () => void;
      assetUrl: (filePath: string) => string;
      getDroppedFilePath?: (file: File) => string;
    };
  }
}
