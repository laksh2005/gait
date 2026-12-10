// Thin wrapper over the backend API. Errors carry the server's plain-language message.
async function request(method, path, body) {
  const opts = { method, headers: {} };
  if (body instanceof FormData) opts.body = body;
  else if (body !== undefined) {
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(body);
  }
  const res = await fetch(`/api${path}`, opts);
  const data = res.headers.get("content-type")?.includes("json") ? await res.json() : null;
  if (!res.ok) {
    const detail = data?.detail;
    const err = new Error(detail?.problems?.join(" ") || (typeof detail === "string" ? detail : `Request failed (${res.status})`));
    err.problems = detail?.problems || [err.message];
    err.status = res.status;
    throw err;
  }
  return data;
}

export const api = {
  upload: (form) => request("POST", "/analyses", form),
  list: () => request("GET", "/analyses"),
  job: (id) => request("GET", `/jobs/${id}`),
  retry: (id) => request("POST", `/jobs/${id}/retry`),
  analysis: (id, v) => request("GET", `/analyses/${id}${v ? `?version=${v}` : ""}`),
  tracks: (id, v) => request("GET", `/analyses/${id}/tracks${v ? `?version=${v}` : ""}`),
  versions: (id) => request("GET", `/analyses/${id}/versions`),
  rerun: (id, params, base_version) => request("POST", `/analyses/${id}/rerun`, { params, base_version }),
  review: (id, cycle, body) => request("POST", `/analyses/${id}/cycles/${cycle}/review`, body),
  summary: (id, version) => request("POST", `/analyses/${id}/summary`, { version }),
  ask: (id, question, version) => request("POST", `/analyses/${id}/ask`, { question, version }),
  share: (id, version) => request("POST", `/analyses/${id}/share`, { version }),
  shares: (id) => request("GET", `/analyses/${id}/shares`),
  revoke: (id, token) => request("DELETE", `/analyses/${id}/share?token=${encodeURIComponent(token)}`),
  shared: (token) => request("GET", `/share/${token}`),
  sharedTracks: (token) => request("GET", `/share/${token}/tracks`),
};

export const videoUrl = (id) => `/api/analyses/${id}/video`;
export const sharedVideoUrl = (token) => `/api/share/${token}/video`;

// Poll a job until it is done or failed.
export async function waitForJob(jobId, onUpdate) {
  for (;;) {
    const job = await api.job(jobId);
    onUpdate?.(job);
    if (job.state === "done" || job.state === "failed") return job;
    await new Promise((r) => setTimeout(r, 1000));
  }
}
