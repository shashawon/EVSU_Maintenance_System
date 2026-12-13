(() => {
  let getToken = () => null;

  function readableError(detail) {
    if (Array.isArray(detail)) {
      return detail.map((item) => {
        const field = Array.isArray(item.loc) ? item.loc.slice(1).join(" → ") : "";
        return `${field ? `${field}: ` : ""}${item.msg || "Invalid value"}`;
      }).join("\n");
    }
    if (typeof detail === "string" && detail.trim()) return detail;
    if (detail && typeof detail === "object") {
      return detail.message || detail.msg || "The request could not be completed.";
    }
    return "The request could not be completed.";
  }

  async function api(path, options = {}) {
    const headers = { ...(options.headers || {}) };
    const token = getToken();
    if (token) headers.Authorization = `Bearer ${token}`;
    let body = options.body;
    if (!(body instanceof FormData) && body && typeof body !== "string") {
      headers["Content-Type"] = "application/json";
      body = JSON.stringify(body);
    }
    const response = await fetch(path, { ...options, body, headers });
    const data = await response.json().catch(() => ({ detail: "Unexpected server response" }));
    if (!response.ok) throw new Error(readableError(data.detail));
    return data;
  }

  window.EvsuApi = {
    configure(tokenProvider) { getToken = tokenProvider; },
    api,
    readableError,
  };
})();
