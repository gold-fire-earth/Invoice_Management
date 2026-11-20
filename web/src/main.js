import { createApp } from "vue";
import { createRouter, createWebHashHistory } from "vue-router";
import App from "./App.vue";
import LedgerPage from "./pages/LedgerPage.vue";
import OverviewPage from "./pages/OverviewPage.vue";
import SettingsPage from "./pages/SettingsPage.vue";
import LoginPage from "./pages/LoginPage.vue";
import { store } from "./store";
import api from "./api";
import "./app.css";

const router = createRouter({
  history: createWebHashHistory(),
  routes: [
    { path: "/", component: OverviewPage },
    { path: "/invoices", component: LedgerPage },
    { path: "/trash", component: LedgerPage, props: { trashed: true } },
    { path: "/settings", component: SettingsPage },
    { path: "/login", component: LoginPage },
  ],
});

router.beforeEach((to) => {
  if (!store.user && to.path !== "/login") return "/login";
  if (store.user && to.path === "/login") return "/";
});

// 先问一次会话状态再挂载，避免登录页闪现
(async () => {
  try {
    store.user = (await api("/auth/status")).user;
  } catch {
    store.user = null;
  }
  store.authReady = true;
  createApp(App).use(router).mount("#app");
})();
