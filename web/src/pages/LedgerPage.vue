<script setup>
import { ref, reactive, computed, onMounted, onBeforeUnmount, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import {
  ChevronDown,
  Search,
  X,
  Download,
  Archive,
  Plus,
  Pencil,
  Trash2,
  RotateCcw,
  CheckCheck,
} from "lucide-vue-next";
import api from "../api";
import { fmtMoney, cnMonth, typeChar } from "../util";
import { store, refreshCompanies, refreshStats } from "../store";
import { toast, confirmDialog, passwordDialog } from "../ui";
import {
  FILTER_TYPE_OPTIONS,
  FILTER_STATUS_OPTIONS,
  FILTER_SUBSTITUTE_OPTIONS,
  BATCH_STATUS_OPTIONS,
  STATUS_CLASS_MAP,
} from "../constants";
import AppSelect from "../components/AppSelect.vue";
import EntryModal from "../components/EntryModal.vue";
import EditModal from "../components/EditModal.vue";

const props = defineProps({ trashed: { type: Boolean, default: false } });
const route = useRoute();
const router = useRouter();

const pageSize = 20;

const rows = ref([]);
const total = ref(0);
const page = ref(1);
const loading = ref(false);
const batchBusy = ref(false);
const q = ref("");
const isComposing = ref(false);
const filters = reactive({
  month: "",
  period: "",
  type: "",
  status: "",
  substitute: "",
  needsReview: false,
});
const view = ref(localStorage.getItem("ledgerView") || "group");
const collapsed = ref(new Set());
const selected = ref(new Set());
const batchStatus = ref("");
const showEntry = ref(false);
const editing = ref(null);
const jumpTo = ref(null);

let searchTimer = null;
let syncingQuery = false;

function applyRouteQuery() {
  syncingQuery = true;
  const rq = route.query || {};
  filters.month = typeof rq.month === "string" ? rq.month : "";
  filters.period = typeof rq.period === "string" ? rq.period : "";
  filters.type = typeof rq.type === "string" ? rq.type : "";
  filters.status = typeof rq.status === "string" ? rq.status : "";
  filters.substitute = typeof rq.substitute === "string" ? rq.substitute : "";
  filters.needsReview = rq.needs_review === "true" || rq.needs_review === "1";
  q.value = typeof rq.q === "string" ? rq.q : "";
  syncingQuery = false;
}

const hasActiveFilters = computed(() =>
  Boolean(
    filters.month ||
    filters.period ||
    filters.type ||
    filters.status ||
    filters.substitute !== "" ||
    filters.needsReview ||
    q.value.trim()
  )
);

watch(view, (v) => localStorage.setItem("ledgerView", v));
watch(filters, () => {
  if (syncingQuery) return;
  page.value = 1;
  load();
});
watch(() => store.companyId, () => {
  page.value = 1;
  load();
});
watch(page, () => load());
watch(() => route.query, () => {
  applyRouteQuery();
  page.value = 1;
  load();
});

onMounted(async () => {
  applyRouteQuery();
  await refreshCompanies();
  load();
});
onBeforeUnmount(() => {
  if (searchTimer) clearTimeout(searchTimer);
});

function onSearchInput() {
  if (isComposing.value) return;
  if (searchTimer) clearTimeout(searchTimer);
  searchTimer = setTimeout(() => {
    page.value = 1;
    load();
  }, 280);
}

function onSearchEnter() {
  if (isComposing.value) return;
  if (searchTimer) clearTimeout(searchTimer);
  page.value = 1;
  load();
}

function clearSearch() {
  q.value = "";
  if (searchTimer) clearTimeout(searchTimer);
  page.value = 1;
  load();
}

function resetFilters() {
  syncingQuery = true;
  filters.month = "";
  filters.period = "";
  filters.type = "";
  filters.status = "";
  filters.substitute = "";
  filters.needsReview = false;
  q.value = "";
  syncingQuery = false;
  if (Object.keys(route.query || {}).length > 0) {
    router.replace({ path: route.path, query: {} });
  } else {
    page.value = 1;
    load();
  }
}

async function reloadAfterChange() {
  await Promise.all([load(), refreshStats({ force: true })]);
}

function buildFilterParams() {
  const p = new URLSearchParams();
  if (store.companyId) p.set("company_id", store.companyId);
  if (filters.month) p.set("month", filters.month);
  if (filters.period) p.set("period", filters.period);
  if (filters.type) p.set("type", filters.type);
  if (filters.status) p.set("status", filters.status);
  if (filters.substitute !== "") p.set("substitute", filters.substitute);
  if (filters.needsReview) p.set("needs_review", "true");
  if (q.value.trim()) p.set("q", q.value.trim());
  if (props.trashed) p.set("trashed", "true");
  return p;
}

async function load() {
  loading.value = true;
  try {
    const p = buildFilterParams();
    p.set("page", page.value);
    p.set("page_size", pageSize);
    const d = await api(`/invoices?${p.toString()}`);
    rows.value = d.items;
    total.value = d.total;
    selected.value.clear();
  } catch (e) {
    toast(e.message || "加载发票列表失败", "error");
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
  return STATUS_CLASS_MAP[s] || "todo";
}
function download(r) {
  const f = r.files && r.files[0];
  if (f) window.open(`/api/files/${f.id}/download`);
}

async function remove(r) {
  const ok = await confirmDialog({
    title: "移入回收站",
    message: `确认将发票「${r.invoice_number || r.seller_name || "#" + r.id}」移入回收站？30 天内可随时恢复。`,
    confirmText: "确认移入",
    danger: true,
  });
  if (!ok) return;
  try {
    await api(`/invoices/${r.id}`, { method: "DELETE" });
    toast("已移入回收站", "success");
    reloadAfterChange();
  } catch (e) {
    toast(e.message || "删除失败", "error");
  }
}

async function restore(r) {
  try {
    await api(`/invoices/${r.id}/restore`, { method: "POST" });
    toast("已恢复至台账", "success");
    reloadAfterChange();
  } catch (e) {
    toast(e.message || "恢复失败", "error");
  }
}

async function purge(r) {
  const ok = await confirmDialog({
    title: "彻底删除发票",
    message: `彻底删除「${r.invoice_number || r.seller_name || "#" + r.id}」？此操作不可恢复。`,
    confirmText: "彻底删除",
    danger: true,
  });
  if (!ok) return;
  try {
    await api(`/invoices/${r.id}?purge=true`, { method: "DELETE" });
    toast("已彻底删除", "warning");
    reloadAfterChange();
  } catch (e) {
    toast(e.message || "彻底删除失败", "error");
  }
}

async function runBatch(payload, successMsg) {
  if (!selRows.value.length || batchBusy.value) return;
  batchBusy.value = true;
  try {
    const res = await api("/invoices/batch", {
      method: "POST",
      body: { ids: [...selected.value], ...payload },
    });
    toast(successMsg(res.updated ?? selRows.value.length), "success");
    await reloadAfterChange();
  } catch (e) {
    toast(e.message || "批量操作失败", "error");
  } finally {
    batchBusy.value = false;
  }
}

async function batchRemove() {
  const ok = await confirmDialog({
    title: "批量移入回收站",
    message: `确认将选中的 ${selRows.value.length} 张发票移入回收站？30 天内可随时恢复。`,
    confirmText: "确认移入",
    danger: true,
  });
  if (!ok) return;
  await runBatch({ action: "trash" }, (n) => `已将 ${n} 张发票移入回收站`);
}

async function batchStatusApply() {
  if (!batchStatus.value) return;
  const target = batchStatus.value;
  await runBatch(
    { action: "set_status", reimbursement_status: target },
    (n) => `已处理 ${n} 张发票为「${target}」`
  );
  batchStatus.value = "";
}

async function batchMarkReviewed() {
  await runBatch({ action: "mark_reviewed" }, (n) => `已标记 ${n} 张发票为已核对`);
}

function jump() {
  const n = parseInt(jumpTo.value, 10);
  if (n >= 1 && n <= pages.value) page.value = n;
  jumpTo.value = null;
}

// 导出：清单 xlsx / 原件包 zip（含清单），均为当前筛选的全部结果；
// ids=true 时只导选中的那批（zip）；zip 可选 AES 加密（密文弹窗输入）
async function doExport(fmt, ids = false) {
  const p = ids ? new URLSearchParams() : buildFilterParams();
  if (ids) {
    p.set("ids", [...selected.value].join(","));
    p.set("format", "zip");
  } else {
    p.set("format", fmt);
  }
  if (p.get("format") === "zip") {
    const pw = await passwordDialog({
      title: "导出原件包（ZIP）",
      message: "可选为原件包设置 AES 解压密码，留空则导出不加密压缩包。",
      label: "解压密码",
      placeholder: "留空 = 不加密",
      allowEmpty: true,
      confirmText: "开始导出",
    });
    if (pw === null) return;
    if (pw) p.set("password", pw);
  }
  window.open(`/api/export?${p.toString()}`);
  toast(p.get("format") === "zip" ? "正在下载原件包…" : "正在下载 Excel 清单…", "info");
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
        <button type="button" class="vt" :class="{ active: view === 'group' }" @click="view = 'group'">按月归档</button>
        <span class="sep">｜</span>
        <button type="button" class="vt" :class="{ active: view === 'flat' }" @click="view = 'flat'">全部列表</button>
      </div>
      <div v-if="!props.trashed" class="btn-group">
        <button type="button" class="btn" :disabled="!total" title="当前筛选的全部结果，导出 Excel 清单" @click="doExport('xlsx')">
          <Download /> 导出清单
        </button>
        <button type="button" class="btn" :disabled="!total" title="当前筛选的全部结果，导出原件 zip（含清单）" @click="doExport('zip')">
          <Archive /> 导出原件包
        </button>
        <button type="button" class="btn primary" :disabled="!store.companyId" @click="showEntry = true">
          <Plus /> 录入发票
        </button>
      </div>
    </div>

    <div class="filters">
      <input v-model="filters.month" type="month" aria-label="开票月份" title="开票月份">
      <input v-model="filters.period" type="month" aria-label="账期" title="账期">
      <AppSelect v-model="filters.type" :options="FILTER_TYPE_OPTIONS" aria-label="发票类型" />
      <AppSelect v-model="filters.status" :options="FILTER_STATUS_OPTIONS" aria-label="报销状态" />
      <AppSelect v-model="filters.substitute" :options="FILTER_SUBSTITUTE_OPTIONS" aria-label="替代票" />
      <button
        v-if="!props.trashed"
        type="button"
        class="filter-chip"
        :class="{ active: filters.needsReview }"
        @click="filters.needsReview = !filters.needsReview"
      >
        仅看待核对
        <span v-if="store.stats?.needs_review" class="mono">({{ store.stats.needs_review }})</span>
      </button>
      <button
        v-if="hasActiveFilters"
        type="button"
        class="btn btn-plain sm"
        @click="resetFilters"
      >
        重置筛选
      </button>
      <span class="search">
        <Search />
        <input
          v-model="q"
          type="text"
          placeholder="号码 / 销售方 / 金额 / 备注"
          @compositionstart="isComposing = true"
          @compositionend="isComposing = false; onSearchInput()"
          @input="onSearchInput"
          @keyup.enter="onSearchEnter"
        >
        <button
          v-if="q"
          type="button"
          class="search-clear"
          aria-label="清空搜索"
          @click="clearSearch"
        >
          <X />
        </button>
      </span>
    </div>

    <div class="sheet ledger">
      <div class="table-scroll">
        <table>
          <thead>
            <tr>
              <th class="col-check"><input type="checkbox" class="cb" :checked="allChecked" :indeterminate.prop="someChecked" aria-label="全选本页" @change="toggleAll"></th>
              <th class="col-number">发票号码</th>
              <th class="col-type">类型</th>
              <th class="col-seller">销售方</th>
              <th class="col-amount num">价税合计</th>
              <th class="col-date">开票日期</th>
              <th class="col-status">报销状态</th>
              <th class="col-period">账期</th>
              <th class="col-notes">备注</th>
              <th class="col-created">上传</th>
              <th class="col-act">操作</th>
            </tr>
          </thead>

          <tbody v-if="loading && !rows.length">
            <tr v-for="n in 5" :key="n" class="skeleton-row">
              <td colspan="11"><div class="skeleton-bar"></div></td>
            </tr>
          </tbody>

          <template v-else v-for="g in groups" :key="g.key ?? 'flat'">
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
                <td class="cell-number">
                  <span class="num-text">{{ r.invoice_number || "—" }}</span>
                  <span v-if="r.needs_review && !props.trashed" class="badge-review">待核对</span>
                </td>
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
                      <button type="button" class="iconbtn" aria-label="恢复" title="恢复至台账" @click="restore(r)"><RotateCcw /></button>
                      <button type="button" class="iconbtn danger" aria-label="彻底删除" title="彻底删除" @click="purge(r)"><Trash2 /></button>
                    </template>
                    <template v-else>
                      <button type="button" class="iconbtn" aria-label="编辑" title="编辑 / 查看原件" @click="editing = r"><Pencil /></button>
                      <button type="button" class="iconbtn danger" aria-label="移入回收站" title="移入回收站" @click="remove(r)"><Trash2 /></button>
                      <button type="button" class="iconbtn" aria-label="下载原件" title="下载原件" :style="r.files && r.files.length ? '' : 'visibility:hidden'" @click="download(r)"><Download /></button>
                    </template>
                  </span>
                </td>
              </tr>
            </tbody>
          </template>
        </table>
      </div>

      <div v-if="!rows.length && !loading" class="empty">
        <p v-if="props.trashed">回收站是空的</p>
        <template v-else-if="hasActiveFilters">
          <p>当前筛选条件下没有找到发票</p>
          <button type="button" class="btn sm" style="margin-top:12px" @click="resetFilters">重置全部筛选</button>
        </template>
        <template v-else>
          <p>尚无发票记录</p>
          <button type="button" class="btn primary sm" style="margin-top:12px" :disabled="!store.companyId" @click="showEntry = true">
            <Plus /> 录入第一张发票
          </button>
        </template>
      </div>

      <div class="totalbar" :class="{ 'has-sel': selRows.length > 0 }">
        <span class="label">本页小计</span>
        <span class="sum">{{ fmtMoney(pageSum) }}</span>
        <span class="selinfo">
          <span class="label">· 选中</span> {{ selRows.length }} <span class="label">张，合计</span>
          <span class="mono">{{ fmtMoney(selSum) }}</span>
        </span>
        <span v-if="!props.trashed" class="batch">
          <AppSelect v-model="batchStatus" :options="BATCH_STATUS_OPTIONS" size="sm" aria-label="批量改状态" />
          <button type="button" class="btn sm" :disabled="!batchStatus || batchBusy" @click="batchStatusApply">应用</button>
          <button type="button" class="btn sm" :disabled="!selRows.length || batchBusy" title="批量标记已核对" @click="batchMarkReviewed">
            <CheckCheck /> 标记已核对
          </button>
          <button type="button" class="btn sm" :disabled="!selRows.length || batchBusy" title="选中这批的原件 zip（含清单）" @click="doExport('zip', true)">导出选中</button>
          <button type="button" class="btn sm danger" :disabled="batchBusy" @click="batchRemove">移入回收站</button>
        </span>
        <span class="right">
          <span class="label mono">{{ total }} 张 · 第 {{ page }}/{{ pages }} 页</span>
          <span class="pager">
            <button type="button" :disabled="page <= 1" aria-label="上一页" @click="page--">‹</button>
            <button v-for="n in pageWindow" :key="n" type="button" :class="{ cur: n === page }" @click="page = n">{{ n }}</button>
            <button type="button" :disabled="page >= pages" aria-label="下一页" @click="page++">›</button>
            <input v-if="pages > 5" v-model="jumpTo" class="jump" type="number" min="1" :max="pages" aria-label="跳转页码" @keyup.enter="jump">
          </span>
        </span>
      </div>
    </div>

    <p class="footnote">—— 纸墨台账 ——</p>

    <EntryModal v-if="showEntry" @close="showEntry = false" @saved="reloadAfterChange" />
    <EditModal v-if="editing" :invoice="editing" @close="editing = null" @saved="reloadAfterChange" />
  </div>
</template>
