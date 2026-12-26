/**
 * Intervention Management page (UI preview state only).
 * WhatsApp Cloud API and MongoDB persistence are not connected yet.
 */
(function () {
    "use strict";

    const ui = window.RTO_UI;
    const allOrders = window.MOCK_PREVIEW_DATA?.orders || [];
    if (!ui) return;

    const queue = allOrders
        .filter((o) => o.riskLevel === "high" || o.riskLevel === "medium")
        .map((o) => ({ ...o, reviewed: false }));

    const tbody = document.getElementById("interventions-table-body");
    const filterEl = document.getElementById("intervention-filter");

    function updateSummary() {
        document.getElementById("int-high-risk-count").textContent = queue.filter((o) => o.riskLevel === "high").length;
        document.getElementById("int-awaiting-count").textContent = queue.filter((o) =>
            o.confirmationStatus.toLowerCase().includes("awaiting") || o.confirmationStatus.toLowerCase().includes("unconfirmed")
        ).length;
        document.getElementById("int-hold-count").textContent = queue.filter((o) => o.status === "On Hold").length;
        document.getElementById("int-reviewed-count").textContent = queue.filter((o) => o.reviewed).length;
    }

    function renderQueue() {
        const mode = filterEl?.value || "high";
        const visible = mode === "high" ? queue.filter((o) => o.riskLevel === "high") : queue;

        tbody.innerHTML = visible
            .map((o) => {
                const risk = ui.getRiskMeta(o.riskLevel);
                const confClass = ui.getStatusBadgeClass(o.confirmationStatus);
                return `
                    <tr data-order-id="${ui.escapeHtml(o.id)}">
                        <td>
                            <div class="fw-semibold text-primary tabular-nums">${ui.escapeHtml(o.id)}</div>
                            <div class="small text-muted">${ui.escapeHtml(o.customer)} &middot; ${ui.escapeHtml(o.city)} (${ui.escapeHtml(o.pincode)})</div>
                            <div class="small fw-medium tabular-nums">${ui.escapeHtml(o.paymentMode)} &middot; ${ui.formatINR(o.amount)}</div>
                        </td>
                        <td>
                            <span class="risk-badge ${risk.badgeClass} tabular-nums">${o.riskScore} &middot; ${risk.label}</span>
                        </td>
                        <td style="max-width: 280px;">
                            <span class="small text-secondary">${ui.escapeHtml(o.suggestedAction)}</span>
                        </td>
                        <td>
                            <span class="status-pill ${confClass}">${ui.escapeHtml(o.confirmationStatus)}</span>
                        </td>
                        <td class="text-end text-nowrap">
                            <div class="btn-group btn-group-sm" role="group" aria-label="Review actions">
                                <button type="button" class="btn btn-outline-success" data-action="approve" data-id="${ui.escapeHtml(o.id)}">Approve</button>
                                <button type="button" class="btn btn-outline-warning" data-action="hold" data-id="${ui.escapeHtml(o.id)}">Hold</button>
                                <button type="button" class="btn btn-outline-danger" data-action="whatsapp" data-id="${ui.escapeHtml(o.id)}">Verify</button>
                            </div>
                        </td>
                    </tr>
                `;
            })
            .join("");

        updateSummary();
    }

    tbody?.addEventListener("click", (e) => {
        const btn = e.target.closest("button[data-action]");
        if (!btn) return;

        const id = btn.getAttribute("data-id");
        const action = btn.getAttribute("data-action");
        const item = queue.find((o) => o.id === id);
        if (!item) return;

        item.reviewed = true;
        if (action === "approve") {
            item.status = "In Transit";
            item.confirmationStatus = "Approved (Preview)";
            ui.showToast(`${id} marked Approved in UI preview only.`, "success");
        } else if (action === "hold") {
            item.status = "On Hold";
            item.confirmationStatus = "On Hold (Preview)";
            ui.showToast(`${id} placed On Hold in UI preview only.`, "warning");
        } else if (action === "whatsapp") {
            item.confirmationStatus = "WhatsApp Sent (Preview)";
            ui.showToast(`Simulated verification trigger for ${id} (WhatsApp API not connected).`, "primary");
        }

        renderQueue();
    });

    filterEl?.addEventListener("change", renderQueue);
    renderQueue();
})();
