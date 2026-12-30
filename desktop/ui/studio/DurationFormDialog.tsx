import React, { useEffect, useRef } from 'react';
import { Clock, Info, LayoutList, TriangleAlert, X } from 'lucide-react';
import { Button } from '../components/ui';
import { pickLocalized } from '../i18n';
import { planStageMigration } from '../modularUtils';
import type { Locale, ModularComposition, StructureBlueprint } from '../types';
import { sectionLabel, type Translate } from './musicianModel';
import type { DurationFormSuggestion } from './recipeInfo';

export type FormChangeRequest =
  | { reason: 'duration'; suggestion: DurationFormSuggestion }
  | { reason: 'blueprint'; blueprint: StructureBlueprint; targetDuration: number | null };

export interface DurationFormDialogProps {
  request?: FormChangeRequest | null;
  /** Backward-compatible shorthand for duration-triggered suggestions. */
  suggestion?: DurationFormSuggestion | null;
  composition: ModularComposition;
  locale: Locale;
  t: Translate;
  onApplyBlueprint: (blueprint: StructureBlueprint, targetDuration: number | null) => void;
  onKeepCurrent: (targetDuration: number | null, reason: 'duration' | 'blueprint') => void;
}

export function DurationFormDialog(props: DurationFormDialogProps): React.ReactElement | null {
  const activeRequest: FormChangeRequest | null =
    props.request ?? (props.suggestion ? { reason: 'duration', suggestion: props.suggestion } : null);
  if (!activeRequest) return null;
  return (
    <DurationFormDialogContent
      activeRequest={activeRequest}
      composition={props.composition}
      locale={props.locale}
      t={props.t}
      onApplyBlueprint={props.onApplyBlueprint}
      onKeepCurrent={props.onKeepCurrent}
    />
  );
}

function DurationFormDialogContent({
  activeRequest,
  composition,
  locale,
  t,
  onApplyBlueprint,
  onKeepCurrent,
}: {
  activeRequest: FormChangeRequest;
  composition: ModularComposition;
  locale: Locale;
  t: Translate;
  onApplyBlueprint: (blueprint: StructureBlueprint, targetDuration: number | null) => void;
  onKeepCurrent: (targetDuration: number | null, reason: 'duration' | 'blueprint') => void;
}): React.ReactElement {
  const blueprint =
    activeRequest.reason === 'duration' ? activeRequest.suggestion.blueprint : activeRequest.blueprint;
  const targetDuration =
    activeRequest.reason === 'duration'
      ? activeRequest.suggestion.targetDuration
      : activeRequest.targetDuration;

  const dialogRef = useRef<HTMLDivElement | null>(null);
  const applyBtnRef = useRef<HTMLButtonElement | null>(null);
  const previousFocusRef = useRef<HTMLElement | null>(null);
  const onKeepRef = useRef(onKeepCurrent);
  onKeepRef.current = onKeepCurrent;
  const targetDurationRef = useRef(targetDuration);
  targetDurationRef.current = targetDuration;
  const reasonRef = useRef(activeRequest.reason);
  reasonRef.current = activeRequest.reason;

  useEffect(() => {
    previousFocusRef.current = document.activeElement as HTMLElement | null;
    const raf = window.requestAnimationFrame(() => applyBtnRef.current?.focus());

    function onKeyDown(e: KeyboardEvent) {
      if (e.key === 'Escape') {
        e.preventDefault();
        e.stopPropagation();
        onKeepRef.current(targetDurationRef.current, reasonRef.current);
        return;
      }
      if (e.key === 'Tab' && dialogRef.current) {
        const focusables = [
          ...dialogRef.current.querySelectorAll<HTMLElement>(
            'a[href], button:not(:disabled), input:not(:disabled), select:not(:disabled), textarea:not(:disabled), [tabindex]:not([tabindex="-1"])',
          ),
        ].filter(el => el.offsetParent !== null);
        if (focusables.length === 0) return;
        const first = focusables[0];
        const last = focusables[focusables.length - 1];
        if (!dialogRef.current.contains(document.activeElement)) {
          e.preventDefault();
          (e.shiftKey ? last : first).focus();
        } else if (e.shiftKey && document.activeElement === first) {
          e.preventDefault();
          last.focus();
        } else if (!e.shiftKey && document.activeElement === last) {
          e.preventDefault();
          first.focus();
        }
      }
    }

    window.addEventListener('keydown', onKeyDown, true);
    return () => {
      window.cancelAnimationFrame(raf);
      window.removeEventListener('keydown', onKeyDown, true);
      const prev = previousFocusRef.current;
      if (prev?.isConnected) prev.focus();
    };
  }, []);

  const migration = planStageMigration(composition.stages, blueprint.stages);
  const currentStages = composition.stages;
  const currentFlow = currentStages.map(s => sectionLabel(s.tag, locale)).join(' → ');
  const suggestedFlow = blueprint.stages.map(s => sectionLabel(s.tag, locale)).join(' → ');
  const blueprintName = pickLocalized(blueprint.name, locale);
  const hasLyrics =
    activeRequest.reason === 'duration'
      ? activeRequest.suggestion.hasLyrics
      : currentStages.some(s => s.lyrics.trim().length > 0);
  const showLyricsNote = hasLyrics || migration.hasLyricsLoss;
  const titleId = 'duration-form-dialog-title';
  const stageListSeparator = locale === 'zh-CN' ? '、' : ', ';

  const handleKeep = () => onKeepCurrent(targetDuration, activeRequest.reason);

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/55 p-4 backdrop-blur-xs"
      data-testid="duration-form-dialog-backdrop"
      onClick={handleKeep}
    >
      <div
        ref={dialogRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        data-testid="duration-form-dialog"
        onClick={e => e.stopPropagation()}
        className="w-full max-w-lg space-y-4 rounded-xl border border-border bg-card p-5 text-foreground shadow-2xl"
      >
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <span className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-border bg-muted/60 text-foreground">
              <LayoutList className="h-4 w-4" aria-hidden="true" />
            </span>
            <div className="min-w-0">
              <h3 id={titleId} className="text-sm font-semibold leading-snug">
                {activeRequest.reason === 'duration'
                  ? t('durationDialog.title', { sec: activeRequest.suggestion.targetDuration })
                  : t('migration.blueprintTitle', {
                      from: migration.fromCount,
                      to: migration.toCount,
                    })}
              </h3>
            </div>
          </div>
          <button
            type="button"
            aria-label={t('notice.close')}
            onClick={handleKeep}
            className="shrink-0 rounded-md p-1 text-muted-foreground transition-colors hover:bg-accent hover:text-foreground cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <p className="text-xs leading-relaxed text-muted-foreground">
          {activeRequest.reason === 'duration'
            ? t(
                activeRequest.suggestion.status === 'too_short'
                  ? 'durationDialog.tooShortDesc'
                  : 'durationDialog.tooLongDesc',
                {
                  sections: activeRequest.suggestion.currentSections,
                  min: activeRequest.suggestion.currentMin,
                  max: activeRequest.suggestion.currentMax,
                  sec: activeRequest.suggestion.targetDuration,
                },
              )
            : t('migration.blueprintDesc', {
                name: blueprintName,
                min: blueprint.min_duration,
                max: blueprint.max_duration,
              })}
        </p>

        <div className="space-y-2.5">
          <div className="space-y-1 rounded-lg border border-border bg-muted/25 p-3">
            <div className="flex items-center justify-between gap-2 text-[11px]">
              <span className="font-medium text-muted-foreground">{t('durationDialog.currentLabel')}</span>
              <span className="inline-flex items-center gap-1 font-mono text-muted-foreground">
                <Clock className="h-3 w-3" aria-hidden="true" />
                <span>
                  {activeRequest.reason === 'duration'
                    ? t('durationDialog.rangeMeta', {
                        sections: activeRequest.suggestion.currentSections,
                        min: activeRequest.suggestion.currentMin,
                        max: activeRequest.suggestion.currentMax,
                      })
                    : t('recipe.sections', { count: migration.fromCount })}
                </span>
              </span>
            </div>
            <p className="text-xs leading-relaxed text-foreground/90">{currentFlow || '—'}</p>
          </div>

          <div className="space-y-1 rounded-lg border border-selected-border bg-selected/40 p-3">
            <div className="flex items-center justify-between gap-2 text-[11px]">
              <span className="inline-flex min-w-0 items-center gap-1.5 font-semibold text-foreground">
                <span className="shrink-0">{t('durationDialog.suggestedLabel')}</span>
                {blueprintName && <span className="truncate font-normal text-muted-foreground">· {blueprintName}</span>}
              </span>
              <span className="inline-flex shrink-0 items-center gap-1 font-mono text-foreground/80">
                <Clock className="h-3 w-3" aria-hidden="true" />
                <span>
                  {t('durationDialog.rangeMeta', {
                    sections: blueprint.stages.length,
                    min: blueprint.min_duration,
                    max: blueprint.max_duration,
                  })}
                </span>
              </span>
            </div>
            <p className="text-xs font-medium leading-relaxed text-foreground">{suggestedFlow || '—'}</p>
          </div>
        </div>

        {(migration.droppedBlockCount > 0 ||
          migration.migratedBlockCount > 0 ||
          migration.fromCount > migration.toCount) && (
          <div data-testid="form-migration-notice" className="space-y-1.5">
            {migration.droppedBlockCount > 0 && (
              <div
                data-testid="form-migration-loss-warning"
                className="flex items-start gap-2 rounded-lg border border-destructive/45 bg-destructive/10 px-3 py-2 text-xs leading-relaxed text-destructive"
              >
                <TriangleAlert className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                <span>
                  {t('migration.lossWarning', {
                    from: migration.fromCount,
                    to: migration.toCount,
                    stages: migration.droppedStageNames
                      .map(tag => sectionLabel(tag, locale))
                      .join(stageListSeparator),
                    count: migration.droppedBlockCount,
                  })}
                </span>
              </div>
            )}
            {migration.migratedBlockCount > 0 && (
              <div
                data-testid="form-migration-auto-info"
                className="flex items-start gap-2 rounded-lg border border-selected-border/60 bg-selected/35 px-3 py-2 text-xs leading-relaxed text-foreground"
              >
                <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-selected-foreground" aria-hidden="true" />
                <span>{t('migration.autoMigrateInfo', { count: migration.migratedBlockCount })}</span>
              </div>
            )}
            {migration.droppedBlockCount === 0 &&
              migration.migratedBlockCount === 0 &&
              migration.fromCount > migration.toCount && (
                <div className="flex items-start gap-2 rounded-lg border border-border bg-muted/50 px-3 py-2 text-xs leading-relaxed text-muted-foreground">
                  <Info className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                  <span>
                    {t('migration.shrinkNotice', {
                      from: migration.fromCount,
                      to: migration.toCount,
                    })}
                  </span>
                </div>
              )}
          </div>
        )}

        {showLyricsNote && (
          <div
            data-testid="duration-dialog-lyrics-note"
            className="flex items-start gap-2 rounded-lg border border-warning/35 bg-warning/10 px-3 py-2 text-xs leading-relaxed text-warning-foreground"
          >
            <TriangleAlert className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            <span>{t('durationDialog.lyricsNote')}</span>
          </div>
        )}

        <div className="flex items-center justify-end gap-2 pt-1">
          <Button
            variant="outline"
            size="sm"
            data-testid="btn-duration-keep-form"
            onClick={handleKeep}
          >
            {activeRequest.reason === 'blueprint' ? t('migration.cancelKeep') : t('durationDialog.keep')}
          </Button>
          <Button
            ref={applyBtnRef}
            variant="action"
            size="sm"
            data-testid="btn-duration-apply-form"
            onClick={() => onApplyBlueprint(blueprint, targetDuration)}
          >
            {activeRequest.reason === 'blueprint' ? t('migration.confirmApply') : t('durationDialog.apply')}
          </Button>
        </div>
      </div>
    </div>
  );
}
