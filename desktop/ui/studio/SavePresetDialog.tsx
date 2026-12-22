import React, { useEffect, useState } from 'react';
import { Button } from '../components/ui';
import { DawIcon } from '../icons';
import type { ModularComposition } from '../types';
import type { Translate } from './musicianModel';

const ICONS = ['sparkles', 'gamepad', 'crown', 'headphones', 'mic', 'coffee', 'wind', 'zap', 'piano', 'flame'];

export interface CustomPresetData {
  name: string;
  summary: string;
  icon: string;
  accent: string;
  composition: ModularComposition;
}

export function SavePresetDialog({
  composition,
  t,
  onSave,
  onClose,
}: {
  composition: ModularComposition;
  t: Translate;
  onSave: (data: CustomPresetData) => Promise<void>;
  onClose: () => void;
}): React.ReactElement {
  const [name, setName] = useState(composition.name);
  const [summary, setSummary] = useState('');
  const [icon, setIcon] = useState(ICONS.includes(composition.icon || '') ? composition.icon! : ICONS[0]);
  const field = 'h-9 w-full rounded-md border border-input bg-background px-3 text-xs outline-none focus:ring-2 focus:ring-ring';

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-6">
      <form
        role="dialog"
        aria-modal="true"
        aria-label={t('modular.savePresetTitle')}
        data-testid="save-preset-modal"
        onSubmit={e => {
          e.preventDefault();
          const clean = name.trim();
          if (!clean) return;
          void onSave({
            name: clean,
            summary: summary.trim(),
            icon,
            accent: composition.accent || '#38bdf8',
            composition: { ...composition, name: clean, icon },
          }).then(onClose);
        }}
        className="w-full max-w-md space-y-3 rounded-xl border border-border bg-card p-5 shadow-2xl"
      >
        <h3 className="text-sm font-semibold">{t('modular.savePresetTitle')}</h3>
        <input
          autoFocus
          data-testid="input-custom-preset-name"
          aria-label={t('modular.presetNamePlaceholder')}
          value={name}
          onChange={e => setName(e.target.value)}
          placeholder={t('modular.presetNamePlaceholder')}
          className={field}
        />
        <input
          aria-label={t('modular.presetSummaryPlaceholder')}
          value={summary}
          onChange={e => setSummary(e.target.value)}
          placeholder={t('modular.presetSummaryPlaceholder')}
          className={field}
        />
        <div className="flex flex-wrap gap-1.5">
          {ICONS.map(name => (
            <Button
              key={name}
              variant={icon === name ? 'default' : 'outline'}
              size="icon"
              aria-label={name}
              aria-pressed={icon === name}
              onClick={() => setIcon(name)}
            >
              <DawIcon name={name} />
            </Button>
          ))}
        </div>
        <div className="flex justify-end gap-2 pt-2">
          <Button variant="outline" size="sm" onClick={onClose}>
            {t('status.cancel')}
          </Button>
          <Button type="submit" size="sm" data-testid="btn-confirm-save-preset" disabled={!name.trim()}>
            {t('modular.savePreset')}
          </Button>
        </div>
      </form>
    </div>
  );
}
