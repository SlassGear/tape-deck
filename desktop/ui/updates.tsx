import { UpdateNotice, UpdateSection, type Updates } from '@slassgear/libkakunouko-react';
import React, { useEffect, useMemo, useState } from 'react';
import type { Locale } from './types';

/** The site still has Tape Deck under the id of ACE Music Studio. */
const downloadPage = (locale: Locale) => `https://slassgear.com${locale === 'zh-CN' ? '' : '/en'}/downloads/#ace-music-studio`;

/** Null until the app has said that this copy can look for updates. */
function useUpdates(locale: Locale): Updates | null {
  const [on, setOn] = useState(false);
  useEffect(() => {
    void window.aceStudio.update('get').then(info => setOn(Boolean(info)), () => {});
  }, []);
  return useMemo(
    () =>
      on
        ? {
            get: () => window.aceStudio.update('get') as ReturnType<Updates['get']>,
            onChange: window.aceStudio.onUpdateChanged,
            check: () => window.aceStudio.update('check'),
            download: () => window.aceStudio.update('download'),
            cancel: () => window.aceStudio.update('cancel'),
            installAndRestart: () => window.aceStudio.update('installAndRestart'),
            prepareGoBack: () => window.aceStudio.update('prepareGoBack'),
            openDownloadPage: () => window.aceStudio.openExternal(downloadPage(locale)),
          }
        : null,
    [on, locale],
  );
}

/** The strip below the top bar: only there while there is something to say. */
export function UpdateBanner({ locale }: { locale: Locale }) {
  const updates = useUpdates(locale);
  return (
    <div data-testid="update-banner" className="update-banner max-h-[40vh] shrink-0 overflow-y-auto border-b border-border bg-muted/60 px-5 py-1.5 empty:hidden">
      {updates && <UpdateNotice updates={updates} locale={locale} />}
    </div>
  );
}

export function AppUpdates({ locale, version }: { locale: Locale; version: string }) {
  const updates = useUpdates(locale);
  return updates && (
    <div data-testid="app-updates">
      <UpdateSection updates={updates} version={version} locale={locale} layout="cards" />
    </div>
  );
}
