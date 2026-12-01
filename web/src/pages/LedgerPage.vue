<script setup>
import { ref, reactive, computed, onMounted, watch } from "vue";
import { ChevronDown, Search, Download, Archive, Plus, Pencil, Trash2, RotateCcw } from "lucide-vue-next";
import api from "../api";
import { fmtMoney, cnMonth, typeChar } from "../util";
import { store, loadCompanies } from "../store";
import AppSelect from "../components/AppSelect.vue";
import EntryModal from "../components/EntryModal.vue";
import EditModal from "../components/EditModal.vue";

const props = defineProps({ trashed: { type: Boolean, default: false } });

const TYPES = ["普票", "专票", "铁路电子客票", "航空行程单", "其他"];
const STATUSES = ["未报销", "报销中", "已报销"];
const typeOptions = [{ value: "", label: "类型 · 全部" }, ...TYPES.map((t) => ({ value: t, label: t }))];
const statusOptions = [{ value: "", label: "状态 · 全部" }, ...STATUSES.map((s) => ({ value: s, label: s }))];
const substituteOptions = [
  { value: "", label: "替代票 · 全部" },
  { value: "true", label: "仅替代票" },
  { value: "false", label: "仅正式票" },
];
const batchOptions = [{ value: "", label: "改状态…" }, ...STATUSES.map((s) => ({ value: s, label: s }))];
const pageSize = 20;

const rows = ref([]);
const total = ref(0);
const page = ref(1);
const loading = ref(false);
const q = ref("");
const filters = reactive({ month: "", period: "", type: "", status: "", substitute: "" });
const view = ref(localStorage.getItem("ledgerView") || "group");
const collapsed = ref(new Set());
const selected = ref(new Set());
const batchStatus = ref("");
const showEntry = ref(false);
const editing = ref(null);
const jumpTo = ref(null);

watch(view, (v) => localStorage.setItem("ledgerView", v));
watch(filters, () => { page.value = 1; load(); });
watch(() => store.companyId, () => { page.value = 1; load(); });
watch(page, () => load());
onMounted(async () => { await loadCompanies(); load(); });

async function load() {
  loading.value = true;
  try {
    const p = new URLSearchParams();
    if (store.companyId) p.set("company_id", store.companyId);
    if (filters.month) p.set("month", filters.month);
    if (filters.period) p.set("period", filters.period);
    if (filters.type) p.set("type", filters.type);
    if (filters.status) p.set("status", filters.status);
    if (filters.substitute !== "") p.set("substitute", filters.substitute);
    if (q.value.trim()) p.set("q", q.value.trim());
    if (props.trashed) p.set("trashed", "true");
    p.set("page", page.value);
    p.set("page_size", pageSize);
    const d = await api(`/invoices?${p.toString()}`);
    rows.value = d.items;
    total.value = d.total;
    selected.value.clear();
  } catch (e) {
    alert(e.message);
  } finally {
    loading.value = false;
  }
}

const pages = computed(() => Math.max(1, Math.ceil(total.value / pageSize)));
const pageWindow = computed(() => {
  const arr = [];
  const start = Math.max(1, Math.min(page.value - 2, pages.value - 4));
  for (let i = start; i < start + 5 && i <= pages.value; i++) arr.push(i);
  return arr;
});

const groups = computed(() => {
  if (view.value === "flat") return [{ key: null, title: "", rows: rows.value }];
  const m = new Map();
  for (const r of rows.value) {
    const key = (r.issue_date || r.created_at || "").slice(0, 7) || "未知";
    if (!m.has(key)) m.set(key, []);
    m.get(key).push(r);
  }
  return [...m.entries()].map(([key, rs]) => ({
    key,
    title: key === "未知" ? "未知月份" : cnMonth(key),
    rows: rs,
    sum: rs.reduce((a, r) => a + r.total_amount, 0),
  }));
});

const pageSum = computed(() => rows.value.reduce((a, r) => a + r.total_amount, 0));
const selRows = computed(() => rows.value.filter((r) => selected.value.has(r.id)));
const selSum = computed(() => selRows.value.reduce((a, r) => a + r.total_amount, 0));
const allChecked = computed(() => rows.value.length > 0 && rows.value.every((r) => selected.value.has(r.id)));
const someChecked = computed(() => selRows.value.length > 0 && !allChecked.value);

function toggleAll() {
  if (allChecked.value) selected.value.clear();
  else rows.value.forEach((r) => selected.value.add(r.id));
}
function toggle(r) {
  if (selected.value.has(r.id)) selected.value.delete(r.id);
  else selected.value.add(r.id);
}
function toggleGroup(key) {
  if (collapsed.value.has(key)) collapsed.value.delete(key);
  else collapsed.value.add(key);
}
function statClass(s) {
  return { 未报销: "todo", 报销中: "doing", 已报销: "done" }[s] || "todo";
}
function download(r) {
  const f = r.files && r.files[0];
  if (f) window.open(`/api/files/${f.id}/download`);
}

async function remove(r) {
  if (!confirm(`确认将 ${r.invoice_number || "该发票"} 移入回收站？`)) return;
  await api(`/invoices/${r.id}`, { method: "DELETE" });
  load();
}
async function restore(r) {
  await api(`/invoices/${r.id}/restore`, { method: "POST" });
  load();
}
async function purge(r) {
  if (!confirm(`彻底删除 ${r.invoice_number || "该发票"}？此操作不可恢复。`)) return;
  await api(`/invoices/${r.id}?purge=true`, { method: "DELETE" });
  load();
}
async function batchRemove() {
  if (!confirm(`将选中的 ${selRows.value.length} 张移入回收站？`)) return;
  for (const r of selRows.value) await api(`/invoices/${r.id}`, { method: "DELETE" });
  load();
}
async function batchStatusApply() {
  for (const r of selRows.value) {
    await api(`/invoices/${r.id}`, { method: "PATCH", body: { reimbursement_status: batchStatus.value } });
  }
  batchStatus.value = "";
  load();
}
function jump() {
  const n = parseInt(jumpTo.value, 10);
  if (n >= 1 && n <= pages.value) page.value = n;
  jumpTo.value = null;
}

// 导出：清单 xlsx / 原件包 zip（含清单），均为当前筛选的全部结果；
// ids=true 时只导选中的那批（zip）；zip 可选 AES 加密（财务常要求加密包）
function doExport(fmt, ids = false) {
  const p = new URLSearchParams();
  if (ids) {
    p.set("ids", [...selected.value].join(","));
    p.set("format", "zip");
  } else {
    if (store.companyId) p.set("company_id", store.companyId);
    if (filters.month) p.set("month", filters.month);
    if (filters.period) p.set("period", filters.period);
    if (filters.type) p.set("type", filters.type);
    if (filters.status) p.set("status", filters.status);
    if (filters.substitute !== "") p.set("substitute", filters.substitute);
    if (q.value.trim()) p.set("q", q.value.trim());
    p.set("format", fmt);
  }
  if (p.get("format") === "zip") {
    const pw = prompt("为原件包设置密码（留空 = 不加密）：");
    if (pw === null) return; // 用户取消
    if (pw) p.set("password", pw);
  }
  window.open(`/api/export?${p.toString()}`);
}
</script>

<template>
  <div>
    <div class="page-head">
      <div>
        <h1>{{ props.trashed ? "回收站" : "发票台账" }}</h1>
        <div class="sub">
          <template v-if="props.trashed">彻底删除不可恢复 · 恢复后回到台账</template>
          <template v-else>共 {{ total }} 张 · 双细线之下，逐月归档</template>
        </div>
      </div>
      <div v-if="!props.trashed" class="viewtoggle">
        <button class="vt" :class="{ active: view === 'group' }" @click="view = 'group'">按月归档</button>
        <span class="sep">｜</span>
        <button class="vt" :class="{ active: view === 'flat' }" @click="view = 'flat'">全部列表</button>
      </div>
      <div v-if="!props.trashed" class="btn-group">
        <button class="btn" :disabled="!total" title="当前筛选的全部结果，导出 Excel 清单" @click="doExport('xlsx')">
          <Download /> 导出清单
        </button>
        <button class="btn" :disabled="!total" title="当前筛选的全部结果，导出原件 zip（含清单）" @click="doExport('zip')">
          <Archive /> 导出原件包
        </button>
        <button class="btn primary" :disabled="!store.companyId" @click="showEntry = true">
          <Plus /> 录入发票
        </button>
      </div>
    </div>

    <div class="filters">
      <input v-model="filters.month" type="month" aria-label="开票月份" title="开票月份">
      <input v-model="filters.period" type="month" aria-label="账期" title="账期">
      <AppSelect v-model="filters.type" :options="typeOptions" aria-label="发票类型" />
      <AppSelect v-model="filters.status" :options="statusOptions" aria-label="报销状态" />
      <AppSelect v-model="filters.substitute" :options="substituteOptions" aria-label="替代票" />
      <span class="search">
        <Search />
        <input
          v-model="q"
          type="text"
          placeholder="号码 / 销售方 / 金额 / 备注（回车搜索）"
          @keyup.enter="page = 1; load()"
        >
      </span>
    </div>

    <div class="sheet ledger">
      <table>
        <colgroup>
          <col style="width:38px"><col style="width:202px"><col style="width:68px"><col style="width:152px">
          <col style="width:96px"><col style="width:90px"><col style="width:92px"><col style="width:74px">
          <col style="width:166px"><col style="width:84px"><col style="width:90px">
        </colgroup>
        <thead>
          <tr>
            <th><input type="checkbox" class="cb" :checked="allChecked" :indeterminate.prop="someChecked" aria-label="全选本页" @change="toggleAll"></th>
            <th>发票号码</th>
            <th>类型</th>
            <th>销售方</th>
            <th class="num">价税合计</th>
            <th>开票日期</th>
            <th>报销状态</th>
            <th>账期</th>
            <th>备注</th>
            <th>上传</th>
            <th>{{ props.trashed ? "操作" : "操作" }}</th>
          </tr>
        </thead>
        <template v-for="g in groups" :key="g.key ?? 'flat'">
          <tbody class="grp" :class="{ collapsed: g.key && collapsed.has(g.key) }">
            <tr v-if="g.key" class="grp-head">
              <td colspan="11">
                <div class="grp-head-in" @click="toggleGroup(g.key)">
                  <span class="caret"><ChevronDown /></span>
                  <span class="g-title">{{ g.title }}</span>
                  <span class="g-meta">{{ g.key }} · {{ g.rows.length }} 张 · 小计 ¥{{ fmtMoney(g.sum) }}</span>
                </div>
              </td>
            </tr>
            <tr v-for="r in g.rows" :key="r.id" class="data" :class="{ selected: selected.has(r.id) }">
              <td class="cell-check"><input type="checkbox" class="cb" :checked="selected.has(r.id)" aria-label="选择" @change="toggle(r)"></td>
              <td class="cell-number">{{ r.invoice_number || "—" }}</td>
              <td class="cell-type">
                <span class="tagwrap">
                  <span class="tag" :title="r.type">{{ typeChar(r.type) }}</span>
                  <span v-if="r.is_substitute" class="tag sub" title="替代票">替</span>
                </span>
              </td>
              <td class="cell-seller" :title="r.seller_name">{{ r.seller_name || "—" }}</td>
              <td class="cell-amount num">{{ fmtMoney(r.total_amount) }}</td>
              <td class="cell-date cell-issue">
                {{ r.issue_date || "—" }}
                <span v-if="r.billing_period" class="cell-period-inline">· 账期 {{ r.billing_period }}</span>
              </td>
              <td class="cell-status"><span class="stat" :class="statClass(r.reimbursement_status)"><span class="dot"></span>{{ r.reimbursement_status }}</span></td>
              <td class="cell-date cell-dim cell-period">{{ r.billing_period || "—" }}</td>
              <td class="cell-dim cell-notes" :title="r.notes">{{ r.notes || "—" }}</td>
              <td class="cell-date cell-dim cell-created">{{ (r.created_at || "").slice(5, 10) }}</td>
              <td class="cell-act">
                <span class="rowact">
                  <template v-if="props.trashed">
                    <button class="iconbtn" aria-label="恢复" @click="restore(r)"><RotateCcw /></button>
                    <button class="iconbtn danger" aria-label="彻底删除" @click="purge(r)"><Trash2 /></button>
                  </template>
                  <template v-else>
                    <button class="iconbtn" aria-label="编辑" @click="editing = r"><Pencil /></button>
                    <button class="iconbtn danger" aria-label="移入回收站" @click="remove(r)"><Trash2 /></button>
                    <button class="iconbtn" aria-label="下载原件" :style="r.files && r.files.length ? '' : 'visibility:hidden'" @click="download(r)"><Download /></button>
                  </template>
                </span>
              </td>
            </tr>
          </tbody>
        </template>
      </table>

      <div v-if="!rows.length && !loading" class="empty">
        {{ props.trashed ? "回收站是空的" : "尚无发票——点右上「录入发票」开始归档" }}
      </div>

      <div class="totalbar" :class="{ 'has-sel': selRows.length > 0 }">
        <span class="label">本页小计</span>
        <span class="sum">{{ fmtMoney(pageSum) }}</span>
        <span class="selinfo">
          <span class="label">· 选中</span> {{ selRows.length }} <span class="label">张，合计</span>
          <span class="mono">{{ fmtMoney(selSum) }}</span>
        </span>
        <span v-if="!props.trashed" class="batch">
          <AppSelect v-model="batchStatus" :options="batchOptions" size="sm" aria-label="批量改状态" />
          <button class="btn sm" :disabled="!batchStatus" @click="batchStatusApply">应用</button>
          <button class="btn sm" :disabled="!selRows.length" title="选中这批的原件 zip（含清单）" @click="doExport('zip', true)">导出选中</button>
          <button class="btn sm danger" @click="batchRemove">移入回收站</button>
        </span>
        <span class="right">
          <span class="label mono">{{ total }} 张 · 第 {{ page }}/{{ pages }} 页</span>
          <span class="pager">
            <button :disabled="page <= 1" aria-label="上一页" @click="page--">‹</button>
            <button v-for="n in pageWindow" :key="n" :class="{ cur: n === page }" @click="page = n">{{ n }}</button>
            <button :disabled="page >= pages" aria-label="下一页" @click="page++">›</button>
            <input v-if="pages > 5" v-model="jumpTo" class="jump" type="number" min="1" :max="pages" aria-label="跳转页码" @keyup.enter="jump">
          </span>
        </span>
      </div>
    </div>

    <p class="footnote">—— 纸墨台账 ——</p>

    <EntryModal v-if="showEntry" @close="showEntry = false" @saved="load" />
    <EditModal v-if="editing" :invoice="editing" @close="editing = null" @saved="load" />
  </div>
</template>
