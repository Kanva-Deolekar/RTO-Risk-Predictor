/**
 * Order Management page wired to Flask + MongoDB Atlas REST APIs:
 * - GET    /api/v1/orders
 * - POST   /api/v1/orders
 * - GET    /api/v1/orders/<order_id>
 * - PUT    /api/v1/orders/<order_id>
 * - POST   /api/v1/orders/upload-csv
 */
(function () {
    "use strict";

    const ui = window.RTO_UI;
    const apiPrefix = (window.APP_CONFIG?.API_PREFIX || "/api/v1").replace(/\/+$/, "");
    if (!ui) return;

    const tbody = document.getElementById("orders-table-body");
    const emptyState = document.getElementById("orders-empty-state");
    const countLabel = document.getElementById("orders-count-label");

    const filterForm = document.getElementById("orders-filter-form");
    const searchInput = document.getElementById("orders-search");
    const paymentFilter = document.getElementById("filter-payment");
    const statusFilter = document.getElementById("filter-status");
    const pincodeFilter = document.getElementById("filter-pincode");
    const resetBtn = document.getElementById("reset-filters-btn");

    function formatDate(iso) {
        if (!iso) return "—";
        const d = new Date(iso);
        return Number.isNaN(d.getTime()) ? String(iso) : d.toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" });
    }

    function formatOutcome(outcome) {
        const val = String(outcome || "pending").toLowerCase();
        if (val === "delivered") return { label: "Delivered", cls: "status-delivered" };
        if (val === "rto") return { label: "RTO", cls: "status-rto" };
        if (val === "in_transit") return { label: "In Transit", cls: "status-transit" };
        if (val === "cancelled") return { label: "Cancelled", cls: "status-hold" };
        return { label: "Pending", cls: "status-pending" };
    }

    function showBoxError(id, msg) {
        const el = document.getElementById(id);
        if (!el) return;
        el.textContent = msg;
        el.classList.remove("d-none");
    }

    function clearBoxError(id) {
        const el = document.getElementById(id);
        if (!el) return;
        el.textContent = "";
        el.classList.add("d-none");
    }

    async function fetchOrders() {
        const params = new URLSearchParams();
        if (searchInput.value.trim()) params.set("q", searchInput.value.trim());
        if (paymentFilter.value) params.set("payment_mode", paymentFilter.value);
        if (statusFilter.value) params.set("status", statusFilter.value);
        if (pincodeFilter.value.trim()) params.set("pincode", pincodeFilter.value.trim());

        const queryString = params.toString() ? `?${params.toString()}` : "";
        countLabel.textContent = "Loading...";

        try {
            const response = await fetch(`${apiPrefix}/orders${queryString}`, {
                headers: { Accept: "application/json" },
                credentials: "same-origin",
            });
            if (response.status === 401) {
                window.location.href = "/login?next=/orders";
                return;
            }
            const payload = await response.json();
            if (!response.ok || !payload?.success) {
                throw new Error(payload?.message || "Failed to load orders.");
            }
            renderOrders(payload.data.orders || []);
        } catch (err) {
            countLabel.textContent = "Error";
            tbody.innerHTML = "";
            emptyState.classList.remove("d-none");
            ui.showToast(err.message, "danger");
        }
    }

    function renderOrders(orders) {
        countLabel.textContent = `${orders.length} order${orders.length === 1 ? "" : "s"}`;

        if (!orders.length) {
            tbody.innerHTML = "";
            emptyState.classList.remove("d-none");
            return;
        }

        emptyState.classList.add("d-none");
        tbody.innerHTML = orders
            .map((o) => {
                const outcome = formatOutcome(o.actual_outcome);
                return `
                    <tr>
                        <td class="fw-semibold text-primary tabular-nums">${ui.escapeHtml(o.order_id)}</td>
                        <td class="text-muted tabular-nums">${formatDate(o.order_timestamp)}</td>
                        <td>
                            <div class="fw-medium">${ui.escapeHtml(o.customer_name || o.customer_id)}</div>
                            <div class="small text-muted">${ui.escapeHtml(o.customer_id)}</div>
                        </td>
                        <td>${ui.escapeHtml(o.product_category)}</td>
                        <td class="tabular-nums">${ui.escapeHtml(o.delivery_pincode)}</td>
                        <td><span class="badge bg-light text-dark border">${ui.escapeHtml(o.payment_mode)}</span></td>
                        <td class="tabular-nums fw-medium">${ui.formatINR(o.order_value)}</td>
                        <td><span class="status-pill ${outcome.cls}">${outcome.label}</span></td>
                        <td class="text-end text-nowrap">
                            <button type="button" class="btn btn-sm btn-outline-secondary" data-action="view" data-id="${ui.escapeHtml(o.order_id)}">View</button>
                            <button type="button" class="btn btn-sm btn-outline-primary" data-action="edit" data-id="${ui.escapeHtml(o.order_id)}">Edit</button>
                        </td>
                    </tr>
                `;
            })
            .join("");
    }

    filterForm?.addEventListener("submit", (e) => {
        e.preventDefault();
        fetchOrders();
    });

    resetBtn?.addEventListener("click", () => {
        searchInput.value = "";
        paymentFilter.value = "";
        statusFilter.value = "";
        pincodeFilter.value = "";
        fetchOrders();
    });

    // Add Order
    const addForm = document.getElementById("add-order-form");
    addForm?.addEventListener("submit", async (e) => {
        e.preventDefault();
        clearBoxError("add-order-error");

        if (!addForm.checkValidity()) {
            addForm.classList.add("was-validated");
            return;
        }

        const dtValue = document.getElementById("order-datetime").value;
        const body = {
            order_id: document.getElementById("order-id").value.trim(),
            customer_id: document.getElementById("order-customer-id").value.trim(),
            customer_name: document.getElementById("order-customer-name").value.trim(),
            customer_phone: document.getElementById("order-customer-phone").value.trim(),
            delivery_pincode: document.getElementById("order-pincode").value.trim(),
            order_value: Number(document.getElementById("order-amount").value),
            payment_mode: document.getElementById("order-payment").value,
            product_category: document.getElementById("order-category").value,
            order_timestamp: dtValue ? new Date(dtValue).toISOString() : undefined,
            previous_order_count: Number(document.getElementById("order-prev-orders").value || 0),
            previous_rto_count: Number(document.getElementById("order-prev-rtos").value || 0),
            actual_outcome: document.getElementById("order-outcome").value,
        };

        try {
            const response = await fetch(`${apiPrefix}/orders`, {
                method: "POST",
                headers: { "Content-Type": "application/json", Accept: "application/json" },
                credentials: "same-origin",
                body: JSON.stringify(body),
            });
            const payload = await response.json();
            if (!response.ok || !payload?.success) {
                showBoxError("add-order-error", payload?.message || "Could not create order.");
                return;
            }

            bootstrap.Modal.getInstance(document.getElementById("addOrderModal"))?.hide();
            addForm.reset();
            addForm.classList.remove("was-validated");
            ui.showToast(`Order ${body.order_id} saved successfully.`, "success");
            fetchOrders();
        } catch (_err) {
            showBoxError("add-order-error", "Network error while saving order.");
        }
    });

    // View & Edit row actions
    tbody?.addEventListener("click", async (e) => {
        const btn = e.target.closest("button[data-action]");
        if (!btn) return;
        const action = btn.getAttribute("data-action");
        const orderId = btn.getAttribute("data-id");

        try {
            const response = await fetch(`${apiPrefix}/orders/${encodeURIComponent(orderId)}`, {
                headers: { Accept: "application/json" },
                credentials: "same-origin",
            });
            const payload = await response.json();
            if (!response.ok || !payload?.data?.order) {
                ui.showToast(payload?.message || "Could not load order details.", "danger");
                return;
            }
            const o = payload.data.order;

            if (action === "view") {
                const outcome = formatOutcome(o.actual_outcome);
                document.getElementById("view-order-body").innerHTML = `
                    <dl class="row small mb-0">
                        <dt class="col-5 text-muted">Order ID</dt><dd class="col-7 fw-semibold">${ui.escapeHtml(o.order_id)}</dd>
                        <dt class="col-5 text-muted">Customer ID</dt><dd class="col-7">${ui.escapeHtml(o.customer_id)}</dd>
                        <dt class="col-5 text-muted">Customer Name</dt><dd class="col-7">${ui.escapeHtml(o.customer_name || "—")}</dd>
                        <dt class="col-5 text-muted">Customer Phone</dt><dd class="col-7">${ui.escapeHtml(o.customer_phone || "—")}</dd>
                        <dt class="col-5 text-muted">Delivery Pincode</dt><dd class="col-7 tabular-nums">${ui.escapeHtml(o.delivery_pincode)}</dd>
                        <dt class="col-5 text-muted">Order Amount</dt><dd class="col-7 tabular-nums fw-semibold">${ui.formatINR(o.order_value)}</dd>
                        <dt class="col-5 text-muted">Payment Mode</dt><dd class="col-7">${ui.escapeHtml(o.payment_mode)}</dd>
                        <dt class="col-5 text-muted">Category</dt><dd class="col-7">${ui.escapeHtml(o.product_category)}</dd>
                        <dt class="col-5 text-muted">Order Date</dt><dd class="col-7">${formatDate(o.order_timestamp)}</dd>
                        <dt class="col-5 text-muted">Previous Orders / RTOs</dt><dd class="col-7 tabular-nums">${o.previous_order_count} / ${o.previous_rto_count}</dd>
                        <dt class="col-5 text-muted">Actual Outcome</dt><dd class="col-7"><span class="status-pill ${outcome.cls}">${outcome.label}</span></dd>
                    </dl>
                `;
                new bootstrap.Modal(document.getElementById("viewOrderModal")).show();
            } else if (action === "edit") {
                clearBoxError("edit-order-error");
                document.getElementById("edit-order-id").value = o.order_id;
                document.getElementById("edit-customer-name").value = o.customer_name || "";
                document.getElementById("edit-customer-phone").value = o.customer_phone || "";
                document.getElementById("edit-pincode").value = o.delivery_pincode || "";
                document.getElementById("edit-amount").value = o.order_value || "";
                document.getElementById("edit-payment").value = o.payment_mode || "COD";
                document.getElementById("edit-category").value = o.product_category || "";
                document.getElementById("edit-prev-orders").value = o.previous_order_count ?? 0;
                document.getElementById("edit-prev-rtos").value = o.previous_rto_count ?? 0;
                document.getElementById("edit-outcome").value = o.actual_outcome || "pending";
                new bootstrap.Modal(document.getElementById("editOrderModal")).show();
            }
        } catch (_err) {
            ui.showToast("Failed to fetch order details.", "danger");
        }
    });

    // Save Edit Order
    const editForm = document.getElementById("edit-order-form");
    editForm?.addEventListener("submit", async (e) => {
        e.preventDefault();
        clearBoxError("edit-order-error");

        if (!editForm.checkValidity()) {
            editForm.classList.add("was-validated");
            return;
        }

        const orderId = document.getElementById("edit-order-id").value;
        const body = {
            customer_name: document.getElementById("edit-customer-name").value.trim(),
            customer_phone: document.getElementById("edit-customer-phone").value.trim(),
            delivery_pincode: document.getElementById("edit-pincode").value.trim(),
            order_value: Number(document.getElementById("edit-amount").value),
            payment_mode: document.getElementById("edit-payment").value,
            product_category: document.getElementById("edit-category").value.trim(),
            previous_order_count: Number(document.getElementById("edit-prev-orders").value || 0),
            previous_rto_count: Number(document.getElementById("edit-prev-rtos").value || 0),
            actual_outcome: document.getElementById("edit-outcome").value,
        };

        try {
            const response = await fetch(`${apiPrefix}/orders/${encodeURIComponent(orderId)}`, {
                method: "PUT",
                headers: { "Content-Type": "application/json", Accept: "application/json" },
                credentials: "same-origin",
                body: JSON.stringify(body),
            });
            const payload = await response.json();
            if (!response.ok || !payload?.success) {
                showBoxError("edit-order-error", payload?.message || "Could not update order.");
                return;
            }
            bootstrap.Modal.getInstance(document.getElementById("editOrderModal"))?.hide();
            editForm.classList.remove("was-validated");
            ui.showToast(`Order ${orderId} updated.`, "success");
            fetchOrders();
        } catch (_err) {
            showBoxError("edit-order-error", "Network error while updating order.");
        }
    });

    // CSV Upload
    const csvForm = document.getElementById("csv-upload-form");
    const csvInput = document.getElementById("csv-file-input");
    const summaryCard = document.getElementById("csv-summary-card");

    document.getElementById("dismiss-csv-summary")?.addEventListener("click", () => {
        summaryCard.classList.add("d-none");
    });

    function renderCsvSummary(summary) {
        document.getElementById("csv-sum-total").textContent = summary.total_rows;
        document.getElementById("csv-sum-success").textContent = summary.success_count;
        document.getElementById("csv-sum-dup").textContent = summary.duplicate_count;
        document.getElementById("csv-sum-failed").textContent = summary.failed_count;

        const invalidWrapper = document.getElementById("csv-invalid-wrapper");
        const invalidBody = document.getElementById("csv-invalid-body");
        if (summary.invalid_rows?.length) {
            invalidWrapper.classList.remove("d-none");
            invalidBody.innerHTML = summary.invalid_rows
                .map(
                    (row) => `
                    <tr>
                        <td class="tabular-nums">${row.row_number}</td>
                        <td class="tabular-nums">${ui.escapeHtml(row.order_id || "—")}</td>
                        <td class="text-danger small">${ui.escapeHtml(row.error)}</td>
                    </tr>
                `
                )
                .join("");
        } else {
            invalidWrapper.classList.add("d-none");
            invalidBody.innerHTML = "";
        }
        summaryCard.classList.remove("d-none");
    }

    csvForm?.addEventListener("submit", async (e) => {
        e.preventDefault();
        clearBoxError("csv-upload-error");

        const file = csvInput.files?.[0];
        if (!file || !file.name.toLowerCase().endsWith(".csv")) {
            csvInput.setCustomValidity("Please choose a valid .csv file.");
            csvForm.classList.add("was-validated");
            return;
        }
        csvInput.setCustomValidity("");

        const formData = new FormData();
        formData.append("file", file);

        const submitBtn = document.getElementById("csv-upload-submit");
        submitBtn.disabled = true;
        submitBtn.textContent = "Uploading...";

        try {
            const response = await fetch(`${apiPrefix}/orders/upload-csv`, {
                method: "POST",
                credentials: "same-origin",
                body: formData,
            });
            const payload = await response.json();
            if (!response.ok || !payload?.success) {
                showBoxError("csv-upload-error", payload?.message || "CSV upload failed.");
                return;
            }

            bootstrap.Modal.getInstance(document.getElementById("uploadCsvModal"))?.hide();
            csvForm.reset();
            csvForm.classList.remove("was-validated");
            renderCsvSummary(payload.data);
            ui.showToast(payload.message, payload.data.failed_count > 0 ? "warning" : "success");
            fetchOrders();
        } catch (_err) {
            showBoxError("csv-upload-error", "Network error during CSV upload.");
        } finally {
            submitBtn.disabled = false;
            submitBtn.textContent = "Upload & Import";
        }
    });

    fetchOrders();
})();
