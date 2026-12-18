<script setup>
import { reactive, ref, computed, onMounted, onBeforeUnmount } from "vue";
import { X, Upload, FileText, ChevronDown } from "lucide-vue-next";
import api from "../api";
import { toast, uiState } from "../ui";
import { INVOICE_TYPE_OPTIONS, REIMBURSE_STATUS_OPTIONS } from "../constants";
import AppSelect from "./AppSelect.vue";
import FilePreviewer from "./FilePreviewer.vue";

const props = defineProps({ invoice: { type: Object, required: true } });
const emit = defineEmits(["close", "saved"]);

const typeOptions = INVOICE_TYPE_OPTIONS;
const statusOptions = REIMBURSE_STATUS_OPTIONS;
const error = ref("");
const busy = ref(false);
const uploading = ref(false);
const fileInput = ref(null);

// 当前发票的附件列表与预览选中项
const files = ref(Array.isArray(props.invoice.files) ? [...props.invoice.files] : []);
const activeId = ref(files.value[0]?.id ?? null);
const activeFile = computed(() =>
  files.value.find((f) => f.id === activeId.value) || files.value[0] || null
);

const form = reactive({
  invoice_number: props.invoice.invoice_number ?? "",
  invoice_code: props.invoice.invoice_code ?? "",
  type: props.invoice.type,
  seller_name: props.invoice.seller_name ?? "",
  buyer_name: props.invoice.buyer_name ?? "",
  amount_excl_tax: props.invoice.amount_excl_tax ?? "",
  total_amount: props.invoice.total_amount,
  tax_amount: props.invoice.tax_amount ?? "",
  issue_date: props.invoice.issue_date ?? "",
  billing_period: props.invoice.billing_period ?? "",
  reimbursement_status: props.invoice.reimbursement_status,
  is_substitute: !!props.invoice.is_substitute,
  needs_review: !!props.invoice.needs_review,
  notes: props.invoice.notes ?? "",
});

const extraFilledCount = computed(() => {
  const vals = [
    props.invoice.invoice_code,
    props.invoice.buyer_name,
    props.invoice.amount_excl_tax,
    props.invoice.tax_amount,
  ];
  return vals.filter((v) => v !== null && v !== undefined && String(v).trim() !== "").length;
});

function numOrNull(v) {
  if (v === null || v === undefined || v === "") return null;
  return Number(v);
}

function selectFile(id) {
  activeId.value = id;
}

function pickFiles() {
  if (busy.value || uploading.value) return;
  fileInput.value?.click();
}

async function onPick(e) {
  const picked = [...(e.target.files || [])];
  e.target.value = "";
  if (!picked.length || uploading.value || busy.value) return;
  error.value = "";
  uploading.value = true;
  try {
    const fd = new FormData();
    for (const f of picked) fd.append("files", f);
    const up = await api("/files/upload", { method: "POST", body: fd });
    const newIds = (up.files || []).map((f) => f.id);
    if (!newIds.length) throw new Error("上传未返回附件编号");

    // 立即追加挂靠到当前发票，并以后端返回的最新 files 列表为准
    const updated = await api(`/invoices/${props.invoice.id}`, {
      method: "PATCH",
      body: { file_ids: newIds },
    });
    if (Array.isArray(updated?.files)) {
      files.value = updated.files;
    } else {
      files.value = [...files.value, ...(up.files || [])];
    }
    const lastNewId = newIds[newIds.length - 1];
    if (files.value.some((f) => f.id === lastNewId)) {
      activeId.value = lastNewId;
    } else if (files.value.length) {
      activeId.value = files.value[files.value.length - 1].id;
    }
    toast("已补充附件", "success");
    emit("saved");
  } catch (e) {
    const msg = e.message || "上传附件失败";
    error.value = msg;
    toast(msg, { type: "error" });
  } finally {
    uploading.value = false;
  }
}

async function save() {
  if (busy.value || uploading.value) return;
  error.value = "";
  if (form.total_amount === null || form.total_amount === "" || Number.isNaN(Number(form.total_amount))) {
    error.value = "价税合计必填";
    return;
  }
  busy.value = true;
  try {
    await api(`/invoices/${props.invoice.id}`, {
      method: "PATCH",
      body: {
        invoice_number: form.invoice_number || null,
        invoice_code: form.invoice_code || null,
        buyer_name: form.buyer_name || null,
        amount_excl_tax: numOrNull(form.amount_excl_tax),
        tax_amount: numOrNull(form.tax_amount),
        type: form.type,
        seller_name: form.seller_name || null,
        total_amount: Number(form.total_amount),
        issue_date: form.issue_date || null,
        billing_period: form.billing_period || null,
        reimbursement_status: form.reimbursement_status,
        is_substitute: !!form.is_substitute,
        needs_review: !!form.needs_review,
        notes: form.notes || null,
      },
    });
    toast("已保存修改", "success");
    emit("saved");
    emit("close");
  } catch (e) {
    error.value = e.status === 409 ? "修改后的发票号码与在册发票重复" : e.message;
  } finally {
    busy.value = false;
  }
}

function onKeydown(e) {
  if (e.defaultPrevented || uiState.confirm || uiState.password) return;
  if (e.key === "Escape" && !busy.value && !uploading.value) {
    emit("close");
  }
}

// 移动端弹窗占满屏幕，锁住背景滚动；Esc 关闭（忙碌/上传时不关闭）
const prevOverflow = document.body.style.overflow;
onMounted(() => {
  document.body.style.overflow = "hidden";
  window.addEventListener("keydown", onKeydown);
});
onBeforeUnmount(() => {
  document.body.style.overflow = prevOverflow;
  window.removeEventListener("keydown", onKeydown);
});
</script>

<template>
  <div class="overlay open" @click.self="!busy && !uploading && emit('close')">
    <div class="modal modal-wide" role="dialog" aria-modal="true" aria-label="编辑发票">
      <div class="modal-head">
        <h2>编辑发票</h2>
        <button class="iconbtn" type="button" aria-label="关闭" :disabled="busy || uploading" @click="emit('close')">
          <X />
        </button>
      </div>

      <div v-if="error" class="errbar">{{ error }}</div>

      <div class="modal-body edit-body">
        <!-- 左侧：原件附件预览与管理 -->
        <section class="edit-left" aria-label="原件附件">
          <div class="attach-head">
            <span class="attach-title">原件附件</span>
            <span class="attach-count mono">{{ files.length }} 张</span>
          </div>

          <div v-if="files.length > 1" class="file-tabs" role="tablist" aria-label="切换附件">
            <button
              v-for="(f, i) in files"
              :key="f.id"
              type="button"
              class="file-tab"
              :class="{ cur: f.id === activeId }"
              role="tab"
              :aria-selected="f.id === activeId"
              @click="selectFile(f.id)"
            >
              <span class="file-tab-idx mono">{{ i + 1 }}</span>
              <span class="file-tab-name" :title="f.original_name">{{ f.original_name }}</span>
            </button>
          </div>

          <div v-if="!files.length" class="attach-empty">
            <FileText class="attach-empty-icon" />
            <div class="attach-empty-title">暂无附件原件</div>
            <p class="attach-empty-text">补充上传 PDF / 图片 / OFD 等原件，方便随时核对票面。</p>
          </div>
          <FilePreviewer
            v-else-if="activeFile"
            :key="activeFile.id"
            :file-id="activeFile.id"
            :filename="activeFile.original_name"
            :mime-type="activeFile.mime"
          />

          <div class="attach-actions">
            <button
              type="button"
              class="btn sm"
              :disabled="uploading || busy"
              @click="pickFiles"
            >
              <Upload /> {{ uploading ? "上传中…" : "补充上传附件" }}
            </button>
            <span v-if="uploading" class="attach-status">正在上传并挂靠…</span>
            <span v-else class="attach-hint">支持 PDF / OFD / 图片 / XML</span>
          </div>
          <input
            ref="fileInput"
            type="file"
            multiple
            hidden
            accept=".pdf,.ofd,.xml,.jpg,.jpeg,.png,.webp,.heic"
            @change="onPick"
          >
        </section>

        <!-- 右侧：编辑表单 -->
        <form class="form edit-form" @submit.prevent>
          <div class="field fw">
            <label>发票号码</label>
            <input v-model="form.invoice_number" class="mono" type="text">
          </div>
          <div class="field">
            <label>发票类型</label>
            <AppSelect v-model="form.type" class="wide" :options="typeOptions" aria-label="发票类型" />
          </div>
          <div class="field">
            <label>价税合计 ¥</label>
            <input v-model.number="form.total_amount" class="mono" type="number" step="0.01" min="0">
          </div>
          <div class="field fw">
            <label>销售方</label>
            <input v-model="form.seller_name" type="text">
          </div>
          <div class="field">
            <label>开票日期</label>
            <input v-model="form.issue_date" type="date">
          </div>
          <div class="field">
            <label>账期</label>
            <input v-model="form.billing_period" type="month">
          </div>
          <div class="field">
            <label>报销状态</label>
            <AppSelect v-model="form.reimbursement_status" class="wide" :options="statusOptions" aria-label="报销状态" />
          </div>
          <div class="field">
            <label>替代票</label>
            <div class="checkline">
              <input id="ebSub" v-model="form.is_substitute" type="checkbox" class="cb">
              <label for="ebSub" class="optlabel">收据 / 行程单等非正式发票的凭证</label>
            </div>
          </div>
          <div class="field">
            <label>待核对</label>
            <div class="checkline">
              <input id="ebRev" v-model="form.needs_review" type="checkbox" class="cb">
              <label for="ebRev" class="optlabel">票面尚未人工核对，确认无误后取消勾选</label>
            </div>
          </div>
          <div class="field fw">
            <label>备注</label>
            <textarea v-model="form.notes"></textarea>
          </div>

          <details class="more-fields">
            <summary>
              <ChevronDown class="more-caret" />
              <span>更多票面字段</span>
              <span v-if="extraFilledCount > 0" class="more-count">已填 {{ extraFilledCount }} 项</span>
            </summary>
            <div class="more-grid">
              <div class="field">
                <label>发票代码</label>
                <input v-model="form.invoice_code" class="mono" type="text">
              </div>
              <div class="field">
                <label>购买方名称</label>
                <input v-model="form.buyer_name" type="text">
              </div>
              <div class="field">
                <label>不含税金额 ¥</label>
                <input v-model.number="form.amount_excl_tax" class="mono" type="number" step="0.01" min="0">
              </div>
              <div class="field">
                <label>税额 ¥</label>
                <input v-model.number="form.tax_amount" class="mono" type="number" step="0.01" min="0">
              </div>
            </div>
          </details>
        </form>
      </div>

      <div class="modal-foot">
        <span class="progress mono">#{{ props.invoice.id }}</span>
        <span class="btn-group">
          <button class="btn btn-plain" type="button" :disabled="busy || uploading" @click="emit('close')">取消</button>
          <button class="btn primary" type="button" :disabled="busy || uploading" @click="save">
            {{ busy ? "保存中…" : "保存" }}
          </button>
        </span>
      </div>
    </div>
  </div>
</template>

<style scoped>
.modal-wide {
  width: 920px;
  max-width: calc(100vw - 40px);
}

.edit-body {
  grid-template-columns: minmax(0, 380px) minmax(0, 1fr);
  align-items: start;
  gap: 22px;
}

.edit-left {
  display: flex;
  flex-direction: column;
  gap: 10px;
  min-width: 0;
}

.attach-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.attach-title {
  font-family: var(--serif);
  font-size: 13px;
  font-weight: 700;
  letter-spacing: 0.08em;
  color: var(--ink);
}
.attach-count {
  font-size: 12px;
  color: var(--ink-2);
}

.file-tabs {
  display: flex;
  flex-direction: column;
  gap: 4px;
  max-height: 120px;
  overflow: auto;
  padding: 4px;
  border: 1px solid var(--line);
  border-radius: var(--radius);
  background: var(--paper);
}
.file-tab {
  display: flex;
  align-items: center;
  gap: 7px;
  width: 100%;
  padding: 5px 8px;
  border-radius: var(--radius-sm);
  text-align: left;
  font-size: 12.5px;
  color: var(--ink-2);
  cursor: pointer;
  transition: background-color var(--dur-fast), color var(--dur-fast);
}
.file-tab:hover {
  background: var(--hover);
  color: var(--ink);
}
.file-tab.cur {
  background: var(--surface);
  color: var(--ink);
  font-weight: 600;
  box-shadow: inset 2px 0 0 var(--seal);
}
.file-tab-idx {
  width: 16px;
  flex: none;
  font-size: 11.5px;
  color: var(--ink-2);
}
.file-tab-name {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.attach-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 8px;
  min-height: 220px;
  padding: 32px 18px;
  text-align: center;
  background: var(--paper);
  border: 1px dashed var(--line);
  border-radius: var(--radius);
}
.attach-empty-icon {
  width: 26px;
  height: 26px;
  color: var(--ink-2);
}
.attach-empty-title {
  font-family: var(--serif);
  font-size: 14px;
  font-weight: 700;
  letter-spacing: 0.06em;
  color: var(--ink);
}
.attach-empty-text {
  max-width: 240px;
  font-size: 12.5px;
  line-height: 1.7;
  color: var(--ink-2);
}

.attach-actions {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}
.attach-actions .btn svg {
  width: 14px;
  height: 14px;
}
.attach-hint,
.attach-status {
  font-size: 12px;
  color: var(--ink-2);
}

.edit-form {
  align-content: start;
  min-width: 0;
}

.more-fields {
  grid-column: 1 / -1;
  padding-top: 4px;
  border-top: 1px solid var(--line);
}
.more-fields summary {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 6px 2px;
  list-style: none;
  cursor: pointer;
  user-select: none;
  font-family: var(--serif);
  font-size: 12.5px;
  font-weight: 700;
  letter-spacing: 0.08em;
  color: var(--ink-2);
}
.more-fields summary::-webkit-details-marker { display: none; }
.more-fields summary:hover { color: var(--ink); }
.more-caret {
  width: 14px;
  height: 14px;
  transition: transform 140ms var(--ease-out);
}
.more-fields[open] .more-caret { transform: rotate(180deg); }
.more-count {
  margin-left: 4px;
  font-family: var(--sans);
  font-size: 11.5px;
  font-weight: 400;
  letter-spacing: 0;
  color: var(--ink-2);
}
.more-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 13px 14px;
  padding: 8px 0 2px;
}

@media (max-width: 860px) {
  .edit-body {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 720px) {
  .modal-wide {
    width: 100%;
    max-width: 100%;
  }
  .edit-body {
    padding: 14px 16px;
  }
  .more-grid {
    grid-template-columns: 1fr;
  }
}
</style>
