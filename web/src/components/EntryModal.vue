<script setup>
/**
 * 录入发票（两步式上传的确认面）：
 * 选文件 / 拖拽 → 上传拿 file_id → /parse 预填 → 左侧真实票面预览 + 右侧表单核对 → 入库。
 * 「自」标记：实心 = 机器带出未动过；用户一改就消失。
 */
import { ref, computed, onMounted, onBeforeUnmount } from "vue";
import { X, Upload, FileText, AlertTriangle, Plus } from "lucide-vue-next";
import api from "../api";
import { nowMonth } from "../util";
import { store } from "../store";
import { toast, uiState } from "../ui";
import { INVOICE_TYPE_OPTIONS, REIMBURSE_STATUS_OPTIONS } from "../constants";
import AppSelect from "./AppSelect.vue";
import FilePreviewer from "./FilePreviewer.vue";

const emit = defineEmits(["close", "saved"]);

const typeOptions = INVOICE_TYPE_OPTIONS;
const statusOptions = REIMBURSE_STATUS_OPTIONS;

const queue = ref([]); // {fileId, name, mime, size, parsedOk, parsedWarnings, auto:Set, form:{}}
const idx = ref(0);
const error = ref("");
const busy = ref(false);
const uploading = ref(false);
const dragging = ref(false);
const fileInput = ref(null);
let dragDepth = 0;

const current = computed(() => queue.value[idx.value]);

const prevOverflow = document.body.style.overflow;
function onKeydown(e) {
  if (e.defaultPrevented || uiState.confirm || uiState.password) return;
  if (e.key === "Escape" && !busy.value && !uploading.value) {
    emit("close");
  }
}

onMounted(() => {
  document.body.style.overflow = "hidden";
  window.addEventListener("keydown", onKeydown);
});
onBeforeUnmount(() => {
  document.body.style.overflow = prevOverflow;
  window.removeEventListener("keydown", onKeydown);
});

async function ingestFiles(fileList) {
  const files = [...(fileList || [])];
  if (!files.length) return;
  uploading.value = true;
  error.value = "";
  const firstAddedIdx = queue.value.length;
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
          .filter(([k, v]) => !["ok", "source", "needs_review", "warnings"].includes(k) && v !== null && v !== undefined)
          .map(([k]) => k)
      );
      queue.value.push({
        fileId: rec.id,
        name: rec.original_name,
        mime: rec.mime || "",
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
          amount_excl_tax: parsed.amount_excl_tax ?? null,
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
    if (!current.value && queue.value.length) {
      idx.value = firstAddedIdx;
    }
  } catch (e) {
    error.value = e.message || "上传解析失败";
  } finally {
    uploading.value = false;
  }
}

function onPick(e) {
  const files = e.target.files;
  ingestFiles(files);
  e.target.value = "";
}

function onDragEnter(e) {
  e.preventDefault();
  dragDepth += 1;
  dragging.value = true;
}

function onDragOver(e) {
  e.preventDefault();
  if (e.dataTransfer) e.dataTransfer.dropEffect = "copy";
}

function onDragLeave(e) {
  e.preventDefault();
  dragDepth = Math.max(0, dragDepth - 1);
  if (dragDepth === 0) dragging.value = false;
}

function onDrop(e) {
  e.preventDefault();
  dragDepth = 0;
  dragging.value = false;
  const files = e.dataTransfer?.files;
  if (files?.length) ingestFiles(files);
}

function manual(key) {
  if (current.value) current.value.auto.delete(key);
}

function selectQueue(i) {
  if (busy.value) return;
  idx.value = i;
  error.value = "";
}

function dropAt(i) {
  if (busy.value) return;
  queue.value.splice(i, 1);
  if (idx.value >= queue.value.length) {
    idx.value = Math.max(0, queue.value.length - 1);
  }
  error.value = "";
}

function formatSize(bytes) {
  if (!bytes) return "0 KB";
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

async function save(keepOpen) {
  const item = current.value;
  if (!item || busy.value) return;
  if (!store.companyId) {
    error.value = "请先在「设置」里添加公司（报销抬头）";
    return;
  }
  if (item.form.total_amount === null || item.form.total_amount === "" || Number.isNaN(Number(item.form.total_amount))) {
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
      amount_excl_tax: item.form.amount_excl_tax === null || item.form.amount_excl_tax === "" ? null : Number(item.form.amount_excl_tax),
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
      toast(saved.warnings.join("；"), { type: "warning", duration: 6000 });
    } else {
      toast("已存入台账", "success");
    }
    queue.value.splice(idx.value, 1);
    if (idx.value >= queue.value.length) idx.value = Math.max(0, queue.value.length - 1);
    emit("saved");
    if (!keepOpen) {
      emit("close");
    }
  } catch (e) {
    if (e.status === 409) {
      error.value = `同号发票已存在（#${e.detail?.existing_id ?? "?"}）——请核对号码，或返回台账查看那张票`;
    } else {
      error.value = e.message || "入库失败";
    }
  } finally {
    busy.value = false;
  }
}
</script>

<template>
  <div class="overlay open" @click.self="!busy && !uploading && emit('close')">
    <div
      class="modal modal-wide"
      role="dialog"
      aria-modal="true"
      aria-label="录入发票"
      @dragenter="onDragEnter"
      @dragover="onDragOver"
      @dragleave="onDragLeave"
      @drop="onDrop"
    >
      <div class="modal-head">
        <h2>录入发票</h2>
        <button class="iconbtn" aria-label="关闭" :disabled="busy || uploading" @click="emit('close')"><X /></button>
      </div>

      <div v-if="error" class="errbar">{{ error }}</div>

      <div class="modal-body entry-body">
        <div class="entry-left">
          <div
            class="dropzone"
            :class="{ compact: queue.length > 0, dragging }"
            role="button"
            tabindex="0"
            @click="fileInput && fileInput.click()"
            @keydown.enter.prevent="fileInput && fileInput.click()"
            @keydown.space.prevent="fileInput && fileInput.click()"
          >
            <template v-if="!queue.length">
              <Upload />
              <span class="strong">{{ dragging ? "松开即可上传解析" : "拖入或点击选择发票" }}</span>
              <span>PDF / OFD / 图片 / XML</span>
              <span class="dz-sub">支持多选，逐张核对入库</span>
            </template>
            <template v-else>
              <Plus />
              <span class="strong">{{ dragging ? "松开继续添加" : "继续拖入或添加文件" }}</span>
              <span class="dz-sub">当前队列 {{ queue.length }} 张</span>
            </template>
            <input
              ref="fileInput"
              type="file"
              multiple
              hidden
              accept=".pdf,.ofd,.xml,.jpg,.jpeg,.png,.webp,.heic"
              @change="onPick"
            >
          </div>

          <div v-if="queue.length > 1" class="queue-strip" aria-label="待录入队列">
            <div
              v-for="(item, i) in queue"
              :key="item.fileId"
              class="q-item"
              :class="{ cur: i === idx, warn: !item.parsedOk || item.parsedWarnings?.length }"
              @click="selectQueue(i)"
            >
              <span class="q-idx mono">{{ i + 1 }}</span>
              <span class="q-name" :title="item.name">{{ item.name }}</span>
              <AlertTriangle v-if="!item.parsedOk || item.parsedWarnings?.length" class="q-warn" />
              <button
                class="iconbtn q-del"
                type="button"
                aria-label="移出队列"
                @click.stop="dropAt(i)"
              ><X /></button>
            </div>
          </div>

          <div v-if="current" class="preview-wrap">
            <FilePreviewer
              :key="current.fileId"
              :file-id="current.fileId"
              :filename="current.name"
              :mime-type="current.mime"
            />
            <div class="filechip">
              <FileText />
              <span class="name" :title="current.name">{{ current.name }}</span>
              <span class="mono">{{ formatSize(current.size) }}</span>
              <button class="iconbtn" type="button" aria-label="丢弃此文件" @click="dropAt(idx)"><X /></button>
            </div>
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
              <label for="cbSub" class="optlabel">收据 / 行程单等非正式凭证</label>
            </div>
          </div>
          <div class="field fw">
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

        <div v-else class="empty entry-empty">
          {{ uploading ? "上传解析中…" : "拖入或选择左侧发票文件后，字段与票面预览将自动呈现" }}
        </div>
      </div>

      <div class="modal-foot">
        <span class="progress">
          <template v-if="uploading">正在上传解析…</template>
          <template v-else>第 {{ queue.length ? idx + 1 : 0 }} / {{ queue.length }} 张</template>
        </span>
        <span class="btn-group">
          <button class="btn btn-plain" type="button" :disabled="busy || uploading" @click="emit('close')">取消</button>
          <button class="btn" type="button" :disabled="!current || busy || uploading" @click="save(false)">
            {{ busy ? "存入中…" : "存入" }}
          </button>
          <button class="btn primary" type="button" :disabled="!current || busy || uploading" @click="save(true)">
            {{ busy ? "存入中…" : (queue.length > 1 ? "存入并下一张" : "存入并继续录") }}
          </button>
        </span>
      </div>
    </div>
  </div>
</template>

<style scoped>
.entry-body {
  grid-template-columns: 340px 1fr;
  align-items: start;
}
.entry-left {
  display: flex;
  flex-direction: column;
  gap: 10px;
  min-width: 0;
}
.dz-sub {
  font-size: 11.5px;
  color: var(--ink-2);
}
.dropzone.compact {
  height: auto;
  flex-direction: row;
  padding: 9px 12px;
  gap: 8px;
  border-width: 1.5px;
}
.dropzone.compact svg {
  width: 16px;
  height: 16px;
  flex: none;
}
.dropzone.compact .strong {
  font-size: 13px;
}
.dropzone.compact .dz-sub {
  margin-left: auto;
}
.queue-strip {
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
.q-item {
  display: flex;
  align-items: center;
  gap: 7px;
  padding: 5px 8px;
  border-radius: var(--radius-sm);
  cursor: pointer;
  font-size: 12.5px;
  color: var(--ink-2);
  transition: background-color var(--dur-fast);
}
.q-item:hover {
  background: var(--hover);
  color: var(--ink);
}
.q-item.cur {
  background: var(--surface);
  color: var(--ink);
  font-weight: 600;
  box-shadow: inset 2px 0 0 var(--seal);
}
.q-idx {
  font-size: 11.5px;
  color: var(--ink-2);
  width: 16px;
  flex: none;
}
.q-name {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.q-warn {
  width: 13px;
  height: 13px;
  color: var(--seal);
  flex: none;
}
.q-del {
  width: 20px;
  height: 20px;
  flex: none;
}
.q-del svg {
  width: 12px;
  height: 12px;
}
.preview-wrap {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.entry-empty {
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 260px;
  padding: 24px;
}
@media (max-width: 860px) {
  .entry-body {
    grid-template-columns: 1fr;
  }
}
</style>
