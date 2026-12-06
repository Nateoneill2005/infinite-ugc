"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.sendTelegramError = sendTelegramError;
exports.sendTelegramNotification = sendTelegramNotification;
async function sendTelegramError(error, context) {
    const msg = error instanceof Error ? error.message : String(error);
    console.error("[broll] error:", msg, context || "");
    if (process.env.TELEGRAM_BOT_TOKEN && process.env.TELEGRAM_CHAT_ID) {
        const lines = [
            "B-roll editor error",
            msg,
            context?.route ? `Route: ${context.route}` : "",
            context?.action ? `Action: ${context.action}` : "",
            context?.details ? `Details: ${context.details}` : "",
        ].filter(Boolean);
        await sendTelegramNotification(lines.join("\n"));
    }
}
async function sendTelegramNotification(message) {
    const token = process.env.TELEGRAM_BOT_TOKEN;
    const chatId = process.env.TELEGRAM_CHAT_ID;
    if (!token || !chatId)
        return;
    try {
        await fetch(`https://api.telegram.org/bot${token}/sendMessage`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ chat_id: chatId, text: message }),
        });
    }
    catch (err) {
        console.error("Telegram notification failed:", err);
    }
}
exports.default = { sendTelegramError, sendTelegramNotification };
