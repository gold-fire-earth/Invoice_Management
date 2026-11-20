import { reactive, watch } from "vue";
import api from "./api";

export const store = reactive({
  theme: localStorage.getItem("theme") || "light",
  user: null,          // {id, username, role} | null
  authReady: false,
  companies: [],
  companyId: Number(localStorage.getItem("companyId")) || null,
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

export async function logout() {
  try { await api("/auth/logout", { method: "POST" }); } catch { /* 忽略 */ }
  store.user = null;
  store.companies = [];
  store.companyId = null;
  location.hash = "#/login";
}
