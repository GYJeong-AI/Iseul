const WEEK_MINUTES = 7 * 24 * 60;

export function weeklyCodexRemaining(result) {
    const legacy = result?.rateLimits;
    const bucket = result?.rateLimitsByLimitId?.codex ??
        (legacy?.limitId == null || legacy.limitId === 'codex' ? legacy : null);
    for (const window of [bucket?.primary, bucket?.secondary]) {
        if (window?.windowDurationMins === WEEK_MINUTES && Number.isFinite(window.usedPercent))
            return Math.max(0, Math.min(100, 100 - window.usedPercent));
    }
    return null;
}
