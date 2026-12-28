import React from 'react';
import { FileMusic, ListMusic, ListPlus, Loader2, SlidersHorizontal, Sparkles, TriangleAlert, X } from 'lucide-react';
import { Button, cn } from '../components/ui';
import type { ModularComposition } from '../types';
import { creationModeOf } from './compositionOps';
import type { DrawerTab } from './Inspector';
import type { Translate } from './musicianModel';
import { qualityTierOf } from './settingsMeta';
import { TakeControls } from './TakeControls';
import type { SetComposition } from './useCompositionHistory';

export interface GenerateBarProps {
  composition: ModularComposition;
  setComposition: SetComposition;
  t: Translate;
  changed: number;
  warnings: number;
  takesCount: number;
  submitting: boolean;
  /** Something is being made: another request waits its turn. */
  queueing: boolean;
  /** Why nothing can be made now; a click on the button leads to what is missing. */
  blocked: string | null;
  activeDrawerTab?: DrawerTab | null;
  onOpenOutput: () => void;
  onOpenChanged: () => void;
  onOpenTakes: () => void;
  onOpenScore?: () => void;
  onDropScore?: () => void;
  onShowWarnings: () => void;
  onGenerate: () => void;
}

export function GenerateBar({
  composition,
  setComposition,
  t,
  changed,
  warnings,
  takesCount,
  submitting,
  queueing,
  blocked,
  activeDrawerTab = null,
  onOpenOutput,
  onOpenChanged,
  onOpenTakes,
  onOpenScore,
  onDropScore,
  onShowWarnings,
  onGenerate,
}: GenerateBarProps): React.ReactElement {
  const mode = creationModeOf(composition);
  const sfx = mode === 'sfx';
  const qualityTier = qualityTierOf(composition.sampler, composition.steps);
  const formatUpper = composition.format.toUpperCase();
  const outputLabel = sfx
    ? formatUpper
    : t('drawer.outputSummary', { quality: t(`quality.${qualityTier}`), format: formatUpper });
  const hasScore = Boolean(composition.score.trim());
  const abcOff = !sfx && !composition.abc && !hasScore;

  return (
    <div
      data-testid="generate-bar"
      className="flex shrink-0 flex-wrap items-center justify-between gap-x-3 gap-y-2 border-t border-border bg-card px-4 py-2"
    >
      <div className="flex min-w-0 flex-wrap items-center gap-1.5">
        <button
          type="button"
          data-testid="btn-open-output-drawer"
          aria-pressed={activeDrawerTab === 'output'}
          onClick={onOpenOutput}
          className={cn(
            'inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 text-xs font-medium transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
            activeDrawerTab === 'output'
              ? 'border-selected-border bg-selected text-selected-foreground'
              : 'border-border bg-background text-foreground hover:bg-accent',
          )}
        >
          <SlidersHorizontal
            className={cn(
              'h-3.5 w-3.5 shrink-0',
              activeDrawerTab === 'output' ? 'text-selected-foreground' : 'text-muted-foreground',
            )}
          />
          <span className="font-mono text-[11px]">{outputLabel}</span>
          {abcOff && (
            <span className="rounded bg-muted px-1 py-0.5 text-[10px] font-normal text-muted-foreground">
              {t('drawer.abcOffTag')}
            </span>
          )}
        </button>

        {changed > 0 && (
          <Button variant="ghost" size="xs" data-testid="btn-changed-settings" onClick={onOpenChanged}>
            <span className="h-1.5 w-1.5 rounded-full bg-warning" aria-hidden="true" />
            <span>{t('pro.changed', { count: changed })}</span>
          </Button>
        )}

        <button
          type="button"
          data-testid="btn-open-takes-drawer"
          aria-pressed={activeDrawerTab === 'takes'}
          onClick={onOpenTakes}
          className={cn(
            'inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 text-xs font-medium transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
            activeDrawerTab === 'takes'
              ? 'border-selected-border bg-selected text-selected-foreground'
              : 'border-border bg-background text-foreground hover:bg-accent',
          )}
        >
          <ListMusic
            className={cn(
              'h-3.5 w-3.5 shrink-0',
              activeDrawerTab === 'takes' ? 'text-selected-foreground' : 'text-muted-foreground',
            )}
          />
          <span>{t('drawer.tab.takes')}</span>
          {queueing && (
            <span
              aria-hidden="true"
              className="h-1.5 w-1.5 shrink-0 animate-pulse rounded-full bg-action"
            />
          )}
          {takesCount > 0 && (
            <span className="rounded bg-muted px-1 py-0.5 font-mono text-[10px] text-muted-foreground">
              {takesCount}
            </span>
          )}
        </button>

        {warnings > 0 && (
          <Button
            variant="ghost"
            size="xs"
            data-testid="btn-show-warnings"
            className="text-warning-foreground"
            onClick={onShowWarnings}
          >
            <TriangleAlert className="h-3 w-3" />
            <span>{t('pro.warnings', { count: warnings })}</span>
          </Button>
        )}
      </div>

      <div className="ml-auto flex flex-wrap items-center justify-end gap-2">
        {!sfx && hasScore && (
          <span
            data-testid="using-score"
            className="inline-flex items-center gap-1 rounded-md border border-selected-border bg-selected px-2 py-1 text-xs text-selected-foreground"
          >
            <button
              type="button"
              onClick={onOpenScore}
              className="inline-flex items-center gap-1 hover:underline cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring rounded-xs"
            >
              <FileMusic className="h-3 w-3 shrink-0" />
              <span>{t('quick.usingScore')}</span>
            </button>
            {onDropScore && (
              <button
                type="button"
                data-testid="btn-drop-score"
                aria-label={t('quick.dropScore')}
                title={t('quick.dropScore')}
                onClick={onDropScore}
                className="rounded p-0.5 text-selected-foreground/80 hover:bg-background/30 hover:text-selected-foreground cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              >
                <X className="h-3 w-3" />
              </button>
            )}
          </span>
        )}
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
