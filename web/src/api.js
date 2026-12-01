let ssoEnabled = false;

export function setSsoEnabled(v) {
  ssoEnabled = !!v;
}

export default async function api(path, opts = {}) {
  const init = { method: opts.method || "GET", headers: {} };
  if (opts.body instanceof FormData) {
    init.body = opts.body;
  } else if (opts.body !== undefined) {
    init.headers["Content-Type"] = "application/json";
    init.body = JSON.stringify(opts.body);
  }
  const res = await fetch(`/api${path}`, init);
  if (!res.ok) {
    // 会话过期：SSO 开启走统一登录（带回跳），关闭时维持跳 hash 登录页。
    // auth 端点自身的 401 是密码错误，不跳。
    if (res.status === 401 && !path.startsWith("/auth") && !location.hash.startsWith("#/login")) {
      if (ssoEnabled) {
        const next = location.pathname + location.hash;
        location.href = "/auth/login?next=" + encodeURIComponent(next);
      } else {
        location.hash = "#/login";
      }
    }
    let detail = null;
    try { detail = (await res.json()).detail; } catch { /* 非 JSON 错误体 */ }
    const msg = typeof detail === "string" ? detail : (detail?.message || `请求失败 (${res.status})`);
    const err = new Error(msg);
    err.status = res.status;
    err.detail = detail;
    throw err;
  }
  return res.status === 204 ? null : res.json();
}
