/**
 * Telegram Bot Notification Utility
 * Sends error messages to a Telegram group chat
 */
interface ErrorContext {
    route?: string;
    action?: string;
    userId?: string;
    avatarId?: string;
    clientId?: string;
    details?: string;
}
/**
 * Send an error notification to the configured Telegram group
 */
export declare function sendTelegramError(error: Error | string, context?: ErrorContext): Promise<void>;
/**
 * Send a general notification (not an error)
 */
export declare function sendTelegramNotification(message: string): Promise<void>;
declare const _default: {
    sendTelegramError: typeof sendTelegramError;
    sendTelegramNotification: typeof sendTelegramNotification;
};
export default _default;
//# sourceMappingURL=telegram.d.ts.map