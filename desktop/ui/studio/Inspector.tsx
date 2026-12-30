import React, { useEffect, useRef, useState } from 'react';
import { Check, Copy, CopyPlus, Eye, EyeOff, FileMusic, Loader2, RotateCcw, SlidersHorizontal, Trash2, Wand2, X } from 'lucide-react';
import { PixelSeedLock } from '../components/brand';
import { Button, InfoPopover, QuietDisclosure, cn } from '../components/ui';
import type {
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
  moveBlock,
  removeBlock,
  toggleBlock,
  updateStage,
  type LaneId,
} from './compositionOps';
import { SECTION_TYPES, SONG, laneName, sectionLabel, type Selection, type Translate } from './musicianModel';
import { blockLabel, blockPromptText, copyTextToClipboard, keyLabel } from './recipeInfo';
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

export type DrawerTab = 'properties' | 'output' | 'takes';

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
  /** Called once `request` has been handled so stale deep-links never re-fire on drawer remount. */
  onRequestHandled?: () => void;
  activeTab: DrawerTab;
  onTabChange: (tab: DrawerTab) => void;
  takes: React.ReactNode;
  takesCount: number;
  hasActiveJob?: boolean;
  /** Overlay over canvas on narrow viewports. */
  overlay?: boolean;
  onRemoveStage: (id: string) => void;
  onOpenScore: () => void;
  onGenerateSkeleton?: () => void;
  generatingSkeleton?: boolean;
  onNotice: (message: string) => void;
  onClose: () => void;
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
const OUTPUT_HIDE: SettingKey[] = ['takeCount', 'format'];

/** Holds what is typed until it is a number in range, so "2" on the way to "24" is not corrected. */
export function NumberInput({
  value,
  min,
  max,
  step,
  onChange,
  className,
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
      className={cn(
        'h-8 rounded-md border border-input bg-background px-2 text-xs outline-none focus:ring-2 focus:ring-ring disabled:opacity-50 font-mono',
        !(className && /\bw-/.test(className)) && 'w-full',
        className,
      )}
    />
  );
}

export function ModifiedStar({
  title,
  testId,
  className,
}: {
  title?: string;
  testId?: string;
  className?: string;
}): React.ReactElement {
  return (
    <span
      role="img"
      data-testid={testId}
      title={title}
      aria-label={title || '*'}
      className={cn('modified-star ml-0.5 inline-block font-bold leading-none', className)}
    >
      *
    </span>
  );
}

function Field({
  label,
  labelSuffix,
  actions,
  htmlFor,
  children,
  hint,
  hintLabel,
  hintTestId,
}: {
  label: string;
  labelSuffix?: React.ReactNode;
  actions?: React.ReactNode;
  htmlFor?: string;
  children: React.ReactNode;
  hint?: string;
  hintLabel?: string;
  hintTestId?: string;
}) {
  return (
    <div className="space-y-1">
      <div className="flex items-center justify-between gap-2">
        <label htmlFor={htmlFor} className="inline-flex min-w-0 items-center text-xs font-medium">
          <span className="truncate">{label}</span>
          {labelSuffix}
        </label>
        {(actions || hint) && (
          <span className="inline-flex shrink-0 items-center gap-1.5">
            {actions}
            {hint && (
              <InfoPopover label={hintLabel || label} testId={hintTestId} align="right">
                {hint}
              </InfoPopover>
            )}
          </span>
        )}
      </div>
      {children}
    </div>
  );
}

export function Inspector(props: InspectorProps): React.ReactElement {
  const {
    composition,
    setComposition,
    engineCapabilities,
    compiled,
    locale,
    t,
    selection,
    baseline,
    changed,
    request,
    onRequestHandled,
    activeTab,
    onTabChange,
    takes,
    takesCount,
    hasActiveJob = false,
    overlay = false,
    onOpenScore,
    onGenerateSkeleton,
    generatingSkeleton,
    onNotice,
    onClose,
  } = props;
  const rootRef = useRef<HTMLElement | null>(null);
  const [forceGroup, setForceGroup] = useState<{ group: SettingGroup; seq: number } | null>(null);
  const handledRequestRef = useRef<InspectorProps['request']>(null);
  const onTabChangeRef = useRef(onTabChange);
  onTabChangeRef.current = onTabChange;
  const onRequestHandledRef = useRef(onRequestHandled);
  onRequestHandledRef.current = onRequestHandled;

  useEffect(() => {
    if (!request) return;
    const { field } = request;
    if (isSetting(field) || field === 'changed') {
      onTabChangeRef.current('output');
      const setting = SETTINGS.find(s => s.key === field);
      if (setting && field !== 'format') {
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
        onRequestHandledRef.current?.();
      };
      // Second rAF ensures nested QuietDisclosure effect commits before focus lookup.
      window.requestAnimationFrame(focusTarget);
    });
    return () => {
      cancelled = true;
      window.cancelAnimationFrame(raf1);
    };
  }, [request, activeTab, forceGroup]);

  const stage = selection.type === 'stage' ? composition.stages.find(s => s.id === selection.id) : undefined;
  const found = selection.type === 'block' ? findBlock(composition, selection.uid) : null;
  const lane: LaneId = stage ? { stageId: stage.id } : found?.lane || 'global';
  const where = laneName(composition, lane, locale, t);
  const title = found ? blockLabel(found.block, locale) : where;
  const mode = creationModeOf(composition);
  const isInstrumental = mode === 'instrumental';
  const hissyReady = Boolean(engineCapabilities?.hissyfilter_ready);
  const formatChanged = changed.includes('format');
  const edit = (patch: Partial<ModularComposition>) => setComposition(prev => ({ ...prev, ...patch }));

  const tabs: Array<{ id: DrawerTab; label: string }> = [
    { id: 'properties', label: t('drawer.tab.properties') },
    { id: 'output', label: t('drawer.tab.output') },
    { id: 'takes', label: t('drawer.tab.takes') },
  ];

  return (
    <aside
      ref={rootRef}
      data-testid="inspector"
      aria-label={t('pro.inspector')}
      className={cn(
        'flex w-[320px] shrink-0 flex-col border-l border-border bg-card xl:w-[352px]',
        overlay && 'absolute inset-y-0 right-0 z-30 shadow-xl',
      )}
    >
      {/* Top 3-tab strip + close button */}
      <div className="flex shrink-0 items-center gap-1.5 border-b border-border px-2.5 py-2">
        <div role="tablist" aria-label={t('pro.inspector')} className="grid min-w-0 flex-1 grid-cols-3 gap-0.5 rounded-lg bg-muted p-0.5">
          {tabs.map(tab => {
            const active = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                role="tab"
                aria-selected={active}
                data-testid={`drawer-tab-${tab.id}`}
                onClick={() => onTabChange(tab.id)}
                className={cn(
                  'inline-flex min-w-0 items-center justify-center gap-1 rounded-md px-1.5 py-1 text-[11px] transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
                  active
                    ? 'bg-background font-semibold text-foreground shadow-2xs'
                    : 'text-muted-foreground hover:text-foreground',
                )}
              >
                <span className="truncate">{tab.label}</span>
                {tab.id === 'output' && changed.length > 0 && (
                  <ModifiedStar
                    testId="drawer-output-changed-badge"
                    title={t('statusBar.modifiedSummary', { count: changed.length })}
                    className="shrink-0"
                  />
                )}
                {tab.id === 'takes' && (
                  <>
                    {hasActiveJob && (
                      <span
                        aria-hidden="true"
                        className="h-1.5 w-1.5 shrink-0 animate-pulse rounded-full bg-action"
                      />
                    )}
                    {takesCount > 0 && (
                      <span className="shrink-0 font-mono text-[10px] text-muted-foreground">{takesCount}</span>
                    )}
                  </>
                )}
              </button>
            );
          })}
        </div>
        <button
          type="button"
          data-testid="btn-close-inspector"
          aria-label={t('notice.close')}
          onClick={onClose}
          className="shrink-0 rounded-md p-1.5 text-muted-foreground hover:bg-accent hover:text-foreground cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        >
          <X className="h-3.5 w-3.5" />
        </button>
      </div>

      {/* Tab body */}
      {activeTab === 'properties' && (
        <div className="min-h-0 flex-1 space-y-4 overflow-y-auto p-4" key={JSON.stringify(selection)}>
          <div className="border-b border-border/70 pb-2.5">
            <h2 className="truncate text-sm font-semibold" data-testid="inspector-title">
              {title}
            </h2>
            <p className="text-[11px] text-muted-foreground" data-testid="inspector-scope">
              {lane === 'global'
                ? t('pro.affectsSong')
                : isInstrumental
                  ? t('pro.affectsHint', { name: where })
                  : t('pro.affectsOnly', { name: where })}
            </p>
          </div>
          {found ? (
            <BlockFields {...props} uid={found.block.uid} />
          ) : stage ? (
            <StageFields {...props} stage={stage} />
          ) : (
            <div className="space-y-3 rounded-lg border border-border bg-muted/25 p-3.5">
              <p className="text-xs leading-relaxed text-muted-foreground">{t('drawer.songPropertiesHint')}</p>
              <Button
                variant="outline"
                size="xs"
                data-testid="btn-open-output-from-props"
                onClick={() => onTabChange('output')}
              >
                <SlidersHorizontal className="h-3 w-3" />
                <span>{t('drawer.openOutputFromProps')}</span>
              </Button>
            </div>
          )}
        </div>
      )}

      {activeTab === 'output' && (
        <div className="min-h-0 flex-1 space-y-4 overflow-y-auto p-4" data-testid="drawer-panel-output">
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

          {mode !== 'sfx' && (
            <QualityTierControl
              composition={composition}
              setComposition={setComposition}
              t={t}
              modified={changed.includes('sampler') || changed.includes('steps')}
              onReset={() => setComposition(prev => resetSettings(prev, baseline, ['sampler', 'steps']))}
            />
          )}

          <div data-field="format">
            <Field
              label={t('setting.format')}
              labelSuffix={
                formatChanged ? (
                  <ModifiedStar
                    testId="modified-mark-format"
                    title={t('composer.modifiedTip', { default: settingValueLabel(baseline, 'format', t, hissyReady) })}
                    className="shrink-0"
                  />
                ) : undefined
              }
              actions={
                formatChanged ? (
                  <button
                    type="button"
                    data-testid="reset-format"
                    title={`${t('setting.reset')}: ${settingValueLabel(baseline, 'format', t, hissyReady)}`}
                    aria-label={`${t('setting.reset')}: ${t('setting.format')}`}
                    onClick={() => setComposition(prev => resetSettings(prev, baseline, ['format']))}
                    className="rounded p-0.5 text-muted-foreground transition-colors hover:bg-accent hover:text-foreground cursor-pointer"
                  >
                    <RotateCcw className="h-3 w-3" />
                  </button>
                ) : undefined
              }
              htmlFor="output-format"
              hint={t('hint.format')}
              hintLabel={t('info.helpLabel')}
              hintTestId="info-setting-format"
            >
              <FormatSelect id="output-format" composition={composition} setComposition={setComposition} t={t} />
            </Field>
          </div>

          <AdvancedSettings
            composition={composition}
            setComposition={setComposition}
            engineCapabilities={engineCapabilities}
            compiled={compiled}
            locale={locale}
            t={t}
            baseline={baseline}
            changed={changed}
            hide={OUTPUT_HIDE}
            hideQualityTier={true}
            groupedDisclosures={true}
            forceGroup={forceGroup}
            onOpenScore={onOpenScore}
            onGenerateSkeleton={onGenerateSkeleton}
            generatingSkeleton={generatingSkeleton}
            onNotice={onNotice}
          />
        </div>
      )}

      {activeTab === 'takes' && (
        <div className="min-h-0 flex-1 overflow-y-auto p-3" data-testid="drawer-panel-takes">
          {takes}
        </div>
      )}
    </aside>
  );
}

function BlockFields({ composition, setComposition, catalog, locale, t, onSelect, onNotice, uid }: InspectorProps & { uid: string }) {
  const { block, lane } = findBlock(composition, uid)!;
  const [copiedPrompt, setCopiedPrompt] = useState(false);
  const copyTimerRef = useRef<number | null>(null);
  useEffect(() => {
    setCopiedPrompt(false);
    return () => {
      if (copyTimerRef.current !== null) window.clearTimeout(copyTimerRef.current);
    };
  }, [uid]);
  const promptText = blockPromptText(block, catalog);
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
        <div className="flex items-start justify-between gap-2 rounded-md border border-border/70 bg-muted/30 px-2 py-1.5">
          <p className="min-w-0 flex-1 select-text break-words font-mono text-xs">{promptText || block.value}</p>
          {promptText && (
            <Button
              type="button"
              variant="ghost"
              size="xs"
              data-testid="btn-copy-block-prompt"
              aria-label={t('library.copyPrompt')}
              title={t('library.copyPrompt')}
              onClick={() => {
                void copyTextToClipboard(promptText).then(ok => {
                  if (!ok) return;
                  setCopiedPrompt(true);
                  if (copyTimerRef.current !== null) window.clearTimeout(copyTimerRef.current);
                  copyTimerRef.current = window.setTimeout(() => setCopiedPrompt(false), 1500);
                  onNotice(t('templates.copiedBlockPrompt'));
                });
              }}
              className="h-6 shrink-0 px-1.5 text-[11px] text-muted-foreground hover:text-foreground"
            >
              {copiedPrompt ? <Check className="h-3 w-3 text-emerald-500" /> : <Copy className="h-3 w-3" />}
              <span>{t(copiedPrompt ? 'library.copied' : 'library.copyPrompt')}</span>
            </Button>
          )}
        </div>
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

/** Tempo, key and meter. */
export function SongBasics({
  composition,
  setComposition,
  locale,
  t,
  baseline,
}: Pick<InspectorProps, 'composition' | 'setComposition' | 'locale' | 't'> & {
  baseline?: ModularComposition;
}): React.ReactElement {
  const edit = (patch: Partial<ModularComposition>) => setComposition(prev => ({ ...prev, ...patch }));
  const bpmModified = Boolean(baseline && composition.bpm !== baseline.bpm);
  const keyModified = Boolean(baseline && composition.keyscale !== baseline.keyscale);
  const meterModified = Boolean(baseline && composition.timesignature !== baseline.timesignature);
  return (
    <>
      <div className="grid grid-cols-2 gap-3">
        <Field
          label={t('recipe.bpm')}
          labelSuffix={
            bpmModified && baseline ? (
              <ModifiedStar
                testId="modified-mark-bpm"
                title={t('composer.modifiedTip', { default: baseline.bpm ? String(baseline.bpm) : t('recipe.auto') })}
                className="shrink-0"
              />
            ) : undefined
          }
          htmlFor="song-bpm"
        >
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
        <Field
          label={t('recipe.key')}
          labelSuffix={
            keyModified && baseline ? (
              <ModifiedStar
                testId="modified-mark-keyscale"
                title={t('composer.modifiedTip', { default: keyLabel(baseline.keyscale, locale, t) })}
                className="shrink-0"
              />
            ) : undefined
          }
          htmlFor="song-key"
        >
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
        <span className="inline-flex items-center text-xs font-medium">
          <span>{t('recipe.meter')}</span>
          {meterModified && baseline && (
            <ModifiedStar
              testId="modified-mark-timesignature"
              title={t('composer.modifiedTip', {
                default: baseline.timesignature === 6 ? '6/8' : `${baseline.timesignature}/4`,
              })}
              className="shrink-0"
            />
          )}
        </span>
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
  modified = false,
  onReset,
}: Pick<InspectorProps, 'composition' | 'setComposition' | 't'> & {
  modified?: boolean;
  onReset?: () => void;
}): React.ReactElement {
  const activeTier = qualityTierOf(composition.sampler, composition.steps);
  const tiers: Array<{ id: keyof typeof QUALITY_TIERS; spec: string }> = [
    { id: 'fast', spec: 'ab3 · 15' },
    { id: 'default', spec: 'midpoint · 16' },
    { id: 'high', spec: 'euler50 · 50' },
  ];
  return (
    <div data-testid="quality-tier-selector" className="space-y-1.5">
      <div className="flex items-center justify-between gap-2 text-xs">
        <span className="inline-flex min-w-0 items-center font-medium">
          <span className="truncate">{t('setting.qualityTier')}</span>
          {modified && (
            <ModifiedStar
              testId="modified-mark-qualityTier"
              title={t('composer.modifiedShort')}
              className="shrink-0"
            />
          )}
        </span>
        <span className="inline-flex items-center gap-1.5">
          {activeTier === 'custom' && (
            <span
              data-testid="quality-tier-custom"
              className="rounded border border-border bg-muted px-1.5 py-0.5 text-[11px] font-medium text-foreground"
            >
              {t('quality.custom')}
            </span>
          )}
          {modified && onReset && (
            <button
              type="button"
              data-testid="reset-qualityTier"
              title={t('setting.reset')}
              aria-label={`${t('setting.reset')}: ${t('setting.qualityTier')}`}
              onClick={onReset}
              className="rounded p-0.5 text-muted-foreground transition-colors hover:bg-accent hover:text-foreground cursor-pointer"
            >
              <RotateCcw className="h-3 w-3" />
            </button>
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
  id,
  composition,
  setComposition,
  t,
}: Pick<InspectorProps, 'composition' | 'setComposition' | 't'> & { id?: string }): React.ReactElement {
  return (
    <select
      id={id}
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
        <div data-field="changed" className="flex items-center justify-end">
          <Button
            variant="ghost"
            size="xs"
            data-testid="btn-reset-advanced"
            onClick={() => reset(changed)}
            className="h-6 px-2 text-[11px] text-muted-foreground hover:text-foreground"
          >
            <RotateCcw className="h-3 w-3" />
            <span>{t('pro.resetAll')}</span>
          </Button>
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
        const groupHasChanged = shown.some(r => changed.includes(r.key));
        const body = (
          <>
            {group === 'render' && !hideQualityTier && creationModeOf(composition) !== 'sfx' && (
              <QualityTierControl
                composition={composition}
                setComposition={setComposition}
                t={t}
                modified={changed.includes('sampler') || changed.includes('steps')}
                onReset={() => reset(['sampler', 'steps'])}
              />
            )}
            {shown.map(({ key, reason }) => {
              const isSfxHissy = key === 'hissyfilter' && creationModeOf(composition) === 'sfx';
              const isHissyMuted = isSfxHissy || (key === 'hissyfilter' && !hissyReady);
              const isChanged = changed.includes(key);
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
                      {isChanged && (
                        <ModifiedStar
                          testId={`modified-mark-${key}`}
                          title={t('composer.modifiedTip', { default: settingValueLabel(baseline, key, t, hissyReady) })}
                          className="shrink-0"
                        />
                      )}
                    </span>
                    <span className="inline-flex shrink-0 items-center gap-1.5">
                      {(key in RANGES || key === 'hissyfilter') && !reason && (
                        <span className="font-mono">{settingValueLabel(composition, key, t, hissyReady)}</span>
                      )}
                      {isChanged && (
                        <button
                          type="button"
                          data-testid={`reset-${key}`}
                          title={`${t('setting.reset')}: ${settingValueLabel(baseline, key, t, hissyReady)}`}
                          aria-label={`${t('setting.reset')}: ${t(`setting.${key}`)}`}
                          onClick={() => reset([key])}
                          className="rounded p-0.5 text-muted-foreground transition-colors hover:bg-accent hover:text-foreground cursor-pointer"
                        >
                          <RotateCcw className="h-3 w-3" />
                        </button>
                      )}
                      <InfoPopover label={t('info.helpLabel')} testId={`info-setting-${key}`} align="right">
                        {key === 'abc' ? t('help.abcDefault') : t(`hint.${key}`)}
                      </InfoPopover>
                    </span>
                  </div>
                  {control(key, Boolean(reason))}
                  {liveNotice && <p className={HINT}>{t(liveNotice)}</p>}
                  {reason === 'effect.temperatureFixed' && (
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
              <h3 className="border-b border-border/70 pb-1 text-[11px] font-semibold text-muted-foreground">
                {t(`pro.group.${group}`)}
                {groupHasChanged && (
                  <ModifiedStar testId={`modified-group-${group}`} title={t('composer.modifiedShort')} />
                )}
              </h3>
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
              title={
                <>
                  {t(`pro.group.${group}`)}
                  {groupHasChanged && (
                    <ModifiedStar testId={`modified-group-${group}`} title={t('composer.modifiedShort')} />
                  )}
                </>
              }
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
