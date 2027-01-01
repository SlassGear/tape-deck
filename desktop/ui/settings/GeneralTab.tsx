import React from 'react';
import { Palette } from 'lucide-react';
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '../components/ui';
import type { Locale, Preferences, ThemeMode } from '../types';
import { AppUpdates } from '../updates';
import { SETTINGS_INPUT_CLASS } from './types';

export interface GeneralTabProps {
  prefs: Preferences;
  version: string;
  onUpdatePrefs: (change: Partial<Preferences>) => void;
  t: (key: string, values?: Record<string, string | number>) => string;
}

const ZOOM_OPTIONS: readonly number[] = [0.9, 1, 1.1, 1.25, 1.5];

export function GeneralTab({ prefs, version, onUpdatePrefs, t }: GeneralTabProps) {
  return (
    <div className="space-y-5">
      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="flex items-center gap-2">
            <Palette className="h-4 w-4 text-muted-foreground" />
            <span>{t('settings.appearanceTitle')}</span>
          </CardTitle>
          <CardDescription>{t('settings.generalSubtitle')}</CardDescription>
        </CardHeader>
        <CardContent className="grid grid-cols-1 gap-4 text-xs sm:grid-cols-2">
          <div>
            <label
              htmlFor="settings-locale"
              className="mb-1.5 block font-medium text-foreground"
            >
              {t('settings.language')}
            </label>
            <select
              id="settings-locale"
              data-testid="select-locale"
              value={prefs.locale}
              onChange={e => onUpdatePrefs({ locale: e.target.value as Locale })}
              className={SETTINGS_INPUT_CLASS}
            >
              <option value="zh-CN">简体中文</option>
              <option value="en">English</option>
            </select>
          </div>

          <div>
            <label
              htmlFor="settings-theme"
              className="mb-1.5 block font-medium text-foreground"
            >
              {t('settings.theme')}
            </label>
            <select
              id="settings-theme"
              data-testid="select-theme"
              value={prefs.theme}
              onChange={e => onUpdatePrefs({ theme: e.target.value as ThemeMode })}
              className={SETTINGS_INPUT_CLASS}
            >
              <option value="dark">{t('settings.themeDark')}</option>
              <option value="light">{t('settings.themeLight')}</option>
              <option value="slassgear">{t('settings.themeSlassGear')}</option>
              <option value="system">{t('settings.themeSystem')}</option>
            </select>
          </div>

          <div className="sm:col-span-2">
            <label
              htmlFor="settings-zoom"
              className="mb-1.5 block font-medium text-foreground"
            >
              {t('settings.zoom')}
            </label>
            <select
              id="settings-zoom"
              data-testid="select-zoom"
              value={prefs.zoom}
              onChange={e => onUpdatePrefs({ zoom: Number(e.target.value) })}
              className={SETTINGS_INPUT_CLASS}
            >
              {ZOOM_OPTIONS.map(zoom => (
                <option key={zoom} value={zoom}>
                  {Math.round(zoom * 100)}%
                </option>
              ))}
            </select>
            <p className="mt-1.5 text-[11px] text-muted-foreground">{t('settings.zoomHint')}</p>
          </div>
        </CardContent>
      </Card>
      <AppUpdates locale={prefs.locale} version={version} />
    </div>
  );
}
