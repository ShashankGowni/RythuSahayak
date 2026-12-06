const API_BASE = "/api/v1";

function token() {
  return localStorage.getItem("rythu_token") || "";
}

function setToken(t) {
  if (t) localStorage.setItem("rythu_token", t);
  else localStorage.removeItem("rythu_token");
}

function authHeaders(extra = {}) {
  const t = token();
  const h = {};
  if (t) h["Authorization"] = "Bearer " + t;
  return Object.assign(h, extra);
}

async function request(path, opts = {}) {
  const headers = Object.assign({}, authHeaders(), opts.headers || {});
  const res = await fetch(API_BASE + path, {
    ...opts,
    headers,
  });
  if (res.status === 401) {
    setToken(null);
    window.location.hash = "#/login";
    throw new Error("Unauthorized");
  }
  if (res.status === 403) {
    throw new Error("Forbidden");
  }
  let data = null;
  const ct = res.headers.get("content-type") || "";
  if (ct.includes("application/json")) {
    data = await res.json();
  }
  if (!res.ok) {
    const err = new Error((data && data.detail) || res.statusText);
    err.status = res.status;
    err.data = data;
    throw err;
  }
  return data;
}

function get(path, params) {
  let url = path;
  if (params) {
    const qs = new URLSearchParams(params).toString();
    if (qs) url += "?" + qs;
  }
  return request(url, { method: "GET" });
}

function post(path, body, headers) {
  return request(path, {
    method: "POST",
    headers: Object.assign({ "Content-Type": "application/json" }, headers),
    body: JSON.stringify(body),
  });
}

function patch(path, body) {
  return request(path, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

function put(path, body) {
  return request(path, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

function del(path) {
  return request(path, { method: "DELETE" });
}

function postForm(path, formData) {
  return request(path, { method: "POST", body: formData });
}

// Authenticated binary download (a plain <a href> cannot send the JWT header).
async function download(path) {
  const res = await fetch(API_BASE + path, { headers: authHeaders() });
  if (res.status === 401) {
    setToken(null);
    window.location.hash = "#/login";
    throw new Error("Unauthorized");
  }
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const data = await res.json();
      detail = data.detail || detail;
    } catch (e) {}
    throw new Error(detail);
  }
  const blob = await res.blob();
  const disposition = res.headers.get("content-disposition") || "";
  let filename = "document";
  const match = /filename\*?=(?:UTF-8''|"?)([^";]+)/i.exec(disposition);
  if (match) {
    try {
      filename = decodeURIComponent(match[1].replace(/"/g, ""));
    } catch (e) {
      filename = match[1].replace(/"/g, "");
    }
  }
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

// Classic script: expose for app.js.
window.API_BASE = API_BASE;
window.api = { token, setToken, get, post, patch, put, del, postForm, download };
