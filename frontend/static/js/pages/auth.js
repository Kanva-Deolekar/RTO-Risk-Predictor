/**
 * Authentication page handlers wired to Flask REST APIs:
 * - POST /api/v1/auth/register
 * - POST /api/v1/auth/login
 */
(function () {
    "use strict";

    const apiPrefix = (window.APP_CONFIG?.API_PREFIX || "/api/v1").replace(/\/+$/, "");

    function showError(elementId, message) {
        const el = document.getElementById(elementId);
        if (!el) return;
        el.textContent = message;
        el.classList.remove("d-none");
    }

    function clearError(elementId) {
        const el = document.getElementById(elementId);
        if (!el) return;
        el.textContent = "";
        el.classList.add("d-none");
    }

    function getSafeNextUrl() {
        const params = new URLSearchParams(window.location.search);
        const next = params.get("next") || "";
        // Prevent open-redirect: only allow relative in-app paths
        if (next.startsWith("/") && !next.startsWith("//")) {
            return next;
        }
        return "/dashboard";
    }

    function setLoading(button, isLoading, loadingText, defaultText) {
        if (!button) return;
        button.disabled = isLoading;
        button.textContent = isLoading ? loadingText : defaultText;
    }

    const registerForm = document.getElementById("register-form");
    if (registerForm) {
        const pwd = document.getElementById("reg-password");
        const confirmPwd = document.getElementById("reg-confirm-password");
        const submitBtn = document.getElementById("register-submit-btn");

        function validatePasswordMatch() {
            if (confirmPwd.value !== pwd.value) {
                confirmPwd.setCustomValidity("Passwords do not match.");
            } else {
                confirmPwd.setCustomValidity("");
            }
        }

        pwd?.addEventListener("input", validatePasswordMatch);
        confirmPwd?.addEventListener("input", validatePasswordMatch);

        registerForm.addEventListener("submit", async (e) => {
            e.preventDefault();
            clearError("register-error");
            validatePasswordMatch();

            if (!registerForm.checkValidity()) {
                registerForm.classList.add("was-validated");
                return;
            }

            setLoading(submitBtn, true, "Creating account...", "Create Account");

            try {
                const response = await fetch(`${apiPrefix}/auth/register`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json", Accept: "application/json" },
                    credentials: "same-origin",
                    body: JSON.stringify({
                        business_name: document.getElementById("reg-business").value.trim(),
                        email: document.getElementById("reg-email").value.trim(),
                        password: pwd.value,
                        confirm_password: confirmPwd.value,
                    }),
                });

                const payload = await response.json();
                if (!response.ok || !payload?.success) {
                    showError("register-error", payload?.message || "Registration failed. Please try again.");
                    return;
                }

                window.location.href = "/dashboard";
            } catch (_err) {
                showError("register-error", "Unable to reach the server. Please check your connection.");
            } finally {
                setLoading(submitBtn, false, "Creating account...", "Create Account");
            }
        });
    }

    const loginForm = document.getElementById("login-form");
    if (loginForm) {
        const submitBtn = document.getElementById("login-submit-btn");

        loginForm.addEventListener("submit", async (e) => {
            e.preventDefault();
            clearError("login-error");

            if (!loginForm.checkValidity()) {
                loginForm.classList.add("was-validated");
                return;
            }

            setLoading(submitBtn, true, "Signing in...", "Log In");

            try {
                const response = await fetch(`${apiPrefix}/auth/login`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json", Accept: "application/json" },
                    credentials: "same-origin",
                    body: JSON.stringify({
                        email: document.getElementById("login-email").value.trim(),
                        password: document.getElementById("login-password").value,
                        remember: Boolean(document.getElementById("remember-me")?.checked),
                    }),
                });

                const payload = await response.json();
                if (!response.ok || !payload?.success) {
                    showError("login-error", payload?.message || "Invalid email or password.");
                    return;
                }

                window.location.href = getSafeNextUrl();
            } catch (_err) {
                showError("login-error", "Unable to reach the server. Please check your connection.");
            } finally {
                setLoading(submitBtn, false, "Signing in...", "Log In");
            }
        });
    }

    const forgotForm = document.getElementById("forgot-password-form");
    if (forgotForm) {
        forgotForm.addEventListener("submit", (e) => {
            e.preventDefault();
            if (!forgotForm.checkValidity()) {
                forgotForm.classList.add("was-validated");
                return;
            }

            const modalEl = document.getElementById("forgotPasswordModal");
            bootstrap.Modal.getInstance(modalEl)?.hide();
            window.RTO_UI?.showToast(
                "Password reset email delivery is not configured yet.",
                "warning"
            );
            forgotForm.classList.remove("was-validated");
            forgotForm.reset();
        });
    }
})();
