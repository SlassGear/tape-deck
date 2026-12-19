import en from '../locales/en.json';
import zhCN from '../locales/zh-CN.json';
import type { Locale, LocalizedText } from './types';

const CATALOGS: Record<Locale, Record<string, string>> = {
  en,
  'zh-CN': zhCN,
};

export function createTranslator(locale: Locale) {
  const dict = CATALOGS[locale] ?? CATALOGS.en;
  return (key: string, values?: Record<string, string | number>) => {
    let text = dict[key] ?? CATALOGS.en[key] ?? key;
    if (values) {
      for (const [k, v] of Object.entries(values)) {
        text = text.replaceAll(`{${k}}`, String(v));
      }
    }
    return text;
  };
}

export function pickLocalized(text: LocalizedText | undefined, locale: Locale): string {
  if (!text) return '';
  return text[locale] || text.en || text['zh-CN'] || '';
}
