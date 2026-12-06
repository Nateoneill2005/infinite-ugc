'use strict';

const express = require('express');
const { prisma } = require('../../dist/lib/prisma');
const { analyzeClipForCaptions } = require('../lib/captionAnalyzer');
const { sanitizeHookList } = require('../lib/hookSanitizer');
const { chatCompletion } = require('../lib/llmClient');
const { buildCombos, buildPlanFromCombo, resolveHookCaption } = require('../lib/batchPlanner');
const { renderEditPlan } = require('../lib/planRenderer');
const { resolveClipMapForFfmpeg, ensureClipOnDisk } = require('../lib/clipStorage');
const path = require('path');
const { v4: uuidv4 } = require('uuid');const router = express.Router();

router.post('/:avatarId/plan', async (req, res) => {
  try {
    const avatar = await prisma.avatar.findUnique({
      where: { id: req.params.avatarId },
      include: { clips: true, client: { include: { hookBank: true } } },
    });
    if (!avatar) return res.status(404).json({ error: 'Avatar not found' });
    const hooks = avatar.clips.filter((c) => c.type === 'hook');
    const brolls = avatar.clips.filter((c) => c.type === 'broll');
    const ctas = avatar.clips.filter((c) => c.type === 'cta');
    if (!hooks.length || !brolls.length || !ctas.length) {
      return res.status(400).json({ error: 'Need hook, broll, and cta clips' });
    }
    const combo = buildCombos(hooks, brolls, ctas, avatar.brollsPerVideo || 1)[0];
    const { hookCaption, captionAlternatives } = await resolveHookCaption({
      hookClip: combo.hook,
      hookBankEntries: avatar.client?.hookBank || [],
      comboIndex: 0,
      analyzeVideos: true,
      brief: req.body.brief,
      captionVariantsPerVideo: 3,
    });
    const plan = buildPlanFromCombo(combo, hookCaption);
    plan.captionAlternatives = captionAlternatives;
    plan.reasoning = req.body.brief
      ? `Single plan for brief: ${req.body.brief}`
      : plan.reasoning;

    const gv = await prisma.generatedVideo.create({
      data: {
        avatarId: avatar.id,
        captionText: hookCaption,
        captionStyle: 'snapchat',
        status: 'planned',
        planStatus: 'pending_review',
        editPlan: JSON.stringify(plan),
        planModel: 'snapchat-analyzer',
        planReasoning: plan.reasoning,
        planCreatedAt: new Date(),
      },
    });

    res.json({
      ok: true,
      generatedVideoId: gv.id,
      model: 'snapchat-analyzer',
      traceId: uuidv4().slice(0, 8),
      plan,
    });
  } catch (err) {
    console.error('auto-edit plan:', err);
    res.status(500).json({ error: err.message || 'Plan failed' });
  }
});

router.post('/:avatarId/batch', async (req, res) => {
  try {
    const captionVariantsPerVideo = Math.max(1, Math.min(5, Number(req.body.captionVariantsPerVideo) || 1));
    const analyzeVideos = req.body.analyzeVideos !== false;
    const generateAll = req.body.all === true || Number(req.body.count) === 0;

    const avatar = await prisma.avatar.findUnique({
      where: { id: req.params.avatarId },
      include: { clips: true, client: { include: { hookBank: { orderBy: { timesUsed: 'asc' } } } } },
    });
    if (!avatar) return res.status(404).json({ error: 'Avatar not found' });

    const hooks = avatar.clips.filter((c) => c.type === 'hook');
    let brolls = avatar.clips.filter((c) => c.type === 'broll');
    let ctas = avatar.clips.filter((c) => c.type === 'cta');
    if (!brolls.length) {
      return res.status(400).json({ error: 'Add at least one b-roll clip' });
    }
    // Simple mode: reuse b-roll when hook/cta video libraries are empty.
    const hookClips = hooks.length ? hooks : [brolls[0]];
    const ctaClips = ctas.length ? ctas : [brolls[brolls.length - 1]];
    const combos = buildCombos(hookClips, brolls, ctaClips, avatar.brollsPerVideo || 1);
    if (!combos.length) {
      return res.status(400).json({ error: 'No valid hook Ã— broll Ã— cta combos' });
    }

    const requested = generateAll ? combos.length : Number(req.body.count) || combos.length;
    const count = Math.max(1, Math.min(combos.length, requested));

    const videos = [];
    const slice = combos.slice(0, count);

    for (let i = 0; i < slice.length; i++) {
      const combo = slice[i];
      const { hookCaption, captionAlternatives } = await resolveHookCaption({
        hookClip: combo.hook,
        hookBankEntries: avatar.client?.hookBank || [],
        comboIndex: i,
        analyzeVideos,
        brief: req.body.brief,
        captionVariantsPerVideo,
      });

      const plan = buildPlanFromCombo(combo, hookCaption);
      plan.captionAlternatives = captionAlternatives;

      const gv = await prisma.generatedVideo.create({
        data: {
          avatarId: avatar.id,
          captionText: hookCaption,
          captionStyle: 'snapchat',
          status: 'planned',
          planStatus: 'approved',
          editPlan: JSON.stringify(plan),
          planModel: analyzeVideos ? 'snapchat-vision' : 'hook-bank',
          planReasoning: plan.reasoning,
          planCreatedAt: new Date(),
        },
      });

      videos.push({
        id: gv.id,
        captionText: hookCaption,
        status: gv.status,
        plan,
      });
    }

    res.json({
      ok: true,
      generated: videos.length,
      availableCombos: combos.length,
      videos,
    });
  } catch (err) {
    console.error('batch:', err);
    res.status(500).json({ error: err.message || 'Batch failed' });
  }
});

router.post('/:generatedVideoId/render', async (req, res) => {
  try {
    const gv = await prisma.generatedVideo.findUnique({
      where: { id: req.params.generatedVideoId },
      include: { avatar: true },
    });
    if (!gv) return res.status(404).json({ error: 'Video not found' });
    if (gv.status === 'completed' && gv.outputPath) {
      return res.json({ ok: true, outputPath: gv.outputPath, cached: true });
    }
    if (!gv.editPlan) return res.status(400).json({ error: 'No edit plan' });

    const plan = JSON.parse(gv.editPlan);
    const clips = await prisma.clip.findMany({ where: { avatarId: gv.avatarId } });
    let clipMap;
    try {
      clipMap = await resolveClipMapForFfmpeg(new Map(clips.map((c) => [c.id, c])));
    } catch (resolveErr) {
      return res.status(422).json({
        error:
          'Source clip files are missing on the server (often after a redeploy). Re-upload your b-roll clips and generate again.',
        detail: resolveErr.message,
      });
    }

    const outDir = path.join(__dirname, '../../storage/output', gv.avatarId);
    const outRel = `output/${gv.avatarId}/video_${uuidv4().slice(0, 8)}.mp4`;
    const outPath = path.join(__dirname, '../../storage', outRel);

    await prisma.generatedVideo.update({
      where: { id: gv.id },
      data: { status: 'rendering' },
    });

    const introPath = gv.avatar.introEnabled ? gv.avatar.introPath : null;
    const outroPath = gv.avatar.outroEnabled ? gv.avatar.outroPath : null;

    await renderEditPlan({
      plan,
      clipMap,
      outputPath: outPath,
      introPath,
      outroPath,
    });

    await prisma.generatedVideo.update({
      where: { id: gv.id },
      data: { status: 'completed', outputPath: outRel },
    });

    res.json({ ok: true, outputPath: outRel, cached: false });
  } catch (err) {
    console.error('render:', err);
    if (err.ffmpegStderr) console.error('ffmpeg stderr:', err.ffmpegStderr);
    await prisma.generatedVideo.update({
      where: { id: req.params.generatedVideoId },
      data: { status: 'failed' },
    }).catch(() => {});    const summary = err.ffmpegSummary || err.message || 'Render failed';
    const status = renderFailureStatus(err);
    res.status(status).json({
      error: err.message || 'Render failed',
      detail: summary,
      hint: /matches no streams|:a\]/.test(summary)
        ? 'One or more clips have no usable audio track; re-export as H.264 MP4 with AAC audio (or video-only).'
        : /font|drawtext|filtergraph|evaluating the expression|parsing filter/i.test(summary)
          ? 'Caption overlay failed (font or caption text). Try a shorter hook without special characters, or re-render after deploy.'
          : /zero-duration|too small|Re-upload/i.test(summary)
            ? 'Re-upload the affected clip as a standard MP4.'
            : undefined,
    });
  }
});

router.post('/:generatedVideoId/reject', async (req, res) => {
  try {
    await prisma.generatedVideo.update({
      where: { id: req.params.generatedVideoId },
      data: { planStatus: 'rejected', status: 'cancelled' },
    });
    res.json({ ok: true });
  } catch (err) {
    res.status(500).json({ error: 'Reject failed' });
  }
});

router.get('/:avatarId/plans', async (req, res) => {
  try {
    const rows = await prisma.generatedVideo.findMany({
      where: { avatarId: req.params.avatarId, editPlan: { not: null } },
      orderBy: { createdAt: 'desc' },
      take: 50,
    });
    res.json(
      rows.map((r) => ({
        id: r.id,
        captionText: r.captionText,
        status: r.status,
        planStatus: r.planStatus,
        planModel: r.planModel,
        planReasoning: r.planReasoning,
        planCreatedAt: r.planCreatedAt,
        outputPath: r.outputPath,
        createdAt: r.createdAt,
        plan: r.editPlan ? JSON.parse(r.editPlan) : null,
      })),
    );
  } catch (err) {
    res.status(500).json({ error: 'Failed to list plans' });
  }
});

/** Update caption on a planned video (pick variant). */
router.patch('/:generatedVideoId/caption', async (req, res) => {
  try {
    const { captionText } = req.body;
    if (!captionText) return res.status(400).json({ error: 'captionText required' });
    const gv = await prisma.generatedVideo.findUnique({ where: { id: req.params.generatedVideoId } });
    if (!gv?.editPlan) return res.status(404).json({ error: 'Plan not found' });
    const plan = JSON.parse(gv.editPlan);
    plan.hookCaption = captionText;
    if (plan.captions?.[0]) plan.captions[0].text = captionText;
    await prisma.generatedVideo.update({
      where: { id: gv.id },
      data: { captionText, editPlan: JSON.stringify(plan) },
    });
    res.json({ ok: true, plan });
  } catch (err) {
    res.status(500).json({ error: 'Update failed' });
  }
});

/** Regenerate caption suggestions for an existing plan's hook clip. */
router.post('/:generatedVideoId/caption-suggest', async (req, res) => {
  try {
    const gv = await prisma.generatedVideo.findUnique({
      where: { id: req.params.generatedVideoId },
      include: { avatar: { include: { clips: true } } },
    });
    if (!gv?.editPlan) return res.status(404).json({ error: 'Plan not found' });
    const plan = JSON.parse(gv.editPlan);
    const hookClipId = plan.clips?.[0]?.clipId;
    const hookClip = gv.avatar.clips.find((c) => c.id === hookClipId);
    if (!hookClip) return res.status(400).json({ error: 'Hook clip missing' });

    const localVideoPath = await ensureClipOnDisk(hookClip);
    const result = await analyzeClipForCaptions({
      videoPath: localVideoPath,
      count: Number(req.body.count) || 5,
      brief: req.body.brief,
      avoid: plan.captionAlternatives || [gv.captionText],
    });

    plan.captionAlternatives = result.captions;
    await prisma.generatedVideo.update({
      where: { id: gv.id },
      data: { editPlan: JSON.stringify(plan) },
    });

    res.json({ ok: true, captions: result.captions, model: result.model, sceneDescription: result.sceneDescription });
  } catch (err) {
    res.status(500).json({ error: err.message || 'Suggest failed' });
  }
});

module.exports = router;


