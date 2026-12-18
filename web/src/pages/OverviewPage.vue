<script setup>
import { ref, computed, onMounted, watch } from "vue";
import { useRouter } from "vue-router";
import { fmtMoney, cnMonth, nowMonth, typeChar } from "../util";
import { store, refreshCompanies, refreshStats } from "../store";

const router = useRouter();
const month = ref(nowMonth());
const loading = ref(false);

const STAT_COLORS = { 未报销: "var(--ink-2)", 报销中: "var(--doing)", 已报销: "var(--ok)" };
const TYPE_COLORS = ["var(--ink)", "var(--doing)", "var(--ok)", "var(--ink-2)"];

async function load() {
  loading.value = true;
  try {
    await refreshCompanies();
    await refreshStats({ month: month.value });
  } finally {
    loading.value = false;
  }
}

onMounted(load);
watch(month, load);
watch(() => store.companyId, load);

function barWidth(amount) {
  const total = store.stats?.total?.amount || 0;
  return total > 0 ? Math.max(2, (amount / total) * 100) : 0;
}

const caliberRows = computed(() => (s) => [
  { label: "按开票日期", d: s.month_breakdown.by_issue_date, query: month.value ? { month: month.value } : null },
  { label: "按账期", d: s.month_breakdown.by_billing_period, query: month.value ? { period: month.value } : null },
  { label: "按上传时间", d: s.month_breakdown.by_upload, query: null },
]);

const storageText = computed(() => {
  const used = store.stats?.storage_used_bytes;
  if (used == null) return "";
  const quota = store.stats?.storage_quota_bytes || 0;
  const usedMB = (used / (1024 * 1024)).toFixed(1);
  if (!quota) return `${usedMB} MB`;
  const quotaMB = Math.round(quota / (1024 * 1024));
  return `${usedMB} / ${quotaMB} MB`;
});

function drill(query) {
  if (!query) return;
  router.push({ path: "/invoices", query });
}
</script>

<template>
  <div>
    <div class="page-head">
      <div>
        <h1>月度对账单</h1>
        <div class="sub">点击任意指标、报销进度或票种，可直接钻取对应台账</div>
      </div>
      <div class="btn-group">
        <input v-model="month" type="month" aria-label="对账月份">
      </div>
    </div>

    <div v-if="loading && !store.stats" class="sheet" style="padding:20px">
      <div class="skeleton-bar" style="height:28px;width:45%;margin-bottom:14px"></div>
      <div class="skeleton-bar" style="height:18px;width:75%"></div>
    </div>

    <template v-else-if="store.stats">
      <div class="ov-hero">
        <span class="item">全部在册</span>
        <span class="big">¥{{ fmtMoney(store.stats.total.amount) }}</span>
        <button type="button" class="item clickable" @click="drill({})">
          <b>{{ store.stats.total.count }}</b> 张
        </button>
        <button type="button" class="item clickable" @click="drill({ substitute: 'true' })">
          替代票 <b>{{ store.stats.substitute.count }}</b> 张 · ¥{{ fmtMoney(store.stats.substitute.amount) }}
        </button>
        <button type="button" class="item clickable" @click="drill({ needs_review: 'true' })">
          <span class="warn">待核对 <b class="warn">{{ store.stats.needs_review }}</b> 张</span>
        </button>
        <span v-if="storageText" class="item" style="margin-left:auto">
          附件空间 <b class="mono">{{ storageText }}</b>
        </span>
      </div>

      <div class="ov-grid">
        <div class="ov-card">
          <h3>报销进度</h3>
          <button
            v-for="r in store.stats.reimbursement"
            :key="r.status"
            type="button"
            class="ov-row clickable"
            @click="drill({ status: r.status })"
          >
            <span class="name stat" :class="{ todo: r.status === '未报销', doing: r.status === '报销中', done: r.status === '已报销' }">
              <span class="dot"></span>{{ r.status }}
            </span>
            <span class="ov-barwrap"><span class="ov-bar" :style="{ width: barWidth(r.amount) + '%', background: STAT_COLORS[r.status] }"></span></span>
            <span class="cnt">{{ r.count }} 张</span>
            <span class="amount">¥{{ fmtMoney(r.amount) }}</span>
          </button>
          <div v-if="!store.stats.reimbursement.length" class="empty">暂无数据</div>
        </div>

        <div class="ov-card">
          <h3>类型构成</h3>
          <button
            v-for="(r, i) in store.stats.types"
            :key="r.type"
            type="button"
            class="ov-row clickable"
            @click="drill({ type: r.type })"
          >
            <span class="name"><span class="tag">{{ typeChar(r.type) }}</span>{{ r.type }}</span>
            <span class="ov-barwrap"><span class="ov-bar" :style="{ width: barWidth(r.amount) + '%', background: TYPE_COLORS[i % TYPE_COLORS.length] }"></span></span>
            <span class="cnt">{{ r.count }} 张</span>
            <span class="amount">¥{{ fmtMoney(r.amount) }}</span>
          </button>
          <div v-if="!store.stats.types.length" class="empty">暂无数据</div>
        </div>
      </div>

      <div class="ov-month">
        <h3>本月 · {{ month ? cnMonth(month) : "" }}</h3>
        <div class="ov-calibers">
          <component
            :is="row.query ? 'button' : 'div'"
            v-for="row in caliberRows(store.stats)"
            :key="row.label"
            :type="row.query ? 'button' : undefined"
            class="ov-caliber"
            :class="{ clickable: !!row.query }"
            @click="row.query && drill(row.query)"
          >
            <div class="lbl">{{ row.label }}</div>
            <div class="amt">¥{{ fmtMoney(row.d.amount) }}</div>
            <div class="cnt">{{ row.d.count }} 张</div>
          </component>
        </div>
      </div>
    </template>

    <div v-else class="sheet">
      <div class="empty">
        <p>暂无统计数据</p>
        <button type="button" class="btn primary sm" style="margin-top:12px" @click="drill({})">前往发票台账</button>
      </div>
    </div>

    <p class="footnote">—— 纸墨台账 ——</p>
  </div>
</template>
