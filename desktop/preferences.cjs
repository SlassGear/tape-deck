const { randomUUID } = require('node:crypto');
const { existsSync, mkdirSync, readFileSync, renameSync, rmSync, writeFileSync } = require('node:fs');
const path = require('node:path');

const catalogs = {
  en: require('./locales/en.json'),
  'zh-CN': require('./locales/zh-CN.json'),
};
const themes = new Set(['system', 'light', 'dark', 'slassgear']);
const studioModes = new Set(['simple', 'pro']);
const zoomLevels = [0.9, 1, 1.1, 1.25, 1.5];
const worksKinds = new Set(['all', 'instrumental', 'vocal', 'sfx']);
const worksOrders = new Set(['newest', 'oldest', 'title', 'longest']);

/** What each preference may be, and what it is until the user picks something. */
const FIELDS = {
  theme: { initial: 'dark', valid: value => themes.has(value) },
  locale: { initial: undefined, valid: value => Object.hasOwn(catalogs, value) },
  studioMode: { initial: 'simple', valid: value => studioModes.has(value) },
  zoom: { initial: 1, valid: value => zoomLevels.includes(value) },
  works: {
    initial: { favorites: false, kind: 'all', order: 'newest' },
    valid: value =>
      Boolean(value) &&
      Object.keys(value).length === 3 &&
      typeof value.favorites === 'boolean' &&
      worksKinds.has(value.kind) &&
      worksOrders.has(value.order),
  },
};

function systemLocale(locale) {
  return /^zh(?:[-_]|$)/i.test(locale || '') ? 'zh-CN' : 'en';
}

function readJsonSafe(filePath) {
  if (!filePath) return { damaged: false, data: {} };
  try {
    const parsed = JSON.parse(readFileSync(filePath, 'utf8').replace(/^\uFEFF/, ''));
    const usable = Boolean(parsed) && typeof parsed === 'object' && !Array.isArray(parsed);
    return { damaged: !usable, data: usable ? parsed : {} };
  } catch (error) {
    if (error.code === 'ENOENT') return { damaged: false, data: {} };
    if (error instanceof SyntaxError) return { damaged: true, data: {} };
    throw error;
  }
}

/** Renames a file that has to make way: preferences.json.old, .old-2 and so on. */
function setAside(file) {
  let number = 1;
  let free = `${file}.old`;
  while (existsSync(free)) free = `${file}.old-${(number += 1)}`;
  renameSync(file, free);
  console.warn(`${file} is damaged and was renamed to ${free}`);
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

function preferences(file, systemLanguage) {
  const { damaged, data: stored } = readJsonSafe(file);
  let inTheWay = damaged;

  let current = Object.fromEntries(
    Object.entries(FIELDS).map(([key, { initial, valid }]) => [key, valid(stored[key]) ? stored[key] : initial]),
  );

  const get = () => ({ ...current, locale: current.locale ?? systemLocale(systemLanguage) });

  function set(change) {
    const keys = change && typeof change === 'object' ? Object.keys(change) : [];
    if (keys.length !== 1 || !Object.hasOwn(FIELDS, keys[0]) || !FIELDS[keys[0]].valid(change[keys[0]])) {
      throw new Error('Invalid Tape Deck preference');
    }
    const next = { ...current, ...change };
    if (inTheWay) setAside(file); // Not replaced: what was in it may still be read by hand.
    inTheWay = false;
    atomicWriteJson(file, next);
    current = next;
    return get();
  }

  return {
    get,
    set,
    text: key => catalogs[get().locale][key] ?? catalogs.en[key] ?? key,
  };
}

/** The next zoom level up (1) or down (-1), or normal size (0). */
function stepZoom(zoom, step) {
  if (step === 0) return 1;
  const at = zoomLevels.indexOf(zoom) + step;
  return zoomLevels[Math.max(0, Math.min(zoomLevels.length - 1, at))];
}

module.exports = { preferences, stepZoom, systemLocale };
