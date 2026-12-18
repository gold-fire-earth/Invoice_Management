import { reactive, watch } from "vue";
import api from "./api";

export const store = reactive({
  theme: localStorage.getItem("theme") || "light",
  user: null,          // {id, username, role} | null
  authReady: false,
  companies: [],
  companyId: Number(localStorage.getItem("companyId")) || null,
  stats: null,         // 全局摘要（含 pendingAmount）
  sso: { enabled: false, login_url: "/auth/login", logout_url: "/auth/logout" },
  allowLocalLogin: true,
});

watch(() => store.theme, (v) => {
  localStorage.setItem("theme", v);
  document.documentElement.dataset.theme = v;
});

watch(() => store.companyId, (v) => {
  if (v) localStorage.setItem("companyId", v);
});

function currentMonth() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
}

function withPending(stats) {
  if (!stats) return null;
  const pending = (stats.reimbursement || []).find((x) => x.status === "未报销");
  return { ...stats, pendingAmount: pending ? pending.amount : 0 };
}

// ---- 去重状态：缓存键 + 进行中 Promise ----
let companiesLoadedFor = null;
let companiesPromise = null;
let companiesPromiseKey = null;

let statsKey = null;
let statsPromise = null;
let statsPromiseKey = null;

/** 公司列表：默认命中缓存直接返回；同一用户并发请求共享一个 Promise；force=true 强制刷新 */
export async function refreshCompanies({ force = false } = {}) {
  if (!store.user) {
    store.companies = [];
    companiesLoadedFor = null;
    return [];
  }
  const key = String(store.user.id);
  if (!force && companiesLoadedFor === key) return store.companies;
  if (!force && companiesPromise && companiesPromiseKey === key) return companiesPromise;

  const p = (async () => {
    try {
      const list = await api("/companies");
      if (companiesPromise !== p) return store.companies; // 已有更新的请求
      store.companies = list;
      companiesLoadedFor = key;
      if (!list.length) {
        store.companyId = null;
      } else if (!list.some((c) => c.id === store.companyId)) {
        store.companyId = list[0].id;
      }
      return list;
    } catch (e) {
      console.error("加载公司失败", e);
      return store.companies;
    }
  })();
  companiesPromise = p;
  companiesPromiseKey = key;
  p.then(() => {
    if (companiesPromise === p) {
      companiesPromise = null;
      companiesPromiseKey = null;
    }
  });
  return p;
}

/** 兼容旧调用名：刷新（默认走缓存去重，与 refreshCompanies 等价） */
export const loadCompanies = refreshCompanies;

/**
 * 全局摘要统计：按 用户/公司/月份 缓存；并发同键请求去重。
 * 增删改发票后调用 refreshStats({ force: true }) 同步顶栏数字。
 */
export async function refreshStats({ month, force = false } = {}) {
  if (!store.user) {
    store.stats = null;
    statsKey = null;
    return null;
  }
  const m = month || currentMonth();
  const key = `${store.user.id}:${store.companyId || 0}:${m}`;
  if (!force && statsKey === key && store.stats) return store.stats;
  if (!force && statsPromise && statsPromiseKey === key) return statsPromise;

  const p = (async () => {
    try {
      const params = new URLSearchParams();
      if (store.companyId) params.set("company_id", store.companyId);
      params.set("month", m);
      const s = await api(`/stats?${params.toString()}`);
      if (statsPromise !== p) return store.stats; // 已有更新的请求
      store.stats = withPending(s);
      statsKey = key;
      return store.stats;
    } catch (e) {
      console.error("加载统计失败", e);
      if (statsPromise === p) {
        store.stats = null;
        statsKey = null;
      }
      return null;
    }
  })();
  statsPromise = p;
  statsPromiseKey = key;
  p.then(() => {
    if (statsPromise === p) {
      statsPromise = null;
      statsPromiseKey = null;
    }
  });
  return p;
}

export function logout() {
  // 必须由服务端销毁本地会话；SSO 开启时它还会 302 到统一登出，再回到登录页。
  companiesLoadedFor = null;
  companiesPromise = null;
  companiesPromiseKey = null;
  statsKey = null;
  statsPromise = null;
  statsPromiseKey = null;
  store.user = null;
  store.companies = [];
  store.companyId = null;
  store.stats = null;
  window.location.href = "/auth/logout";
}
