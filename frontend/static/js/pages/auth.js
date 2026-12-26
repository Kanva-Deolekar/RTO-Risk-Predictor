/**
 * Client-side validation for Login, Registration, and Forgot Password forms.
 * Note: UI preview only — no backend auth API is called yet.
 */
(function () {
    "use strict";

    const registerForm = document.getElementById("register-form");
    if (registerForm) {
        const pwd = document.getElementById("reg-password");
        const confirmPwd = document.getElementById("reg-confirm-password");

        function validatePasswordMatch() {
            if (confirmPwd.value !== pwd.value) {
                confirmPwd.setCustomValidity("Passwords do not match.");
            } else {
                confirmPwd.setCustomValidity("");
            }
        }

        pwd?.addEventListener("input", validatePasswordMatch);
        confirmPwd?.addEventListener("input", validatePasswordMatch);

        registerForm.addEventListener("submit", (e) => {
            e.preventDefault();
            validatePasswordMatch();

            if (!registerForm.checkValidity()) {
                registerForm.classList.add("was-validated");
                return;
            }

            window.RTO_UI?.showToast(
                "Registration form validated (UI preview only — not saved to a backend).",
                "success"
            );
            registerForm.classList.remove("was-validated");
            registerForm.reset();
        });
    }

    const loginForm = document.getElementById("login-form");
    if (loginForm) {
        loginForm.addEventListener("submit", (e) => {
            e.preventDefault();
            if (!loginForm.checkValidity()) {
                loginForm.classList.add("was-validated");
                return;
            }

            window.RTO_UI?.showToast(
                "Login form validated (UI preview only — no authentication backend connected).",
                "primary"
            );
            loginForm.classList.remove("was-validated");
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
                "Password reset preview submitted (no email sent — backend not connected).",
                "warning"
            );
            forgotForm.classList.remove("was-validated");
            forgotForm.reset();
        });
    }
})();
