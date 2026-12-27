import React from 'react';
import { cn } from '../components/ui';
import { SETTINGS_TABS, type SettingsDirty, type SettingsTab } from './types';

export interface SettingsTabsProps {
  tab: SettingsTab;
  dirty: SettingsDirty;
  engineAttention?: boolean;
  onSelect: (tab: SettingsTab) => void;
  t: (key: string, values?: Record<string, string | number>) => string;
}

/**
 * Magi Dock-inspired underline tablist for Settings subtabs:
 * - ArrowLeft / ArrowRight / Home / End keyboard focus navigation with roving tabIndex
 * - Amber unsaved indicator dot per tab when form edits are pending save
 */
export function SettingsTabs({
  tab,
  dirty,
  engineAttention = false,
  onSelect,
  t,
}: SettingsTabsProps): React.ReactElement {
  function focusTab(next: SettingsTab) {
    onSelect(next);
    document.getElementById(`settings-tab-${next}`)?.focus();
  }

  function handleKeyDown(e: React.KeyboardEvent<HTMLDivElement>) {
    const idx = SETTINGS_TABS.findIndex(item => item.id === tab);
    if (idx < 0) return;
    if (e.key === 'ArrowRight') {
      e.preventDefault();
      focusTab(SETTINGS_TABS[(idx + 1) % SETTINGS_TABS.length].id);
    } else if (e.key === 'ArrowLeft') {
      e.preventDefault();
      focusTab(SETTINGS_TABS[(idx - 1 + SETTINGS_TABS.length) % SETTINGS_TABS.length].id);
    } else if (e.key === 'Home') {
      e.preventDefault();
      focusTab(SETTINGS_TABS[0].id);
    } else if (e.key === 'End') {
      e.preventDefault();
      focusTab(SETTINGS_TABS[SETTINGS_TABS.length - 1].id);
    }
  }

  return (
    <div
      role="tablist"
      aria-label={t('settings.title')}
      data-testid="settings-tabs"
      onKeyDown={handleKeyDown}
      className="mb-6 flex items-center gap-1 overflow-x-auto border-b border-border"
    >
      {SETTINGS_TABS.map(item => {
        const selected = tab === item.id;
        const isDirty = Boolean(dirty[item.id]);
        const showAttention = item.id === 'engine' && engineAttention && !isDirty;
        return (
          <button
            key={item.id}
            type="button"
            role="tab"
            id={`settings-tab-${item.id}`}
            data-testid={`settings-tab-${item.id}`}
            aria-selected={selected}
            aria-controls={`settings-panel-${item.id}`}
            tabIndex={selected ? 0 : -1}
            onClick={() => onSelect(item.id)}
            className={cn(
              'relative inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap border-b-2 px-3 py-2 text-[13px] transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-inset',
              selected
                ? 'border-foreground font-medium text-foreground'
                : 'border-transparent text-muted-foreground hover:text-foreground',
            )}
          >
            <span>{t(item.labelKey)}</span>
            {isDirty && (
              <>
                <span
                  data-testid={`settings-tab-dot-${item.id}`}
                  title={t('settings.unsavedChanges')}
                  aria-hidden="true"
                  className="inline-block h-1.5 w-1.5 rounded-full bg-warning"
                />
                <span className="sr-only">{t('settings.unsavedChanges')}</span>
              </>
            )}
            {showAttention && (
              <>
                <span
                  data-testid="settings-tab-attention-engine"
                  title={t('settings.engineNeedsSetup')}
                  aria-hidden="true"
                  className="inline-block h-1.5 w-1.5 rounded-full bg-warning/80"
                />
                <span className="sr-only">{t('settings.engineNeedsSetup')}</span>
              </>
            )}
          </button>
        );
      })}
    </div>
  );
}
