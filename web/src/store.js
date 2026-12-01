import { reactive, watch } from "vue";
import api from "./api";

export const store = reactive({
  theme: localStorage.getItem("theme") || "light",
  user: null,          // {id, username, role} | null
  authReady: false,
  companies: [],
  companyId: Number(localStorage.getItem("companyId")) || null,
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

export async function loadCompanies() {
  if (!store.user) return;
  try {
    store.companies = await api("/companies");
    if (!store.companies.length) {
      store.companyId = null;
    } else if (!store.companies.some((c) => c.id === store.companyId)) {
      store.companyId = store.companies[0].id;
    }
  } catch (e) {
    console.error("加载公司失败", e);
  }
}

export function logout() {
  // 必须由服务端销毁本地会话；SSO 开启时它还会 302 到统一登出，再回到登录页。
  store.user = null;
  store.companies = [];
  store.companyId = null;
  window.location.href = "/auth/logout";
}
