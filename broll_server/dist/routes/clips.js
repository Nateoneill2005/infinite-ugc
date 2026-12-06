"use strict";
var __importDefault = (this && this.__importDefault) || function (mod) {
    return (mod && mod.__esModule) ? mod : { "default": mod };
};
Object.defineProperty(exports, "__esModule", { value: true });
exports.clipRoutes = void 0;
const express_1 = require("express");
const multer_1 = __importDefault(require("multer"));
const path_1 = __importDefault(require("path"));
const promises_1 = __importDefault(require("fs/promises"));
const uuid_1 = require("uuid");
const prisma_1 = require("../lib/prisma");
const ffmpeg_1 = require("../lib/ffmpeg");
exports.clipRoutes = (0, express_1.Router)();
// Bulk assign clip group
exports.clipRoutes.post('/bulk-group', async (req, res) => {
    try {
        const { clipIds, clipGroupId } = req.body;
        if (!Array.isArray(clipIds)) {
            return res.status(400).json({ error: 'clipIds required' });
        }
        const result = await prisma_1.prisma.clip.updateMany({
            where: { id: { in: clipIds } },
            data: { clipGroupId: clipGroupId || null }
        });
        res.json({ updated: result.count, clipGroupId: clipGroupId || null });
    }
    catch (error) {
        console.error('Error bulk-assigning clips:', error);
        res.status(500).json({ error: 'Failed to bulk-assign clips' });
    }
});
// Configure multer for video uploads
const storage = multer_1.default.diskStorage({
    destination: async (req, file, cb) => {
        const avatarId = req.params.avatarId || req.body.avatarId;
        const dir = path_1.default.join(__dirname, '../../storage/clips', avatarId);
        await promises_1.default.mkdir(dir, { recursive: true });
        cb(null, dir);
    },
    filename: (req, file, cb) => {
        const ext = path_1.default.extname(file.originalname);
        const filename = `${(0, uuid_1.v4)()}${ext}`;
        cb(null, filename);
    }
});
const upload = (0, multer_1.default)({
    storage,
    fileFilter: (req, file, cb) => {
        const allowedTypes = ['video/mp4', 'video/quicktime', 'video/webm', 'video/x-msvideo'];
        if (allowedTypes.includes(file.mimetype)) {
            cb(null, true);
        }
        else {
            cb(new Error('Invalid file type. Only video files are allowed.'));
        }
    },
    limits: {
        fileSize: 500 * 1024 * 1024 // 500MB max
    }
});
// Upload clip to avatar
exports.clipRoutes.post('/upload/:avatarId', upload.single('video'), async (req, res) => {
    try {
        if (!req.file) {
            return res.status(400).json({ error: 'No video file provided' });
        }
        const avatarId = req.params.avatarId;
        const type = req.body.type || 'broll';
        // Try to probe video for metadata (optional - works without FFmpeg)
        let videoInfo = { duration: 0, width: 0, height: 0 };
        try {
            videoInfo = await (0, ffmpeg_1.probeVideo)(req.file.path);
        }
        catch (probeErr) {
            console.warn('FFmpeg not available, skipping video probe:', probeErr);
        }
        // Get current max order
        const maxOrderClip = await prisma_1.prisma.clip.findFirst({
            where: { avatarId },
            orderBy: { order: 'desc' }
        });
        const nextOrder = (maxOrderClip?.order ?? -1) + 1;
        const { clipRelPath, uploadClipToCloud } = require('../../extensions/lib/clipStorage');
        const storedFilename = req.file.filename;
        const filepath = clipRelPath(avatarId, storedFilename);
        await uploadClipToCloud(req.file.path, avatarId, storedFilename);
        const clip = await prisma_1.prisma.clip.create({
            data: {
                avatarId,
                filename: storedFilename,
                filepath,
                duration: videoInfo.duration || null,
                width: videoInfo.width || null,
                height: videoInfo.height || null,
                type,
                order: nextOrder,
                trimEnd: videoInfo.duration || null
            }
        });
        res.status(201).json(clip);
    }
    catch (error) {
        console.error('Error uploading clip:', error);
        res.status(500).json({ error: 'Failed to upload clip' });
    }
});
// Get clip info
exports.clipRoutes.get('/:id', async (req, res) => {
    try {
        const clip = await prisma_1.prisma.clip.findUnique({
            where: { id: req.params.id }
        });
        if (!clip) {
            return res.status(404).json({ error: 'Clip not found' });
        }
        res.json(clip);
    }
    catch (error) {
        console.error('Error fetching clip:', error);
        res.status(500).json({ error: 'Failed to fetch clip' });
    }
});
// Update clip
exports.clipRoutes.put('/:id', async (req, res) => {
    try {
        const { type, order, trimStart, trimEnd, clipGroupId } = req.body;
        const data = { type, order, trimStart, trimEnd };
        if (clipGroupId !== undefined)
            data.clipGroupId = clipGroupId;
        const clip = await prisma_1.prisma.clip.update({
            where: { id: req.params.id },
            data
        });
        res.json(clip);
    }
    catch (error) {
        console.error('Error updating clip:', error);
        res.status(500).json({ error: 'Failed to update clip' });
    }
});
// Delete clip
exports.clipRoutes.delete('/:id', async (req, res) => {
    try {
        const clip = await prisma_1.prisma.clip.findUnique({
            where: { id: req.params.id }
        });
        if (!clip) {
            return res.status(404).json({ error: 'Clip not found' });
        }
        // Delete file from disk
        await promises_1.default.unlink(clip.filepath).catch(() => { });
        await prisma_1.prisma.clip.delete({
            where: { id: req.params.id }
        });
        res.status(204).send();
    }
    catch (error) {
        console.error('Error deleting clip:', error);
        res.status(500).json({ error: 'Failed to delete clip' });
    }
});
// Probe video info
exports.clipRoutes.get('/:id/info', async (req, res) => {
    try {
        const clip = await prisma_1.prisma.clip.findUnique({
            where: { id: req.params.id }
        });
        if (!clip) {
            return res.status(404).json({ error: 'Clip not found' });
        }
        const info = await (0, ffmpeg_1.probeVideo)(clip.filepath);
        res.json(info);
    }
    catch (error) {
        console.error('Error probing clip:', error);
        res.status(500).json({ error: 'Failed to probe clip' });
    }
});
// Upload intro/outro clip for avatar
exports.clipRoutes.post('/intro-outro/:avatarId', upload.single('video'), async (req, res) => {
    try {
        if (!req.file) {
            return res.status(400).json({ error: 'No video file provided' });
        }
        const { avatarId } = req.params;
        const { clipType } = req.body; // 'intro' or 'outro'
        if (!['intro', 'outro'].includes(clipType)) {
            return res.status(400).json({ error: 'clipType must be "intro" or "outro"' });
        }
        // Update avatar with intro/outro path
        const updateData = clipType === 'intro'
            ? { introPath: req.file.path }
            : { outroPath: req.file.path };
        const avatar = await prisma_1.prisma.avatar.update({
            where: { id: avatarId },
            data: updateData
        });
        res.json({
            success: true,
            path: req.file.path,
            avatar
        });
    }
    catch (error) {
        console.error('Error uploading intro/outro:', error);
        res.status(500).json({ error: 'Failed to upload intro/outro' });
    }
});
//# sourceMappingURL=clips.js.map