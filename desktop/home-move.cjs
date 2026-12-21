const { lstatSync, mkdirSync, readdirSync, realpathSync, renameSync, rmdirSync, statSync, unlinkSync, writeFileSync } = require('node:fs');
const path = require('node:path');

// Same file as MOVE_MARKER in src/tape_deck/home_move.py: written into the old folder before the
// rename, read and removed by the worker once it has rewritten the paths stored inside.
const MOVE_MARKER = '.moved-from.json';

function exists(target) {
  try {
    lstatSync(target);
    return true;
  } catch {
    return false;
  }
}

function isDir(target) {
  try {
    return statSync(target).isDirectory();
  } catch {
    return false;
  }
}

function isEmptyDir(target) {
  try {
    return lstatSync(target).isDirectory() && readdirSync(target).length === 0;
  } catch {
    return false;
  }
}

function pathForms(dir) {
  const forms = [path.resolve(dir)];
  if (!lstatSync(dir).isSymbolicLink()) {
    // Stored paths were resolved, so a symlinked parent (e.g. /home -> /var/home) shows up too.
    const real = realpathSync.native(dir);
    if (!forms.includes(real)) forms.push(real);
  }
  return forms;
}

/**
 * Rename oldDir to newDir once. Returns { status: 'none' | 'moved' | 'kept-both' | 'failed', error? }.
 * Nothing is deleted except an empty newDir; when the rename fails, oldDir is left as it was.
 */
function moveOldFolder(oldDir, newDir, { marker = false } = {}) {
  if (!isDir(oldDir)) return { status: 'none' };
  let removedEmpty = false;
  if (exists(newDir)) {
    if (!isEmptyDir(newDir)) return { status: 'kept-both' };
    try {
      rmdirSync(newDir);
      removedEmpty = true;
    } catch {
      return { status: 'kept-both' };
    }
  }
  const markerFile = path.join(oldDir, MOVE_MARKER);
  try {
    if (marker) {
      const temporary = `${markerFile}.tmp`;
      writeFileSync(temporary, JSON.stringify({ from: pathForms(oldDir) }, null, 2) + '\n', 'utf8');
      renameSync(temporary, markerFile);
    }
    renameSync(oldDir, newDir);
  } catch (error) {
    if (marker) {
      for (const file of [markerFile, `${markerFile}.tmp`]) {
        try {
          unlinkSync(file);
        } catch {
          // Not written
        }
      }
    }
    if (removedEmpty) {
      try {
        mkdirSync(newDir, { recursive: true });
      } catch {
        // Electron recreates it when needed
      }
    }
    return { status: 'failed', error: error instanceof Error ? error.message : String(error) };
  }
  return { status: 'moved' };
}

module.exports = { MOVE_MARKER, moveOldFolder };
