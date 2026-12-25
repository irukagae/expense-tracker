export async function apiRequest(url, method, data) {
    const options = {
        method,
        headers: { Accept: "application/json" },
    };

    if (data !== undefined) {
        options.headers["Content-Type"] = "application/json";
        options.body = JSON.stringify(data);
    }

    const response = await fetch(url, options);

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