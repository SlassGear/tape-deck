import type { Locale, StudioMode } from './types';

export type ManualAnchor = 'overview' | 'quick' | 'musician' | 'reverse' | 'library-works';

export function buildOnlineManualUrl(locale: Locale, anchor?: ManualAnchor): string {
  const base =
    locale === 'zh-CN'
      ? 'https://slassgear.com/tools/tape-deck/manual/'
      : 'https://slassgear.com/en/tools/tape-deck/manual/';
  return anchor ? `${base}#${anchor}` : base;
}

export function onlineManualUrlForContext(
  locale: Locale,
  tab: 'studio' | 'works' | 'library' | 'settings',
  studioMode: StudioMode,
): string {
  if (tab === 'studio') {
    if (studioMode === 'simple') return buildOnlineManualUrl(locale, 'quick');
    if (studioMode === 'pro') return buildOnlineManualUrl(locale, 'musician');
    if (studioMode === 'reverse') return buildOnlineManualUrl(locale, 'reverse');
  }
  if (tab === 'works' || tab === 'library') {
    return buildOnlineManualUrl(locale, 'library-works');
  }
  return buildOnlineManualUrl(locale);
}
