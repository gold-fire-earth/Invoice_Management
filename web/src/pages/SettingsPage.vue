<script setup>
import { reactive, ref, computed, onMounted } from "vue";
import { Plus, Pencil, Trash2, KeyRound } from "lucide-vue-next";
import api from "../api";
import { store, refreshCompanies } from "../store";
import { toast, confirmDialog, passwordDialog } from "../ui";
import AppSelect from "../components/AppSelect.vue";

const form = reactive({ name: "", tax_id: "" });
const editing = ref(null); // { id, name, tax_id }
const error = ref("");

// 用户管理（仅 admin）
const isAdmin = computed(() => store.user?.role === "admin");
const users = ref([]);
const userForm = reactive({ username: "", password: "", role: "user" });
const userError = ref("");
const roleOptions = [
  { value: "user", label: "普通用户" },
  { value: "admin", label: "管理员" },
];

// 当前用户附件存储用量（来自 T1.3 /api/auth/status 前向兼容字段）
const storage = reactive({ used: 0, quota: 0, maxUpload: 0, loaded: false });
const storagePercent = computed(() => {
  if (!storage.quota || storage.quota <= 0) return 0;
  return Math.min(100, (storage.used / storage.quota) * 100);
});
const storagePercentText = computed(() => {
  const p = storagePercent.value;
  if (p > 0 && p < 1) return `${p.toFixed(1)}%`;
  return `${Math.round(p)}%`;
});
const storageBarWidth = computed(() => `${storagePercent.value}%`);

function fmtBytes(n) {
  const value = Number(n) || 0;
  if (value <= 0) return "0 B";
  const units = ["B", "KB", "MB", "GB", "TB"];
  let v = value;
  let i = 0;
  while (v >= 1024 && i < units.length - 1) {
    v /= 1024;
    i += 1;
  }
  if (i === 0) return `${v} B`;
  return `${v.toFixed(v >= 10 ? 1 : 2)} ${units[i]}`;
}

async function loadStorage() {
  try {
    const st = await api("/auth/status");
    storage.used = Number(st?.storage_used_bytes) || 0;
    storage.quota = Number(st?.storage_quota_bytes) || 0;
    storage.maxUpload = Number(st?.max_upload_bytes) || 0;
  } catch {
    // 状态接口失败时回退到全局 stats（若已有）
    if (store.stats) {
      storage.used = Number(store.stats.storage_used_bytes) || 0;
      storage.quota = Number(store.stats.storage_quota_bytes) || 0;
      storage.maxUpload = Number(store.stats.max_upload_bytes) || 0;
    }
  } finally {
    storage.loaded = true;
  }
}

onMounted(() => {
  refreshCompanies();
  if (isAdmin.value) loadUsers();
  loadStorage();
});

async function loadUsers() {
  try { users.value = await api("/admin/users"); } catch (e) { userError.value = e.message; }
}

async function add() {
  error.value = "";
  if (!form.name.trim()) { error.value = "公司名不能为空"; return; }
  try {
    await api("/companies", { method: "POST", body: { name: form.name.trim(), tax_id: form.tax_id || null } });
    form.name = ""; form.tax_id = "";
    await refreshCompanies({ force: true });
    toast("公司已添加", { type: "success" });
  } catch (e) {
    error.value = e.message;
  }
}

async function saveEdit() {
  error.value = "";
  try {
    await api(`/companies/${editing.value.id}`, {
      method: "PATCH",
      body: { name: editing.value.name.trim(), tax_id: editing.value.tax_id || null },
    });
    editing.value = null;
    await refreshCompanies({ force: true });
    toast("公司信息已更新", { type: "success" });
  } catch (e) {
    error.value = e.message;
  }
}

async function del(c) {
  const ok = await confirmDialog({
    title: "删除公司",
    message: `确认删除公司「${c.name}」？名下有在册发票时将无法删除。`,
    confirmText: "删除",
    danger: true,
  });
  if (!ok) return;
  error.value = "";
  try {
    await api(`/companies/${c.id}`, { method: "DELETE" });
    await refreshCompanies({ force: true });
    toast("公司已删除", { type: "success" });
  } catch (e) {
    error.value = e.message;
  }
}

async function addUser() {
  userError.value = "";
  try {
    await api("/admin/users", { method: "POST", body: { ...userForm, username: userForm.username.trim() } });
    userForm.username = ""; userForm.password = ""; userForm.role = "user";
    await loadUsers();
    toast("用户已添加", { type: "success" });
  } catch (e) {
    userError.value = e.message;
  }
}

async function resetPassword(u) {
  const pw = await passwordDialog({
    title: "重置密码",
    message: `为「${u.username}」设置新密码（至少 8 位），重置后该用户的其他会话将失效。`,
    label: "新密码",
    placeholder: "至少 8 位",
    minLength: 8,
    allowEmpty: false,
    confirmText: "重置密码",
  });
  if (pw === null) return;
  try {
    await api(`/admin/users/${u.id}`, { method: "PATCH", body: { password: pw } });
    toast("已重置密码，该用户的其他会话已失效", { type: "success" });
  } catch (e) {
    toast(e.message, { type: "error" });
  }
}

async function toggleDisabled(u) {
  userError.value = "";
  try {
    await api(`/admin/users/${u.id}`, { method: "PATCH", body: { disabled: !u.disabled } });
    await loadUsers();
    toast(u.disabled ? "用户已启用" : "用户已停用", { type: "success" });
  } catch (e) {
    userError.value = e.message;
  }
}

async function delUser(u) {
  const ok = await confirmDialog({
    title: "删除用户",
    message: `确认删除用户「${u.username}」？此操作不可恢复。`,
    confirmText: "删除",
    danger: true,
  });
  if (!ok) return;
  userError.value = "";
  try {
    await api(`/admin/users/${u.id}`, { method: "DELETE" });
    await loadUsers();
    toast("用户已删除", { type: "success" });
  } catch (e) {
    userError.value = e.message;
  }
}

async function changeMyPassword() {
  const oldPw = await passwordDialog({
    title: "修改我的密码",
    message: "请输入当前密码以验证身份。",
    label: "当前密码",
    placeholder: "请输入当前密码",
    allowEmpty: false,
    confirmText: "下一步",
  });
  if (oldPw === null) return;
  const newPw = await passwordDialog({
    title: "修改我的密码",
    message: "请设置新密码（至少 8 位）。修改后其他会话将被登出，当前会话保留。",
    label: "新密码",
    placeholder: "至少 8 位",
    minLength: 8,
    allowEmpty: false,
    confirmText: "保存新密码",
  });
  if (newPw === null) return;
  try {
    await api("/auth/change-password", {
      method: "POST",
      body: { old_password: oldPw, new_password: newPw },
    });
    toast("密码已修改（当前会话保留）", { type: "success" });
  } catch (e) {
    toast(e.message, { type: "error" });
  }
}
</script>

<template>
  <div>
    <div class="page-head">
      <div>
        <h1>设置</h1>
        <div class="sub">
          当前账号：{{ store.user?.username }}（{{ isAdmin ? "管理员" : "普通用户" }}）· 公司（报销抬头）管理{{ isAdmin ? " · 用户管理" : "" }}
        </div>
      </div>
      <div class="btn-group">
        <button class="btn" @click="changeMyPassword"><KeyRound /> 修改我的密码</button>
      </div>
    </div>

    <!-- 账号信息：附件存储用量与配额 -->
    <section class="account-storage" aria-label="账号附件存储用量">
      <div class="storage-top">
        <div class="storage-title-wrap">
          <span class="storage-title">附件存储</span>
          <span v-if="!storage.loaded" class="storage-note">加载中…</span>
          <span v-else-if="storage.quota <= 0" class="storage-note">未设置总量配额（不限）</span>
          <span v-else class="storage-note">已用 {{ storagePercentText }}</span>
        </div>
        <div class="storage-numbers mono">
          <strong>{{ storage.loaded ? fmtBytes(storage.used) : "—" }}</strong>
          <span v-if="storage.quota > 0"> / {{ fmtBytes(storage.quota) }}</span>
          <span v-else-if="storage.loaded"> / 不限</span>
        </div>
      </div>
      <div
        v-if="storage.quota > 0"
        class="storage-track"
        role="progressbar"
        aria-label="附件配额使用进度"
        aria-valuemin="0"
        aria-valuemax="100"
        :aria-valuenow="Math.round(storagePercent)"
      >
        <span class="storage-fill" :style="{ width: storageBarWidth }"></span>
      </div>
      <div v-if="storage.loaded" class="storage-meta">
        <span v-if="storage.maxUpload > 0">单文件上限 {{ fmtBytes(storage.maxUpload) }}</span>
        <span v-else>单文件不限</span>
        <span v-if="storage.quota > 0 && storage.used > storage.quota" class="storage-over">已超出配额</span>
      </div>
    </section>

    <div v-if="error" class="errbar" style="margin:0 0 14px">{{ error }}</div>

    <div class="sheet scroll" style="margin-bottom:14px">
      <div class="toolbar">
        <input v-model="form.name" type="text" placeholder="公司全称（报销抬头）" class="grow">
        <input v-model="form.tax_id" type="text" placeholder="纳税人识别号（可选）" class="mono w240">
        <button class="btn primary" @click="add"><Plus /> 添加公司</button>
      </div>
      <table class="settings-table">
        <thead>
          <tr>
            <th>公司名称</th>
            <th>纳税人识别号</th>
            <th class="num">在册发票</th>
            <th>创建时间</th>
            <th style="width:110px">操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="c in store.companies" :key="c.id" class="data">
            <template v-if="editing && editing.id === c.id">
              <td><input v-model="editing.name" type="text" style="width:100%"></td>
              <td><input v-model="editing.tax_id" type="text" class="mono" style="width:100%"></td>
              <td class="num cell-amount">{{ c.invoice_count }}</td>
              <td class="cell-date cell-dim">{{ c.created_at }}</td>
              <td>
                <span style="display:flex;gap:6px">
                  <button class="btn sm" @click="saveEdit">保存</button>
                  <button class="btn sm btn-plain" @click="editing = null">取消</button>
                </span>
              </td>
            </template>
            <template v-else>
              <td>{{ c.name }}</td>
              <td class="mono cell-dim">{{ c.tax_id || "—" }}</td>
              <td class="num cell-amount">{{ c.invoice_count }}</td>
              <td class="cell-date cell-dim">{{ c.created_at }}</td>
              <td>
                <span class="rowact" style="opacity:1">
                  <button class="iconbtn" aria-label="编辑" @click="editing = { id: c.id, name: c.name, tax_id: c.tax_id || '' }"><Pencil /></button>
                  <button class="iconbtn danger" aria-label="删除" @click="del(c)"><Trash2 /></button>
                </span>
              </td>
            </template>
          </tr>
        </tbody>
      </table>
      <div v-if="!store.companies.length" class="empty">还没有公司——先在上面添加一个报销抬头</div>
    </div>

    <!-- 用户管理（仅 admin） -->
    <div v-if="isAdmin" class="sheet scroll">
      <div v-if="userError" class="errbar" style="margin:0">{{ userError }}</div>
      <div class="hintbar" style="margin:14px 14px 0">
        普通用户可在登录页自助注册（默认 role=user，数据独立）。此处可手工开户、重置密码、停用或删除。
      </div>
      <div class="toolbar">
        <input v-model="userForm.username" type="text" placeholder="用户名（2-30 字符）" class="grow">
        <input v-model="userForm.password" type="password" placeholder="初始密码（至少 8 位）" class="w220">
        <AppSelect v-model="userForm.role" :options="roleOptions" size="sm" aria-label="角色" />
        <button class="btn primary" @click="addUser"><Plus /> 添加用户</button>
      </div>
      <table class="settings-table">
        <thead>
          <tr>
            <th>用户名</th>
            <th>角色</th>
            <th>状态</th>
            <th class="num">公司数</th>
            <th>创建时间</th>
            <th style="width:190px">操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="u in users" :key="u.id" class="data">
            <td>{{ u.username }}{{ u.id === store.user.id ? "（我）" : "" }}</td>
            <td>{{ u.role === "admin" ? "管理员" : "普通用户" }}</td>
            <td>
              <span class="stat" :class="u.disabled ? 'todo' : 'done'"><span class="dot"></span>{{ u.disabled ? "已停用" : "正常" }}</span>
            </td>
            <td class="num cell-amount">{{ u.company_count }}</td>
            <td class="cell-date cell-dim">{{ u.created_at }}</td>
            <td>
              <span class="rowact" style="opacity:1">
                <button class="btn sm" @click="resetPassword(u)">重置密码</button>
                <button class="btn sm" :disabled="u.id === store.user.id" @click="toggleDisabled(u)">{{ u.disabled ? "启用" : "停用" }}</button>
                <button class="btn sm danger" :disabled="u.id === store.user.id" @click="delUser(u)">删除</button>
              </span>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <p class="footnote">—— 纸墨台账 ——</p>
  </div>
</template>

<style scoped>
.account-storage {
  margin-bottom: 14px;
  padding: 13px 16px;
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--radius);
}
.storage-top {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
}
.storage-title-wrap {
  display: flex;
  align-items: baseline;
  gap: 10px;
  flex-wrap: wrap;
}
.storage-title {
  font-family: var(--serif);
  font-size: 13px;
  font-weight: 700;
  letter-spacing: 0.06em;
  color: var(--ink);
}
.storage-note {
  font-size: 12px;
  color: var(--ink-2);
}
.storage-numbers {
  font-family: var(--mono);
  font-variant-numeric: tabular-nums;
  font-size: 13px;
  color: var(--ink-2);
}
.storage-numbers strong {
  font-weight: 600;
  color: var(--ink);
}
.storage-track {
  height: 6px;
  margin-top: 10px;
  background: var(--hover);
  border: 1px solid var(--line);
  border-radius: var(--radius-sm);
  overflow: hidden;
}
.storage-fill {
  display: block;
  height: 100%;
  background: var(--ink);
  transition: width 180ms var(--ease-out);
}
.storage-meta {
  display: flex;
  gap: 12px;
  flex-wrap: wrap;
  margin-top: 8px;
  font-size: 12px;
  color: var(--ink-2);
}
.storage-over { color: var(--seal); }

@media (max-width: 720px) {
  .account-storage { padding: 12px; }
}
</style>
