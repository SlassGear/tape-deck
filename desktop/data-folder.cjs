const { readFileSync, statSync } = require('node:fs');
const path = require('node:path');

/**
 * Where the songs, settings, runtime and weights of `home` are: there, or in the folder that its note names.
 * The same as src/tape_deck/data_folder.py, which writes the note. Throws when that folder is not there.
 */
function dataFolder(home) {
  const note = path.join(home, 'data-folder.json');
  let folder;
  try {
    folder = JSON.parse(readFileSync(note, 'utf8')).path;
  } catch (error) {
    if (error.code === 'ENOENT') return home;
    throw Object.assign(error, { folder: note, note });
  }
  try {
    if (statSync(folder).isDirectory()) return folder;
  } catch {
    // Not connected
  }
  throw Object.assign(new Error(`${folder} is not there`), { folder: String(folder), note });
}

module.exports = { dataFolder };
