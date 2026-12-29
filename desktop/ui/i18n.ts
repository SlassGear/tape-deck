import en from '../locales/en.json';
import zhCN from '../locales/zh-CN.json';
import type { JobRecord, Locale, LocalizedText } from './types';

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

/** The label, message or error of a job, in English when the worker has only that. */
export function jobText(
  t: (key: string, values?: Record<string, string | number>) => string,
  job: JobRecord | undefined,
  part: 'label' | 'message' | 'error',
): string {
  const key = job?.[`${part}_key`];
  const values = part === 'message' ? job?.message_values : part === 'error' ? job?.error_values : undefined;
  const text = key ? t(key, values) : key;
  return (text && text !== key ? text.trim() : job?.[part]) || '';
}

export function pickLocalized(text: LocalizedText | undefined, locale: Locale): string {
  if (!text) return '';
  return text[locale] || text.en || text['zh-CN'] || '';
}
