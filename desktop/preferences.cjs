const { randomUUID } = require('node:crypto');
const { mkdirSync, readFileSync, renameSync, rmSync, writeFileSync } = require('node:fs');
const path = require('node:path');

const catalogs = {
  en: require('./locales/en.json'),
  'zh-CN': require('./locales/zh-CN.json'),
};
const themes = new Set(['system', 'light', 'dark', 'slassgear']);
const studioModes = new Set(['simple', 'pro']);

function systemLocale(locale) {
  return /^zh(?:[-_]|$)/i.test(locale || '') ? 'zh-CN' : 'en';
}

function readJsonSafe(filePath) {
  if (!filePath) return { found: false, data: {} };
  try {
    const parsed = JSON.parse(readFileSync(filePath, 'utf8'));
    if (parsed && typeof parsed === 'object' && !Array.isArray(parsed)) {
      return { found: true, data: parsed };
    }
    return { found: true, data: {} };
  } catch (error) {
    if (error.code === 'ENOENT' || error instanceof SyntaxError) {
      return { found: false, data: {} };
    }
    throw error;
  }
}

function atomicWriteJson(file, payload) {
  mkdirSync(path.dirname(file), { recursive: true });
  const temporary = `${file}.${randomUUID()}.tmp`;
  try {
    writeFileSync(temporary, JSON.stringify(payload) + '\n', { encoding: 'utf8', flag: 'wx' });
    renameSync(temporary, file);
  } finally {
    rmSync(temporary, { force: true });
  }
}

function preferences(file, systemLanguage, legacyFile) {
  let { found, data: stored } = readJsonSafe(file);
  if (!found && legacyFile && legacyFile !== file) {
    const legacy = readJsonSafe(legacyFile);
    if (legacy.found) {
      stored = legacy.data;
      try {
        atomicWriteJson(file, stored);
      } catch {
        // Non-fatal: still inherit in-memory preferences if destination cannot be written yet
      }
    }
  }

  let theme = themes.has(stored.theme) ? stored.theme : 'dark';
  let locale = Object.hasOwn(catalogs, stored.locale) ? stored.locale : undefined;
  let studioMode = studioModes.has(stored.studioMode) ? stored.studioMode : 'simple';

  const get = () => ({ theme, locale: locale ?? systemLocale(systemLanguage), studioMode });

  function set(change) {
    const keys = change && typeof change === 'object' ? Object.keys(change) : [];
    if (
      keys.length !== 1 ||
      !['theme', 'locale', 'studioMode'].includes(keys[0]) ||
      (keys[0] === 'theme' && !themes.has(change.theme)) ||
      (keys[0] === 'locale' && !Object.hasOwn(catalogs, change.locale)) ||
      (keys[0] === 'studioMode' && !studioModes.has(change.studioMode))
    ) {
      throw new Error('Invalid Tape Deck preference');
    }
    const next = { theme, locale, studioMode, ...change };
    atomicWriteJson(file, next);
    ({ theme, locale, studioMode } = next);
    return get();
  }

  return {
    get,
    set,
    text: key => catalogs[get().locale][key] ?? catalogs.en[key] ?? key,
  };
}

module.exports = { preferences, systemLocale };
