/**
 * Analytics page charts (Chart.js) and Pincode RTO Heatmap (Leaflet + OSM).
 * All values come from isolated MOCK_PREVIEW_DATA.
 */
(function () {
    "use strict";

    const data = window.MOCK_PREVIEW_DATA;
    const ui = window.RTO_UI;
    if (!data || !ui) return;

    if (window.Chart) {
        // 1. RTO Trend (%)
        const trendEl = document.getElementById("analyticsRtoTrendChart");
        if (trendEl) {
            new Chart(trendEl, {
                type: "line",
                data: {
                    labels: data.rtoTrend.labels,
                    datasets: [
                        {
                            label: "RTO Rate (%)",
                            data: data.rtoTrend.rtoRate,
                            borderColor: "#2563eb",
                            backgroundColor: "rgba(37, 99, 235, 0.1)",
                            fill: true,
                            tension: 0.35,
                            borderWidth: 2.5,
                            pointRadius: 4,
                        },
                    ],
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: { legend: { display: false } },
                    scales: {
                        y: {
                            beginAtZero: true,
                            suggestedMax: 25,
                            ticks: { callback: (v) => `${v}%` },
                            grid: { color: "#f1f5f9" },
                        },
                        x: { grid: { display: false } },
                    },
                },
            });
        }

        // 2. Delivered vs RTO
        const dvrEl = document.getElementById("deliveredVsRtoChart");
        if (dvrEl) {
            new Chart(dvrEl, {
                type: "bar",
                data: {
                    labels: data.rtoTrend.labels,
                    datasets: [
                        {
                            label: "Delivered",
                            data: data.rtoTrend.deliveredCount,
                            backgroundColor: "#16a34a",
                            borderRadius: 6,
                        },
                        {
                            label: "RTO",
                            data: data.rtoTrend.rtoCount,
                            backgroundColor: "#dc2626",
                            borderRadius: 6,
                        },
                    ],
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: { position: "bottom", labels: { boxWidth: 12 } },
                    },
                    scales: {
                        y: { beginAtZero: true, grid: { color: "#f1f5f9" } },
                        x: { grid: { display: false } },
                    },
                },
            });
        }

        // 3. Product Category Analysis
        const catEl = document.getElementById("categoryRtoChart");
        if (catEl) {
            const catColors = data.categoryAnalysis.rtoRates.map((rate) => {
                if (rate > 20) return "#dc2626";
                if (rate >= 15) return "#f59e0b";
                return "#16a34a";
            });
            new Chart(catEl, {
                type: "bar",
                data: {
                    labels: data.categoryAnalysis.labels,
                    datasets: [
                        {
                            label: "RTO Rate (%)",
                            data: data.categoryAnalysis.rtoRates,
                            backgroundColor: catColors,
                            borderRadius: 6,
                        },
                    ],
                },
                options: {
                    indexAxis: "y",
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: { legend: { display: false } },
                    scales: {
                        x: {
                            beginAtZero: true,
                            suggestedMax: 30,
                            ticks: { callback: (v) => `${v}%` },
                            grid: { color: "#f1f5f9" },
                        },
                        y: { grid: { display: false } },
                    },
                },
            });
        }

        // 4. Financial Loss Analysis
        const lossEl = document.getElementById("financialLossChart");
        if (lossEl) {
            new Chart(lossEl, {
                type: "bar",
                data: {
                    labels: data.financialLossTrend.labels,
                    datasets: [
                        {
                            label: "Forward Shipping",
                            data: data.financialLossTrend.forwardShippingLoss,
                            backgroundColor: "#2563eb",
                            borderRadius: 4,
                        },
                        {
                            label: "Reverse Shipping",
                            data: data.financialLossTrend.reverseShippingLoss,
                            backgroundColor: "#f59e0b",
                            borderRadius: 4,
                        },
                        {
                            label: "Handling / Packaging",
                            data: data.financialLossTrend.handlingInventoryLoss,
                            backgroundColor: "#dc2626",
                            borderRadius: 4,
                        },
                    ],
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: { position: "bottom", labels: { boxWidth: 12 } },
                    },
                    scales: {
                        x: { stacked: true, grid: { display: false } },
                        y: {
                            stacked: true,
                            beginAtZero: true,
                            ticks: { callback: (v) => `₹${(v / 1000).toFixed(0)}k` },
                            grid: { color: "#f1f5f9" },
                        },
                    },
                },
            });
        }
    }

    // 5. Pincode-level RTO Heatmap (Leaflet + OpenStreetMap)
    const mapContainer = document.getElementById("pincode-map");
    if (mapContainer && window.L) {
        const map = L.map(mapContainer).setView([22.5937, 78.9629], 5);

        L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
            attribution: "&copy; OpenStreetMap contributors",
            maxZoom: 18,
        }).addTo(map);

        data.pincodeHeatmap.forEach((pt) => {
            const meta = ui.getRiskMeta(pt.risk);
            const radius = Math.max(10, Math.min(24, Math.sqrt(pt.orders) * 0.55));

            const circle = L.circleMarker([pt.lat, pt.lng], {
                radius,
                color: meta.color,
                fillColor: meta.color,
                fillOpacity: 0.35,
                weight: 2,
            }).addTo(map);

            circle.bindPopup(`
                <div style="min-width: 170px;">
                    <strong>${ui.escapeHtml(pt.city)} (${ui.escapeHtml(pt.pincode)})</strong><br />
                    <span style="font-size: 12px; color: #475569;">State: ${ui.escapeHtml(pt.state)}</span><br />
                    <span style="font-size: 12px;">Orders (mock): <strong>${ui.formatNumber(pt.orders)}</strong></span><br />
                    <span style="font-size: 12px;">RTO Rate: <strong style="color: ${meta.color};">${pt.rtoRate}% (${meta.label})</strong></span>
                </div>
            `);
        });
    }
})();
