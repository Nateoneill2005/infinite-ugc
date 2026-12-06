"use strict";
var __importDefault = (this && this.__importDefault) || function (mod) {
    return (mod && mod.__esModule) ? mod : { "default": mod };
};
Object.defineProperty(exports, "__esModule", { value: true });
exports.generateRoutes = void 0;
const express_1 = require("express");
const path_1 = __importDefault(require("path"));
const promises_1 = __importDefault(require("fs/promises"));
const uuid_1 = require("uuid");
const prisma_1 = require("../lib/prisma");
const ffmpeg_1 = require("../lib/ffmpeg");
const telegram_1 = require("../utils/telegram");
exports.generateRoutes = (0, express_1.Router)();
const CAPTION_STYLES = [
    { name: 'Bold Center', position: 'center', fontColor: '#FFFFFF', bgColor: null, fontSize: 56 },
    { name: 'Box Top', position: 'top', fontColor: '#FFFFFF', bgColor: '#000000AA', fontSize: 48 },
    { name: 'Box Bottom', position: 'bottom', fontColor: '#FFFFFF', bgColor: '#000000AA', fontSize: 48 },
    { name: 'Neon Pink', position: 'center', fontColor: '#FF00FF', bgColor: null, fontSize: 52 },
    { name: 'Yellow Pop', position: 'bottom', fontColor: '#FFD700', bgColor: '#000000CC', fontSize: 50 },
];
// Generate videos for an avatar and distribute to usernames
exports.generateRoutes.post('/avatar/:avatarId', async (req, res) => {
    try {
        const { captions } = req.body; // Array of caption texts
        const avatar = await prisma_1.prisma.avatar.findUnique({
            where: { id: req.params.avatarId },
            include: {
                client: true,
                clips: { orderBy: { order: 'asc' } },
                usernames: true
            }
        });
        if (!avatar) {
            return res.status(404).json({ error: 'Avatar not found' });
        }
        if (avatar.clips.length === 0) {
            return res.status(400).json({ error: 'No clips uploaded for this avatar' });
        }
        if (avatar.usernames.length === 0) {
            return res.status(400).json({ error: 'No usernames added for this avatar' });
        }
        // How many videos to generate
        const videoCount = avatar.videoCount || 5;
        const captionList = captions || ['Check this out!', 'You need to see this', 'This is amazing', 'Watch till the end', 'Link in bio'];
        // Create generated video records
        const videos = [];
        for (let i = 0; i < videoCount; i++) {
            const captionText = captionList[i % captionList.length];
            const style = CAPTION_STYLES[i % CAPTION_STYLES.length];
            // Distribute evenly across usernames
            const username = avatar.usernames[i % avatar.usernames.length];
            const video = await prisma_1.prisma.generatedVideo.create({
                data: {
                    avatarId: avatar.id,
                    usernameId: username.id,
                    captionText,
                    captionStyle: style.name,
                    status: 'pending'
                }
            });
            videos.push({ video, style, username });
        }
        res.json({
            message: `Created ${videos.length} videos to generate`,
            videoCount: videos.length,
            videos: videos.map(v => ({
                id: v.video.id,
                caption: v.video.captionText,
                assignedTo: v.username.handle
            }))
        });
        // Process in background
        for (const { video, style } of videos) {
            try {
                await prisma_1.prisma.generatedVideo.update({
                    where: { id: video.id },
                    data: { status: 'rendering' }
                });
                const outputDir = path_1.default.join(__dirname, '../../storage/output', avatar.id);
                await promises_1.default.mkdir(outputDir, { recursive: true });
                const outputFilename = `video_${(0, uuid_1.v4)().slice(0, 8)}.mp4`;
                const outputPath = path_1.default.join(outputDir, outputFilename);
                const clips = avatar.clips.map(clip => ({
                    filepath: clip.filepath,
                    trimStart: clip.trimStart,
                    trimEnd: clip.trimEnd
                }));
                await (0, ffmpeg_1.renderVideo)({
                    clips,
                    caption: {
                        text: video.captionText,
                        fontFamily: 'Inter-Bold',
                        fontSize: style.fontSize,
                        fontColor: style.fontColor,
                        bgColor: style.bgColor || undefined,
                        position: style.position
                    },
                    outputPath
                });
                await prisma_1.prisma.generatedVideo.update({
                    where: { id: video.id },
                    data: { status: 'completed', outputPath }
                });
                // Send webhook if configured
                if (avatar.client?.webhookUrl) {
                    try {
                        await fetch(avatar.client.webhookUrl, {
                            method: 'POST',
                            headers: { 'Content-Type': 'application/json' },
                            body: JSON.stringify({
                                event: 'video_generated',
                                video: {
                                    id: video.id,
                                    captionText: video.captionText,
                                    outputPath,
                                    assignedUsername: video.usernameId
                                },
                                avatar: { id: avatar.id, name: avatar.name },
                                client: { id: avatar.client.id, name: avatar.client.name },
                                timestamp: new Date().toISOString()
                            })
                        });
                    }
                    catch (webhookErr) {
                        console.error('Webhook failed:', webhookErr);
                    }
                }
            }
            catch (err) {
                console.error(`Error generating video ${video.id}:`, err);
                (0, telegram_1.sendTelegramError)(err, {
                    route: 'POST /api/generate/avatar',
                    action: 'Rendering video',
                    avatarId: avatar.id,
                    details: `Video ID: ${video.id}, Caption: ${video.captionText}`
                });
                await prisma_1.prisma.generatedVideo.update({
                    where: { id: video.id },
                    data: { status: 'failed' }
                }).catch(() => { });
            }
        }
    }
    catch (error) {
        console.error('Error in video generation:', error);
        (0, telegram_1.sendTelegramError)(error, {
            route: 'POST /api/generate/avatar',
            action: 'Starting video generation',
            avatarId: req.params.avatarId
        });
        res.status(500).json({ error: 'Failed to start video generation' });
    }
});
// Get generation status for avatar
exports.generateRoutes.get('/avatar/:avatarId/status', async (req, res) => {
    try {
        const videos = await prisma_1.prisma.generatedVideo.findMany({
            where: { avatarId: req.params.avatarId },
            include: { username: true },
            orderBy: { createdAt: 'desc' }
        });
        const stats = {
            total: videos.length,
            pending: videos.filter(v => v.status === 'pending').length,
            planned: videos.filter(v => v.status === 'planned').length,
            rendering: videos.filter(v => v.status === 'rendering').length,
            completed: videos.filter(v => v.status === 'completed').length,
            failed: videos.filter(v => v.status === 'failed').length
        };
        res.json({ stats, videos });
    }
    catch (error) {
        console.error('Error fetching generation status:', error);
        res.status(500).json({ error: 'Failed to fetch status' });
    }
});
//# sourceMappingURL=generate.js.map