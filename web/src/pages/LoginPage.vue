<script setup>
import { ref, onMounted } from "vue";
import { useRouter } from "vue-router";
import { LogIn } from "lucide-vue-next";
import api from "../api";
import { store } from "../store";

const router = useRouter();
const needsBootstrap = ref(false);
const loaded = ref(false);
const username = ref("");
const password = ref("");
const confirm = ref("");
const error = ref("");
const busy = ref(false);

onMounted(async () => {
  try {
    const s = await api("/auth/status");
    needsBootstrap.value = s.needs_bootstrap;
    if (s.user) {
      store.user = s.user;
      router.replace("/");
    }
  } catch { /* 后端没起来时留在本页 */ }
  loaded.value = true;
});

async function submit() {
  error.value = "";
  if (!username.value.trim() || !password.value) {
    error.value = "请填写用户名和密码";
    return;
  }
  if (needsBootstrap.value && password.value !== confirm.value) {
    error.value = "两次输入的密码不一致";
    return;
  }
  busy.value = true;
  try {
    const path = needsBootstrap.value ? "/auth/bootstrap" : "/auth/login";
    const r = await api(path, {
      method: "POST",
      body: { username: username.value.trim(), password: password.value },
    });
    store.user = r.user;
    router.replace("/");
  } catch (e) {
    error.value = e.message;
  } finally {
    busy.value = false;
  }
}
</script>

<template>
  <div class="login-wrap">
    <div class="login-card">
      <div class="login-brand">
        <div class="zh">发 票 盒</div>
        <div class="en">Invoice Ledger</div>
      </div>
      <div class="login-rule"></div>

      <template v-if="loaded">
        <h2>{{ needsBootstrap ? "初始化管理员" : "登入台账" }}</h2>
        <p v-if="needsBootstrap" class="login-tip">首次使用：创建管理员账号，本机已有数据将归入此账号名下。</p>

        <form class="login-form" @submit.prevent="submit">
          <div class="field">
            <label>用户名</label>
            <input v-model="username" type="text" autocomplete="username" @keyup.enter="submit">
          </div>
          <div class="field">
            <label>密码{{ needsBootstrap ? "（至少 8 位）" : "" }}</label>
            <input v-model="password" type="password" autocomplete="current-password" @keyup.enter="submit">
          </div>
          <div v-if="needsBootstrap" class="field">
            <label>确认密码</label>
            <input v-model="confirm" type="password" autocomplete="new-password" @keyup.enter="submit">
          </div>
          <p v-if="error" class="login-err">{{ error }}</p>
          <button class="btn primary btn-block" type="submit" :disabled="busy">
            <LogIn /> {{ needsBootstrap ? "创建并进入" : "登入" }}
          </button>
        </form>
      </template>
      <p v-else class="login-note">连接服务中……</p>

      <p class="login-note">数据保存在本机 · 会话有效期 30 天</p>
    </div>
  </div>
</template>
