'use strict';

const path = require('path');
const fs = require('fs/promises');
const fsSync = require('fs');

const STORAGE_ROOT = path.join(__dirname, '../../storage');

function storageModule() {
  try {
    return require('../../dist/utils/storage');
  } catch {
    return null;
  }
}

/** Disk filename for a clip row (UUID on disk; legacy rows may store original name). */
function clipDiskFilename(clip) {
  const fromPath = (clip.filepath || '').replace(/\\/g, '/').split('/').pop();
  if (fromPath && fromPath.includes('.')) return fromPath;
  return clip.filename;
}

function clipRelPath(avatarId, filename) {
  return `clips/${avatarId}/${filename}`;
}

function clipAbsPath(relOrAbs, avatarId, filename) {
  const diskName = filename || (relOrAbs && path.basename(String(relOrAbs).replace(/\\/g, '/')));
  if (diskName && avatarId) {
    const canonical = path.join(STORAGE_ROOT, clipRelPath(avatarId, diskName));
    if (fsSync.existsSync(canonical)) return canonical;
  }
  if (relOrAbs) {
    const normalized = String(relOrAbs).replace(/\\/g, '/');
    if (path.isAbsolute(relOrAbs) && fsSync.existsSync(relOrAbs)) return relOrAbs;
    const idx = normalized.indexOf('clips/');
    if (idx >= 0) {
      const candidate = path.join(STORAGE_ROOT, normalized.slice(idx));
      if (fsSync.existsSync(candidate)) return candidate;
    }
    if (!path.isAbsolute(relOrAbs)) {
      const candidate = path.join(STORAGE_ROOT, relOrAbs);
      if (fsSync.existsSync(candidate)) return candidate;
    }
  }
  if (diskName && avatarId) {
    return path.join(STORAGE_ROOT, clipRelPath(avatarId, diskName));
  }
  throw new Error('Cannot resolve clip path');
}

function supabaseObjectKey(avatarId, filename) {
  return `broll/clips/${avatarId}/${filename}`;
}

async function uploadClipToCloud(localPath, avatarId, filename) {
  const mod = storageModule();
  if (!mod?.isCloudStorage?.()) return;
  try {
    await mod.uploadFile(localPath, supabaseObjectKey(avatarId, filename));
  } catch (err) {
    // Local disk is canonical for dev/self-host; cloud is best-effort for Railway redeploys.
    console.warn(
      `clip cloud upload skipped (${avatarId}/${filename}): ${err.message || err}`,
    );
  }
}

async function downloadClipFromCloud(localPath, avatarId, filename) {
  const mod = storageModule();
  if (!mod?.isCloudStorage?.()) return false;
  await fs.mkdir(path.dirname(localPath), { recursive: true });
  await mod.downloadFile(supabaseObjectKey(avatarId, filename), localPath);
  return fsSync.existsSync(localPath);
}

const MIN_CLIP_BYTES = 1024;

async function assertClipFileReadable(abs, clip) {
  const stat = await fs.stat(abs);
  if (!stat.isFile() || stat.size < MIN_CLIP_BYTES) {
    throw new Error(
      `Clip file is missing or too small (${clip.id}, ${stat.size || 0} bytes). Re-upload the MP4.`,
    );
  }
  return abs;
}

/** Ensure clip MP4 exists on local disk; pull from Supabase when configured. */
async function ensureClipOnDisk(clip) {
  const filename = clipDiskFilename(clip);
  const abs = clipAbsPath(clip.filepath, clip.avatarId, filename);
  if (fsSync.existsSync(abs)) return assertClipFileReadable(abs, clip);
  const restored = await downloadClipFromCloud(abs, clip.avatarId, filename);
  if (restored) return assertClipFileReadable(abs, clip);
  throw new Error(`Clip file missing on disk: ${clip.id} (${filename}). Re-upload the clip.`);
}

/** Return clip with filepath resolved to a readable local absolute path. */
async function resolveClipForFfmpeg(clip) {
  const localPath = await ensureClipOnDisk(clip);
  return { ...clip, filepath: localPath };
}

async function resolveClipMapForFfmpeg(clipMap) {
  const resolved = new Map();
  for (const [id, clip] of clipMap.entries()) {
    resolved.set(id, await resolveClipForFfmpeg(clip));
  }
  return resolved;
}

module.exports = {
  STORAGE_ROOT,
  clipDiskFilename,
  clipRelPath,
  clipAbsPath,
  ensureClipOnDisk,
  resolveClipForFfmpeg,
  resolveClipMapForFfmpeg,
  uploadClipToCloud,
  downloadClipFromCloud,
};
