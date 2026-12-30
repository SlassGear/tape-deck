import React from 'react';
import { UnifiedTemplateBrowser } from './studio/UnifiedTemplateBrowser';
import type {
  AppState,
  CustomModularPreset,
  LibraryEntry,
  Locale,
  MusicianPreset,
  PlayableItem,
  StarterCombo,
} from './types';

interface LibraryViewProps {
  state: AppState;
  locale: Locale;
  t: (key: string, values?: Record<string, string | number>) => string;
  currentPlayable: PlayableItem | null;
  playing: boolean;
  currentTime?: number;
  playerDuration?: number;
  loop?: boolean;
  onToggleLoop?: () => void;
  onPlayPreset: (preset: MusicianPreset) => void;
  onPlayEntry: (entry: LibraryEntry, seekSeconds?: number) => void;
  onDownloadPreset?: (preset: MusicianPreset) => void;
  onDownloadEntry?: (entry: LibraryEntry) => void;
  onSelectPreset: (preset: MusicianPreset) => void;
  onSelectCustom?: (preset: CustomModularPreset) => void;
  onDeleteCustom?: (id: string) => void;
  onSelectCombo?: (combo: StarterCombo) => void;
  onUseTemplate: (entry: LibraryEntry) => void;
  onUseAsStyleRef?: (entry: LibraryEntry) => void;
  onRefreshLibrary: () => void;
  onCopyNotice: (msg: string) => void;
}

/**
 * Full-page carrier of the unified Template & Showcase Browser.
 * Defaults to Built-in Presets side-by-side with Online Presets as twin first-class citizens,
 * sharing 100% of categories, mood color filter, global search, audition playback, A/B compare,
 * V7.2 form/loops, and card actions with `TemplateBrowserModal`.
 */
export function LibraryView({
  state,
  locale,
  t,
  currentPlayable,
  playing,
  currentTime = 0,
  playerDuration = 0,
  loop = false,
  onToggleLoop,
  onPlayPreset,
  onPlayEntry,
  onDownloadPreset,
  onDownloadEntry,
  onSelectPreset,
  onSelectCustom,
  onDeleteCustom,
  onSelectCombo,
  onUseTemplate,
  onUseAsStyleRef,
  onRefreshLibrary,
  onCopyNotice,
}: LibraryViewProps) {
  return (
    <UnifiedTemplateBrowser
      variant="page"
      mode="library"
      catalog={state.musician}
      library={state.library}
      locale={locale}
      t={t}
      currentPlayable={currentPlayable}
      playing={playing}
      currentTime={currentTime}
      playerDuration={playerDuration}
      loop={loop}
      onToggleLoop={onToggleLoop}
      onSelectPreset={onSelectPreset}
      onSelectCustom={onSelectCustom}
      onDeleteCustom={onDeleteCustom}
      onSelectCombo={onSelectCombo}
      onSelectExample={onUseTemplate}
      onUseAsStyleRef={onUseAsStyleRef}
      onPlayPreset={onPlayPreset}
      onPlayExample={onPlayEntry}
      onDownloadPreset={onDownloadPreset}
      onDownloadExample={onDownloadEntry}
      onRefreshLibrary={onRefreshLibrary}
      onCopyNotice={onCopyNotice}
    />
  );
}
