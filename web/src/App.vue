<script setup>
import { ref, computed, watch, onMounted } from "vue";
import { useRoute } from "vue-router";
import { Sun, Moon, LogOut } from "lucide-vue-next";
import { store, loadCompanies, logout } from "./store";
import api from "./api";
import { todayCN, fmtMoney } from "./util";
import AppSelect from "./components/AppSelect.vue";

const route = useRoute();
const stats = ref(null);
const today = todayCN();
const companyOptions = computed(() => store.companies.map((c) => ({ value: c.id, label: c.name })));

async function fetchStats() {
  if (!store.user) { stats.value = null; return; }
  try {
    const p = store.companyId ? `?company_id=${store.companyId}` : "";
    const s = await api(`/stats${p}`);
    const pending = s.reimbursement.find((x) => x.status === "未报销");
    s.pendingAmount = pending ? pending.amount : 0;
    stats.value = s;
  } catch {
    stats.value = null;
  }
}

onMounted(async () => {
  document.documentElement.dataset.theme = store.theme;
  if (store.user) {
    await loadCompanies();
    fetchStats();
  }
});
watch(() => store.companyId, fetchStats);
watch(route, fetchStats);

function toggleTheme() {
  store.theme = store.theme === "dark" ? "light" : "dark";
}
</script>

<template>
  <header class="masthead">
    <div class="mh-main">
      <div class="ear">
        <template v-if="stats">
          在册 <b>{{ stats.total.count }}</b> 张<br>
          未报销 ¥{{ fmtMoney(stats.pendingAmount) }}
        </template>
        <template v-else>在册 <b>—</b> 张</template>
      </div>
      <div class="mh-brand">
        <div class="zh">发 票 盒</div>
        <div class="en">Invoice Ledger</div>
      </div>
      <div class="ear right">
        <template v-if="stats">
          <span class="warn">待核对 {{ stats.needs_review }} 张</span><br>
          替代票 {{ stats.substitute.count }} 张
        </template>
      </div>
    </div>
    <div class="mh-navrow">
      <nav class="mh-nav">
        <router-link to="/">概览</router-link>
        <router-link to="/invoices">发票</router-link>
        <router-link to="/trash">回收站</router-link>
        <router-link to="/settings">设置</router-link>
        <span class="theme">
          <button v-if="store.user" class="userbtn" :title="`登出（${store.user.username}）`" @click="logout">
            <span class="uname">{{ store.user.username }}</span> <LogOut style="width:12px;height:12px" />
          </button>
          <button class="iconbtn" aria-label="切换明暗主题" @click="toggleTheme">
            <Sun v-if="store.theme !== 'dark'" />
            <Moon v-else />
          </button>
        </span>
      </nav>
    </div>
    <div class="mh-dateline">
      <AppSelect v-if="route.path !== '/login'" v-model="store.companyId"
                 :options="companyOptions" size="xs"
                 placeholder="（请先在设置中添加公司）" aria-label="切换公司" />
      <span v-else></span>
      <span>{{ today }}</span>
    </div>
  </header>

  <main class="page">
    <router-view :key="route.fullPath" />
  </main>

  <footer class="site-foot">
    <a href="https://beian.miit.gov.cn/" target="_blank" rel="noopener noreferrer">鄂ICP备2026071446号-1</a>
  </footer>
</template>
