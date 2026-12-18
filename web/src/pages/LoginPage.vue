<script setup>
import { ref, computed, onMounted } from "vue";
import { useRouter } from "vue-router";
import { LogIn, UserPlus, ChevronDown } from "lucide-vue-next";
import api from "../api";
import { store } from "../store";

const router = useRouter();
const needsBootstrap = ref(false);
const allowRegistration = ref(false);
const ssoEnabled = ref(false);
const allowLocal = ref(true);
const loaded = ref(false);
const mode = ref("login");      // login | register（bootstrap 时忽略）
const username = ref("");
const password = ref("");
const confirm = ref("");
const error = ref("");
const busy = ref(false);

const isRegister = computed(() => !ssoEnabled.value && !needsBootstrap.value && mode.value === "register");
const needsConfirm = computed(() => needsBootstrap.value || isRegister.value);
const showLocalForm = computed(() => !ssoEnabled.value || allowLocal.value);
const title = computed(() => {
  if (ssoEnabled.value) return "进入发票盒";
  return needsBootstrap.value ? "初始化管理员" : isRegister.value ? "注册新账号" : "登入台账";
});

onMounted(async () => {
  try {
    const s = await api("/auth/status");
    needsBootstrap.value = s.needs_bootstrap;
    allowRegistration.value = !!s.allow_registration;
    ssoEnabled.value = !!s.sso?.enabled;
    allowLocal.value = s.allow_local_login !== false;
    store.sso = s.sso || store.sso;
    store.allowLocalLogin = allowLocal.value;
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

function goSso() {
  window.location.href = "/auth/login";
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
        <!-- 统一身份：主入口是通行证，本地表单收进「管理员登录」折叠块 -->
        <template v-if="ssoEnabled">
          <div class="sso-entry">
            <h2>{{ title }}</h2>
            <p class="login-tip">使用 Wayne Apps 通行证进入，无需再记一套密码。</p>

            <button class="btn primary btn-block sso-cta" type="button" :disabled="busy" @click="goSso">
              <LogIn /> 用通行证进入
            </button>
          </div>

          <details v-if="showLocalForm" class="bp-details">
            <summary class="bp-summary">
              <span class="bp-label">{{ needsBootstrap ? "初始化管理员（本地）" : "管理员登录 · 应急入口" }}</span>
              <ChevronDown class="bp-caret" />
            </summary>
            <div class="bp-body">
              <p class="bp-tip">
                {{ needsBootstrap
                  ? "当前尚无管理员账号，可先用本地账号完成初始化。"
                  : "仅在统一通行证暂时不可用时，使用本地管理员账号应急登录。" }}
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
                <button class="btn btn-block" type="submit" :disabled="busy">
                  <LogIn v-if="!isRegister" />
                  <UserPlus v-else />
                  {{ needsBootstrap ? "创建并进入" : "登入" }}
                </button>
              </form>
            </div>
          </details>
        </template>

        <!-- 本地登录模式（未接统一身份）：与原来完全一致 -->
        <template v-else>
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
      </template>
      <p v-else class="login-note">连接服务中……</p>

      <p class="login-note">数据保存在本机 · 会话有效期 30 天</p>
    </div>
  </div>
</template>

<style scoped>
.sso-entry h2 {
  margin-bottom: 10px;
}
.sso-entry .login-tip {
  margin-bottom: 18px;
}
.sso-cta {
  height: 40px;
  font-weight: 600;
  letter-spacing: 0.04em;
}

.bp-details {
  margin-top: 22px;
  padding-top: 14px;
  border-top: 1px solid var(--line);
}
.bp-summary {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  padding: 6px 10px;
  border: 1px solid transparent;
  border-radius: var(--radius);
  font-family: var(--serif);
  font-size: 12.5px;
  letter-spacing: 0.08em;
  color: var(--ink-2);
  cursor: pointer;
  list-style: none;
  user-select: none;
  transition: color var(--dur-fast), background-color var(--dur-fast), border-color var(--dur-fast);
}
.bp-summary::-webkit-details-marker { display: none; }
.bp-summary::before { content: none; }
.bp-summary:hover {
  color: var(--ink);
  background: var(--hover);
  border-color: var(--line);
}
.bp-details[open] .bp-summary {
  color: var(--ink);
  background: var(--surface-alt);
  border-color: var(--line);
}
.bp-caret {
  width: 14px;
  height: 14px;
  transition: transform 140ms var(--ease-out);
}
.bp-details[open] .bp-caret {
  transform: rotate(180deg);
}
.bp-body {
  margin-top: 14px;
}
.bp-tip {
  margin-bottom: 12px;
  font-size: 12.5px;
  line-height: 1.7;
  color: var(--ink-2);
  text-align: center;
}
</style>
