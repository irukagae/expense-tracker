export async function apiRequest(url, method, data) {
    const target = new URL(url, window.location.href);
    const headers = { Accept: "application/json" };
    const token = sessionStorage.getItem("expense_tracker_access_token");

    if (token && target.origin === window.location.origin) {
        headers.Authorization = `Bearer ${token}`;
    }

    const options = { method, headers };

    if (data !== undefined) {
        headers["Content-Type"] = "application/json";
        options.body = JSON.stringify(data);
    }

    const response = await fetch(target, options);

    if (!response.ok) {
        const body = await response.json().catch(() => ({}));
        const detail = body.detail;

        if (Array.isArray(detail)) {
            const messages = detail.map((error) => {
                const field = error.loc?.slice(1).join(".") || "Request";
                return `${field}: ${error.msg}`;
            });
            throw new Error(messages.join(" · "));
        }

        throw new Error(
            typeof detail === "string" ? detail : `Request failed (${response.status})`
        );
    }

    if (response.status === 204) return;
    return response.json();
}