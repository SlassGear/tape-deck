import { execFileSync, spawnSync } from 'node:child_process';
import { existsSync, mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { fileURLToPath } from 'node:url';
import path from 'node:path';

const desktopDir = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const windows = process.platform === 'win32';
const env = { ...process.env };
delete env.WAYLAND_DISPLAY;
delete env.ELECTRON_RUN_AS_NODE;

const pwBin = path.join(desktopDir, 'node_modules', '.bin', windows ? 'playwright.cmd' : 'playwright');
const args = ['test', ...process.argv.slice(2)];

// Found with the real home: version managers look for their settings there.
if (!env.TAPE_DECK_PYTHON && !env.TAPE_DECK_TEST_EXECUTABLE) {
  const local = path.resolve(desktopDir, '..', '.venv', windows ? 'Scripts/python.exe' : 'bin/python');
  env.TAPE_DECK_PYTHON = existsSync(local)
    ? local
    : execFileSync(windows ? 'python' : 'python3', ['-c', 'import sys; print(sys.executable)'], { encoding: 'utf8' }).trim();
}
// The components and settings that all SG tools share must not be this computer's own.
const home = mkdtempSync(path.join(tmpdir(), 'tape-deck-e2e-'));
Object.assign(env, { HOME: home, USERPROFILE: home, SLASSGEAR_HOME: path.join(home, 'slassgear') });
for (const name of ['TAPE_DECK_HOME', 'XDG_CONFIG_HOME', 'XDG_DATA_HOME', 'XDG_CACHE_HOME']) delete env[name];

// TAPE_DECK_TEST_DISPLAY picks a fixed X display; otherwise xvfb-run looks for a free one.
const display = env.TAPE_DECK_TEST_DISPLAY ? ['-n', env.TAPE_DECK_TEST_DISPLAY] : ['-a'];
const options = { cwd: desktopDir, env, stdio: 'inherit', shell: windows };
const res =
  process.platform === 'linux'
    ? spawnSync('xvfb-run', [...display, '-s', '-screen 0 1440x920x24', pwBin, ...args], options)
    : spawnSync(pwBin, args, options);

rmSync(home, { recursive: true, force: true, maxRetries: 5 });
process.exit(res.status ?? 1);
