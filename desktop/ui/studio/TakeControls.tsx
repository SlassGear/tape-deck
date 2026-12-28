import React from 'react';
import { InfoPopover } from '../components/ui';
import type { ModularComposition } from '../types';
import { creationModeOf } from './compositionOps';
import type { Translate } from './musicianModel';
import type { SetComposition } from './useCompositionHistory';

const OPTION =
  'rounded-md px-2 py-1 text-xs whitespace-nowrap text-muted-foreground hover:text-foreground aria-pressed:bg-selected aria-pressed:font-semibold aria-pressed:text-selected-foreground cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring';

/** How many songs one click makes, and how they differ: always next to the generate button with plain-language help. */
export function TakeControls({
  composition,
  setComposition,
  t,
}: {
  composition: ModularComposition;
  setComposition: SetComposition;
  t: Translate;
}): React.ReactElement {
  const { takeCount, takeStrategy } = composition;
  return (
    <div className="flex flex-wrap items-center gap-2">
      <div role="group" aria-label={t('setting.takeCount')} title={t('setting.takeCount')} className="flex rounded-lg border border-border p-0.5">
        {([1, 2, 4] as const).map(n => (
          <button
            key={n}
            type="button"
            data-testid={`studio-takes-${n}`}
            aria-pressed={takeCount === n}
            onClick={() => setComposition(prev => ({ ...prev, takeCount: n }))}
            className={`${OPTION} font-mono`}
          >
            ×{n}
          </button>
        ))}
      </div>
      {takeCount > 1 && creationModeOf(composition) !== 'sfx' && (
        <div role="group" aria-label={t('setting.takeStrategy')} className="flex rounded-lg border border-border p-0.5">
          {(['twin-seeds', 'safe-vs-creative'] as const).map(value => (
            <button
              key={value}
              type="button"
              data-testid={`takes-strategy-${value}`}
              aria-pressed={takeStrategy === value}
              title={t(value === 'twin-seeds' ? 'takes.strategyHint.twin' : 'takes.strategyHint.safe')}
              onClick={() => setComposition(prev => ({ ...prev, takeStrategy: value }))}
              className={OPTION}
            >
              {t(value === 'twin-seeds' ? 'setting.takeStrategy.twin' : 'setting.takeStrategy.safe')}
            </button>
          ))}
        </div>
      )}
      <InfoPopover
        label={t('help.takeControlsTitle')}
        align="center"
        testId="info-take-controls"
      >
        <p className="font-medium text-popover-foreground">{t('help.takeControlsTitle')}</p>
        <p className="mt-1 text-popover-foreground">{t('help.takeControlsBody')}</p>
      </InfoPopover>
    </div>
  );
}
