import React, { useEffect, useRef, useState } from 'react';
import { ChevronDown, Copy, CopyPlus, Eye, EyeOff, FileMusic, Loader2, RotateCcw, Trash2, TriangleAlert, Wand2, X } from 'lucide-react';
import { PixelSeedLock } from '../components/brand';
import { Button, InfoPopover, QuietDisclosure, SegmentedTabs, cn } from '../components/ui';
import { applyBlueprintToComposition } from '../modularUtils';
import type {
  CreationMode,
  EngineCapabilities,
  Locale,
  ModularComposition,
  ModularStage,
  MusicianCatalog,
  MusicianCompiledResult,
  SfxPostOptions,
} from '../types';
import {
  KEY_OPTIONS,
  canPlace,
  creationModeOf,
  duplicateStage,
  findBlock,
  hasStyle,
  moveBlock,
  removeBlock,
  setLyrics,
  switchCreationMode,
  toggleBlock,
  updateStage,
  type LaneId,
} from './compositionOps';
import { LYRICS_TEMPLATES } from './quickContent';
import { SECTION_TYPES, SONG, laneName, sectionLabel, type Selection, type Translate } from './musicianModel';
import { blockLabel, isAdvisoryStructureHealth, keyLabel, visibleStructureHealth } from './recipeInfo';
import {
  QUALITY_TIERS,
  SAMPLER_DEFAULT_STEPS,
  SETTINGS,
  SETTING_GROUPS,
  qualityTierOf,
  resetSettings,
  resolveEffectiveHissyfilter,
  settingIgnoredReason,
  settingValueLabel,
  type SettingGroup,
  type SettingKey,
} from './settingsMeta';
import type { SetComposition } from './useCompositionHistory';

/** Everything the inspector can be asked to show. */
export type InspectorField =
  | 'freePrompt'
  | 'bpm'
  | 'keyscale'
  | 'timesignature'
  | 'duration'
  | 'changed'
  | 'warnings'
  | SettingKey;

export interface InspectorProps {
  composition: ModularComposition;
  setComposition: SetComposition;
  catalog?: MusicianCatalog;
  engineCapabilities?: EngineCapabilities;
  compiled: MusicianCompiledResult | null;
  locale: Locale;
  t: Translate;
  selection: Selection;
  onSelect: (selection: Selection) => void;
  baseline: ModularComposition;
  changed: SettingKey[];
  /** A new object asks again for the same field. */
  request: { field: InspectorField } | null;
  onRemoveStage: (id: string) => void;
  onReplaced: (message: string) => void;
  onOpenScore: () => void;
  onGenerateSkeleton?: () => void;
  generatingSkeleton?: boolean;
  onNotice: (message: string) => void;
  /** Given in a narrow window, where the inspector lies over the page. */
  onClose?: () => void;
}

const INPUT =
  'h-8 w-full rounded-md border border-input bg-background px-2 text-xs outline-none focus:ring-2 focus:ring-ring disabled:opacity-50';
const AREA =
  'w-full resize-y rounded-md border border-input bg-background p-2 text-xs leading-relaxed outline-none focus:ring-2 focus:ring-ring disabled:opacity-50';
const PILL =
  'rounded-md border border-input px-1.5 py-0.5 font-mono text-[11px] text-muted-foreground hover:text-foreground aria-pressed:border-selected-border aria-pressed:bg-selected aria-pressed:font-medium aria-pressed:text-selected-foreground cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring';
const HINT = 'text-[11px] leading-snug text-muted-foreground';
const SAMPLERS = ['midpoint', 'ab3', 'euler50', 'euler16'];
const RANGES = {
  musicTemperature: [0.5, 1.45, 0.05],
  loopPenalty: [1, 1.55, 0.05],
  cfgScale: [1, 6, 0.5],
  scoreSemitones: [-12, 12, 1],
  scoreOctaves: [-2, 2, 1],
} as const;

const isSetting = (field: InspectorField): field is SettingKey => SETTINGS.some(s => s.key === field);

/** Holds what is typed until it is a number in range, so "2" on the way to "24" is not corrected. */
function NumberInput({
  value,
  min,
  max,
  step,
  onChange,
  ...rest
}: {
  value: number | null;
  min: number;
  max: number;
  step?: number;
  onChange: (value: number | null) => void;
} & Omit<React.InputHTMLAttributes<HTMLInputElement>, 'value' | 'onChange' | 'min' | 'max' | 'step'>): React.ReactElement {
  const [draft, setDraft] = useState(value === null ? '' : String(value));
  const [prevValue, setPrevValue] = useState(value);
  if (!Object.is(value, prevValue)) {
    setPrevValue(value);
    if ((draft === '' ? null : Number(draft)) !== value) {
      setDraft(value === null ? '' : String(value));
    }
  }
  return (
    <input
      {...rest}
      type="number"
      min={min}
      max={max}
      step={step}
      value={draft}
      onChange={e => {
        setDraft(e.target.value);
        const n = Number(e.target.value);
        if (e.target.value === '') onChange(null);
        else if (Number.isFinite(n) && n >= min && n <= max) onChange(n);
      }}
      onBlur={e => {
        const raw = e.currentTarget.value;
        if (raw === '') {
          setDraft(value === null ? '' : String(value));
          return;
        }
        const parsed = Number(raw);
        if (!Number.isFinite(parsed)) {
          setDraft(value === null ? '' : String(value));
          return;
        }
        const n = Math.max(min, Math.min(max, parsed));
        setDraft(String(n));
        if (n !== value) onChange(n);
      }}
      className={cn(INPUT, 'font-mono')}
    />
  );
}

function Field({
  label,
  htmlFor,
  children,
  hint,
  hintLabel,
}: {
  label: string;
  htmlFor?: string;
  children: React.ReactNode;
  hint?: string;
  hintLabel?: string;
}) {
  return (
    <div className="space-y-1">
      <div className="flex items-center justify-between gap-2">
        <label htmlFor={htmlFor} className="block text-xs font-medium">
          {label}
        </label>
        {hint && (
          <InfoPopover label={hintLabel || label} align="right">
            {hint}
          </InfoPopover>
        )}
      </div>
      {children}
    </div>
  );
}

export function Inspector(props: InspectorProps): React.ReactElement {
  const { composition, locale, t, selection, request, onClose } = props;
  const rootRef = useRef<HTMLElement | null>(null);
  const [advancedOpen, setAdvancedOpen] = useState(false);
  const [forceGroup, setForceGroup] = useState<{ group: SettingGroup; seq: number } | null>(null);
  const handledRequestRef = useRef<InspectorProps['request']>(null);

  useEffect(() => {
    if (selection.type !== 'song') {
      setForceGroup(null);
    }
  }, [selection.type]);

  useEffect(() => {
    if (!request) return;
    const { field } = request;
    if (isSetting(field) || field === 'changed') {
      setAdvancedOpen(true);
      const setting = SETTINGS.find(s => s.key === field);
      if (setting) {
        setForceGroup(prev => ({ group: setting.group, seq: (prev?.seq ?? 0) + 1 }));
      }
    }
  }, [request]);

  useEffect(() => {
    if (!request || handledRequestRef.current === request) return;
    const { field } = request;
    let cancelled = false;
    const raf1 = window.requestAnimationFrame(() => {
      if (cancelled) return;
      const focusTarget = () => {
        if (cancelled) return;
        const el = rootRef.current?.querySelector<HTMLElement>(`[data-field="${field}"]`);
        if (!el) return;
        handledRequestRef.current = request;
        el.scrollIntoView({ block: 'center' });
        const formInputs = 'input:not(:disabled), select:not(:disabled), textarea:not(:disabled)';
        const fallbackButtons = 'button:not(:disabled):not([data-info-popover-trigger])';
        const target =
          (el.matches(formInputs) ? el : el.querySelector<HTMLElement>(formInputs)) ||
          (el.matches(fallbackButtons) ? el : el.querySelector<HTMLElement>(fallbackButtons)) ||
          el;
        target.focus({ preventScroll: true });
      };
      // Second rAF ensures nested QuietDisclosure effect commits before focus lookup.
      window.requestAnimationFrame(focusTarget);
    });
    return () => {
      cancelled = true;
      window.cancelAnimationFrame(raf1);
    };
  }, [request, advancedOpen, forceGroup]);

  const stage = selection.type === 'stage' ? composition.stages.find(s => s.id === selection.id) : undefined;
  const found = selection.type === 'block' ? findBlock(composition, selection.uid) : null;
  const lane: LaneId = stage ? { stageId: stage.id } : found?.lane || 'global';
  const where = laneName(composition, lane, locale, t);
  const title = found ? blockLabel(found.block, locale) : where;
  const isInstrumental = creationModeOf(composition) === 'instrumental';

  return (
    <aside
      ref={rootRef}
      data-testid="inspector"
      aria-label={t('pro.inspector')}
      className={cn(
        'flex w-[300px] shrink-0 flex-col border-l border-border bg-card xl:w-80',
        onClose && 'absolute inset-y-0 right-0 z-30 shadow-xl',
      )}
    >
      <div className="relative shrink-0 border-b border-border px-4 py-2.5">
        {onClose && (
          <button
            type="button"
            data-testid="btn-close-inspector"
            aria-label={t('notice.close')}
            onClick={onClose}
            className="absolute right-2 top-2 rounded p-1.5 text-muted-foreground hover:bg-accent hover:text-foreground cursor-pointer"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        )}
        <h2 className="truncate text-sm font-semibold" data-testid="inspector-title">{title}</h2>
        <p className="text-[11px] text-muted-foreground" data-testid="inspector-scope">
          {lane === 'global'
            ? t('pro.affectsSong')
            : isInstrumental
              ? t('pro.affectsHint', { name: where })
              : t('pro.affectsOnly', { name: where })}
        </p>
      </div>
      <div className="min-h-0 flex-1 space-y-4 overflow-y-auto p-4" key={JSON.stringify(selection)}>
        {found ? (
          <BlockFields {...props} uid={found.block.uid} />
        ) : stage ? (
          <StageFields {...props} stage={stage} />
        ) : (
          <SongFields {...props} advancedOpen={advancedOpen} onAdvancedOpen={setAdvancedOpen} forceGroup={forceGroup} />
        )}
      </div>
    </aside>
  );
}

function BlockFields({ composition, setComposition, locale, t, onSelect, uid }: InspectorProps & { uid: string }) {
  const { block, lane } = findBlock(composition, uid)!;
  const laneValue = lane === 'global' ? 'global' : lane.stageId;
  const toLane = (value: string): LaneId => (value === 'global' ? 'global' : { stageId: value });
  const lanes = ['global', ...composition.stages.map(s => s.id)];
  const free = lanes.filter(value => value !== laneValue && canPlace(composition, block, toLane(value)));
  const nameOf = (value: string) => laneName(composition, toLane(value), locale, t);
  return (
    <>
      <p className="text-xs text-muted-foreground">
        {t(`modules.kind.${block.kind}`)}
        {block.role && ` · ${t(`modules.role.${block.role}`)}`}
      </p>
      <Field label={t('pro.sentAs')}>
        <p className="font-mono text-xs">{block.value}</p>
      </Field>
      <Field label={t('pro.lane')} htmlFor="block-lane">
        <select
          id="block-lane"
          data-testid="select-block-lane"
          value={laneValue}
          onChange={e => {
            const next = e.target.value;
            setComposition(prev => moveBlock(prev, uid, toLane(next)));
          }}
          className={INPUT}
        >
          {lanes.map(value => (
            <option key={value} value={value} disabled={value !== laneValue && !free.includes(value)}>
              {nameOf(value)}
            </option>
          ))}
        </select>
      </Field>
      {free.length > 0 && (
        <Field label={t('pro.copyTo')} htmlFor="block-copy">
          <select
            id="block-copy"
            data-testid="select-block-copy"
            value=""
            onChange={e => {
              const next = e.target.value;
              setComposition(prev => moveBlock(prev, uid, toLane(next), undefined, true));
            }}
            className={INPUT}
          >
            <option value="">{t('pro.choose')}</option>
            {free.map(value => (
              <option key={value} value={value}>
                {nameOf(value)}
              </option>
            ))}
          </select>
        </Field>
      )}
      <div className="flex gap-2">
        <Button
          variant="outline"
          size="xs"
          data-testid={`block-bypass-${uid}`}
          aria-pressed={!block.enabled}
          onClick={() => setComposition(prev => toggleBlock(prev, uid))}
        >
          {block.enabled ? <EyeOff className="h-3 w-3" /> : <Eye className="h-3 w-3" />}
          <span>{t(block.enabled ? 'pro.turnOff' : 'pro.turnOn')}</span>
        </Button>
        <Button
          variant="outline"
          size="xs"
          data-testid="btn-remove-block"
          onClick={() => {
            onSelect(lane === 'global' ? SONG : { type: 'stage', id: lane.stageId });
            setComposition(prev => removeBlock(prev, uid));
          }}
        >
          <Trash2 className="h-3 w-3" />
          <span>{t('pro.remove')}</span>
        </Button>
      </div>
      {lane !== 'global' && (
        <p className={HINT}>
          {t(
            creationModeOf(composition) === 'instrumental'
              ? 'pro.sectionModulesInstrumental'
              : 'pro.sectionModules',
          )}
        </p>
      )}
      <p className={HINT}>{t('pro.blockKeys')}</p>
    </>
  );
}

function StageFields({
  composition,
  setComposition,
  locale,
  t,
  onSelect,
  onRemoveStage,
  stage,
}: InspectorProps & { stage: ModularStage }) {
  const edit = (patch: Partial<ModularStage>) => setComposition(prev => updateStage(prev, stage.id, patch));
  const mode = creationModeOf(composition);
  const isInstrumental = mode === 'instrumental';
  const hasLockedScore = Boolean((composition.score || '').trim());
  const typeHintKey = hasLockedScore
    ? 'pro.sectionTypeHintScore'
    : mode === 'vocal'
      ? 'pro.sectionTypeHint'
      : 'pro.sectionTypeHintInstrumental';
  return (
    <>
      <Field label={t('pro.sectionType')} htmlFor="stage-tag" hint={t(typeHintKey)} hintLabel={t('info.helpLabel')}>
        <input
          id="stage-tag"
          data-testid="input-stage-tag"
          list="section-types"
          value={stage.tag}
          onChange={e => edit({ tag: e.target.value })}
          className={INPUT}
        />
        <datalist id="section-types">
          {SECTION_TYPES.map(tag => (
            <option key={tag} value={tag}>
              {sectionLabel(tag, locale)}
            </option>
          ))}
        </datalist>
      </Field>
      <Field
        label={t('pro.cue')}
        htmlFor="stage-cue"
        hint={t(isInstrumental ? 'pro.sectionModulesInstrumental' : 'pro.sectionModules')}
        hintLabel={t('info.helpLabel')}
      >
        <textarea
          id="stage-cue"
          data-testid="input-stage-cue"
          rows={2}
          value={stage.customCue}
          onChange={e => edit({ customCue: e.target.value })}
          placeholder={t('pro.cuePlaceholder')}
          className={AREA}
        />
      </Field>
      {creationModeOf(composition) === 'vocal' && (
        <Field label={t('recipe.lyrics')} htmlFor="stage-lyrics">
          <textarea
            id="stage-lyrics"
            data-testid="input-lyrics"
            rows={8}
            value={stage.lyrics}
            onChange={e => edit({ lyrics: e.target.value })}
            placeholder={t('pro.lyricsPlaceholder')}
            className={AREA}
          />
        </Field>
      )}
      <div className="flex flex-wrap gap-2">
        <Button variant="outline" size="xs" data-testid="btn-toggle-stage" onClick={() => edit({ enabled: !stage.enabled })}>
          {stage.enabled ? <EyeOff className="h-3 w-3" /> : <Eye className="h-3 w-3" />}
          <span>{t(stage.enabled ? 'pro.turnOff' : 'pro.turnOn')}</span>
        </Button>
        <Button
          variant="outline"
          size="xs"
          data-testid="btn-duplicate-stage"
          onClick={() => setComposition(prev => duplicateStage(prev, stage.id))}
        >
          <CopyPlus className="h-3 w-3" />
          <span>{t('pro.duplicate')}</span>
        </Button>
        <Button
          variant="outline"
          size="xs"
          data-testid="btn-remove-stage"
          disabled={composition.stages.length < 2}
          onClick={() => {
            onSelect(SONG);
            onRemoveStage(stage.id);
          }}
        >
          <Trash2 className="h-3 w-3" />
          <span>{t('studio.delete')}</span>
        </Button>
      </div>
      <p className={HINT}>{t('pro.stageKeys')}</p>
    </>
  );
}

function SongFields({
  composition,
  setComposition,
  catalog,
  engineCapabilities,
  compiled,
  locale,
  t,
  baseline,
  changed,
  onReplaced,
  onOpenScore,
  onGenerateSkeleton,
  generatingSkeleton,
  onNotice,
  advancedOpen,
  onAdvancedOpen,
  forceGroup,
}: InspectorProps & {
  advancedOpen: boolean;
  onAdvancedOpen: (open: boolean) => void;
  forceGroup?: { group: SettingGroup; seq: number } | null;
}) {
  const mode = creationModeOf(composition);
  const sfx = mode === 'sfx';
  const hasLockedScore = Boolean((composition.score || '').trim());
  const edit = (patch: Partial<ModularComposition>) => setComposition(prev => ({ ...prev, ...patch }));
  const warnings = compiled?.warnings || [];
  const health = visibleStructureHealth(composition, compiled?.structure_health);
  const blueprint = health && catalog?.blueprints?.find(b => b.id === health.suggested_blueprint_id);
  const durations: Array<number | null> = sfx ? [1.5, 2, 3, 4, 6, 8] : [null, 30, 60, 90, 120, 180, 300];

  return (
    <>
      {warnings.length > 0 && (
        <ul
          data-field="warnings"
          data-testid="warning-list"
          tabIndex={-1}
          className="space-y-1 rounded-lg border border-warning/35 bg-warning/10 p-2.5 text-xs text-warning-foreground outline-none"
        >
          {warnings.map((w, i) => (
            <li key={i} className="flex gap-1.5">
              <TriangleAlert className="mt-0.5 h-3 w-3 shrink-0" />
              <span>{w[locale]}</span>
            </li>
          ))}
        </ul>
      )}

      <SegmentedTabs<CreationMode>
        value={mode}
        onValueChange={next => {
          const loses = hasStyle(composition) && (next === 'sfx' || sfx);
          setComposition(prev => switchCreationMode(prev, next, locale));
          if (loses) onReplaced(t('quick.typeCleared'));
        }}
        className="w-full [&>button]:flex-1"
        items={(['instrumental', 'vocal', 'sfx'] as const).map(value => ({
          value,
          label: t(`recipe.mode.${value}`),
          testId: `btn-mode-${value}`,
        }))}
      />

      <Field label={t('recipe.description')} htmlFor="song-prompt">
        <textarea
          id="song-prompt"
          data-field="freePrompt"
          data-testid="input-prompt"
          rows={3}
          value={composition.freePrompt}
          onChange={e => edit({ freePrompt: e.target.value })}
          placeholder={t('pro.promptPlaceholder')}
          className={AREA}
        />
      </Field>

      {!sfx && <SongBasics composition={composition} setComposition={setComposition} locale={locale} t={t} />}

      <Field
        label={t('recipe.duration')}
        htmlFor="song-duration"
        hint={composition.duration === null ? t('studio.durationAutoHint') : undefined}
        hintLabel={t('info.helpLabel')}
      >
        <div className="flex flex-wrap gap-1">
          {durations.map(sec => (
            <button
              key={String(sec)}
              type="button"
              data-testid={`btn-${sfx ? 'sfx-' : ''}dur-${sec === null ? 'auto' : String(sec).replace('.', '_')}`}
              aria-pressed={composition.duration === sec}
              onClick={() => edit({ duration: sec })}
              className={PILL}
            >
              {sec === null ? t('recipe.auto') : `${sec}s`}
            </button>
          ))}
        </div>
        <div className="flex items-center gap-1.5">
          <NumberInput
            id="song-duration"
            data-field="duration"
            data-testid="input-duration"
            min={sfx ? 1 : 10}
            max={sfx ? 10 : 600}
            step={sfx ? 0.5 : 1}
            value={composition.duration}
            onChange={duration => {
              if (duration !== null || !sfx) edit({ duration });
            }}
            placeholder={t('recipe.auto')}
          />
          <span className="text-xs text-muted-foreground">{t('pro.seconds')}</span>
        </div>
        {health && (() => {
          const isAdvisory = isAdvisoryStructureHealth(health);
          const isTransfer =
            mode === 'instrumental' && composition.instrumentalStrategy === 'vocal-score-transfer';
          return (
            <div
              data-testid="structure-health-bar"
              data-severity={isAdvisory ? 'advisory' : 'warning'}
              data-field={!isAdvisory && warnings.length === 0 ? 'warnings' : undefined}
              tabIndex={-1}
              className={cn(
                'space-y-2 rounded-lg border p-2.5 text-xs',
                isAdvisory
                  ? 'border-border bg-muted/50 text-foreground'
                  : 'border-warning/35 bg-warning/10 text-warning-foreground',
              )}
            >
              {isAdvisory && (
                <p className="font-medium text-foreground">{t('structure.advisoryTitle')}</p>
              )}
              <p>{health[locale]}</p>
              <div className="flex flex-wrap gap-1.5">
                {blueprint && !hasLockedScore && !isTransfer && (
                  <Button
                    variant="outline"
                    size="xs"
                    data-testid="btn-apply-suggested-blueprint"
                    onClick={() => {
                      setComposition(prev => applyBlueprintToComposition(prev, blueprint));
                      onReplaced(t('pro.blueprintApplied', { name: blueprint.name[locale] }));
                    }}
                  >
                    {t('studio.applyBlueprint')}
                  </Button>
                )}
                <Button
                  variant="outline"
                  size="xs"
                  data-testid="btn-sync-recommended-duration"
                  onClick={() => edit({ duration: health.recommended_duration })}
                >
                  {t('studio.syncRecDuration', { sec: health.recommended_duration })}
                </Button>
              </div>
            </div>
          );
        })()}
      </Field>

      {mode === 'vocal' && (
        <>
          <div className="grid grid-cols-2 gap-3">
            <Field label={t('simple.lyricsLang')} htmlFor="song-language">
              <select
                id="song-language"
                data-testid="select-vocal-language"
                value={composition.language}
                onChange={e => edit({ language: e.target.value })}
                className={INPUT}
              >
                <option value="">{t('recipe.auto')}</option>
                <option value="zh">中文</option>
                <option value="en">English</option>
                <option value="ja">日本語</option>
                <option value="ko">한국어</option>
              </select>
            </Field>
            <Field label={t('musician.vocalStyle')} htmlFor="song-vocal">
              <input
                id="song-vocal"
                data-testid="input-vocal-style"
                value={composition.vocalStyle}
                onChange={e => edit({ vocalStyle: e.target.value })}
                placeholder={t('pro.vocalPlaceholder')}
                className={INPUT}
              />
            </Field>
          </div>
          <Field label={t('quick.lyricsTemplate')} hint={t('pro.lyricsWhere')} hintLabel={t('info.helpLabel')}>
            <div className="flex gap-1.5">
              {(['zh', 'en', 'ja'] as const).map(lang => (
                <Button
                  key={lang}
                  variant="outline"
                  size="xs"
                  data-testid={`btn-skeleton-${lang}`}
                  onClick={() => {
                    const had = composition.stages.some(s => s.lyrics.trim());
                    setComposition(prev => ({
                      ...setLyrics(prev, LYRICS_TEMPLATES[lang]),
                      language: lang,
                      duration: prev.duration === null ? null : Math.max(prev.duration, 120),
                    }));
                    if (had) onReplaced(t('quick.lyricsReplaced'));
                  }}
                >
                  {{ zh: '中文', en: 'English', ja: '日本語' }[lang]}
                </Button>
              ))}
            </div>
          </Field>
        </>
      )}

      <Field label={t('pro.title')} htmlFor="song-title">
        <input
          id="song-title"
          data-testid="input-track-title"
          value={composition.name}
          onChange={e => edit({ name: e.target.value })}
          placeholder={t('pro.titlePlaceholder')}
          className={INPUT}
        />
      </Field>

      {/* Advanced: the only place with these settings */}
      <div className="-mx-4 border-t border-border px-4 pt-3">
        <button
          type="button"
          data-testid="advanced-engine-collapsible"
          aria-expanded={advancedOpen}
          onClick={() => onAdvancedOpen(!advancedOpen)}
          className="flex w-full items-center gap-1.5 rounded text-xs font-semibold cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        >
          <ChevronDown className={cn('h-3.5 w-3.5 text-muted-foreground', !advancedOpen && '-rotate-90')} />
          <span>{t('pro.advanced')}</span>
          <span className="ml-auto font-normal text-muted-foreground">
            {changed.length ? t('pro.changed', { count: changed.length }) : t('pro.advancedDefault')}
          </span>
        </button>
      </div>
      {advancedOpen && (
        <AdvancedSettings
          composition={composition}
          setComposition={setComposition}
          engineCapabilities={engineCapabilities}
          compiled={compiled}
          locale={locale}
          t={t}
          baseline={baseline}
          changed={changed}
          forceGroup={forceGroup}
          onOpenScore={onOpenScore}
          onGenerateSkeleton={onGenerateSkeleton}
          generatingSkeleton={generatingSkeleton}
          onNotice={onNotice}
        />
      )}
    </>
  );
}

/** Tempo, key and meter. */
export function SongBasics({
  composition,
  setComposition,
  locale,
  t,
}: Pick<InspectorProps, 'composition' | 'setComposition' | 'locale' | 't'>): React.ReactElement {
  const edit = (patch: Partial<ModularComposition>) => setComposition(prev => ({ ...prev, ...patch }));
  return (
    <>
      <div className="grid grid-cols-2 gap-3">
        <Field label={t('recipe.bpm')} htmlFor="song-bpm">
          <NumberInput
            id="song-bpm"
            data-field="bpm"
            data-testid="input-bpm"
            min={40}
            max={220}
            value={composition.bpm}
            onChange={bpm => edit({ bpm })}
            placeholder={t('recipe.auto')}
          />
        </Field>
        <Field label={t('recipe.key')} htmlFor="song-key">
          <select
            id="song-key"
            data-field="keyscale"
            data-testid="select-key"
            value={composition.keyscale}
            onChange={e => edit({ keyscale: e.target.value })}
            className={INPUT}
          >
            {KEY_OPTIONS.map(k => (
              <option key={k || 'auto'} value={k}>
                {keyLabel(k, locale, t)}
              </option>
            ))}
          </select>
        </Field>
      </div>
      <div className="flex items-center justify-between gap-2" data-field="timesignature" role="group" aria-label={t('recipe.meter')}>
        <span className="text-xs font-medium">{t('recipe.meter')}</span>
        <span className="flex gap-1">
          {[4, 3, 6].map(m => (
            <button
              key={m}
              type="button"
              data-testid={`btn-meter-${m}`}
              aria-pressed={composition.timesignature === m}
              onClick={() => edit({ timesignature: m })}
              className={PILL}
            >
              {m === 6 ? '6/8' : `${m}/4`}
            </button>
          ))}
        </span>
      </div>
    </>
  );
}

/** 3-tier generation quality selector (Fast / Default / High). */
export function QualityTierControl({
  composition,
  setComposition,
  t,
}: Pick<InspectorProps, 'composition' | 'setComposition' | 't'>): React.ReactElement {
  const activeTier = qualityTierOf(composition.sampler, composition.steps);
  const tiers: Array<{ id: keyof typeof QUALITY_TIERS; spec: string }> = [
    { id: 'fast', spec: 'ab3 · 15' },
    { id: 'default', spec: 'midpoint · 16' },
    { id: 'high', spec: 'euler50 · 50' },
  ];
  return (
    <div data-testid="quality-tier-selector" className="space-y-1.5">
      <div className="flex items-center justify-between gap-2 text-xs">
        <span className="font-medium">{t('setting.qualityTier')}</span>
        <span className="inline-flex items-center gap-1.5">
          {activeTier === 'custom' && (
            <span
              data-testid="quality-tier-custom"
              className="rounded border border-border bg-muted px-1.5 py-0.5 text-[11px] font-medium text-foreground"
            >
              {t('quality.custom')}
            </span>
          )}
          <InfoPopover label={t('info.helpLabel')} testId="info-quality-tier" align="right">
            {t('hint.qualityTier')}
          </InfoPopover>
        </span>
      </div>
      <div className="grid grid-cols-3 gap-1" role="group" aria-label={t('setting.qualityTier')}>
        {tiers.map(({ id, spec }) => (
          <button
            key={id}
            type="button"
            data-testid={`quality-tier-${id}`}
            aria-pressed={activeTier === id}
            onClick={() => setComposition(prev => ({ ...prev, ...QUALITY_TIERS[id] }))}
            className={cn(
              PILL,
              'flex flex-col items-center justify-center gap-0.5 px-1.5 py-1.5 font-sans text-center',
            )}
          >
            <span className="text-xs font-medium leading-tight">{t(`quality.${id}`)}</span>
            <span className="font-mono text-[10px]">{spec}</span>
          </button>
        ))}
      </div>
    </div>
  );
}

/** Output file format dropdown. */
export function FormatSelect({
  composition,
  setComposition,
  t,
}: Pick<InspectorProps, 'composition' | 'setComposition' | 't'>): React.ReactElement {
  return (
    <select
      aria-label={t('setting.format')}
      data-testid="select-advanced-format"
      value={composition.format}
      onChange={e => setComposition(prev => ({ ...prev, format: e.target.value as ModularComposition['format'] }))}
      className={INPUT}
    >
      {(['mp3', 'flac', 'wav', 'ogg'] as const).map(f => (
        <option key={f} value={f}>
          {f === 'ogg' ? 'OGG Vorbis' : f.toUpperCase()}
        </option>
      ))}
    </select>
  );
}

export function AdvancedSettings({
  composition,
  setComposition,
  engineCapabilities,
  compiled,
  locale,
  t,
  baseline,
  changed,
  hide = [],
  hideQualityTier = false,
  groupedDisclosures = true,
  forceGroup = null,
  onOpenScore,
  onGenerateSkeleton,
  generatingSkeleton = false,
  onNotice,
}: Pick<InspectorProps, 'composition' | 'setComposition' | 'engineCapabilities' | 'locale' | 't' | 'baseline' | 'changed' | 'onOpenScore' | 'onGenerateSkeleton' | 'generatingSkeleton' | 'onNotice'> & {
  /** Left out where nothing is compiled while editing. */
  compiled?: MusicianCompiledResult | null;
  /** Settings the page already shows somewhere else. */
  hide?: SettingKey[];
  /** Hide QualityTierControl when rendered outside (e.g. QuickView frequent controls). */
  hideQualityTier?: boolean;
  /** Wrap each setting group and compiled preview in compact QuietDisclosure panels. */
  groupedDisclosures?: boolean;
  /** Force-open a specific setting group (e.g. from focusField deep-link). */
  forceGroup?: { group: SettingGroup; seq: number } | null;
}): React.ReactElement {
  const edit = (patch: Partial<ModularComposition>) => setComposition(prev => ({ ...prev, ...patch }));
  const reset = (keys: SettingKey[]) => setComposition(prev => resetSettings(prev, baseline, keys));
  const prompt = compiled?.active_prompt || '';
  const hissyReady = Boolean(engineCapabilities?.hissyfilter_ready);

  function slider(key: keyof typeof RANGES, disabled: boolean) {
    const [min, max, step] = RANGES[key];
    return (
      <input
        type="range"
        aria-label={t(`setting.${key}`)}
        data-testid={`input-${key}`}
        min={min}
        max={max}
        step={step}
        disabled={disabled}
        value={composition[key]}
        onChange={e => edit({ [key]: Number(e.target.value) })}
        className="w-full accent-foreground disabled:opacity-40"
      />
    );
  }

  function check(label: string, checked: boolean, onChange: (on: boolean) => void, testId: string, disabled = false) {
    return (
      <label className="flex items-center gap-2 text-xs cursor-pointer">
        <input type="checkbox" data-testid={testId} checked={checked} disabled={disabled} onChange={e => onChange(e.target.checked)} />
        <span>{label}</span>
      </label>
    );
  }

  function control(key: SettingKey, disabled: boolean): React.ReactNode {
    switch (key) {
      case 'takeCount':
        return null; // next to the generate button
      case 'takeStrategy':
        return (
          <div className="flex gap-1">
            {(['safe-vs-creative', 'twin-seeds'] as const).map(value => (
              <button
                key={value}
                type="button"
                data-testid={`strategy-${value}`}
                disabled={disabled}
                aria-pressed={composition.takeStrategy === value}
                onClick={() => edit({ takeStrategy: value })}
                className={cn(PILL, 'flex-1 py-1 font-sans disabled:opacity-40')}
              >
                {t(value === 'twin-seeds' ? 'setting.takeStrategy.twin' : 'setting.takeStrategy.safe')}
              </button>
            ))}
          </div>
        );
      case 'seed':
        return (
          <input
            type="number"
            aria-label={t('setting.seed')}
            data-testid="input-advanced-seed"
            value={composition.seed}
            onChange={e => edit({ seed: e.target.value })}
            placeholder={t('setting.random')}
            className={cn(INPUT, 'font-mono')}
          />
        );
      case 'musicTemperature':
      case 'loopPenalty':
      case 'cfgScale':
      case 'scoreSemitones':
      case 'scoreOctaves':
        return slider(key, disabled);
      case 'sampler':
        return (
          <select
            aria-label={t('setting.sampler')}
            data-testid="select-advanced-sampler"
            value={composition.sampler}
            onChange={e => {
              const sampler = e.target.value;
              edit({ sampler, steps: SAMPLER_DEFAULT_STEPS[sampler] ?? composition.steps });
            }}
            className={INPUT}
          >
            {SAMPLERS.map(s => (
              <option key={s} value={s}>
                {s} · {t(`sampler.${s}`)}
              </option>
            ))}
          </select>
        );
      case 'steps':
        return (
          <NumberInput
            aria-label={t('setting.steps')}
            data-testid="input-advanced-steps"
            min={8}
            max={64}
            value={composition.steps}
            onChange={steps => {
              if (steps !== null) edit({ steps });
            }}
          />
        );
      case 'format':
        return <FormatSelect composition={composition} setComposition={setComposition} t={t} />;
      case 'hissyfilter':
        return (
          <input
            type="range"
            aria-label={t('setting.hissyfilter')}
            data-testid="input-hissyfilter"
            title={
              creationModeOf(composition) === 'sfx'
                ? t('effect.sfxIgnores')
                : hissyReady
                  ? t('hint.hissyfilter')
                  : t('hint.hissyfilterMissing')
            }
            min={0}
            max={1}
            step={0.05}
            disabled={disabled || !hissyReady || creationModeOf(composition) === 'sfx'}
            value={resolveEffectiveHissyfilter(composition, hissyReady)}
            onChange={e => edit({ hissyfilter: Number(e.target.value) })}
            className="w-full accent-foreground disabled:cursor-not-allowed disabled:opacity-40"
          />
        );
      case 'sfxPost':
        return (['trimSilence', 'fadeEdges', 'normalize'] as const).map((k: keyof SfxPostOptions) => {
          const post = { trimSilence: true, fadeEdges: true, normalize: true, ...composition.sfxPost };
          return (
            <div key={k}>
              {check(
                t({ trimSilence: 'studio.sfxTrimSilence', fadeEdges: 'studio.sfxFadeEdges', normalize: 'studio.sfxNormalize' }[k]),
                post[k],
                on => edit({ sfxPost: { ...post, [k]: on } }),
                `chk-sfx-${k}`,
              )}
            </div>
          );
        });
      case 'abc':
        return check(
          t('pro.abcOn'),
          composition.abc || Boolean(composition.score.trim()),
          abc => edit({ abc }),
          'advanced-toggle-abc',
          disabled,
        );
      case 'lockPlanCaption':
        return check(
          t('pro.lockOn'),
          composition.lockPlanCaption,
          lockPlanCaption => edit({ lockPlanCaption }),
          'chk-lock-plan-caption',
          disabled,
        );
      case 'score':
        return (
          <div className="space-y-1.5">
            <textarea
              aria-label={t('setting.score')}
              data-testid="input-abc-score"
              rows={4}
              value={composition.score}
              onChange={e => edit({ score: e.target.value })}
              placeholder={t('pro.scorePlaceholder')}
              className={cn(AREA, 'font-mono')}
            />
            <div className="flex flex-wrap items-center gap-1.5">
              <Button variant="outline" size="xs" data-testid="btn-open-score" disabled={!composition.score.trim()} onClick={onOpenScore}>
                <FileMusic className="h-3 w-3" />
                <span>{t('score.open')}</span>
              </Button>
              {onGenerateSkeleton && !composition.score.trim() && creationModeOf(composition) !== 'sfx' && (
                <span className="inline-flex items-center gap-1">
                  <Button
                    variant="outline"
                    size="xs"
                    data-testid="btn-inspector-generate-skeleton"
                    title={t('inspector.skeletonHint')}
                    disabled={generatingSkeleton}
                    onClick={onGenerateSkeleton}
                    className="text-muted-foreground hover:text-foreground"
                  >
                    {generatingSkeleton ? <Loader2 className="h-3 w-3 animate-spin" /> : <Wand2 className="h-3 w-3" />}
                    <span>{t(generatingSkeleton ? 'timeline.generatingSkeleton' : 'timeline.generateSkeleton')}</span>
                  </Button>
                  <InfoPopover label={t('info.helpLabel')} testId="inspector-skeleton-hint" align="right">
                    {t('inspector.skeletonHint')}
                  </InfoPopover>
                </span>
              )}
            </div>
          </div>
        );
      case 'promptLang':
        return (
          <div className="flex gap-1">
            {(['en', 'zh-CN'] as const).map(lang => (
              <button
                key={lang}
                type="button"
                data-testid={`musician-lang-${lang === 'en' ? 'en' : 'zh'}`}
                aria-pressed={(composition.promptLang || 'en') === lang}
                onClick={() => edit({ promptLang: lang })}
                className={cn(PILL, 'flex-1 py-1 font-sans')}
              >
                {lang === 'en' ? 'English' : '中文'}
              </button>
            ))}
          </div>
        );
    }
  }

  function groupNote(group: SettingGroup): string {
    const isSfx = creationModeOf(composition) === 'sfx';
    switch (group) {
      case 'takes':
        return [
          !isSfx
            ? t(composition.takeStrategy === 'twin-seeds' ? 'setting.takeStrategy.twin' : 'setting.takeStrategy.safe')
            : null,
          composition.seed.trim() ? `#${composition.seed.trim()}` : null,
          changed.includes('musicTemperature') ? composition.musicTemperature.toFixed(2) : null,
        ]
          .filter(Boolean)
          .join(' · ');
      case 'score':
        return [
          composition.score.trim() ? t('setting.filled') : composition.abc ? t('setting.on') : t('setting.off'),
          composition.scoreSemitones ? `${composition.scoreSemitones > 0 ? '+' : ''}${composition.scoreSemitones}st` : null,
          composition.scoreOctaves ? `${composition.scoreOctaves > 0 ? '+' : ''}${composition.scoreOctaves}oct` : null,
        ]
          .filter(Boolean)
          .join(' · ');
      case 'render':
        return [
          !isSfx ? t(`quality.${qualityTierOf(composition.sampler, composition.steps)}`) : null,
          `${composition.sampler}/${composition.steps}`,
          composition.format.toUpperCase(),
          !isSfx && hissyReady ? `${Math.round(resolveEffectiveHissyfilter(composition, hissyReady) * 100)}%` : null,
        ]
          .filter(Boolean)
          .join(' · ');
      case 'prompt':
        return [
          composition.lockPlanCaption ? t('setting.lockPlanCaption') : null,
          composition.promptLang === 'zh-CN' ? '中文' : 'English',
        ]
          .filter(Boolean)
          .join(' · ');
    }
  }

  return (
    <div className={groupedDisclosures ? 'space-y-2.5' : 'space-y-4'} data-testid="advanced-settings">
      {changed.length > 0 && (
        <div data-field="changed" data-testid="changed-settings" className="space-y-1.5 rounded-lg border border-border p-2.5">
          <div className="flex items-center justify-between text-xs">
            <span className="font-medium">{t('pro.changed', { count: changed.length })}</span>
            <Button variant="ghost" size="xs" data-testid="btn-reset-advanced" onClick={() => reset(changed)}>
              <RotateCcw className="h-3 w-3" />
              <span>{t('pro.resetAll')}</span>
            </Button>
          </div>
          {changed.map(key => (
            <div key={key} className="flex items-center justify-between gap-2 text-xs">
              <span className="min-w-0 truncate">
                {t(`setting.${key}`)}: <strong>{settingValueLabel(composition, key, t, hissyReady)}</strong>
              </span>
              <button
                type="button"
                data-testid={`reset-${key}`}
                title={`${t('setting.reset')}: ${settingValueLabel(baseline, key, t, hissyReady)}`}
                aria-label={`${t('setting.reset')}: ${t(`setting.${key}`)}`}
                onClick={() => reset([key])}
                className="rounded p-1 text-muted-foreground hover:text-foreground cursor-pointer"
              >
                <RotateCcw className="h-3 w-3" />
              </button>
            </div>
          ))}
        </div>
      )}

      {SETTING_GROUPS.map(group => {
        const reasons = SETTINGS.filter(s => s.group === group && s.key !== 'takeCount' && !hide.includes(s.key)).map(s => ({
          key: s.key,
          reason: settingIgnoredReason(composition, s.key),
        }));
        // What this type of sound never uses is left out, not greyed.
        const shown = reasons.filter(r => r.reason !== 'effect.sfxIgnores' && r.reason !== 'effect.sfxOnly');
        if (!shown.length) return null;
        const body = (
          <>
            {group === 'render' && !hideQualityTier && creationModeOf(composition) !== 'sfx' && (
              <QualityTierControl composition={composition} setComposition={setComposition} t={t} />
            )}
            {shown.map(({ key, reason }) => {
              const isSfxHissy = key === 'hissyfilter' && creationModeOf(composition) === 'sfx';
              const isHissyMuted = isSfxHissy || (key === 'hissyfilter' && !hissyReady);
              const liveNotice =
                reason ||
                (isSfxHissy
                  ? 'effect.sfxIgnores'
                  : key === 'hissyfilter' && !hissyReady
                    ? 'hint.hissyfilterMissing'
                    : null);
              return (
                <div key={key} data-field={key} data-testid={`setting-${key}`} className="space-y-1">
                  <div className="flex items-center justify-between gap-2 text-xs">
                    <span className={cn('inline-flex min-w-0 items-center gap-1 font-medium', (reason || isHissyMuted) && 'text-muted-foreground')}>
                      {key === 'seed' && <PixelSeedLock locked={Boolean(composition.seed.trim())} size={11} />}
                      <span className="truncate">{t(`setting.${key}`)}</span>
                      {changed.includes(key) && (
                        <span className="shrink-0 rounded bg-selected px-1 text-[11px] font-normal text-selected-foreground">{t('pro.edited')}</span>
                      )}
                    </span>
                    <span className="inline-flex shrink-0 items-center gap-1.5">
                      {(key in RANGES || key === 'hissyfilter') && !reason && (
                        <span className="font-mono">{settingValueLabel(composition, key, t, hissyReady)}</span>
                      )}
                      <InfoPopover label={t('info.helpLabel')} testId={`info-setting-${key}`} align="right">
                        {t(`hint.${key}`)}
                      </InfoPopover>
                    </span>
                  </div>
                  {control(key, Boolean(reason))}
                  {liveNotice && <p className={HINT}>{t(liveNotice)}</p>}
                  {(reason === 'effect.temperatureFixed' || reason === 'effect.lockFixed') && (
                    <Button variant="outline" size="xs" data-testid={`btn-twin-for-${key}`} onClick={() => edit({ takeStrategy: 'twin-seeds' })}>
                      {t('pro.useTwin')}
                    </Button>
                  )}
                </div>
              );
            })}
          </>
        );
        if (!groupedDisclosures) {
          return (
            <section key={group} data-testid={`setting-group-${group}`} className="space-y-2.5">
              <h3 className="border-b border-border/70 pb-1 text-[11px] font-semibold text-muted-foreground">{t(`pro.group.${group}`)}</h3>
              {body}
            </section>
          );
        }
        return (
          <section key={group} data-testid={`setting-group-${group}`}>
            <QuietDisclosure
              compact
              persistId={`inspector-adv-${group}`}
              testId={`setting-group-toggle-${group}`}
              title={t(`pro.group.${group}`)}
              note={groupNote(group)}
              force={forceGroup?.group === group ? forceGroup.seq : false}
              bodyClassName="space-y-3"
            >
              {body}
            </QuietDisclosure>
          </section>
        );
      })}

      {compiled !== undefined && (() => {
        const compiledLyrics = (compiled?.compiled_lyrics || '').trim();
        const isInstrumental = creationModeOf(composition) === 'instrumental';
        const onlyBracketTags =
          Boolean(compiledLyrics) &&
          compiledLyrics
            .split('\n')
            .map(line => line.trim())
            .filter(Boolean)
            .every(line => line.startsWith('[') && line.endsWith(']'));
        const copyBtn = (
          <Button
            variant="ghost"
            size="xs"
            data-testid="btn-copy-prompt"
            disabled={!prompt}
            onClick={() => {
              navigator.clipboard
                .writeText(prompt)
                .then(() => onNotice(t('library.copiedPrompt')))
                .catch(() => {});
            }}
          >
            <Copy className="h-3 w-3" />
            <span>{t('musician.copyCompiled')}</span>
          </Button>
        );
        return (
          <section data-testid="compiled-preview">
            <QuietDisclosure
              compact
              persistId="inspector-adv-compiled"
              testId="compiled-preview-toggle"
              title={t('pro.sent')}
              note={prompt ? (prompt.length > 28 ? `${prompt.slice(0, 28)}…` : prompt) : '—'}
              actions={copyBtn}
              bodyClassName="space-y-1.5"
            >
              <p data-testid="musician-compiled-prompt" className="rounded-lg border border-border bg-muted/40 p-2.5 text-xs leading-relaxed">
                {prompt || '—'}
              </p>
              {isInstrumental && onlyBracketTags && (
                <p data-testid="compiled-lyrics-instrumental-note" className={HINT}>
                  {t('pro.compiledLyricsInstrumentalNote')}
                </p>
              )}
              <pre
                data-testid="musician-compiled-lyrics"
                className="max-h-56 overflow-y-auto whitespace-pre-wrap rounded-lg border border-border bg-muted/40 p-2.5 font-mono text-[11px] text-muted-foreground"
              >
                {compiled?.compiled_lyrics || '—'}
              </pre>
            </QuietDisclosure>
          </section>
        );
      })()}
    </div>
  );
}
