/**
 * Settings page validation and pre-population from MOCK_PREVIEW_DATA.
 * UI preview only — no changes are persisted to a backend database.
 */
(function () {
    "use strict";

    const ui = window.RTO_UI;
    const profile = window.MOCK_PREVIEW_DATA?.sellerProfile;
    if (!ui) return;

    if (profile) {
        document.getElementById("set-business-name").value = profile.businessName;
        document.getElementById("set-owner-name").value = profile.ownerName;
        document.getElementById("set-email").value = profile.email;
        document.getElementById("set-phone").value = profile.phone;
        document.getElementById("set-gstin").value = profile.gstin;
        document.getElementById("set-dispatch-city").value = profile.dispatchCity;
    }

    function bindPreviewForm(formId, successMessage) {
        const form = document.getElementById(formId);
        form?.addEventListener("submit", (e) => {
            e.preventDefault();
            if (!form.checkValidity()) {
                form.classList.add("was-validated");
                return;
            }
            form.classList.remove("was-validated");
            ui.showToast(successMessage, "success");
        });
    }

    bindPreviewForm("profile-settings-form", "Seller profile validated (UI preview only — not saved).");
    bindPreviewForm("notifications-settings-form", "Notification preferences updated locally (UI preview only).");
    bindPreviewForm("business-settings-form", "Business thresholds validated (UI preview only — not saved).");
})();
