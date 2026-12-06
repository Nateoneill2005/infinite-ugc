"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.captionRoutes = void 0;
const express_1 = require("express");
const prisma_1 = require("../lib/prisma");
exports.captionRoutes = (0, express_1.Router)();
const XAI_API_URL = 'https://api.x.ai/v1/chat/completions';
// Generate caption variations using Grok
exports.captionRoutes.post('/generate', async (req, res) => {
    try {
        const { projectId, productDescription, tone, count = 5 } = req.body;
        if (!process.env.XAI_API_KEY) {
            return res.status(500).json({ error: 'XAI_API_KEY not configured' });
        }
        const systemPrompt = `You are a creative copywriter specializing in Instagram Reels hooks. 
Generate short, punchy caption hooks that grab attention in the first 1-2 seconds.
The captions should be 3-8 words max, designed to overlay on video content.
Style: Bold, direct, curiosity-inducing, or emotionally engaging.
Format: Return ONLY a JSON array of strings, no other text.`;
        const userPrompt = `Generate ${count} Instagram Reel hook captions for this product/content:

Product/Content: ${productDescription}
${tone ? `Tone: ${tone}` : ''}

Examples of good hooks:
- "Wait for it..."
- "Nobody talks about this"
- "Stop scrolling"
- "This changed everything"
- "You need to see this"

Return a JSON array of ${count} unique hook captions.`;
        const messages = [
            { role: 'system', content: systemPrompt },
            { role: 'user', content: userPrompt }
        ];
        const response = await fetch(XAI_API_URL, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'Authorization': `Bearer ${process.env.XAI_API_KEY}`
            },
            body: JSON.stringify({
                model: 'grok-beta',
                messages,
                temperature: 0.8,
                max_tokens: 500
            })
        });
        if (!response.ok) {
            const errorText = await response.text();
            console.error('Grok API error:', errorText);
            return res.status(500).json({ error: 'Failed to generate captions' });
        }
        const data = await response.json();
        const content = data.choices[0]?.message?.content || '[]';
        // Parse the JSON array from the response
        let captions;
        try {
            // Handle potential markdown code blocks
            const jsonMatch = content.match(/\[[\s\S]*\]/);
            captions = jsonMatch ? JSON.parse(jsonMatch[0]) : [];
        }
        catch {
            console.error('Failed to parse Grok response:', content);
            captions = [];
        }
        // Save suggestions to database if projectId provided
        if (projectId && captions.length > 0) {
            await Promise.all(captions.map(text => prisma_1.prisma.captionSuggestion.create({
                data: {
                    projectId,
                    text,
                    tone: tone || null
                }
            })));
        }
        res.json({ captions });
    }
    catch (error) {
        console.error('Error generating captions:', error);
        res.status(500).json({ error: 'Failed to generate captions' });
    }
});
// Get saved caption suggestions for a project
exports.captionRoutes.get('/suggestions/:projectId', async (req, res) => {
    try {
        const suggestions = await prisma_1.prisma.captionSuggestion.findMany({
            where: { projectId: req.params.projectId },
            orderBy: { createdAt: 'desc' }
        });
        res.json(suggestions);
    }
    catch (error) {
        console.error('Error fetching suggestions:', error);
        res.status(500).json({ error: 'Failed to fetch suggestions' });
    }
});
// Create variant from caption
exports.captionRoutes.post('/variant', async (req, res) => {
    try {
        const { projectId, captionText, name, captionStyle, fontFamily, fontSize, fontColor, bgColor, position } = req.body;
        const variant = await prisma_1.prisma.variant.create({
            data: {
                projectId,
                name: name || `Variant - ${captionText.slice(0, 20)}`,
                captionText,
                captionStyle: captionStyle || 'bold-center',
                fontFamily: fontFamily || 'Inter-Bold',
                fontSize: fontSize || 48,
                fontColor: fontColor || '#FFFFFF',
                bgColor: bgColor || null,
                position: position || 'center'
            }
        });
        res.status(201).json(variant);
    }
    catch (error) {
        console.error('Error creating variant:', error);
        res.status(500).json({ error: 'Failed to create variant' });
    }
});
// Get variants for project
exports.captionRoutes.get('/variants/:projectId', async (req, res) => {
    try {
        const variants = await prisma_1.prisma.variant.findMany({
            where: { projectId: req.params.projectId },
            orderBy: { createdAt: 'desc' }
        });
        res.json(variants);
    }
    catch (error) {
        console.error('Error fetching variants:', error);
        res.status(500).json({ error: 'Failed to fetch variants' });
    }
});
// Delete variant
exports.captionRoutes.delete('/variant/:id', async (req, res) => {
    try {
        await prisma_1.prisma.variant.delete({
            where: { id: req.params.id }
        });
        res.status(204).send();
    }
    catch (error) {
        console.error('Error deleting variant:', error);
        res.status(500).json({ error: 'Failed to delete variant' });
    }
});
// Generate variant matrix (all caption × style combinations)
exports.captionRoutes.post('/matrix/:projectId', async (req, res) => {
    try {
        const { captions, styles } = req.body;
        // captions: string[]
        // styles: Array<{ name, position, fontFamily, fontSize, fontColor, bgColor }>
        const variants = [];
        for (const caption of captions) {
            for (const style of styles) {
                const variant = await prisma_1.prisma.variant.create({
                    data: {
                        projectId: req.params.projectId,
                        name: `${caption.slice(0, 15)} - ${style.name}`,
                        captionText: caption,
                        captionStyle: style.name,
                        fontFamily: style.fontFamily || 'Inter-Bold',
                        fontSize: style.fontSize || 48,
                        fontColor: style.fontColor || '#FFFFFF',
                        bgColor: style.bgColor || null,
                        position: style.position || 'center'
                    }
                });
                variants.push(variant);
            }
        }
        res.status(201).json({
            message: `Created ${variants.length} variants`,
            variants
        });
    }
    catch (error) {
        console.error('Error creating variant matrix:', error);
        res.status(500).json({ error: 'Failed to create variant matrix' });
    }
});
//# sourceMappingURL=captions.js.map