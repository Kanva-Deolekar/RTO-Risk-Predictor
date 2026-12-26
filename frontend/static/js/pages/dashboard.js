/**
 * Main Dashboard rendering using isolated MOCK_PREVIEW_DATA and Chart.js.
 */
(function () {
    "use strict";

    const data = window.MOCK_PREVIEW_DATA;
    const ui = window.RTO_UI;
    if (!data || !ui) return;

    // Populate KPI cards
    const kpis = data.dashboardKpis;
    document.getElementById("kpi-total-orders").textContent = ui.formatNumber(kpis.totalOrders);
    document.getElementById("kpi-delivered-orders").textContent = ui.formatNumber(kpis.deliveredOrders);
    document.getElementById("kpi-rto-orders").textContent = ui.formatNumber(kpis.rtoOrders);
    document.getElementById("kpi-rto-rate").textContent = `${kpis.rtoRate.toFixed(1)}%`;
    document.getElementById("kpi-high-risk").textContent = ui.formatNumber(kpis.highRiskOrders);
    document.getElementById("kpi-estimated-losses").textContent = ui.formatINR(kpis.estimatedLosses);

    // Populate Recent Orders table (top 6)
    const tbody = document.getElementById("recent-orders-body");
    if (tbody) {
        tbody.innerHTML = data.orders
            .slice(0, 6)
            .map((order) => {
                const risk = ui.getRiskMeta(order.riskLevel);
                const statusClass = ui.getStatusBadgeClass(order.status);
                return `
                    <tr>
                        <td class="fw-semibold text-primary tabular-nums">${ui.escapeHtml(order.id)}</td>
                        <td>
                            <div class="fw-medium">${ui.escapeHtml(order.customer)}</div>
                            <div class="small text-muted">${ui.escapeHtml(order.city)}, ${ui.escapeHtml(order.state)}</div>
                        </td>
                        <td class="tabular-nums">${ui.escapeHtml(order.pincode)}</td>
                        <td><span class="badge bg-light text-dark border">${ui.escapeHtml(order.paymentMode)}</span></td>
                        <td class="tabular-nums fw-medium">${ui.formatINR(order.amount)}</td>
                        <td>
                            <span class="risk-badge ${risk.badgeClass} tabular-nums">
                                ${order.riskScore} &middot; ${risk.label}
                            </span>
                        </td>
                        <td><span class="status-pill ${statusClass}">${ui.escapeHtml(order.status)}</span></td>
                    </tr>
                `;
            })
            .join("");
    }

    // Charts
    if (!window.Chart) return;

    const trendCanvas = document.getElementById("dashboardRtoTrendChart");
    if (trendCanvas) {
        new Chart(trendCanvas, {
            type: "line",
            data: {
                labels: data.rtoTrend.labels,
                datasets: [
                    {
                        label: "RTO Rate (%)",
                        data: data.rtoTrend.rtoRate,
                        borderColor: "#2563eb",
                        backgroundColor: "rgba(37, 99, 235, 0.1)",
                        borderWidth: 2.5,
                        fill: true,
                        tension: 0.35,
                        pointRadius: 4,
                        pointBackgroundColor: "#2563eb",
                    },
                ],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: { display: false },
                },
                scales: {
                    y: {
                        beginAtZero: true,
                        suggestedMax: 25,
                        ticks: { callback: (val) => `${val}%` },
                        grid: { color: "#f1f5f9" },
                    },
                    x: {
                        grid: { display: false },
                    },
                },
            },
        });
    }

    const distCanvas = document.getElementById("dashboardRiskDistChart");
    if (distCanvas) {
        new Chart(distCanvas, {
            type: "doughnut",
            data: {
                labels: data.riskDistribution.labels,
                datasets: [
                    {
                        data: data.riskDistribution.counts,
                        backgroundColor: ["#16a34a", "#f59e0b", "#dc2626"],
                        borderWidth: 2,
                        borderColor: "#ffffff",
                    },
                ],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                cutout: "66%",
                plugins: {
                    legend: {
                        position: "bottom",
                        labels: { boxWidth: 12, padding: 14, font: { size: 12 } },
                    },
                },
            },
        });
    }
})();
