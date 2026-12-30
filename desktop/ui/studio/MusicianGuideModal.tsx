import React, { useEffect, useRef } from 'react';
import { BookOpen, ExternalLink, X } from 'lucide-react';
import { Button } from '../components/ui';
import type { Locale } from '../types';
import type { Translate } from './musicianModel';

export const MUSICIAN_GUIDE_STORAGE_KEY = 'tape-deck:musician-guide-seen-v1';

export function hasSeenMusicianGuide(): boolean {
  try {
    return window.localStorage.getItem(MUSICIAN_GUIDE_STORAGE_KEY) === '1';
  } catch {
    return false;
  }
}

export function markMusicianGuideSeen(): void {
  try {
    window.localStorage.setItem(MUSICIAN_GUIDE_STORAGE_KEY, '1');
  } catch {
    // Ignore storage quota or sandbox restrictions
  }
}

export interface MusicianGuideModalProps {
  open: boolean;
  locale: Locale;
  t: Translate;
  onOpenOnlineManual: (url: string) => void;
  onClose: () => void;
}

export function MusicianGuideModal(props: MusicianGuideModalProps): React.ReactElement | null {
  if (!props.open) return null;
  return <MusicianGuideModalContent {...props} />;
}

function MusicianGuideModalContent({
  locale,
  t,
  onOpenOnlineManual,
  onClose,
}: MusicianGuideModalProps): React.ReactElement {
  const dialogRef = useRef<HTMLDivElement | null>(null);
  const primaryBtnRef = useRef<HTMLButtonElement | null>(null);
  const previousFocusRef = useRef<HTMLElement | null>(null);
  const onCloseRef = useRef(onClose);
  onCloseRef.current = onClose;

  useEffect(() => {
    previousFocusRef.current = document.activeElement as HTMLElement | null;
    const raf = window.requestAnimationFrame(() => primaryBtnRef.current?.focus());

    function onKeyDown(e: KeyboardEvent) {
      if (e.key === 'Escape') {
        e.preventDefault();
        e.stopPropagation();
        onCloseRef.current();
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

  const manualUrl =
    locale === 'zh-CN'
      ? 'https://slassgear.com/tools/tape-deck/'
      : 'https://slassgear.com/en/tools/tape-deck/';
  const titleId = 'musician-guide-modal-title';
  const tips = [t('musicianGuide.tip1'), t('musicianGuide.tip2'), t('musicianGuide.tip3')];

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/55 p-4 backdrop-blur-xs"
      data-testid="musician-guide-backdrop"
      onClick={onClose}
    >
      <div
        ref={dialogRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        data-testid="musician-guide-modal"
        onClick={e => e.stopPropagation()}
        className="w-full max-w-md space-y-4 rounded-xl border border-border bg-card p-5 text-foreground shadow-2xl"
      >
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <span className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-action/30 bg-action/10 text-action-text">
              <BookOpen className="h-4 w-4" aria-hidden="true" />
            </span>
            <h3 id={titleId} className="text-sm font-semibold leading-snug">
              {t('musicianGuide.title')}
            </h3>
          </div>
          <button
            type="button"
            aria-label={t('notice.close')}
            onClick={onClose}
            className="shrink-0 rounded-md p-1 text-muted-foreground transition-colors hover:bg-accent hover:text-foreground cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <p className="text-xs leading-relaxed text-muted-foreground">{t('musicianGuide.subtitle')}</p>

        <ul className="space-y-2 rounded-lg border border-border bg-muted/30 p-3.5 text-xs leading-relaxed text-foreground/90">
          {tips.map((tip, idx) => (
            <li key={idx} className="flex items-start gap-2.5">
              <span
                aria-hidden="true"
                className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-action"
              />
              <span>{tip}</span>
            </li>
          ))}
        </ul>

        <div className="flex items-center justify-end gap-2 pt-1">
          <Button
            variant="outline"
            size="sm"
            data-testid="btn-dismiss-musician-guide"
            onClick={onClose}
          >
            {t('musicianGuide.start')}
          </Button>
          <Button
            ref={primaryBtnRef}
            variant="action"
            size="sm"
            data-testid="btn-open-online-manual"
            onClick={() => {
              onOpenOnlineManual(manualUrl);
              onClose();
            }}
          >
            <span>{t('musicianGuide.openManual')}</span>
            <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
          </Button>
        </div>
      </div>
    </div>
  );
}
