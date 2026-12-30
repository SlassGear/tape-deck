import React, { useEffect, useRef, useState } from 'react';
import type {
  CustomModularPreset,
  LibraryEntry,
  LibraryState,
  Locale,
  MusicianCatalog,
  MusicianPreset,
  PlayableItem,
  StarterCombo,
} from '../types';
import type { Translate } from './musicianModel';
import { UnifiedTemplateBrowser } from './UnifiedTemplateBrowser';

export type TemplateBrowserMode = 'musician' | 'quick';

export interface TemplateBrowserModalProps {
  open: boolean;
  mode: TemplateBrowserMode;
  catalog?: MusicianCatalog;
  library: LibraryState;
  locale: Locale;
  t: Translate;
  selectedId?: string | null;
  currentPlayable: PlayableItem | null;
  playing: boolean;
  currentTime?: number;
  playerDuration?: number;
  loop?: boolean;
  onToggleLoop?: () => void;
  onClose: () => void;
  /** Optional fallback focus restorer when the original trigger button unmounts while the modal was open. */
  onRestoreFocus?: () => void;
  onSelectPreset: (preset: MusicianPreset) => void;
  /** Quick mode toggle-clear when clicking already-selected preset. */
  onClearStyle?: () => void;
  /** Musician mode: mix preset instruments/color into current composition. */
  onMixPreset?: (preset: MusicianPreset) => void;
  onSelectCustom: (preset: CustomModularPreset) => void;
  onDeleteCustom?: (id: string) => void;
  onSelectCombo?: (combo: StarterCombo) => void;
  onSelectExample: (entry: LibraryEntry) => void;
  onUseAsStyleRef?: (entry: LibraryEntry) => void;
  onPlayPreset: (preset: MusicianPreset) => void;
  onPlayExample: (entry: LibraryEntry, seekSeconds?: number) => void;
  onDownloadPreset?: (preset: MusicianPreset) => void;
  onDownloadExample?: (entry: LibraryEntry) => void;
  onRefreshLibrary?: () => void;
  onCopyNotice?: (msg: string) => void;
}

/**
 * Modal carrier of the unified Template & Showcase Browser shared by Musician Mode and Quick Create.
 * - Opens on demand on Built-in Presets (side-by-side with Online Presets as twin first-class citizens),
 *   auto-focuses global search, and supports Escape & backdrop close with focus restoration.
 * - Renders the exact same `UnifiedTemplateBrowser` used by the full-page `LibraryView`.
 */
export function TemplateBrowserModal(props: TemplateBrowserModalProps): React.ReactElement | null {
  if (!props.open) return null;
  return <TemplateBrowserDialog {...props} />;
}

function TemplateBrowserDialog({
  mode,
  catalog,
  library,
  locale,
  t,
  selectedId,
  currentPlayable,
  playing,
  currentTime,
  playerDuration,
  loop,
  onToggleLoop,
  onClose,
  onRestoreFocus,
  onSelectPreset,
  onClearStyle,
  onMixPreset,
  onSelectCustom,
  onDeleteCustom,
  onSelectCombo,
  onSelectExample,
  onUseAsStyleRef,
  onPlayPreset,
  onPlayExample,
  onDownloadPreset,
  onDownloadExample,
  onRefreshLibrary,
  onCopyNotice,
}: TemplateBrowserModalProps): React.ReactElement {
  const [deleting, setDeleting] = useState<string | null>(null);
  const dialogRef = useRef<HTMLDivElement | null>(null);
  const searchRef = useRef<HTMLInputElement | null>(null);
  const previousFocusRef = useRef<HTMLElement | null>(null);
  const onCloseRef = useRef(onClose);
  onCloseRef.current = onClose;
  const onRestoreFocusRef = useRef(onRestoreFocus);
  onRestoreFocusRef.current = onRestoreFocus;
  const deletingRef = useRef<string | null>(null);
  deletingRef.current = deleting;

  useEffect(() => {
    previousFocusRef.current = document.activeElement as HTMLElement | null;
    const raf = window.requestAnimationFrame(() => searchRef.current?.focus());
    function onKeyDown(e: KeyboardEvent) {
      if (e.key === 'Escape') {
        e.preventDefault();
        e.stopPropagation();
        if (deletingRef.current) {
          const id = deletingRef.current;
          setDeleting(null);
          window.requestAnimationFrame(() =>
            document.querySelector<HTMLElement>(`[data-testid="btn-delete-preset-${id}"]`)?.focus(),
          );
          return;
        }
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
      if (prev?.isConnected) {
        prev.focus();
      } else {
        window.requestAnimationFrame(() => onRestoreFocusRef.current?.());
      }
    };
  }, []);

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/55 p-4 backdrop-blur-xs"
      data-testid="template-browser-backdrop"
      onClick={onClose}
    >
      <div
        ref={dialogRef}
        role="dialog"
        aria-modal="true"
        aria-label={t('templates.unifiedTitle')}
        data-testid="template-browser-modal"
        onClick={e => e.stopPropagation()}
        className="flex h-[min(86vh,740px)] w-full max-w-5xl flex-col overflow-hidden rounded-xl border border-border bg-card text-foreground shadow-2xl"
      >
        <UnifiedTemplateBrowser
          variant="modal"
          mode={mode}
          catalog={catalog}
          library={library}
          locale={locale}
          t={t}
          selectedId={selectedId}
          currentPlayable={currentPlayable}
          playing={playing}
          currentTime={currentTime}
          playerDuration={playerDuration}
          loop={loop}
          onToggleLoop={onToggleLoop}
          searchInputRef={searchRef}
          deletingId={deleting}
          onDeletingIdChange={setDeleting}
          onClose={onClose}
          onSelectPreset={onSelectPreset}
          onClearStyle={onClearStyle}
          onMixPreset={onMixPreset}
          onSelectCustom={onSelectCustom}
          onDeleteCustom={onDeleteCustom}
          onSelectCombo={onSelectCombo}
          onSelectExample={onSelectExample}
          onUseAsStyleRef={onUseAsStyleRef}
          onPlayPreset={onPlayPreset}
          onPlayExample={onPlayExample}
          onDownloadPreset={onDownloadPreset}
          onDownloadExample={onDownloadExample}
          onRefreshLibrary={onRefreshLibrary}
          onCopyNotice={onCopyNotice}
        />
      </div>
    </div>
  );
}
