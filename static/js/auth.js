import { apiRequest } from "./api.js";

const tokenKey = "expense_tracker_access_token";
const nav = document.getElementById("auth-nav");

async function signIn(username, password) {
    const response = await fetch(nav.dataset.tokenUrl, {
        method: "POST",
        headers: { Accept: "application/json" },
        body: new URLSearchParams({ username, password }),
    });

    if (response.status === 401) {
        throw new Error("Incorrect username or password.");
    }

    if (!response.ok) {
        throw new Error(`Sign-in failed (${response.status}). Please try again.`);
    }

    const data = await response.json();
    if (!data.access_token) {
        throw new Error("The server did not return an access token.");
    }

    sessionStorage.setItem(tokenKey, data.access_token);
}

function showAccount(username) {
    document.getElementById("guest-links").hidden = Boolean(username);
    document.getElementById("signed-in-links").hidden = !username;
    document.getElementById("signed-in-name").textContent = username || "";
}

async function updateNavigation() {
    const token = sessionStorage.getItem(tokenKey);
    if (!token) {
        showAccount(null);
        return;
    }

    try {
        const response = await fetch(nav.dataset.meUrl, {
            headers: {
                Accept: "application/json",
                Authorization: `Bearer ${token}`,
            },
        });

        if (response.status === 401) {
            sessionStorage.removeItem(tokenKey);
            showAccount(null);
            return;
        }

        if (!response.ok) throw new Error();

        const user = await response.json();
        showAccount(user.username);

        // Pre-fill the existing Add expense form for the signed-in user.
        // defaultValue survives the form.reset() in expense_forms.js.
        const ownerInput = document.querySelector('#expense-form [name="user_id"]');
        if (ownerInput) ownerInput.defaultValue = String(user.id);
    } catch {
        showAccount("Account unavailable");
    }
}

function handleSubmit(formId, submit) {
    const form = document.getElementById(formId);
    if (!form) return;

    form.addEventListener("submit", async (event) => {
        event.preventDefault();

        const button = form.querySelector('button[type="submit"]');
        const errorBox = form.querySelector(".form-error");
        if (button.disabled) return;

        button.disabled = true;
        errorBox.textContent = "";

        try {
            await submit(form);
        } catch (error) {
            errorBox.textContent = error.message;
        } finally {
            button.disabled = false;
        }
    });
}

handleSubmit("login-form", async (form) => {
    await signIn(
        form.elements.username.value.trim(),
        form.elements.password.value
    );

    window.location.replace(nav.dataset.homeUrl);
});

handleSubmit("register-form", async (form) => {
    const fields = form.elements;
    const username = fields.username.value.trim();
    const password = fields.password.value;

    if (password !== fields.confirm_password.value) {
        throw new Error("The passwords do not match.");
    }

    if (password !== password.trim()) {
        throw new Error("Remove spaces at the beginning or end of your password.");
    }

    await apiRequest(form.action, "POST", {
        username,
        email: fields.email.value.trim(),
        password,
    });

    // Registration has succeeded. If login fails, avoid creating the user twice.
    try {
        await signIn(username, password);
    } catch {
        const loginUrl = new URL(nav.dataset.loginUrl);
        loginUrl.searchParams.set("registered", "1");
        window.location.replace(loginUrl);
        return;
    }

    window.location.replace(nav.dataset.homeUrl);
});

document.getElementById("logout-button").addEventListener("click", () => {
    sessionStorage.removeItem(tokenKey);
    window.location.replace(nav.dataset.homeUrl);
});

const registrationMessage = document.getElementById("registration-message");
if (registrationMessage && new URLSearchParams(location.search).has("registered")) {
    registrationMessage.hidden = false;
}

window.addEventListener("pageshow", updateNavigation);