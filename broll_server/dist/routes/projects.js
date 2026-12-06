"use strict";
var __importDefault = (this && this.__importDefault) || function (mod) {
    return (mod && mod.__esModule) ? mod : { "default": mod };
};
Object.defineProperty(exports, "__esModule", { value: true });
exports.projectRoutes = void 0;
const express_1 = require("express");
const prisma_1 = require("../lib/prisma");
const promises_1 = __importDefault(require("fs/promises"));
const path_1 = __importDefault(require("path"));
exports.projectRoutes = (0, express_1.Router)();
// Get all projects
exports.projectRoutes.get('/', async (req, res) => {
    try {
        const projects = await prisma_1.prisma.project.findMany({
            include: {
                clips: true,
                variants: true
            },
            orderBy: { createdAt: 'desc' }
        });
        res.json(projects);
    }
    catch (error) {
        console.error('Error fetching projects:', error);
        res.status(500).json({ error: 'Failed to fetch projects' });
    }
});
// Get single project
exports.projectRoutes.get('/:id', async (req, res) => {
    try {
        const project = await prisma_1.prisma.project.findUnique({
            where: { id: req.params.id },
            include: {
                clips: { orderBy: { order: 'asc' } },
                variants: true
            }
        });
        if (!project) {
            return res.status(404).json({ error: 'Project not found' });
        }
        res.json(project);
    }
    catch (error) {
        console.error('Error fetching project:', error);
        res.status(500).json({ error: 'Failed to fetch project' });
    }
});
// Create project
exports.projectRoutes.post('/', async (req, res) => {
    try {
        const { name, description, avatarId } = req.body;
        const project = await prisma_1.prisma.project.create({
            data: { name, description, avatarId: avatarId || null }
        });
        // Create storage directory for this project
        const storageDir = path_1.default.join(__dirname, '../../storage/clips', project.id);
        await promises_1.default.mkdir(storageDir, { recursive: true });
        res.status(201).json(project);
    }
    catch (error) {
        console.error('Error creating project:', error);
        res.status(500).json({ error: 'Failed to create project' });
    }
});
// Update project
exports.projectRoutes.put('/:id', async (req, res) => {
    try {
        const { name, description } = req.body;
        const project = await prisma_1.prisma.project.update({
            where: { id: req.params.id },
            data: { name, description }
        });
        res.json(project);
    }
    catch (error) {
        console.error('Error updating project:', error);
        res.status(500).json({ error: 'Failed to update project' });
    }
});
// Delete project
exports.projectRoutes.delete('/:id', async (req, res) => {
    try {
        // Delete storage directory
        const storageDir = path_1.default.join(__dirname, '../../storage/clips', req.params.id);
        await promises_1.default.rm(storageDir, { recursive: true, force: true });
        await prisma_1.prisma.project.delete({
            where: { id: req.params.id }
        });
        res.status(204).send();
    }
    catch (error) {
        console.error('Error deleting project:', error);
        res.status(500).json({ error: 'Failed to delete project' });
    }
});
// Update clip order
exports.projectRoutes.put('/:id/sequence', async (req, res) => {
    try {
        const { clips } = req.body; // Array of { id, order, trimStart, trimEnd }
        await Promise.all(clips.map((clip) => prisma_1.prisma.clip.update({
            where: { id: clip.id },
            data: {
                order: clip.order,
                trimStart: clip.trimStart ?? 0,
                trimEnd: clip.trimEnd ?? null
            }
        })));
        const project = await prisma_1.prisma.project.findUnique({
            where: { id: req.params.id },
            include: { clips: { orderBy: { order: 'asc' } } }
        });
        res.json(project);
    }
    catch (error) {
        console.error('Error updating sequence:', error);
        res.status(500).json({ error: 'Failed to update sequence' });
    }
});
//# sourceMappingURL=projects.js.map