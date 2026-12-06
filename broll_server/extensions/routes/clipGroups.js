'use strict';

const express = require('express');
const { prisma } = require('../../dist/lib/prisma');
const { slugify } = require('../lib/batchPlanner');

const router = express.Router();

router.get('/avatar/:avatarId', async (req, res) => {
  try {
    const groups = await prisma.clipGroup.findMany({
      where: { avatarId: req.params.avatarId },
      include: { clips: true },
      orderBy: { createdAt: 'asc' },
    });
    res.json(
      groups.map((g) => ({
        id: g.id,
        avatarId: g.avatarId,
        name: g.name,
        slug: g.slug,
        description: g.description,
        clipCount: g.clips.length,
        byType: g.clips.reduce((acc, c) => {
          acc[c.type] = (acc[c.type] || 0) + 1;
          return acc;
        }, {}),
        createdAt: g.createdAt,
        updatedAt: g.updatedAt,
      })),
    );
  } catch (err) {
    res.status(500).json({ error: 'Failed to fetch groups' });
  }
});

router.post('/avatar/:avatarId', async (req, res) => {
  try {
    const name = (req.body.name || '').trim();
    if (!name) return res.status(400).json({ error: 'name required' });
    const slug = slugify(name);
    const group = await prisma.clipGroup.create({
      data: {
        avatarId: req.params.avatarId,
        name,
        slug,
        description: req.body.description || null,
      },
    });
    res.status(201).json({ ...group, clipCount: 0, byType: {} });
  } catch (err) {
    res.status(500).json({ error: err.message || 'Create failed' });
  }
});

router.patch('/:id', async (req, res) => {
  try {
    const group = await prisma.clipGroup.update({
      where: { id: req.params.id },
      data: {
        name: req.body.name,
        description: req.body.description,
      },
      include: { clips: true },
    });
    res.json({
      ...group,
      clipCount: group.clips.length,
      byType: group.clips.reduce((acc, c) => {
        acc[c.type] = (acc[c.type] || 0) + 1;
        return acc;
      }, {}),
    });
  } catch (err) {
    res.status(500).json({ error: 'Update failed' });
  }
});

router.delete('/:id', async (req, res) => {
  try {
    await prisma.clip.updateMany({ where: { clipGroupId: req.params.id }, data: { clipGroupId: null } });
    await prisma.clipGroup.delete({ where: { id: req.params.id } });
    res.status(204).send();
  } catch (err) {
    res.status(500).json({ error: 'Delete failed' });
  }
});

module.exports = router;
