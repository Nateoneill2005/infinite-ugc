"use strict";
/**
 * Daily Report Scheduler
 * Sends a summary of yesterday's successes and failures at 8 AM EST
 */
var __importDefault = (this && this.__importDefault) || function (mod) {
    return (mod && mod.__esModule) ? mod : { "default": mod };
};
Object.defineProperty(exports, "__esModule", { value: true });
exports.initDailyReportScheduler = initDailyReportScheduler;
exports.triggerDailyReport = triggerDailyReport;
const node_cron_1 = __importDefault(require("node-cron"));
const client_1 = require("@prisma/client");
const telegram_1 = require("./telegram");
const prisma = new client_1.PrismaClient();
/**
 * Get yesterday's date range in UTC (adjusted for EST)
 */
function getYesterdayRange() {
    const now = new Date();
    // EST is UTC-5 (or UTC-4 during DST)
    // We want yesterday in EST timezone
    const estOffset = -5 * 60; // EST offset in minutes
    const localOffset = now.getTimezoneOffset();
    const estNow = new Date(now.getTime() + (localOffset - estOffset) * 60000);
    // Get yesterday's start and end in EST
    const yesterdayStart = new Date(estNow);
    yesterdayStart.setDate(yesterdayStart.getDate() - 1);
    yesterdayStart.setHours(0, 0, 0, 0);
    const yesterdayEnd = new Date(estNow);
    yesterdayEnd.setDate(yesterdayEnd.getDate() - 1);
    yesterdayEnd.setHours(23, 59, 59, 999);
    // Convert back to UTC for database queries
    const start = new Date(yesterdayStart.getTime() - (localOffset - estOffset) * 60000);
    const end = new Date(yesterdayEnd.getTime() - (localOffset - estOffset) * 60000);
    return { start, end };
}
/**
 * Fetch statistics for yesterday
 */
async function fetchDailyStats() {
    const { start, end } = getYesterdayRange();
    // Generated videos stats
    const generatedVideos = await prisma.generatedVideo.groupBy({
        by: ['status'],
        where: {
            createdAt: {
                gte: start,
                lte: end
            }
        },
        _count: true
    });
    const genStats = {
        total: 0,
        completed: 0,
        failed: 0,
        pending: 0,
        rendering: 0
    };
    generatedVideos.forEach(g => {
        genStats.total += g._count;
        if (g.status === 'completed')
            genStats.completed = g._count;
        else if (g.status === 'failed')
            genStats.failed = g._count;
        else if (g.status === 'pending')
            genStats.pending = g._count;
        else if (g.status === 'rendering')
            genStats.rendering = g._count;
    });
    // Incoming videos stats
    const incomingVideos = await prisma.incomingVideo.groupBy({
        by: ['status'],
        where: {
            createdAt: {
                gte: start,
                lte: end
            }
        },
        _count: true
    });
    const inStats = {
        total: 0,
        completed: 0,
        failed: 0,
        processing: 0
    };
    incomingVideos.forEach(v => {
        inStats.total += v._count;
        if (v.status === 'completed')
            inStats.completed = v._count;
        else if (v.status === 'failed')
            inStats.failed = v._count;
        else if (v.status === 'processing')
            inStats.processing = v._count;
    });
    // Total clients and avatars
    const clients = await prisma.client.count();
    const avatars = await prisma.avatar.count();
    return {
        generatedVideos: genStats,
        incomingVideos: inStats,
        clients,
        avatars
    };
}
/**
 * Format the daily report message
 */
function formatDailyReport(stats) {
    const yesterday = new Date();
    yesterday.setDate(yesterday.getDate() - 1);
    const dateStr = yesterday.toLocaleDateString('en-US', {
        weekday: 'long',
        year: 'numeric',
        month: 'long',
        day: 'numeric',
        timeZone: 'America/New_York'
    });
    let message = `📊 *Daily Report - ${dateStr}*\n\n`;
    // Generated Videos Section
    message += `🎬 *Generated Videos*\n`;
    if (stats.generatedVideos.total > 0) {
        const successRate = stats.generatedVideos.total > 0
            ? Math.round((stats.generatedVideos.completed / stats.generatedVideos.total) * 100)
            : 0;
        message += `  ✅ Completed: ${stats.generatedVideos.completed}\n`;
        message += `  ❌ Failed: ${stats.generatedVideos.failed}\n`;
        message += `  ⏳ Pending: ${stats.generatedVideos.pending}\n`;
        message += `  🔄 Rendering: ${stats.generatedVideos.rendering}\n`;
        message += `  📈 Success Rate: ${successRate}%\n`;
    }
    else {
        message += `  No videos generated yesterday\n`;
    }
    message += `\n`;
    // Incoming Videos Section
    message += `📥 *Incoming Videos (Webhook)*\n`;
    if (stats.incomingVideos.total > 0) {
        const successRate = stats.incomingVideos.total > 0
            ? Math.round((stats.incomingVideos.completed / stats.incomingVideos.total) * 100)
            : 0;
        message += `  ✅ Completed: ${stats.incomingVideos.completed}\n`;
        message += `  ❌ Failed: ${stats.incomingVideos.failed}\n`;
        message += `  🔄 Processing: ${stats.incomingVideos.processing}\n`;
        message += `  📈 Success Rate: ${successRate}%\n`;
    }
    else {
        message += `  No incoming videos yesterday\n`;
    }
    message += `\n`;
    // System Overview
    message += `📋 *System Overview*\n`;
    message += `  👥 Total Clients: ${stats.clients}\n`;
    message += `  🎭 Total Avatars: ${stats.avatars}\n`;
    message += `\n_Report generated at 8:00 AM EST_`;
    return message;
}
/**
 * Send the daily report
 */
async function sendDailyReport() {
    console.log('📊 Generating daily report...');
    try {
        const stats = await fetchDailyStats();
        const message = formatDailyReport(stats);
        await (0, telegram_1.sendTelegramNotification)(message);
        console.log('✅ Daily report sent to Telegram');
    }
    catch (error) {
        console.error('❌ Failed to send daily report:', error);
    }
}
/**
 * Initialize the daily report scheduler
 * Runs at 8:00 AM EST every day
 * Cron: 0 8 * * * (8:00 AM)
 * Since Railway runs in UTC, we need to adjust: 8 AM EST = 1 PM UTC (13:00)
 * During DST (EDT), 8 AM EDT = 12 PM UTC (12:00)
 */
function initDailyReportScheduler() {
    // Schedule for 13:00 UTC (8 AM EST) - adjust during DST if needed
    // Using 13:00 UTC which is 8 AM EST (standard time)
    const cronSchedule = '0 13 * * *';
    node_cron_1.default.schedule(cronSchedule, () => {
        console.log('⏰ Daily report cron triggered');
        sendDailyReport();
    }, {
        timezone: 'America/New_York'
    });
    console.log('📅 Daily report scheduler initialized - will run at 8:00 AM EST');
}
/**
 * Manually trigger the daily report (for testing)
 */
async function triggerDailyReport() {
    await sendDailyReport();
}
exports.default = { initDailyReportScheduler, triggerDailyReport };
//# sourceMappingURL=dailyReport.js.map