/**
 * Daily Report Scheduler
 * Sends a summary of yesterday's successes and failures at 8 AM EST
 */
/**
 * Initialize the daily report scheduler
 * Runs at 8:00 AM EST every day
 * Cron: 0 8 * * * (8:00 AM)
 * Since Railway runs in UTC, we need to adjust: 8 AM EST = 1 PM UTC (13:00)
 * During DST (EDT), 8 AM EDT = 12 PM UTC (12:00)
 */
export declare function initDailyReportScheduler(): void;
/**
 * Manually trigger the daily report (for testing)
 */
export declare function triggerDailyReport(): Promise<void>;
declare const _default: {
    initDailyReportScheduler: typeof initDailyReportScheduler;
    triggerDailyReport: typeof triggerDailyReport;
};
export default _default;
//# sourceMappingURL=dailyReport.d.ts.map