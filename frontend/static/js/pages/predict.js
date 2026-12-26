/**
 * RTO Prediction page UI preview.
 * IMPORTANT: Uses a simple client-side heuristic solely to demonstrate the
 * risk score UI layout. Real ML inference (Scikit-learn/XGBoost) is NOT connected yet.
 */
(function () {
    "use strict";

    const ui = window.RTO_UI;
    const form = document.getElementById("prediction-form");
    if (!form || !ui) return;

    const pastOrdersInput = document.getElementById("pred-past-orders");
    const pastRtosInput = document.getElementById("pred-past-rtos");
    const placeholder = document.getElementById("prediction-placeholder");
    const resultBox = document.getElementById("prediction-result");

    function validateHistory() {
        const orders = Number(pastOrdersInput.value || 0);
        const rtos = Number(pastRtosInput.value || 0);
        if (rtos > orders) {
            pastRtosInput.setCustomValidity("Past RTOs cannot exceed past orders.");
        } else {
            pastRtosInput.setCustomValidity("");
        }
    }

    pastOrdersInput?.addEventListener("input", validateHistory);
    pastRtosInput?.addEventListener("input", validateHistory);

    form.addEventListener("submit", (e) => {
        e.preventDefault();
        validateHistory();

        if (!form.checkValidity()) {
            form.classList.add("was-validated");
            return;
        }

        const orderId = document.getElementById("pred-order-id").value.trim() || "New Order";
        const payment = document.getElementById("pred-payment").value;
        const amount = Number(document.getElementById("pred-amount").value);
        const category = document.getElementById("pred-category").value;
        const pastOrders = Number(pastOrdersInput.value);
        const pastRtos = Number(pastRtosInput.value);
        const pincode = document.getElementById("pred-pincode").value.trim();
        const addressQuality = document.getElementById("pred-customer-history").value;

        // UI preview heuristic only (NOT an ML prediction)
        let score = 15;
        const factors = [];

        if (payment === "COD") {
            score += 28;
            factors.push("Cash on Delivery carries higher return risk than prepaid.");
        } else {
            factors.push("Prepaid order significantly lowers RTO probability.");
        }

        if (amount >= 2500) {
            score += 12;
            factors.push(`Higher order value (${ui.formatINR(amount)}) increases hesitation risk.`);
        }

        if (category === "Apparel" || category === "Footwear") {
            score += 10;
            factors.push(`${category} category typically experiences higher return rates.`);
        }

        if (pastRtos > 0) {
            const ratio = pastOrders > 0 ? pastRtos / pastOrders : 1;
            score += Math.min(28, Math.round(ratio * 30));
            factors.push(`Customer has ${pastRtos} past RTO(s) out of ${pastOrders} order(s).`);
        } else if (pastOrders >= 3) {
            score -= 8;
            factors.push("Reliable repeat buyer with zero past RTOs.");
        }

        if (addressQuality !== "complete") {
            score += addressQuality === "minimal" ? 14 : 7;
            factors.push("Incomplete delivery address may cause failed delivery attempts.");
        }

        score = Math.max(5, Math.min(96, score));
        const riskMeta = ui.getRiskMeta(score);

        let action = "Auto-approve order for standard courier dispatch.";
        if (riskMeta.level === "high") {
            action = "Hold shipment pending WhatsApp COD confirmation or offer a prepaid discount nudge.";
        } else if (riskMeta.level === "medium") {
            action = "Send an automated address & delivery slot confirmation message before pickup.";
        }

        // Update UI
        placeholder.classList.add("d-none");
        resultBox.classList.remove("d-none");

        const ring = document.getElementById("result-ring");
        ring.className = `risk-score-ring ${riskMeta.level} mb-3`;
        document.getElementById("result-score").textContent = String(score);

        const badge = document.getElementById("result-badge");
        badge.className = `risk-badge ${riskMeta.badgeClass}`;
        badge.textContent = riskMeta.label;

        document.getElementById("result-meta").textContent = `${orderId} • ${payment} • Pincode ${pincode}`;
        document.getElementById("result-action").textContent = action;
        document.getElementById("result-factors").innerHTML = factors
            .map((f) => `<li class="list-group-item px-0 py-2 text-secondary">${ui.escapeHtml(f)}</li>`)
            .join("");

        ui.showToast("Preview score generated (simulated UI — ML model not connected).", "primary");
    });

    document.getElementById("pred-reset-btn")?.addEventListener("click", () => {
        form.classList.remove("was-validated");
        placeholder.classList.remove("d-none");
        resultBox.classList.add("d-none");
    });
})();
