"use strict";
var __importDefault = (this && this.__importDefault) || function (mod) {
    return (mod && mod.__esModule) ? mod : { "default": mod };
};
Object.defineProperty(exports, "__esModule", { value: true });
exports.renderRoutes = void 0;
const express_1 = require("express");
const path_1 = __importDefault(require("path"));
const promises_1 = __importDefault(require("fs/promises"));
const uuid_1 = require("uuid");
const prisma_1 = require("../lib/prisma");
const ffmpeg_1 = require("../lib/ffmpeg");
exports.renderRoutes = (0, express_1.Router)();
// Send webhook notification when render completes
async function sendWebhook(webhookUrl, payload) {
    try {
        const response = await fetch(webhookUrl, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });
        console.log(`Webhook sent to ${webhookUrl}: ${response.status}`);
        return response.ok;
    }
    catch (error) {
        console.error('Webhook failed:', error);
        return false;
    }
}
// Render a variant
exports.renderRoutes.post('/variant/:variantId', async (req, res) => {
    try {
        const variant = await prisma_1.prisma.variant.findUnique({
            where: { id: req.params.variantId },
            include: {
                project: {
                    include: {
                        clips: { orderBy: { order: 'asc' } },
                        avatar: {
                            include: {
                                page: {
                                    include: { client: true }
                                }
                            }
                        }
                    }
                }
            }
        });
        if (!variant) {
            return res.status(404).json({ error: 'Variant not found' });
        }
        // Update status to rendering
        await prisma_1.prisma.variant.update({
            where: { id: variant.id },
            data: { status: 'rendering' }
        });
        // Prepare output path
        const outputDir = path_1.default.join(__dirname, '../../storage/output', variant.projectId);
        await promises_1.default.mkdir(outputDir, { recursive: true });
        const outputFilename = `${variant.name.replace(/[^a-z0-9]/gi, '_')}_${(0, uuid_1.v4)().slice(0, 8)}.mp4`;
        const outputPath = path_1.default.join(outputDir, outputFilename);
        // Prepare clips for rendering
        const clips = variant.project.clips.map(clip => ({
            filepath: clip.filepath,
            trimStart: clip.trimStart,
            trimEnd: clip.trimEnd
        }));
        // Render video
        await (0, ffmpeg_1.renderVideo)({
            clips,
            caption: {
                text: variant.captionText,
                fontFamily: variant.fontFamily,
                fontSize: variant.fontSize,
                fontColor: variant.fontColor,
                bgColor: variant.bgColor || undefined,
                position: variant.position
            },
            outputPath
        });
        // Update variant with output path
        const updatedVariant = await prisma_1.prisma.variant.update({
            where: { id: variant.id },
            data: {
                status: 'completed',
                outputPath
            }
        });
        // Send webhook if client has one configured
        const webhookUrl = variant.project.avatar?.page?.client?.webhookUrl;
        if (webhookUrl) {
            await sendWebhook(webhookUrl, {
                event: 'render_complete',
                variant: {
                    id: updatedVariant.id,
                    name: updatedVariant.name,
                    captionText: updatedVariant.captionText,
                    status: updatedVariant.status,
                    outputPath: updatedVariant.outputPath
                },
                project: {
                    id: variant.project.id,
                    name: variant.project.name
                },
                timestamp: new Date().toISOString()
            });
        }
        res.json(updatedVariant);
    }
    catch (error) {
        console.error('Error rendering variant:', error);
        // Update status to failed
        await prisma_1.prisma.variant.update({
            where: { id: req.params.variantId },
            data: { status: 'failed' }
        }).catch(() => { });
        res.status(500).json({ error: 'Failed to render variant' });
    }
});
// Render all variants for a project
exports.renderRoutes.post('/project/:projectId/all', async (req, res) => {
    try {
        const variants = await prisma_1.prisma.variant.findMany({
            where: { projectId: req.params.projectId, status: 'pending' }
        });
        res.json({
            message: `Started rendering ${variants.length} variants`,
            variantIds: variants.map(v => v.id)
        });
        // Process variants in background (not blocking response)
        for (const variant of variants) {
            try {
                // Trigger render for each variant
                const project = await prisma_1.prisma.project.findUnique({
                    where: { id: req.params.projectId },
                    include: { clips: { orderBy: { order: 'asc' } } }
                });
                if (!project)
                    continue;
                await prisma_1.prisma.variant.update({
                    where: { id: variant.id },
                    data: { status: 'rendering' }
                });
                const outputDir = path_1.default.join(__dirname, '../../storage/output', variant.projectId);
                await promises_1.default.mkdir(outputDir, { recursive: true });
                const outputFilename = `${variant.name.replace(/[^a-z0-9]/gi, '_')}_${(0, uuid_1.v4)().slice(0, 8)}.mp4`;
                const outputPath = path_1.default.join(outputDir, outputFilename);
                const clips = project.clips.map(clip => ({
                    filepath: clip.filepath,
                    trimStart: clip.trimStart,
                    trimEnd: clip.trimEnd
                }));
                await (0, ffmpeg_1.renderVideo)({
                    clips,
                    caption: {
                        text: variant.captionText,
                        fontFamily: variant.fontFamily,
                        fontSize: variant.fontSize,
                        fontColor: variant.fontColor,
                        bgColor: variant.bgColor || undefined,
                        position: variant.position
                    },
                    outputPath
                });
                await prisma_1.prisma.variant.update({
                    where: { id: variant.id },
                    data: { status: 'completed', outputPath }
                });
                // Send webhook for batch render too
                const fullProject = await prisma_1.prisma.project.findUnique({
                    where: { id: variant.projectId },
                    include: { avatar: { include: { page: { include: { client: true } } } } }
                });
                const webhookUrl = fullProject?.avatar?.page?.client?.webhookUrl;
                if (webhookUrl) {
                    await sendWebhook(webhookUrl, {
                        event: 'render_complete',
                        variant: { id: variant.id, name: variant.name, outputPath },
                        project: { id: project.id, name: project.name },
                        timestamp: new Date().toISOString()
                    });
                }
            }
            catch (err) {
                console.error(`Error rendering variant ${variant.id}:`, err);
                await prisma_1.prisma.variant.update({
                    where: { id: variant.id },
                    data: { status: 'failed' }
                }).catch(() => { });
            }
        }
    }
    catch (error) {
        console.error('Error batch rendering:', error);
        res.status(500).json({ error: 'Failed to start batch render' });
    }
});
// Bulk render across multiple projects (for a client or avatar)
exports.renderRoutes.post('/bulk', async (req, res) => {
    try {
        const { projectIds, avatarId, clientId } = req.body;
        let targetProjectIds = projectIds || [];
        // If avatarId provided, get all projects for that avatar
        if (avatarId && !projectIds) {
            const avatar = await prisma_1.prisma.avatar.findUnique({
                where: { id: avatarId },
                include: { projects: true }
            });
            targetProjectIds = avatar?.projects.map(p => p.id) || [];
        }
        // If clientId provided, get all projects for all avatars under that client
        if (clientId && !projectIds && !avatarId) {
            const client = await prisma_1.prisma.client.findUnique({
                where: { id: clientId },
                include: {
                    pages: {
                        include: {
                            avatars: {
                                include: { projects: true }
                            }
                        }
                    }
                }
            });
            targetProjectIds = client?.pages.flatMap(p => p.avatars.flatMap(a => a.projects.map(proj => proj.id))) || [];
        }
        // Get all pending variants for these projects
        const variants = await prisma_1.prisma.variant.findMany({
            where: {
                projectId: { in: targetProjectIds },
                status: 'pending'
            },
            include: {
                project: {
                    include: {
                        clips: { orderBy: { order: 'asc' } },
                        avatar: { include: { page: { include: { client: true } } } }
                    }
                }
            }
        });
        res.json({
            message: `Started bulk rendering ${variants.length} variants across ${targetProjectIds.length} projects`,
            variantCount: variants.length,
            projectCount: targetProjectIds.length
        });
        // Process in background
        for (const variant of variants) {
            try {
                if (!variant.project || variant.project.clips.length === 0)
                    continue;
                await prisma_1.prisma.variant.update({
                    where: { id: variant.id },
                    data: { status: 'rendering' }
                });
                const outputDir = path_1.default.join(__dirname, '../../storage/output', variant.projectId);
                await promises_1.default.mkdir(outputDir, { recursive: true });
                const outputFilename = `${variant.name.replace(/[^a-z0-9]/gi, '_')}_${(0, uuid_1.v4)().slice(0, 8)}.mp4`;
                const outputPath = path_1.default.join(outputDir, outputFilename);
                const clips = variant.project.clips.map(clip => ({
                    filepath: clip.filepath,
                    trimStart: clip.trimStart,
                    trimEnd: clip.trimEnd
                }));
                await (0, ffmpeg_1.renderVideo)({
                    clips,
                    caption: {
                        text: variant.captionText,
                        fontFamily: variant.fontFamily,
                        fontSize: variant.fontSize,
                        fontColor: variant.fontColor,
                        bgColor: variant.bgColor || undefined,
                        position: variant.position
                    },
                    outputPath
                });
                await prisma_1.prisma.variant.update({
                    where: { id: variant.id },
                    data: { status: 'completed', outputPath }
                });
                // Send webhook
                const webhookUrl = variant.project.avatar?.page?.client?.webhookUrl;
                if (webhookUrl) {
                    await sendWebhook(webhookUrl, {
                        event: 'render_complete',
                        variant: { id: variant.id, name: variant.name, outputPath },
                        project: { id: variant.project.id, name: variant.project.name },
                        timestamp: new Date().toISOString()
                    });
                }
            }
            catch (err) {
                console.error(`Bulk render error for variant ${variant.id}:`, err);
                await prisma_1.prisma.variant.update({
                    where: { id: variant.id },
                    data: { status: 'failed' }
                }).catch(() => { });
            }
        }
    }
    catch (error) {
        console.error('Error in bulk render:', error);
        res.status(500).json({ error: 'Failed to start bulk render' });
    }
});
// Get variant status
exports.renderRoutes.get('/status/:variantId', async (req, res) => {
    try {
        const variant = await prisma_1.prisma.variant.findUnique({
            where: { id: req.params.variantId }
        });
        if (!variant) {
            return res.status(404).json({ error: 'Variant not found' });
        }
        res.json({
            id: variant.id,
            status: variant.status,
            outputPath: variant.outputPath
        });
    }
    catch (error) {
        console.error('Error fetching variant status:', error);
        res.status(500).json({ error: 'Failed to fetch status' });
    }
});
//# sourceMappingURL=render.js.map