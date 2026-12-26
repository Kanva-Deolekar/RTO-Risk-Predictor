/**
 * Shared frontend UI utilities for AI-Based RTO Risk Predictor.
 * Keeps formatting, badges, toast feedback, and icon setup reusable across pages.
 */
(function (global) {
    "use strict";

    function initIcons() {
        if (global.lucide && typeof global.lucide.createIcons === "function") {
            global.lucide.createIcons();
        }
    }

    function formatINR(value) {
        const num = Number(value) || 0;
        return new Intl.NumberFormat("en-IN", {
            style: "currency",
            currency: "INR",
            maximumFractionDigits: 0,
        }).format(num);
    }

    function formatNumber(value) {
        const num = Number(value) || 0;
        return new Intl.NumberFormat("en-IN").format(num);
    }

    function getRiskMeta(levelOrScore) {
        let level = levelOrScore;
        if (typeof levelOrScore === "number") {
            const t = global.APP_CONFIG?.RISK_THRESHOLDS || { LOW_MAX: 35, MEDIUM_MAX: 65 };
            if (levelOrScore <= t.LOW_MAX) level = "low";
            else if (levelOrScore <= t.MEDIUM_MAX) level = "medium";
            else level = "high";
        }

        const key = String(level || "low").toLowerCase();
        if (key === "high") return { level: "high", label: "High Risk", badgeClass: "risk-high", color: "#dc2626" };
        if (key === "medium") return { level: "medium", label: "Medium Risk", badgeClass: "risk-medium", color: "#d97706" };
        return { level: "low", label: "Low Risk", badgeClass: "risk-low", color: "#16a34a" };
    }

    function getStatusBadgeClass(status) {
        const s = String(status || "").toLowerCase();
        if (s.includes("delivered") || s.includes("verified") || s.includes("approved")) return "status-delivered";
        if (s === "rto" || s.includes("failed") || s.includes("flag")) return "status-rto";
        if (s.includes("transit") || s.includes("sent") || s.includes("confirmed")) return "status-transit";
        if (s.includes("hold")) return "status-hold";
        return "status-pending";
    }

    function escapeHtml(text) {
        const div = document.createElement("div");
        div.textContent = text == null ? "" : String(text);
        return div.innerHTML;
    }

    function showToast(message, variant = "primary") {
        const container = document.getElementById("toast-container");
        if (!container) return;

        const toastEl = document.createElement("div");
        const bgClass = {
            primary: "text-bg-primary",
            success: "text-bg-success",
            warning: "text-bg-warning",
            danger: "text-bg-danger",
            dark: "text-bg-dark",
        }[variant] || "text-bg-primary";

        toastEl.className = `toast align-items-center ${bgClass} border-0`;
        toastEl.setAttribute("role", "status");
        toastEl.setAttribute("aria-live", "polite");
        toastEl.setAttribute("aria-atomic", "true");
        toastEl.innerHTML = `
            <div class="d-flex">
                <div class="toast-body small fw-medium">${escapeHtml(message)}</div>
                <button type="button" class="btn-close btn-close-white me-2 m-auto" data-bs-dismiss="toast" aria-label="Close"></button>
            </div>
        `;
        container.appendChild(toastEl);

        const bsToast = new bootstrap.Toast(toastEl, { delay: 3800 });
        toastEl.addEventListener("hidden.bs.toast", () => toastEl.remove());
        bsToast.show();
    }

    function bindLogoutButtons() {
        const apiPrefix = (global.APP_CONFIG?.API_PREFIX || "/api/v1").replace(/\/+$/, "");
        document.querySelectorAll("[data-logout-btn]").forEach((btn) => {
            btn.addEventListener("click", async () => {
                try {
                    await fetch(`${apiPrefix}/auth/logout`, {
                        method: "POST",
                        headers: { Accept: "application/json" },
                        credentials: "same-origin",
                    });
                } finally {
                    window.location.href = "/login";
                }
            });
        });
    }

    global.RTO_UI = Object.freeze({
        initIcons,
        formatINR,
        formatNumber,
        getRiskMeta,
        getStatusBadgeClass,
        escapeHtml,
        showToast,
    });

    document.addEventListener("DOMContentLoaded", () => {
        initIcons();
        bindLogoutButtons();
    });
})(window);
