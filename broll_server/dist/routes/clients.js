"use strict";
var __importDefault = (this && this.__importDefault) || function (mod) {
    return (mod && mod.__esModule) ? mod : { "default": mod };
};
Object.defineProperty(exports, "__esModule", { value: true });
exports.clientRoutes = void 0;
const express_1 = require("express");
const prisma_1 = require("../lib/prisma");
const path_1 = __importDefault(require("path"));
const promises_1 = __importDefault(require("fs/promises"));
exports.clientRoutes = (0, express_1.Router)();
// Get all clients with avatars and usernames
exports.clientRoutes.get('/', async (req, res) => {
    try {
        const clients = await prisma_1.prisma.client.findMany({
            include: {
                avatars: {
                    include: {
                        usernames: true,
                        clips: true,
                        generatedVideos: true
                    }
                }
            },
            orderBy: { createdAt: 'desc' }
        });
        res.json(clients);
    }
    catch (error) {
        console.error('Error fetching clients:', error);
        res.status(500).json({ error: 'Failed to fetch clients' });
    }
});
// Create client
exports.clientRoutes.post('/', async (req, res) => {
    try {
        const { name, webhookUrl } = req.body;
        const client = await prisma_1.prisma.client.create({
            data: { name, webhookUrl }
        });
        res.status(201).json(client);
    }
    catch (error) {
        console.error('Error creating client:', error);
        res.status(500).json({ error: 'Failed to create client' });
    }
});
// Delete client
exports.clientRoutes.delete('/:id', async (req, res) => {
    try {
        await prisma_1.prisma.client.delete({ where: { id: req.params.id } });
        res.status(204).send();
    }
    catch (error) {
        console.error('Error deleting client:', error);
        res.status(500).json({ error: 'Failed to delete client' });
    }
});
// === AVATARS ===
// Create avatar for client
exports.clientRoutes.post('/:clientId/avatars', async (req, res) => {
    try {
        const { name, description, videoCount } = req.body;
        const avatar = await prisma_1.prisma.avatar.create({
            data: {
                clientId: req.params.clientId,
                name,
                description,
                videoCount: videoCount || 5
            }
        });
        // Create storage directory
        const storageDir = path_1.default.join(__dirname, '../../storage/clips', avatar.id);
        await promises_1.default.mkdir(storageDir, { recursive: true });
        res.status(201).json(avatar);
    }
    catch (error) {
        console.error('Error creating avatar:', error);
        res.status(500).json({ error: 'Failed to create avatar' });
    }
});
// Get avatar with all data
exports.clientRoutes.get('/avatars/:id', async (req, res) => {
    try {
        const avatar = await prisma_1.prisma.avatar.findUnique({
            where: { id: req.params.id },
            include: {
                client: true,
                usernames: true,
                clips: { orderBy: { order: 'asc' } },
                generatedVideos: { include: { username: true } }
            }
        });
        if (!avatar) {
            return res.status(404).json({ error: 'Avatar not found' });
        }
        res.json(avatar);
    }
    catch (error) {
        console.error('Error fetching avatar:', error);
        res.status(500).json({ error: 'Failed to fetch avatar' });
    }
});
// Update avatar (including videoCount, introPath, outroPath)
exports.clientRoutes.put('/avatars/:id', async (req, res) => {
    try {
        const { name, description, videoCount, introPath, outroPath, brollsPerVideo, introEnabled, outroEnabled } = req.body;
        const data = { name, description, videoCount, introPath, outroPath };
        if (brollsPerVideo !== undefined)
            data.brollsPerVideo = Math.max(1, Math.min(3, Number(brollsPerVideo) || 1));
        if (introEnabled !== undefined)
            data.introEnabled = Boolean(introEnabled);
        if (outroEnabled !== undefined)
            data.outroEnabled = Boolean(outroEnabled);
        const avatar = await prisma_1.prisma.avatar.update({
            where: { id: req.params.id },
            data
        });
        res.json(avatar);
    }
    catch (error) {
        console.error('Error updating avatar:', error);
        res.status(500).json({ error: 'Failed to update avatar' });
    }
});
// Delete avatar
exports.clientRoutes.delete('/avatars/:id', async (req, res) => {
    try {
        await prisma_1.prisma.avatar.delete({ where: { id: req.params.id } });
        res.status(204).send();
    }
    catch (error) {
        console.error('Error deleting avatar:', error);
        res.status(500).json({ error: 'Failed to delete avatar' });
    }
});
// === USERNAMES ===
// Add username to avatar
exports.clientRoutes.post('/avatars/:avatarId/usernames', async (req, res) => {
    try {
        const { handle, platform } = req.body;
        const username = await prisma_1.prisma.username.create({
            data: {
                avatarId: req.params.avatarId,
                handle,
                platform: platform || 'instagram'
            }
        });
        res.status(201).json(username);
    }
    catch (error) {
        console.error('Error creating username:', error);
        res.status(500).json({ error: 'Failed to create username' });
    }
});
// Delete username
exports.clientRoutes.delete('/usernames/:id', async (req, res) => {
    try {
        await prisma_1.prisma.username.delete({ where: { id: req.params.id } });
        res.status(204).send();
    }
    catch (error) {
        console.error('Error deleting username:', error);
        res.status(500).json({ error: 'Failed to delete username' });
    }
});
//# sourceMappingURL=clients.js.map