"use strict";
var __importDefault = (this && this.__importDefault) || function (mod) {
    return (mod && mod.__esModule) ? mod : { "default": mod };
};
Object.defineProperty(exports, "__esModule", { value: true });
const express_1 = __importDefault(require("express"));
const cors_1 = __importDefault(require("cors"));
const dotenv_1 = __importDefault(require("dotenv"));
const path_1 = __importDefault(require("path"));
// Load env FIRST before other imports that might use env vars
// In production (Railway), env vars are injected directly
dotenv_1.default.config();
const clients_1 = require("./routes/clients");
const clips_1 = require("./routes/clips");
const generate_1 = require("./routes/generate");
const webhook_1 = __importDefault(require("./routes/webhook"));
const telegram_1 = require("./utils/telegram");
const dailyReport_1 = require("./utils/dailyReport");
const app = (0, express_1.default)();
const PORT = process.env.PORT || 3001;
// CORS configuration for production
const corsOptions = {
    origin: process.env.FRONTEND_URL || '*',
    credentials: true
};
app.use((0, cors_1.default)(corsOptions));
app.use(express_1.default.json());
// Infinite UGC extensions (storage hydration must register before /storage static)
try {
    const { mountBrollExtensions } = require('../extensions');
    mountBrollExtensions(app);
}
catch (extErr) {
    console.warn('B-roll extensions not loaded:', extErr.message);
}
// Serve uploaded clips statically (hydrated from Supabase on miss when configured)
app.use('/storage', express_1.default.static(path_1.default.join(__dirname, '../storage')));
// API routes
app.use('/api/clients', clients_1.clientRoutes);
app.use('/api/clips', clips_1.clipRoutes);
app.use('/api/generate', generate_1.generateRoutes);
app.use('/api/webhook', webhook_1.default);
// Health check
app.get('/api/health', (req, res) => {
    res.json({ status: 'ok', timestamp: new Date().toISOString() });
});
// Test endpoint to verify Telegram notifications
app.get('/api/test-telegram', async (req, res) => {
    await (0, telegram_1.sendTelegramError)(new Error('Test error notification'), {
        route: '/api/test-telegram',
        action: 'Testing Telegram integration',
        details: 'This is a test error to verify Telegram bot is working'
    });
    res.json({ message: 'Test error sent to Telegram' });
});
// Manually trigger daily report (for testing)
app.get('/api/test-daily-report', async (req, res) => {
    await (0, dailyReport_1.triggerDailyReport)();
    res.json({ message: 'Daily report sent to Telegram' });
});
// Global error handler - sends all unhandled errors to Telegram
app.use((err, req, res, next) => {
    console.error('❌ Unhandled error:', err);
    (0, telegram_1.sendTelegramError)(err, {
        route: `${req.method} ${req.path}`,
        action: 'Unhandled exception',
        details: `Body: ${JSON.stringify(req.body || {}).substring(0, 200)}`
    });
    res.status(500).json({ error: 'Internal server error' });
});
// Handle uncaught exceptions
process.on('uncaughtException', (err) => {
    console.error('❌ Uncaught Exception:', err);
    (0, telegram_1.sendTelegramError)(err, { action: 'Uncaught Exception' });
});
process.on('unhandledRejection', (reason) => {
    console.error('❌ Unhandled Rejection:', reason);
    (0, telegram_1.sendTelegramError)(reason instanceof Error ? reason : new Error(String(reason)), {
        action: 'Unhandled Promise Rejection'
    });
});
app.listen(PORT, () => {
    console.log(`🚀 Server running on http://localhost:${PORT}`);
    // Initialize daily report scheduler
    (0, dailyReport_1.initDailyReportScheduler)();
});
//# sourceMappingURL=index.js.map