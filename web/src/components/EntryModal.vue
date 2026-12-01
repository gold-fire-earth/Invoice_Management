<script setup>
/**
 * 录入发票（两步式上传的确认面）：
 * 选文件 → 上传拿 file_id → /parse 预填 → 用户过目修改 → 入库。
 * 「自」标记：实心 = 机器带出未动过；用户一改就消失。
 */
import { ref, computed, onMounted, onBeforeUnmount } from "vue";
import { X, Upload, FileText } from "lucide-vue-next";
import api from "../api";
import { nowMonth } from "../util";
import { store } from "../store";
import AppSelect from "./AppSelect.vue";

const emit = defineEmits(["close", "saved"]);

const TYPES = ["普票", "专票", "铁路电子客票", "航空行程单", "其他"];
const STATUSES = ["未报销", "报销中", "已报销"];
const typeOptions = TYPES.map((t) => ({ value: t, label: t }));
const statusOptions = STATUSES.map((s) => ({ value: s, label: s }));

const queue = ref([]); // {fileId, name, size, parsedOk, auto:Set, form:{}}
const idx = ref(0);
const error = ref("");
const busy = ref(false);
const fileInput = ref(null);

const current = computed(() => queue.value[idx.value]);

// 移动端弹窗占满屏幕，锁住背景滚动
const prevOverflow = document.body.style.overflow;
onMounted(() => { document.body.style.overflow = "hidden"; });
onBeforeUnmount(() => { document.body.style.overflow = prevOverflow; });

async function onPick(e) {
  const files = [...(e.target.files || [])];
  e.target.value = "";
  if (!files.length) return;
  busy.value = true;
  error.value = "";
  try {
    for (const f of files) {
      const fd = new FormData();
      fd.append("files", f);
      const up = await api("/files/upload", { method: "POST", body: fd });
      const rec = up.files[0];
      const pr = await api("/invoices/parse", { method: "POST", body: { file_ids: [rec.id] } });
      const parsed = pr.results[0].parsed;
      const auto = new Set(
        Object.entries(parsed)
          .filter(([k, v]) => !["ok", "source", "needs_review"].includes(k) && v !== null && v !== undefined)
          .map(([k]) => k)
      );
      queue.value.push({
        fileId: rec.id,
        name: rec.original_name,
        size: rec.size,
        parsedOk: parsed.ok,
        parsedWarnings: parsed.warnings || [],
        auto,
        form: {
          invoice_number: parsed.invoice_number ?? "",
          invoice_code: parsed.invoice_code ?? "",
          type: parsed.type || "普票",
          seller_name: parsed.seller_name ?? "",
          buyer_name: parsed.buyer_name ?? "",
          total_amount: parsed.total_amount ?? null,
          tax_amount: parsed.tax_amount ?? null,
          issue_date: parsed.issue_date ?? "",
          billing_period: (parsed.issue_date || "").slice(0, 7) || nowMonth(),
          reimbursement_status: "未报销",
          is_substitute: false,
          needs_review: true,
          notes: parsed.notes ?? "",
        },
      });
    }
  } catch (e) {
    error.value = e.message;
  } finally {
    busy.value = false;
  }
}

function manual(key) {
  if (current.value) current.value.auto.delete(key);
}

function dropCurrent() {
  queue.value.splice(idx.value, 1);
  if (idx.value >= queue.value.length) idx.value = queue.value.length - 1;
  if (!queue.value.length) emit("close");
}

async function save(next) {
  const item = current.value;
  if (!item) return;
  if (!store.companyId) {
    error.value = "请先在「设置」里添加公司（报销抬头）";
    return;
  }
  if (item.form.total_amount === null || item.form.total_amount === "") {
    error.value = "价税合计必填";
    return;
  }
  error.value = "";
  busy.value = true;
  try {
    const body = {
      company_id: store.companyId,
      invoice_number: item.form.invoice_number || null,
      invoice_code: item.form.invoice_code || null,
      type: item.form.type,
      seller_name: item.form.seller_name || null,
      buyer_name: item.form.buyer_name || null,
      total_amount: Number(item.form.total_amount),
      tax_amount: item.form.tax_amount === null || item.form.tax_amount === "" ? null : Number(item.form.tax_amount),
      issue_date: item.form.issue_date || null,
      billing_period: item.form.billing_period || null,
      reimbursement_status: item.form.reimbursement_status,
      is_substitute: !!item.form.is_substitute,
      needs_review: !!item.form.needs_review,
      notes: item.form.notes || null,
      file_ids: [item.fileId],
    };
    const saved = await api("/invoices", { method: "POST", body });
    if (saved?.warnings?.length) {
      alert(saved.warnings.join("\n"));  // 已入库，只是提醒（如跨公司同号）
    }
    queue.value.splice(idx.value, 1);
    if (idx.value >= queue.value.length) idx.value = Math.max(0, queue.value.length - 1);
    emit("saved");
    if (!queue.value.length) emit("close");
  } catch (e) {
    if (e.status === 409) {
      error.value = `同号发票已存在（#${e.detail?.existing_id ?? "?"}）——请核对号码，或返回台账查看那张票`;
    } else {
      error.value = e.message;
    }
  } finally {
    busy.value = false;
  }
}
</script>

<template>
  <div class="overlay open" @click.self="emit('close')">
    <div class="modal" role="dialog" aria-label="录入发票">
      <div class="modal-head">
        <h2>录入发票</h2>
        <button class="iconbtn" aria-label="关闭" @click="emit('close')"><X /></button>
      </div>

      <div v-if="error" class="errbar">{{ error }}</div>

      <div class="modal-body">
        <div>
          <div class="dropzone" @click="fileInput && fileInput.click()">
            <Upload />
            <span class="strong">拖入或点击选择</span>
            <span>PDF / OFD / 图片</span>
            <span style="font-size:11.5px">支持多选，逐张确认</span>
            <input ref="fileInput" type="file" multiple hidden
                   accept=".pdf,.ofd,.xml,.jpg,.jpeg,.png,.webp,.heic" @change="onPick">
          </div>
          <div class="docface" aria-hidden="true">
            <div class="redbar"></div>
            <div class="ln w80"></div>
            <div class="ln"></div>
            <div class="ln w60"></div>
          </div>
          <div v-if="current" class="filechip">
            <FileText />
            <span class="name" :title="current.name">{{ current.name }}</span>
            <span>{{ (current.size / 1024).toFixed(0) }} KB</span>
            <button class="iconbtn" aria-label="丢弃此文件" @click="dropCurrent"><X /></button>
          </div>
        </div>

        <form v-if="current" class="form" @submit.prevent>
          <div v-if="!current.parsedOk" class="hintbar">未识别出字段，请手动补录 · 已默认勾选「待核对」</div>
          <div v-if="current.parsedWarnings?.length" class="hintbar warn">
            ⚠ {{ current.parsedWarnings.join("；") }}——请重点核对
          </div>

          <div class="field fw">
            <label>发票号码 <span v-if="current.auto.has('invoice_number')" class="auto" title="解析带出">自</span></label>
            <input v-model="current.form.invoice_number" class="mono" type="text" @input="manual('invoice_number')">
          </div>
          <div class="field">
            <label>发票类型 <span v-if="current.auto.has('type')" class="auto" title="解析带出">自</span></label>
            <AppSelect v-model="current.form.type" class="wide" :options="typeOptions" aria-label="发票类型" @update:model-value="manual('type')" />
          </div>
          <div class="field">
            <label>价税合计 ¥ <span v-if="current.auto.has('total_amount')" class="auto" title="解析带出">自</span></label>
            <input v-model.number="current.form.total_amount" class="mono" type="number" step="0.01" min="0" @input="manual('total_amount')">
          </div>
          <div class="field fw">
            <label>销售方 <span v-if="current.auto.has('seller_name')" class="auto" title="解析带出">自</span></label>
            <input v-model="current.form.seller_name" type="text" @input="manual('seller_name')">
          </div>
          <div class="field">
            <label>开票日期 <span v-if="current.auto.has('issue_date')" class="auto" title="解析带出">自</span></label>
            <input v-model="current.form.issue_date" type="date" @input="manual('issue_date')">
          </div>
          <div class="field">
            <label>账期</label>
            <input v-model="current.form.billing_period" type="month">
          </div>
          <div class="field">
            <label>报销状态</label>
            <AppSelect v-model="current.form.reimbursement_status" class="wide" :options="statusOptions" aria-label="报销状态" />
          </div>
          <div class="field">
            <label>替代票</label>
            <div class="checkline">
              <input id="cbSub" v-model="current.form.is_substitute" type="checkbox" class="cb">
              <label for="cbSub" class="optlabel">收据 / 行程单等非正式发票的凭证</label>
            </div>
          </div>
          <div class="field">
            <label>待核对</label>
            <div class="checkline">
              <input id="cbRev" v-model="current.form.needs_review" type="checkbox" class="cb">
              <label for="cbRev" class="optlabel">票面尚未人工核对，确认无误后取消勾选</label>
            </div>
          </div>
          <div class="field fw">
            <label>备注 <span v-if="current.auto.has('notes')" class="auto" title="解析带出">自</span></label>
            <textarea v-model="current.form.notes" placeholder="如：金山北—杭州东 D381" @input="manual('notes')"></textarea>
          </div>
        </form>

        <div v-else class="empty" style="grid-column:1/-1">
          {{ busy ? "上传解析中…" : "选择左侧文件后，字段将自动带出" }}
        </div>
      </div>

      <div class="modal-foot">
        <span class="progress">第 {{ queue.length ? idx + 1 : 0 }} / {{ queue.length }} 张</span>
        <span class="btn-group">
          <button class="btn btn-plain" @click="emit('close')">取消</button>
          <button class="btn" :disabled="!current || busy" @click="save(false)">存入</button>
          <button class="btn primary" :disabled="!current || busy" @click="save(true)">存入并录下一张</button>
        </span>
      </div>
    </div>
  </div>
</template>
