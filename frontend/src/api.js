async function request(path, options = {}) {
  const res = await fetch(`/api${path}`, options);
  const body = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = body.detail;
    const message = typeof detail === "string" ? detail : detail?.message || `Request failed (${res.status})`;
    const err = new Error(message);
    err.errors = detail?.errors || [];
    throw err;
  }
  return body;
}

export const api = {
  meta: () => request("/meta"),
  brief: () => request("/brief"),
  orders: (params = {}) => {
    const q = new URLSearchParams(Object.entries(params).filter(([, v]) => v));
    return request(`/orders?${q}`);
  },
  order: (id) => request(`/orders/${encodeURIComponent(id)}`),
  advance: (id, qcPassed) =>
    request(`/orders/${encodeURIComponent(id)}/advance`, {
      method: "POST", headers: { "content-type": "application/json" },
      body: JSON.stringify(qcPassed === undefined ? {} : { qc_passed: qcPassed }),
    }),
  ship: (id) => request(`/orders/${encodeURIComponent(id)}/ship`, { method: "POST" }),
  raiseIssue: (id, description) =>
    request(`/orders/${encodeURIComponent(id)}/issues`, {
      method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ description }),
    }),
  resolveIssue: (issueId) => request(`/issues/${issueId}/resolve`, { method: "POST" }),
  report: (name) => request(`/reports/${name}`),
  ask: (question) =>
    request("/copilot", {
      method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ question }),
    }),
  agent: (question) =>
    request("/agent", {
      method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ question }),
    }),
  traces: () => request("/ai/traces"),
  importCsv: (file) => {
    const form = new FormData();
    form.append("file", file);
    return request("/import", { method: "POST", body: form });
  },
};
