<script setup>
import { ref, computed, onMounted } from "vue";
import { useRouter } from "vue-router";
import { LogIn, UserPlus } from "lucide-vue-next";
import api from "../api";
import { store } from "../store";

const router = useRouter();
const needsBootstrap = ref(false);
const allowRegistration = ref(false);
const loaded = ref(false);
const mode = ref("login");      // login | register（bootstrap 时忽略）
const username = ref("");
const password = ref("");
const confirm = ref("");
const error = ref("");
const busy = ref(false);

const isRegister = computed(() => !needsBootstrap.value && mode.value === "register");
const needsConfirm = computed(() => needsBootstrap.value || isRegister.value);
const title = computed(() =>
  needsBootstrap.value ? "初始化管理员" : isRegister.value ? "注册新账号" : "登入台账");

onMounted(async () => {
  try {
    const s = await api("/auth/status");
    needsBootstrap.value = s.needs_bootstrap;
    allowRegistration.value = !!s.allow_registration;
    if (s.user) {
      store.user = s.user;
      router.replace("/");
    }
  } catch { /* 后端没起来时留在本页 */ }
  loaded.value = true;
});

function switchMode(next) {
  mode.value = next;
  confirm.value = "";
  error.value = "";
}

async function submit() {
  error.value = "";
  if (!username.value.trim() || !password.value) {
    error.value = "请填写用户名和密码";
    return;
  }
  if (needsConfirm.value && password.value !== confirm.value) {
    error.value = "两次输入的密码不一致";
    return;
  }
  busy.value = true;
  try {
    const path = needsBootstrap.value ? "/auth/bootstrap"
      : isRegister.value ? "/auth/register"
      : "/auth/login";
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
        <h2>{{ title }}</h2>
        <p v-if="needsBootstrap" class="login-tip">首次使用：创建管理员账号，本机已有数据将归入此账号名下。</p>
        <p v-else-if="isRegister" class="login-tip">
          注册后拥有自己独立的公司与台账，发票数据按账号隔离。
        </p>

        <form class="login-form" @submit.prevent="submit">
          <div class="field">
            <label>用户名</label>
            <input v-model="username" type="text" autocomplete="username" @keyup.enter="submit">
          </div>
          <div class="field">
            <label>密码{{ needsConfirm ? "（至少 8 位）" : "" }}</label>
            <input v-model="password" type="password"
                   :autocomplete="needsConfirm ? 'new-password' : 'current-password'"
                   @keyup.enter="submit">
          </div>
          <div v-if="needsConfirm" class="field">
            <label>确认密码</label>
            <input v-model="confirm" type="password" autocomplete="new-password" @keyup.enter="submit">
          </div>
          <p v-if="error" class="login-err">{{ error }}</p>
          <button class="btn primary btn-block" type="submit" :disabled="busy">
            <LogIn v-if="!isRegister" />
            <UserPlus v-else />
            {{ needsBootstrap ? "创建并进入" : isRegister ? "注册并进入" : "登入" }}
          </button>
        </form>

        <p v-if="!needsBootstrap && allowRegistration" class="login-switch">
          <template v-if="isRegister">
            已有账号？<button type="button" @click="switchMode('login')">返回登入</button>
          </template>
          <template v-else>
            还没有账号？<button type="button" @click="switchMode('register')">注册一个</button>
          </template>
        </p>
      </template>
      <p v-else class="login-note">连接服务中……</p>

      <p class="login-note">数据保存在本机 · 会话有效期 30 天</p>
    </div>
  </div>
</template>
