<script setup>
import { computed, watch, onMounted } from "vue";
import { useRoute, useRouter } from "vue-router";
import { Sun, Moon, LogOut } from "lucide-vue-next";
import { store, refreshCompanies, refreshStats, logout } from "./store";
import AppSelect from "./components/AppSelect.vue";
import ToastHost from "./components/ToastHost.vue";
import ConfirmDialog from "./components/ConfirmDialog.vue";
import PasswordDialog from "./components/PasswordDialog.vue";

const route = useRoute();
const router = useRouter();
const companyOptions = computed(() => store.companies.map((c) => ({ value: c.id, label: c.name })));
const needsReviewCount = computed(() => store.stats?.needs_review || 0);

onMounted(async () => {
  document.documentElement.dataset.theme = store.theme;
  if (store.user) {
    await refreshCompanies();
    refreshStats();
  }
});
watch(() => store.companyId, () => {
  if (store.user) refreshStats();
});

function toggleTheme() {
  store.theme = store.theme === "dark" ? "light" : "dark";
}

function goNeedsReview() {
  router.push({ path: "/invoices", query: { needs_review: "true" } });
}
</script>

<template>
  <header class="app-header">
    <div class="hdr-main">
      <router-link to="/" class="brand" aria-label="发票盒首页">
        <span class="brand-mark" aria-hidden="true">票</span>
        <span class="brand-name">发票盒</span>
      </router-link>

      <nav v-if="route.path !== '/login'" class="hdr-nav" aria-label="主导航">
        <router-link to="/">概览</router-link>
        <router-link to="/invoices">发票</router-link>
        <router-link to="/trash">回收站</router-link>
        <router-link to="/settings">设置</router-link>
      </nav>

      <div class="hdr-right">
        <div v-if="route.path !== '/login' && store.user" class="hdr-company">
          <AppSelect
            v-model="store.companyId"
            :options="companyOptions"
            size="xs"
            placeholder="请先添加公司"
            aria-label="切换公司"
          />
        </div>

        <button
          v-if="route.path !== '/login' && store.user && needsReviewCount > 0"
          type="button"
          class="review-pill"
          title="查看待核对发票"
          @click="goNeedsReview"
        >
          <span class="review-dot" aria-hidden="true"></span>
          <span>待核对 <b class="mono">{{ needsReviewCount }}</b></span>
        </button>

        <button
          v-if="store.user"
          type="button"
          class="userbtn"
          :title="`登出（${store.user.username}）`"
          @click="logout"
        >
          <span class="uname">{{ store.user.username }}</span>
          <LogOut style="width:13px;height:13px" />
        </button>

        <button type="button" class="iconbtn" aria-label="切换明暗主题" @click="toggleTheme">
          <Sun v-if="store.theme !== 'dark'" />
          <Moon v-else />
        </button>
      </div>
    </div>
  </header>

  <main class="page">
    <router-view :key="route.fullPath" />
  </main>

  <footer class="site-foot">
    <a href="https://beian.miit.gov.cn/" target="_blank" rel="noopener noreferrer">鄂ICP备2026071446号-1</a>
  </footer>

  <ToastHost />
  <ConfirmDialog />
  <PasswordDialog />
</template>
