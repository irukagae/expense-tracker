import { apiRequest } from "./api.js";

const form = document.querySelector("#forgot-password-form, #reset-password-form");

if (form) {
    form.addEventListener("submit", async (event) => {
        event.preventDefault();

        const button = form.querySelector('button[type="submit"]');
        const errorBox = form.querySelector(".form-error");

        if (button.disabled) return;
        button.disabled = true;
        errorBox.textContent = "";

        try {
            if (form.id === "forgot-password-form") {
                await apiRequest(form.action, "POST", {
                    email: form.elements.email.value.trim().toLowerCase(),
                });

                form.hidden = true;
                document.getElementById("reset-email-message").textContent =
                    "If an account exists with that email address, you’ll receive a password reset link.";
                return;
            }

            const password = form.elements.new_password.value;
            if (password !== form.elements.confirm_password.value) {
                throw new Error("The passwords do not match.");
            }

            const token = new URLSearchParams(window.location.search).get("token");
            await apiRequest(form.action, "POST", {
                token,
                new_password: password,
            });

            window.location.replace(`${form.dataset.loginUrl}?reset=1`);
        } catch (error) {
            errorBox.textContent = error.message;
        } finally {
            button.disabled = false;
        }
    });
}