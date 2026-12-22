import React from 'react';
import { Loader2, SlidersHorizontal, Sparkles, TriangleAlert } from 'lucide-react';
import { Button, cn } from '../components/ui';
import type { Locale, ModularComposition } from '../types';
import { creationModeOf } from './compositionOps';
import type { InspectorField } from './Inspector';
import type { Translate } from './musicianModel';
import { durationLabel, keyLabel } from './recipeInfo';

export interface GenerateBarProps {
  composition: ModularComposition;
  onTakeCount: (count: 1 | 2 | 4) => void;
  locale: Locale;
  t: Translate;
  changed: number;
  warnings: number;
  busy: boolean;
  canGenerate: boolean;
  /** Show the input behind a readout. */
  onFocusField: (field: InspectorField) => void;
  onGenerate: () => void;
}

export function GenerateBar({
  composition,
  onTakeCount,
  locale,
  t,
  changed,
  warnings,
  busy,
  canGenerate,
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
    <div data-testid="generate-bar" className="flex shrink-0 items-center justify-between gap-3 border-t border-border bg-card px-4 py-2">
      <div className="flex min-w-0 items-center gap-1">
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
            className="text-amber-700 dark:text-amber-300"
            onClick={() => onFocusField('warnings')}
          >
            <TriangleAlert className="h-3 w-3" />
            <span>{t('pro.warnings', { count: warnings })}</span>
          </Button>
        )}
      </div>

      <div className="flex shrink-0 items-center gap-2">
        <div role="group" aria-label={t('setting.takeCount')} title={t('setting.takeCount')} className="flex rounded-lg border border-border p-0.5">
          {([1, 2, 4] as const).map(n => (
            <button
              key={n}
              type="button"
              data-testid={`studio-takes-${n}`}
              aria-pressed={composition.takeCount === n}
              onClick={() => onTakeCount(n)}
              className={cn(
                'rounded-md px-2 py-1 font-mono text-xs cursor-pointer',
                composition.takeCount === n ? 'bg-secondary font-semibold' : 'text-muted-foreground hover:text-foreground',
              )}
            >
              ×{n}
            </button>
          ))}
        </div>
        <Button data-testid="btn-generate" disabled={!canGenerate} onClick={onGenerate} className="min-w-32 font-semibold">
          {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4" />}
          <span>{busy ? t('simple.generating') : t(sfx ? 'quick.generateSfx' : 'quick.generate', { count: composition.takeCount })}</span>
        </Button>
      </div>
    </div>
  );
}
