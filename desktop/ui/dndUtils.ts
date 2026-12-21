import type React from 'react';

export const DND_MIME_BLOCK = 'application/x-ace-block';
export const DND_MIME_PRESET = 'application/x-ace-preset';
export const DND_MIME_STAGE = 'application/x-ace-stage';
export const DND_MIME_SHOWCASE = 'application/x-ace-showcase';
export const DND_MIME_VIBE = 'application/x-ace-vibe';

const ALL_ACE_MIMES = [
  DND_MIME_BLOCK,
  DND_MIME_PRESET,
  DND_MIME_STAGE,
  DND_MIME_SHOWCASE,
  DND_MIME_VIBE,
  'text/plain',
] as const;

export function writeDndPayload(
  e: React.DragEvent,
  mime: string,
  data: Record<string, unknown>,
  effect: 'copy' | 'move' = 'copy',
): void {
  const dt = e.dataTransfer;
  if (!dt) return;
  try {
    dt.effectAllowed = effect;
  } catch {
    // Ignore restricted drag contexts
  }
  const serialized = JSON.stringify(data);
  try {
    dt.setData(mime, serialized);
  } catch {
    // Some environments only permit text/plain
  }
  try {
    dt.setData('text/plain', serialized);
  } catch {
    // Ignore
  }
}

function tryParseObject(raw: string): Record<string, unknown> | null {
  if (!raw || !raw.trim()) return null;
  try {
    const parsed: unknown = JSON.parse(raw);
    if (parsed && typeof parsed === 'object' && !Array.isArray(parsed)) {
      return parsed as Record<string, unknown>;
    }
  } catch {
    return null;
  }
  return null;
}

export function readDndPayload(e: React.DragEvent): Record<string, unknown> | null {
  const dt = e.dataTransfer;
  if (!dt) return null;
  for (const mime of ALL_ACE_MIMES) {
    try {
      const raw = dt.getData(mime);
      const parsed = tryParseObject(raw);
      if (parsed) return parsed;
    } catch {
      // Try next MIME
    }
  }
  return null;
}

export async function readDroppedTextFile(
  e: React.DragEvent,
  allowedExts: string[],
): Promise<{ name: string; ext: string; text: string } | null> {
  const files = e.dataTransfer?.files;
  if (!files || files.length === 0) return null;

  const normalizedAllowed = allowedExts.map((ext) => {
    const lower = ext.trim().toLowerCase();
    return lower.startsWith('.') ? lower : `.${lower}`;
  });

  for (let i = 0; i < files.length; i += 1) {
    const file = files[i];
    if (!file) continue;
    const dotIdx = file.name.lastIndexOf('.');
    const ext = dotIdx >= 0 ? file.name.slice(dotIdx).toLowerCase() : '';
    if (normalizedAllowed.length > 0 && !normalizedAllowed.includes(ext)) {
      continue;
    }
    try {
      const text = await file.text();
      return { name: file.name, ext, text };
    } catch {
      return null;
    }
  }

  return null;
}

export const AUDIO_FILE_EXTENSIONS = ['.mp3', '.mpga', '.wav', '.flac', '.ogg', '.m4a', '.aac'];

export function hasDraggedAudioFiles(e: React.DragEvent): boolean {
  const dt = e.dataTransfer;
  if (!dt) return false;
  return Array.from(dt.types || []).includes('Files');
}

export function getDroppedAudioFilePath(e: React.DragEvent): string | null {
  const files = e.dataTransfer?.files;
  if (!files || files.length === 0) return null;

  for (let i = 0; i < files.length; i += 1) {
    const file = files[i];
    if (!file || typeof file.name !== 'string') continue;
    const lowerName = file.name.toLowerCase();
    const isSupported = AUDIO_FILE_EXTENSIONS.some((ext) => lowerName.endsWith(ext));
    if (!isSupported) continue;
    const resolved =
      window.aceStudio?.getDroppedFilePath?.(file) ||
      (file as File & { path?: string }).path ||
      null;
    if (typeof resolved === 'string' && resolved.trim().length > 0) {
      return resolved;
    }
  }

  return null;
}

export function reorderList<T>(items: T[], fromIdx: number, toIdx: number): T[] {
  if (
    fromIdx < 0 ||
    fromIdx >= items.length ||
    toIdx < 0 ||
    toIdx >= items.length ||
    fromIdx === toIdx
  ) {
    return items.slice();
  }
  const next = items.slice();
  const [moved] = next.splice(fromIdx, 1);
  next.splice(toIdx, 0, moved);
  return next;
}
