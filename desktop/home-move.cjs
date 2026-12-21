const { randomBytes } = require('node:crypto');
const { lstatSync, mkdirSync, readFileSync, readdirSync, realpathSync, renameSync, rmdirSync, statSync, unlinkSync, writeFileSync } = require('node:fs');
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

function removeQuietly(file) {
  try {
    unlinkSync(file);
  } catch {
    // Not there
  }
}

// Remove the marker only if this start wrote it: a start racing this one may own it.
function dropOwnMarker(markerFile, nonce) {
  try {
    if (JSON.parse(readFileSync(markerFile, 'utf8')).nonce === nonce) unlinkSync(markerFile);
  } catch {
    // Gone, moved with the folder, or not ours
  }
}

/**
 * Rename oldDir to newDir once. Returns { status: 'none' | 'moved' | 'kept-both' | 'failed', error? }.
 * Nothing is deleted except an empty newDir; when the rename fails, oldDir is left as it was.
 * Several starts may race (the app twice, the CLI beside it): the one that loses the rename
 * finds oldDir gone and newDir there, and reports 'none'.
 */
function moveOldFolder(oldDir, newDir, { marker = false } = {}) {
  if (!isDir(oldDir)) return { status: 'none' };
  const settled = () => (isDir(oldDir) ? { status: 'kept-both' } : { status: 'none' });
  let removedEmpty = false;
  if (exists(newDir)) {
    if (!isEmptyDir(newDir)) return settled();
    try {
      rmdirSync(newDir);
      removedEmpty = true;
    } catch (error) {
      if (error?.code !== 'ENOENT') {
        return isDir(oldDir) ? { status: 'failed', error: error instanceof Error ? error.message : String(error) } : { status: 'none' };
      }
    }
  }
  const markerFile = path.join(oldDir, MOVE_MARKER);
  const nonce = randomBytes(8).toString('hex');
  const draft = `${markerFile}.${process.pid}-${randomBytes(4).toString('hex')}.tape-deck-move.tmp`;
  try {
    if (marker) {
      writeFileSync(draft, JSON.stringify({ from: pathForms(oldDir), nonce }, null, 2) + '\n', 'utf8');
      renameSync(draft, markerFile);
    }
    renameSync(oldDir, newDir);
  } catch (error) {
    if (marker) {
      removeQuietly(draft);
      dropOwnMarker(markerFile, nonce);
    }
    if (!isDir(oldDir) && isDir(newDir)) return { status: 'none' };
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
