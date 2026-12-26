/**
 * Centralized frontend configuration.
 * Runtime values are injected by Flask via window.__APP_RUNTIME_CONFIG__.
 */
(function (global) {
    "use strict";

    const runtime = global.__APP_RUNTIME_CONFIG__ || {};
    const apiPrefix = (runtime.apiPrefix || "/api/v1").replace(/\/+$/, "");

    global.APP_CONFIG = Object.freeze({
        APP_NAME: runtime.appName || "AI-Based RTO Risk Predictor",
        APP_VERSION: runtime.appVersion || "0.1.0",
        API_PREFIX: apiPrefix,
        PREVIEW_MODE: Boolean(runtime.previewMode ?? true),
        CURRENCY_SYMBOL: "₹",
        RISK_THRESHOLDS: Object.freeze({
            LOW_MAX: 35,
            MEDIUM_MAX: 65,
        }),
        ENDPOINTS: Object.freeze({
            HEALTH: `${apiPrefix}/health`,
        }),
    });
})(window);
