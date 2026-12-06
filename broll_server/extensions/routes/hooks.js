'use strict';

const express = require('express');
const { prisma } = require('../../dist/lib/prisma');
const { sanitizeHookList } = require('../lib/hookSanitizer');
const { chatCompletion } = require('../lib/llmClient');

const router = express.Router();

router.get('/:clientId', async (req, res) => {
  try {
    const entries = await prisma.hookBankEntry.findMany({
      where: { clientId: req.params.clientId },
      orderBy: { createdAt: 'desc' },
    });
    const seeds = entries.filter((e) => e.isSeed);
    const variants = entries.filter((e) => !e.isSeed);
    res.json({ clientId: req.params.clientId, seeds, variants, total: entries.length });
  } catch (err) {
    res.status(500).json({ error: 'Failed to load hooks' });
  }
});

router.post('/:clientId/bulk', async (req, res) => {
  try {
    const texts = Array.isArray(req.body.texts) ? req.body.texts : [];
    const { accepted, rejected } = sanitizeHookList(texts);
    let created = 0;
    for (const text of accepted) {
      await prisma.hookBankEntry.create({
        data: { clientId: req.params.clientId, text, isSeed: true },
      });
      created++;
    }
    res.json({ created, rejected });
  } catch (err) {
    res.status(500).json({ error: 'Bulk create failed' });
  }
});

router.delete('/:clientId/:entryId', async (req, res) => {
  try {
    await prisma.hookBankEntry.delete({ where: { id: req.params.entryId } });
    res.status(204).send();
  } catch (err) {
    res.status(500).json({ error: 'Delete failed' });
  }
});

router.post('/:clientId/variants', async (req, res) => {
  try {
    const count = Math.max(1, Math.min(30, Number(req.body.count) || 10));
    const seeds = await prisma.hookBankEntry.findMany({
      where: { clientId: req.params.clientId, isSeed: true },
      take: 5,
    });
    const seedTexts = seeds.map((s) => s.text);
    const system = `You write viral short-form hook captions. Lowercase, casual, no corporate words. Return JSON only: {"variants":["..."]}`;
    const user = `Generate ${count} hook variants inspired by:\n${seedTexts.join('\n')}\nContext: ${req.body.clientContext || 'UGC ads'}\nStyle: ${req.body.styleNotes || 'Snapchat/TikTok overlay hooks'}`;
    const { text, model } = await chatCompletion({ system, user, temperature: 0.9 });
    const match = text.match(/\{[\s\S]*\}/);
    let raw = [];
    if (match) {
      try {
        raw = JSON.parse(match[0]).variants || [];
      } catch {
        raw = [];
      }
    }
    const { accepted, rejected } = sanitizeHookList(raw);
    const variants = [];
    for (const t of accepted.slice(0, count)) {
      const row = await prisma.hookBankEntry.create({
        data: {
          clientId: req.params.clientId,
          text: t,
          isSeed: false,
          parentId: seeds[0]?.id || null,
        },
      });
      variants.push(row);
    }
    res.json({ requested: count, generated: variants.length, model, variants, rejected });
  } catch (err) {
    res.status(500).json({ error: err.message || 'Variant generation failed' });
  }
});

module.exports = router;
