<script setup>
import { ref, computed, onMounted, watch } from "vue";
import api from "../api";
import { fmtMoney, cnMonth, nowMonth } from "../util";
import { store, loadCompanies } from "../store";

const stats = ref(null);
const month = ref(nowMonth());

const STAT_COLORS = { 未报销: "var(--ink-2)", 报销中: "var(--doing)", 已报销: "var(--ok)" };
const TYPE_COLORS = ["var(--seal)", "var(--doing)", "var(--ok)", "var(--ink-2)"];

async function load() {
  try {
    const p = new URLSearchParams();
    if (store.companyId) p.set("company_id", store.companyId);
    p.set("month", month.value);
    stats.value = await api(`/stats?${p.toString()}`);
  } catch (e) {
    stats.value = null;
  }
}

onMounted(async () => { await loadCompanies(); load(); });
watch(month, load);
watch(() => store.companyId, load);

function barWidth(amount) {
  const total = stats.value?.total?.amount || 0;
  return total > 0 ? Math.max(2, (amount / total) * 100) : 0;
}
const caliberRows = computed(() => s => [
  { label: "按开票日期", d: s.month_breakdown.by_issue_date },
  { label: "按账期", d: s.month_breakdown.by_billing_period },
  { label: "按上传时间", d: s.month_breakdown.by_upload },
]);
</script>

<template>
  <div>
    <div class="page-head">
      <div>
        <h1>月度对账单</h1>
        <div class="sub">同一张发票可能只落在其中一个口径下</div>
      </div>
      <div class="btn-group">
        <input v-model="month" type="month" aria-label="对账月份">
      </div>
    </div>

    <template v-if="stats">
      <div class="ov-hero">
        <span class="item">全部在册</span>
        <span class="big">¥{{ fmtMoney(stats.total.amount) }}</span>
        <span class="item"><b>{{ stats.total.count }}</b> 张</span>
        <span class="item">替代票 <b>{{ stats.substitute.count }}</b> 张 · ¥{{ fmtMoney(stats.substitute.amount) }}</span>
        <span class="item"><span class="warn">待核对 <b class="warn">{{ stats.needs_review }}</b> 张</span></span>
      </div>

      <div class="ov-grid">
        <div class="ov-card">
          <h3>报销进度</h3>
          <div v-for="r in stats.reimbursement" :key="r.status" class="ov-row">
            <span class="name stat" :class="{ todo: r.status === '未报销', doing: r.status === '报销中', done: r.status === '已报销' }">
              <span class="dot"></span>{{ r.status }}
            </span>
            <span class="ov-barwrap"><span class="ov-bar" :style="{ width: barWidth(r.amount) + '%', background: STAT_COLORS[r.status] }"></span></span>
            <span class="cnt">{{ r.count }} 张</span>
            <span class="amount">¥{{ fmtMoney(r.amount) }}</span>
          </div>
          <div v-if="!stats.reimbursement.length" class="empty">暂无数据</div>
        </div>

        <div class="ov-card">
          <h3>类型构成</h3>
          <div v-for="(r, i) in stats.types" :key="r.type" class="ov-row">
            <span class="name"><span class="tag">{{ { 普票: '普', 专票: '专', 铁路电子客票: '铁', 航空行程单: '航' }[r.type] || '他' }}</span>{{ r.type }}</span>
            <span class="ov-barwrap"><span class="ov-bar" :style="{ width: barWidth(r.amount) + '%', background: TYPE_COLORS[i % TYPE_COLORS.length] }"></span></span>
            <span class="cnt">{{ r.count }} 张</span>
            <span class="amount">¥{{ fmtMoney(r.amount) }}</span>
          </div>
          <div v-if="!stats.types.length" class="empty">暂无数据</div>
        </div>
      </div>

      <div class="ov-month">
        <h3>本月 · {{ month ? cnMonth(month) : "" }}</h3>
        <div class="ov-calibers">
          <div v-for="row in caliberRows(stats)" :key="row.label" class="ov-caliber">
            <div class="lbl">{{ row.label }}</div>
            <div class="amt">¥{{ fmtMoney(row.d.amount) }}</div>
            <div class="cnt">{{ row.d.count }} 张</div>
          </div>
        </div>
      </div>
    </template>

    <div v-else class="sheet"><div class="empty">暂无数据</div></div>

    <p class="footnote">—— 纸墨台账 ——</p>
  </div>
</template>
