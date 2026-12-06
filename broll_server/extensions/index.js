'use strict';

const express = require('express');
const path = require('path');
const fs = require('fs/promises');
const fsSync = require('fs');
const autoEditRoutes = require('./routes/autoEdit');
const hooksRoutes = require('./routes/hooks');
const clipGroupsRoutes = require('./routes/clipGroups');
const captionsAnalyzeRoutes = require('./routes/captionsAnalyze');
const { clipRelPath, downloadClipFromCloud } = require('./lib/clipStorage');

/**
 * Hydrate clip files from Supabase when local disk is empty (Railway redeploy).
 * Must be registered before express.static('/storage').
 */
function mountStorageHydration(app) {
  app.get('/storage/clips/:avatarId/:filename', async (req, res, next) => {
    try {
      const localPath = path.join(
        __dirname,
        '../../storage',
        clipRelPath(req.params.avatarId, req.params.filename),
      );
      if (fsSync.existsSync(localPath)) return next();
      const ok = await downloadClipFromCloud(
        localPath,
        req.params.avatarId,
        req.params.filename,
      );
      if (ok) return next();
    } catch (err) {
      console.warn('storage hydrate:', err.message);
    }
    return next();
  });
}

/**
 * Mount Infinite UGC broll extensions onto an Express app.
 * Adds auto-edit batch, Snapchat caption analysis, hook bank, clip groups.
 */
function mountBrollExtensions(app) {
  mountStorageHydration(app);
  app.use('/api/auto-edit', autoEditRoutes);
  app.use('/api/hooks', hooksRoutes);
  app.use('/api/clip-groups', clipGroupsRoutes);
  app.use('/api/captions', captionsAnalyzeRoutes);
  console.log('✅ B-roll extensions mounted (Snapchat captions, auto-edit, hooks)');
}

module.exports = { mountBrollExtensions, mountStorageHydration };
