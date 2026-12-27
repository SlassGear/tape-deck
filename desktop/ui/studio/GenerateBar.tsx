import React from 'react';
import { ListPlus, Loader2, SlidersHorizontal, Sparkles, TriangleAlert } from 'lucide-react';
import { Button } from '../components/ui';
import type { Locale, ModularComposition } from '../types';
import { creationModeOf } from './compositionOps';
import type { InspectorField } from './Inspector';
import type { Translate } from './musicianModel';
import { durationLabel, keyLabel } from './recipeInfo';
import { TakeControls } from './TakeControls';
import type { SetComposition } from './useCompositionHistory';

export interface GenerateBarProps {
  composition: ModularComposition;
  setComposition: SetComposition;
  locale: Locale;
  t: Translate;
  changed: number;
  warnings: number;
  submitting: boolean;
  /** Something is being made: another request waits its turn. */
  queueing: boolean;
  /** Why nothing can be made now; a click on the button leads to what is missing. */
  blocked: string | null;
  /** Hide redundant BPM/Key/Meter/Duration LCD when right Inspector already displays Song settings. */
  showLcd?: boolean;
  /** Show the input behind a readout. */
  onFocusField: (field: InspectorField) => void;
  onGenerate: () => void;
}

export function GenerateBar({
  composition,
  setComposition,
  locale,
  t,
  changed,
  warnings,
  submitting,
  queueing,
  blocked,
  showLcd = true,
  onFocusField,
  onGenerate,
}: GenerateBarProps): React.ReactElement {
  const sfx = creationModeOf(composition) === 'sfx';
  const meter = composition.timesignature === 6 ? '6/8' : `${composition.timesignature}/4`;
  const readouts: Array<{ field: InspectorField; label: string; value: string }> = [
    ...(sfx
      ? []
      : ([
          { field: 'bpm', label: t('recipe.bpm'), value: composition.bpm ? `${composition.bpm} BPM` : t('recipe.auto') },
          { field: 'keyscale', label: t('recipe.key'), value: keyLabel(composition.keyscale, locale, t) },
          { field: 'timesignature', label: t('recipe.meter'), value: meter },
        ] as const)),
    { field: 'duration', label: t('recipe.duration'), value: durationLabel(composition.duration, t) },
  ];

  return (
    <div data-testid="generate-bar" className="flex shrink-0 flex-wrap items-center justify-between gap-x-3 gap-y-2 border-t border-border bg-card px-4 py-2">
      <div className="flex min-w-0 items-center gap-1">
        {showLcd && (
          <div className="daw-lcd flex items-center rounded-lg border border-zinc-800">
            {readouts.map(r => (
              <button
                key={r.field}
                type="button"
                data-testid={`lcd-${r.field}`}
                title={t('pro.readoutHint', { name: r.label })}
                aria-label={`${r.label}: ${r.value}`}
                onClick={() => onFocusField(r.field)}
                className="relative z-10 whitespace-nowrap px-2.5 py-1.5 font-mono text-xs text-zinc-100 hover:underline cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              >
                <span className="mr-1 hidden text-zinc-400 xl:inline">{r.label}</span>
                {r.value}
              </button>
            ))}
          </div>
        )}
        {changed > 0 && (
          <Button variant="ghost" size="xs" data-testid="btn-changed-settings" onClick={() => onFocusField('changed')}>
            <SlidersHorizontal className="h-3 w-3" />
            <span>{t('pro.changed', { count: changed })}</span>
          </Button>
        )}
        {warnings > 0 && (
          <Button
            variant="ghost"
            size="xs"
            data-testid="btn-show-warnings"
            className="text-warning-foreground"
            onClick={() => onFocusField('warnings')}
          >
            <TriangleAlert className="h-3 w-3" />
            <span>{t('pro.warnings', { count: warnings })}</span>
          </Button>
        )}
      </div>

      <div className="ml-auto flex flex-wrap items-center justify-end gap-2">
        <TakeControls composition={composition} setComposition={setComposition} t={t} />
        <GenerateButton
          testId="btn-generate"
          label={t(sfx ? 'quick.generateSfx' : 'quick.generate', { count: composition.takeCount })}
          submitting={submitting}
          queueing={queueing}
          blocked={blocked}
          onGenerate={onGenerate}
          t={t}
        />
      </div>
    </div>
  );
}

/** The one filled button of the page. It stays clickable when blocked, to say what is missing. */
export function GenerateButton({
  testId,
  label,
  submitting,
  queueing,
  blocked,
  onGenerate,
  t,
}: {
  testId: string;
  label: string;
  submitting: boolean;
  queueing: boolean;
  blocked: string | null;
  onGenerate: () => void;
  t: Translate;
}): React.ReactElement {
  return (
    <Button
      variant="action"
      data-testid={testId}
      disabled={submitting}
      aria-disabled={blocked ? true : undefined}
      title={blocked || undefined}
      onClick={onGenerate}
      className="min-w-32 font-semibold aria-disabled:opacity-50"
    >
      {submitting ? <Loader2 className="h-4 w-4 animate-spin" /> : queueing ? <ListPlus className="h-4 w-4" /> : <Sparkles className="h-4 w-4" />}
      <span>{queueing ? `${t('quick.enqueue')} · ${label}` : label}</span>
    </Button>
  );
}
