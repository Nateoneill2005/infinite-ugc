"use strict";
var __importDefault = (this && this.__importDefault) || function (mod) {
    return (mod && mod.__esModule) ? mod : { "default": mod };
};
Object.defineProperty(exports, "__esModule", { value: true });
const express_1 = require("express");
const client_1 = require("@prisma/client");
const path_1 = __importDefault(require("path"));
const fs_1 = __importDefault(require("fs"));
const https_1 = __importDefault(require("https"));
const http_1 = __importDefault(require("http"));
const child_process_1 = require("child_process");
const telegram_1 = require("../utils/telegram");
const router = (0, express_1.Router)();
const prisma = new client_1.PrismaClient();
const STORAGE_DIR = path_1.default.join(process.cwd(), 'storage');
// Incoming webhook - receive video from AI UGC generator
router.post('/receive/:avatarId', async (req, res) => {
    try {
        const { avatarId } = req.params;
        const { videoUrl, metadata } = req.body;
        if (!videoUrl) {
            return res.status(400).json({ error: 'videoUrl is required' });
        }
        // Verify avatar exists
        const avatar = await prisma.avatar.findUnique({
            where: { id: avatarId },
            include: { client: true }
        });
        if (!avatar) {
            return res.status(404).json({ error: 'Avatar not found' });
        }
        // Create incoming video record
        const incomingVideo = await prisma.incomingVideo.create({
            data: {
                avatarId,
                sourceUrl: videoUrl,
                metadata: metadata ? JSON.stringify(metadata) : null,
                status: 'pending'
            }
        });
        // Process in background
        processIncomingVideo(incomingVideo.id, avatar, videoUrl);
        res.json({
            success: true,
            message: 'Video received, processing started',
            videoId: incomingVideo.id
        });
    }
    catch (err) {
        console.error('Webhook receive error:', err);
        (0, telegram_1.sendTelegramError)(err, {
            route: 'POST /api/webhook/receive',
            action: 'Receiving incoming video',
            avatarId: req.params.avatarId
        });
        res.status(500).json({ error: 'Failed to receive video' });
    }
});
// Get status of incoming video
router.get('/status/:videoId', async (req, res) => {
    try {
        const video = await prisma.incomingVideo.findUnique({
            where: { id: req.params.videoId },
            include: { avatar: { include: { client: true } } }
        });
        if (!video) {
            return res.status(404).json({ error: 'Video not found' });
        }
        res.json(video);
    }
    catch (err) {
        res.status(500).json({ error: 'Failed to get status' });
    }
});
// List incoming videos for avatar
router.get('/incoming/:avatarId', async (req, res) => {
    try {
        const videos = await prisma.incomingVideo.findMany({
            where: { avatarId: req.params.avatarId },
            orderBy: { createdAt: 'desc' }
        });
        res.json(videos);
    }
    catch (err) {
        res.status(500).json({ error: 'Failed to list videos' });
    }
});
async function processIncomingVideo(videoId, avatar, videoUrl) {
    const incomingDir = path_1.default.join(STORAGE_DIR, 'incoming', avatar.id);
    const outputDir = path_1.default.join(STORAGE_DIR, 'processed', avatar.id);
    fs_1.default.mkdirSync(incomingDir, { recursive: true });
    fs_1.default.mkdirSync(outputDir, { recursive: true });
    try {
        // Update status to processing
        await prisma.incomingVideo.update({
            where: { id: videoId },
            data: { status: 'processing' }
        });
        // Download the video
        const inputPath = path_1.default.join(incomingDir, `${videoId}.mp4`);
        await downloadFile(videoUrl, inputPath);
        // Update with source path
        await prisma.incomingVideo.update({
            where: { id: videoId },
            data: { sourcePath: inputPath }
        });
        // Check if we have intro/outro to add
        const hasIntro = avatar.introPath && fs_1.default.existsSync(avatar.introPath);
        const hasOutro = avatar.outroPath && fs_1.default.existsSync(avatar.outroPath);
        let outputPath = inputPath; // Default: no processing needed
        if (hasIntro || hasOutro) {
            // Concatenate intro + video + outro using FFmpeg
            outputPath = path_1.default.join(outputDir, `${videoId}_final.mp4`);
            await concatenateVideos(avatar.introPath, inputPath, avatar.outroPath, outputPath);
        }
        else {
            // Just copy to output
            outputPath = path_1.default.join(outputDir, `${videoId}_final.mp4`);
            fs_1.default.copyFileSync(inputPath, outputPath);
        }
        // Update as completed
        await prisma.incomingVideo.update({
            where: { id: videoId },
            data: {
                status: 'completed',
                outputPath
            }
        });
        // Send webhook to content poster if configured
        if (avatar.client.webhookUrl) {
            await sendWebhook(avatar.client.webhookUrl, {
                event: 'video_processed',
                videoId,
                avatarId: avatar.id,
                avatarName: avatar.name,
                clientId: avatar.client.id,
                clientName: avatar.client.name,
                outputPath,
                status: 'completed'
            });
        }
        console.log(`✅ Processed incoming video: ${videoId}`);
    }
    catch (err) {
        console.error(`❌ Failed to process video ${videoId}:`, err);
        (0, telegram_1.sendTelegramError)(err, {
            route: 'processIncomingVideo',
            action: 'Processing incoming video',
            avatarId: avatar.id,
            details: `Video ID: ${videoId}, URL: ${videoUrl}`
        });
        await prisma.incomingVideo.update({
            where: { id: videoId },
            data: { status: 'failed' }
        });
    }
}
function downloadFile(url, destPath) {
    return new Promise((resolve, reject) => {
        const file = fs_1.default.createWriteStream(destPath);
        const protocol = url.startsWith('https') ? https_1.default : http_1.default;
        protocol.get(url, (response) => {
            if (response.statusCode === 302 || response.statusCode === 301) {
                // Follow redirect
                downloadFile(response.headers.location, destPath).then(resolve).catch(reject);
                return;
            }
            response.pipe(file);
            file.on('finish', () => {
                file.close();
                resolve();
            });
        }).on('error', (err) => {
            fs_1.default.unlink(destPath, () => { });
            reject(err);
        });
    });
}
function concatenateVideos(introPath, mainPath, outroPath, outputPath) {
    return new Promise((resolve, reject) => {
        // Create concat file list
        const concatDir = path_1.default.dirname(outputPath);
        const concatFile = path_1.default.join(concatDir, `concat_${Date.now()}.txt`);
        let fileList = '';
        if (introPath && fs_1.default.existsSync(introPath)) {
            fileList += `file '${introPath.replace(/\\/g, '/')}'\n`;
        }
        fileList += `file '${mainPath.replace(/\\/g, '/')}'\n`;
        if (outroPath && fs_1.default.existsSync(outroPath)) {
            fileList += `file '${outroPath.replace(/\\/g, '/')}'\n`;
        }
        fs_1.default.writeFileSync(concatFile, fileList);
        const ffmpeg = (0, child_process_1.spawn)('ffmpeg', [
            '-y',
            '-f', 'concat',
            '-safe', '0',
            '-i', concatFile,
            '-c', 'copy',
            outputPath
        ]);
        ffmpeg.on('close', (code) => {
            fs_1.default.unlinkSync(concatFile); // Clean up
            if (code === 0) {
                resolve();
            }
            else {
                reject(new Error(`FFmpeg exited with code ${code}`));
            }
        });
        ffmpeg.on('error', reject);
    });
}
async function sendWebhook(url, data) {
    try {
        const response = await fetch(url, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(data)
        });
        console.log(`Webhook sent to ${url}: ${response.status}`);
    }
    catch (err) {
        console.error(`Failed to send webhook to ${url}:`, err);
    }
}
exports.default = router;
//# sourceMappingURL=webhook.js.map