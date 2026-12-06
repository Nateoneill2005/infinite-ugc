'use strict';

const express = require('express');
const { prisma } = require('../../dist/lib/prisma');
const { analyzeClipForCaptions } = require('../lib/captionAnalyzer');
const { ensureClipOnDisk } = require('../lib/clipStorage');

const router = express.Router();

/** Analyze a clip by ID and return Snapchat hook suggestions. */
router.post('/analyze', async (req, res) => {
  try {
    const { clipId, count = 5, brief, avatarId } = req.body;
    let videoPath = null;
    let bankSample = [];

    if (clipId) {
      const clip = await prisma.clip.findUnique({
        where: { id: clipId },
        include: { avatar: { include: { client: { include: { hookBank: { take: 8 } } } } } },
      });
      if (!clip) return res.status(404).json({ error: 'Clip not found' });
      videoPath = await ensureClipOnDisk(clip);
      bankSample = clip.avatar?.client?.hookBank?.map((h) => h.text) || [];
    } else if (avatarId) {
      const hook = await prisma.clip.findFirst({
        where: { avatarId, type: 'hook' },
        include: { avatar: { include: { client: { include: { hookBank: { take: 8 } } } } } },
      });
      if (!hook) return res.status(404).json({ error: 'No hook clip for avatar' });
      videoPath = await ensureClipOnDisk(hook);
      bankSample = hook.avatar?.client?.hookBank?.map((h) => h.text) || [];
    } else {
      return res.status(400).json({ error: 'clipId or avatarId required' });
    }

    const result = await analyzeClipForCaptions({
      videoPath,
      count: Math.min(8, Math.max(3, Number(count) || 5)),
      brief,
      hookBankSample: bankSample,
    });

    if (avatarId || clipId) {
      const avId = avatarId || (await prisma.clip.findUnique({ where: { id: clipId } }))?.avatarId;
      if (avId) {
        await Promise.all(
          result.captions.map((text) =>
            prisma.captionSuggestion.create({
              data: { avatarId: avId, text, tone: 'snapchat' },
            }),
          ),
        );
      }
    }

    res.json({
      ok: true,
      captions: result.captions,
      rejected: result.rejected,
      model: result.model,
      sceneDescription: result.sceneDescription,
      transcript: result.transcript,
    });
  } catch (err) {
    console.error('caption analyze:', err);
    res.status(500).json({ error: err.message || 'Analysis failed' });
  }
});

router.get('/suggestions/:avatarId', async (req, res) => {
  try {
    const rows = await prisma.captionSuggestion.findMany({
      where: { avatarId: req.params.avatarId },
      orderBy: { createdAt: 'desc' },
      take: 30,
    });
    res.json(rows);
  } catch (err) {
    res.status(500).json({ error: 'Failed to fetch suggestions' });
  }
});

module.exports = router;
