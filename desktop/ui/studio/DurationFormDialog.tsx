import React, { useEffect, useRef } from 'react';
import { AlertTriangle, Clock, LayoutList, X } from 'lucide-react';
import { Button } from '../components/ui';
import { pickLocalized } from '../i18n';
import type { Locale, ModularComposition, StructureBlueprint } from '../types';
import { sectionLabel, type Translate } from './musicianModel';
import type { DurationFormSuggestion } from './recipeInfo';

export interface DurationFormDialogProps {
  suggestion: DurationFormSuggestion | null;
  composition: ModularComposition;
  locale: Locale;
  t: Translate;
  onApplyBlueprint: (blueprint: StructureBlueprint, targetDuration: number) => void;
  onKeepCurrent: (targetDuration: number) => void;
}

export function DurationFormDialog(props: DurationFormDialogProps): React.ReactElement | null {
  if (!props.suggestion) return null;
  return <DurationFormDialogContent {...props} suggestion={props.suggestion} />;
}

function DurationFormDialogContent({
  suggestion,
  composition,
  locale,
  t,
  onApplyBlueprint,
  onKeepCurrent,
}: Omit<DurationFormDialogProps, 'suggestion'> & {
  suggestion: DurationFormSuggestion;
}): React.ReactElement {
  const dialogRef = useRef<HTMLDivElement | null>(null);
  const applyBtnRef = useRef<HTMLButtonElement | null>(null);
  const previousFocusRef = useRef<HTMLElement | null>(null);
  const onKeepRef = useRef(onKeepCurrent);
  onKeepRef.current = onKeepCurrent;
  const targetDurationRef = useRef(suggestion.targetDuration);
  targetDurationRef.current = suggestion.targetDuration;

  useEffect(() => {
    previousFocusRef.current = document.activeElement as HTMLElement | null;
    const raf = window.requestAnimationFrame(() => applyBtnRef.current?.focus());

    function onKeyDown(e: KeyboardEvent) {
      if (e.key === 'Escape') {
        e.preventDefault();
        e.stopPropagation();
        onKeepRef.current(targetDurationRef.current);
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

  const enabledStages = composition.stages.filter(s => s.enabled !== false);
  const currentStages = enabledStages.length > 0 ? enabledStages : composition.stages;
  const currentFlow = currentStages.map(s => sectionLabel(s.tag, locale)).join(' → ');
  const suggestedFlow = suggestion.blueprint.stages.map(s => sectionLabel(s.tag, locale)).join(' → ');
  const blueprintName = pickLocalized(suggestion.blueprint.name, locale);
  const titleId = 'duration-form-dialog-title';

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/55 p-4 backdrop-blur-xs"
      data-testid="duration-form-dialog-backdrop"
      onClick={() => onKeepCurrent(suggestion.targetDuration)}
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
                {t('durationDialog.title', { sec: suggestion.targetDuration })}
              </h3>
            </div>
          </div>
          <button
            type="button"
            aria-label={t('notice.close')}
            onClick={() => onKeepCurrent(suggestion.targetDuration)}
            className="shrink-0 rounded-md p-1 text-muted-foreground transition-colors hover:bg-accent hover:text-foreground cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <p className="text-xs leading-relaxed text-muted-foreground">
          {t(suggestion.status === 'too_short' ? 'durationDialog.tooShortDesc' : 'durationDialog.tooLongDesc', {
            sections: suggestion.currentSections,
            min: suggestion.currentMin,
            max: suggestion.currentMax,
            sec: suggestion.targetDuration,
          })}
        </p>

        <div className="space-y-2.5">
          <div className="space-y-1 rounded-lg border border-border bg-muted/25 p-3">
            <div className="flex items-center justify-between gap-2 text-[11px]">
              <span className="font-medium text-muted-foreground">{t('durationDialog.currentLabel')}</span>
              <span className="inline-flex items-center gap-1 font-mono text-muted-foreground">
                <Clock className="h-3 w-3" aria-hidden="true" />
                <span>
                  {t('durationDialog.rangeMeta', {
                    sections: suggestion.currentSections,
                    min: suggestion.currentMin,
                    max: suggestion.currentMax,
                  })}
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
                    sections: suggestion.blueprint.stages.length,
                    min: suggestion.blueprint.min_duration,
                    max: suggestion.blueprint.max_duration,
                  })}
                </span>
              </span>
            </div>
            <p className="text-xs font-medium leading-relaxed text-foreground">{suggestedFlow || '—'}</p>
          </div>
        </div>

        {suggestion.hasLyrics && (
          <div
            data-testid="duration-dialog-lyrics-note"
            className="flex items-start gap-2 rounded-lg border border-warning/35 bg-warning/10 px-3 py-2 text-xs leading-relaxed text-warning-foreground"
          >
            <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            <span>{t('durationDialog.lyricsNote')}</span>
          </div>
        )}

        <div className="flex items-center justify-end gap-2 pt-1">
          <Button
            variant="outline"
            size="sm"
            data-testid="btn-duration-keep-form"
            onClick={() => onKeepCurrent(suggestion.targetDuration)}
          >
            {t('durationDialog.keep')}
          </Button>
          <Button
            ref={applyBtnRef}
            variant="action"
            size="sm"
            data-testid="btn-duration-apply-form"
            onClick={() => onApplyBlueprint(suggestion.blueprint, suggestion.targetDuration)}
          >
            {t('durationDialog.apply')}
          </Button>
        </div>
      </div>
    </div>
  );
}
