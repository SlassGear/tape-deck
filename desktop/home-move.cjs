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

// Windows refuses to rename a folder while anything holds a file in it open (a racing start
// writing its marker, a virus scanner), so a failed rename is retried for a moment.
const RENAME_ATTEMPTS = 10;
const RENAME_RETRY_MS = 200;

function sleep(ms) {
  Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, ms);
}

function removeQuietly(file) {
  try {
    unlinkSync(file);
  } catch {
    // Not there
  }
}

// A racing start overwrites the marker with its own, and removes it again when its rename fails;
// if that lands between this start's write and rename, the folder moves without one. The start
// whose rename succeeded puts it back.
function ensureMarker(markerFile, payload) {
  if (exists(markerFile)) return;
  try {
    writeFileSync(markerFile, payload, 'utf8');
  } catch {
    // The worker still finds the old paths through its check for a folder moved by hand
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
  let failure = null;
  for (let attempt = 0; attempt < RENAME_ATTEMPTS; attempt++) {
    if (attempt > 0) sleep(RENAME_RETRY_MS);
    const draft = `${markerFile}.${process.pid}-${randomBytes(4).toString('hex')}.tape-deck-move.tmp`;
    try {
      let payload = null;
      if (marker) {
        payload = JSON.stringify({ from: pathForms(oldDir), nonce }, null, 2) + '\n';
        writeFileSync(draft, payload, 'utf8');
        renameSync(draft, markerFile);
      }
      renameSync(oldDir, newDir);
      if (payload) ensureMarker(path.join(newDir, MOVE_MARKER), payload);
      return { status: 'moved' };
    } catch (error) {
      if (marker) {
        removeQuietly(draft);
        dropOwnMarker(markerFile, nonce);
      }
      failure = error;
      if (!isDir(oldDir)) break;
    }
  }
  if (!isDir(oldDir) && isDir(newDir)) return { status: 'none' };
  if (removedEmpty) {
    try {
      mkdirSync(newDir, { recursive: true });
    } catch {
      // Electron recreates it when needed
    }
  }
  return { status: 'failed', error: failure instanceof Error ? failure.message : String(failure) };
}

module.exports = { MOVE_MARKER, moveOldFolder };
