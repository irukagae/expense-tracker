const main = document.querySelector("main");
const nav = document.getElementById("auth-nav");
const tokenKey = "expense_tracker_access_token";

async function loadPrivatePage() {
    const token = sessionStorage.getItem(tokenKey);

    if (!token) {
        window.location.replace(nav.dataset.loginUrl);
        return;
    }

    const response = await fetch(window.location.href, {
        headers: {
            Accept: "text/html",
            Authorization: `Bearer ${token}`,
        },
        cache: "no-store",
    });

    if (response.status === 401) {
        sessionStorage.removeItem(tokenKey);
        window.location.replace(nav.dataset.loginUrl);
        return;
    }

    // Both the success template and your 403/404 error template have a <main>.
    const page = new DOMParser().parseFromString(await response.text(), "text/html");
    const content = page.querySelector("main");

    if (!content || content.hasAttribute("data-private-page")) {
        throw new Error("Could not load this page.");
    }

    main.replaceChildren(...content.childNodes);
    document.title = page.title;

    if (response.ok) {
        await import("./expense_forms.js");
    }
}

if (main.hasAttribute("data-private-page")) {
    loadPrivatePage().catch(() => {
        main.textContent = "Could not load this page. Refresh to try again.";
    });

    // Recheck the session if Back/Forward restores an old dashboard.
    window.addEventListener("pageshow", (event) => {
        if (event.persisted) window.location.reload();
    });
}