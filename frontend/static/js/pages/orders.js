/**
 * Order Management page logic (client-side preview state only).
 */
(function () {
    "use strict";

    const ui = window.RTO_UI;
    const sourceOrders = window.MOCK_PREVIEW_DATA?.orders || [];
    if (!ui) return;

    // Work on a shallow copy so mock-data.js stays untouched
    const orders = [...sourceOrders];

    const tbody = document.getElementById("orders-table-body");
    const emptyState = document.getElementById("orders-empty-state");
    const countLabel = document.getElementById("orders-count-label");
    const searchInput = document.getElementById("orders-search");
    const paymentFilter = document.getElementById("filter-payment");
    const riskFilter = document.getElementById("filter-risk");
    const statusFilter = document.getElementById("filter-status");
    const resetBtn = document.getElementById("reset-filters-btn");

    function renderOrders() {
        const query = (searchInput?.value || "").trim().toLowerCase();
        const payment = paymentFilter?.value || "";
        const risk = riskFilter?.value || "";
        const status = statusFilter?.value || "";

        const filtered = orders.filter((o) => {
            const matchesQuery =
                !query ||
                o.id.toLowerCase().includes(query) ||
                o.customer.toLowerCase().includes(query) ||
                o.city.toLowerCase().includes(query) ||
                o.pincode.includes(query);
            const matchesPayment = !payment || o.paymentMode === payment;
            const matchesRisk = !risk || o.riskLevel === risk;
            const matchesStatus = !status || o.status === status;
            return matchesQuery && matchesPayment && matchesRisk && matchesStatus;
        });

        countLabel.textContent = `${filtered.length} order${filtered.length === 1 ? "" : "s"}`;

        if (!filtered.length) {
            tbody.innerHTML = "";
            emptyState.classList.remove("d-none");
            return;
        }

        emptyState.classList.add("d-none");
        tbody.innerHTML = filtered
            .map((o) => {
                const riskMeta = ui.getRiskMeta(o.riskLevel);
                const statusClass = ui.getStatusBadgeClass(o.status);
                return `
                    <tr>
                        <td class="fw-semibold text-primary tabular-nums">${ui.escapeHtml(o.id)}</td>
                        <td class="text-muted tabular-nums">${ui.escapeHtml(o.date)}</td>
                        <td>
                            <div class="fw-medium">${ui.escapeHtml(o.customer)}</div>
                            <div class="small text-muted">${ui.escapeHtml(o.city)}${o.state ? `, ${ui.escapeHtml(o.state)}` : ""}</div>
                        </td>
                        <td>${ui.escapeHtml(o.category)}</td>
                        <td class="tabular-nums">${ui.escapeHtml(o.pincode)}</td>
                        <td><span class="badge bg-light text-dark border">${ui.escapeHtml(o.paymentMode)}</span></td>
                        <td class="tabular-nums fw-medium">${ui.formatINR(o.amount)}</td>
                        <td><span class="risk-badge ${riskMeta.badgeClass} tabular-nums">${o.riskScore} &middot; ${riskMeta.label}</span></td>
                        <td><span class="status-pill ${statusClass}">${ui.escapeHtml(o.status)}</span></td>
                    </tr>
                `;
            })
            .join("");
    }

    [searchInput, paymentFilter, riskFilter, statusFilter].forEach((el) => {
        el?.addEventListener("input", renderOrders);
        el?.addEventListener("change", renderOrders);
    });

    resetBtn?.addEventListener("click", () => {
        searchInput.value = "";
        paymentFilter.value = "";
        riskFilter.value = "";
        statusFilter.value = "";
        renderOrders();
    });

    // Add New Order (in-memory preview)
    const addForm = document.getElementById("add-order-form");
    addForm?.addEventListener("submit", (e) => {
        e.preventDefault();
        if (!addForm.checkValidity()) {
            addForm.classList.add("was-validated");
            return;
        }

        const paymentMode = document.getElementById("order-payment").value;
        const previewScore = paymentMode === "COD" ? 58 : 22;
        const riskLevel = ui.getRiskMeta(previewScore).level;

        const newOrder = {
            id: `ORD-${Math.floor(95000 + Math.random() * 4900)}`,
            date: new Date().toISOString().slice(0, 10),
            customer: document.getElementById("order-customer").value.trim(),
            city: document.getElementById("order-city").value.trim(),
            state: "IN",
            pincode: document.getElementById("order-pincode").value.trim(),
            category: document.getElementById("order-category").value,
            paymentMode,
            amount: Number(document.getElementById("order-amount").value),
            riskScore: previewScore,
            riskLevel,
            status: document.getElementById("order-status").value,
        };

        orders.unshift(newOrder);
        renderOrders();

        bootstrap.Modal.getInstance(document.getElementById("addOrderModal"))?.hide();
        addForm.reset();
        addForm.classList.remove("was-validated");
        ui.showToast(`Added ${newOrder.id} to local preview table (not saved to MongoDB).`, "success");
    });

    // CSV Upload validation (client-side preview only)
    const csvInput = document.getElementById("csv-file-input");
    const csvSummary = document.getElementById("csv-file-summary");
    const csvForm = document.getElementById("csv-upload-form");

    csvInput?.addEventListener("change", () => {
        const file = csvInput.files?.[0];
        if (!file) {
            csvSummary.classList.add("d-none");
            return;
        }
        const isCsv = file.name.toLowerCase().endsWith(".csv");
        const underLimit = file.size <= 10 * 1024 * 1024;
        if (!isCsv || !underLimit) {
            csvInput.setCustomValidity("Please choose a .csv file under 10 MB.");
            csvSummary.classList.add("d-none");
        } else {
            csvInput.setCustomValidity("");
            csvSummary.textContent = `Selected: ${file.name} (${(file.size / 1024).toFixed(1)} KB)`;
            csvSummary.classList.remove("d-none");
        }
    });

    csvForm?.addEventListener("submit", (e) => {
        e.preventDefault();
        if (!csvForm.checkValidity()) {
            csvForm.classList.add("was-validated");
            return;
        }

        const file = csvInput.files?.[0];
        bootstrap.Modal.getInstance(document.getElementById("uploadCsvModal"))?.hide();
        csvForm.reset();
        csvSummary.classList.add("d-none");
        csvForm.classList.remove("was-validated");
        ui.showToast(`Validated "${file?.name}" locally (no backend upload connected yet).`, "primary");
    });

    renderOrders();
})();
