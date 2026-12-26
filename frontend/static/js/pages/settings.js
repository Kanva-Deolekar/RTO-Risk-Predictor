/**
 * Settings page wired to Flask Seller Profile API:
 * - GET /api/v1/profile
 * - PUT /api/v1/profile
 */
(function () {
    "use strict";

    const ui = window.RTO_UI;
    const apiPrefix = (window.APP_CONFIG?.API_PREFIX || "/api/v1").replace(/\/+$/, "");
    if (!ui) return;

    const businessEl = document.getElementById("set-business-name");
    const ownerEl = document.getElementById("set-owner-name");
    const emailEl = document.getElementById("set-email");
    const phoneEl = document.getElementById("set-phone");
    const gstinEl = document.getElementById("set-gstin");
    const cityEl = document.getElementById("set-dispatch-city");

    // Email is read-only for profile updates (account identifier)
    if (emailEl) {
        emailEl.readOnly = true;
    }

    async function loadProfile() {
        try {
            const response = await fetch(`${apiPrefix}/profile`, {
                headers: { Accept: "application/json" },
                credentials: "same-origin",
            });
            if (response.status === 401) {
                window.location.href = "/login?next=/settings";
                return;
            }
            const payload = await response.json();
            const profile = payload?.data?.profile;
            if (!response.ok || !profile) return;

            businessEl.value = profile.business_name || "";
            ownerEl.value = profile.owner_name || "";
            emailEl.value = profile.email || "";
            phoneEl.value = profile.phone || "";
            gstinEl.value = profile.gstin || "";
            cityEl.value = profile.dispatch_city || "";
        } catch (_err) {
            ui.showToast("Could not load seller profile from server.", "danger");
        }
    }

    const profileForm = document.getElementById("profile-settings-form");
    profileForm?.addEventListener("submit", async (e) => {
        e.preventDefault();
        if (!profileForm.checkValidity()) {
            profileForm.classList.add("was-validated");
            return;
        }

        try {
            const response = await fetch(`${apiPrefix}/profile`, {
                method: "PUT",
                headers: { "Content-Type": "application/json", Accept: "application/json" },
                credentials: "same-origin",
                body: JSON.stringify({
                    business_name: businessEl.value.trim(),
                    owner_name: ownerEl.value.trim(),
                    phone: phoneEl.value.trim(),
                    gstin: gstinEl.value.trim(),
                    dispatch_city: cityEl.value.trim(),
                }),
            });
            const payload = await response.json();
            if (!response.ok || !payload?.success) {
                ui.showToast(payload?.message || "Failed to update seller profile.", "danger");
                return;
            }
            profileForm.classList.remove("was-validated");
            ui.showToast("Seller profile updated successfully.", "success");
        } catch (_err) {
            ui.showToast("Unable to save profile. Please try again.", "danger");
        }
    });

    function bindPreviewForm(formId, successMessage) {
        const form = document.getElementById(formId);
        form?.addEventListener("submit", (e) => {
            e.preventDefault();
            if (!form.checkValidity()) {
                form.classList.add("was-validated");
                return;
            }
            form.classList.remove("was-validated");
            ui.showToast(successMessage, "primary");
        });
    }

    bindPreviewForm("notifications-settings-form", "Notification preferences updated locally (UI preview only).");
    bindPreviewForm("business-settings-form", "Business thresholds validated (UI preview only — not persisted yet).");

    loadProfile();
})();
