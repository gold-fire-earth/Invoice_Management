<script setup>
import { reactive, ref, computed, onMounted } from "vue";
import { Plus, Pencil, Trash2, KeyRound } from "lucide-vue-next";
import api from "../api";
import { store, loadCompanies } from "../store";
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

onMounted(() => {
  loadCompanies();
  if (isAdmin.value) loadUsers();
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
    await loadCompanies();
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
    await loadCompanies();
  } catch (e) {
    error.value = e.message;
  }
}

async function del(c) {
  if (!confirm(`删除公司「${c.name}」？`)) return;
  error.value = "";
  try {
    await api(`/companies/${c.id}`, { method: "DELETE" });
    await loadCompanies();
  } catch (e) {
    error.value = e.message;
  }
}

async function addUser() {
  userError.value = "";
  try {
    await api("/admin/users", { method: "POST", body: { ...userForm, username: userForm.username.trim() } });
    userForm.username = ""; userForm.password = ""; userForm.role = "user";
    loadUsers();
  } catch (e) {
    userError.value = e.message;
  }
}

async function resetPassword(u) {
  const pw = prompt(`为「${u.username}」设置新密码（至少 8 位）：`);
  if (pw === null) return;
  try {
    await api(`/admin/users/${u.id}`, { method: "PATCH", body: { password: pw } });
    alert("已重置密码，该用户的其他会话已失效");
  } catch (e) {
    alert(e.message);
  }
}

async function toggleDisabled(u) {
  userError.value = "";
  try {
    await api(`/admin/users/${u.id}`, { method: "PATCH", body: { disabled: !u.disabled } });
    loadUsers();
  } catch (e) {
    userError.value = e.message;
  }
}

async function delUser(u) {
  if (!confirm(`删除用户「${u.username}」？`)) return;
  userError.value = "";
  try {
    await api(`/admin/users/${u.id}`, { method: "DELETE" });
    loadUsers();
  } catch (e) {
    userError.value = e.message;
  }
}

async function changeMyPassword() {
  const oldPw = prompt("当前密码：");
  if (oldPw === null) return;
  const newPw = prompt("新密码（至少 8 位）：");
  if (newPw === null) return;
  try {
    await api("/auth/change-password", { method: "POST", body: { old_password: oldPw, new_password: newPw } });
    alert("密码已修改（当前会话保留）");
  } catch (e) {
    alert(e.message);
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
