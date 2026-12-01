<script setup>
import { reactive, ref, onMounted, onBeforeUnmount } from "vue";
import { X } from "lucide-vue-next";
import api from "../api";
import AppSelect from "./AppSelect.vue";

const props = defineProps({ invoice: { type: Object, required: true } });
const emit = defineEmits(["close", "saved"]);

const TYPES = ["普票", "专票", "铁路电子客票", "航空行程单", "其他"];
const STATUSES = ["未报销", "报销中", "已报销"];
const typeOptions = TYPES.map((t) => ({ value: t, label: t }));
const statusOptions = STATUSES.map((s) => ({ value: s, label: s }));
const error = ref("");
const busy = ref(false);

// 移动端弹窗占满屏幕，锁住背景滚动
const prevOverflow = document.body.style.overflow;
onMounted(() => { document.body.style.overflow = "hidden"; });
onBeforeUnmount(() => { document.body.style.overflow = prevOverflow; });

const form = reactive({
  invoice_number: props.invoice.invoice_number ?? "",
  type: props.invoice.type,
  seller_name: props.invoice.seller_name ?? "",
  total_amount: props.invoice.total_amount,
  issue_date: props.invoice.issue_date ?? "",
  billing_period: props.invoice.billing_period ?? "",
  reimbursement_status: props.invoice.reimbursement_status,
  is_substitute: !!props.invoice.is_substitute,
  needs_review: !!props.invoice.needs_review,
  notes: props.invoice.notes ?? "",
});

async function save() {
  error.value = "";
  busy.value = true;
  try {
    await api(`/invoices/${props.invoice.id}`, {
      method: "PATCH",
      body: {
        invoice_number: form.invoice_number || null,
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
    emit("saved");
    emit("close");
  } catch (e) {
    error.value = e.status === 409 ? "修改后的发票号码与在册发票重复" : e.message;
  } finally {
    busy.value = false;
  }
}
</script>

<template>
  <div class="overlay open" @click.self="emit('close')">
    <div class="modal" role="dialog" aria-label="编辑发票" style="width:600px">
      <div class="modal-head">
        <h2>编辑发票</h2>
        <button class="iconbtn" aria-label="关闭" @click="emit('close')"><X /></button>
      </div>

      <div v-if="error" class="errbar">{{ error }}</div>

      <div class="modal-body" style="grid-template-columns:1fr">
        <form class="form" @submit.prevent>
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
        </form>
      </div>

      <div class="modal-foot">
        <span class="progress mono">#{{ props.invoice.id }}</span>
        <span class="btn-group">
          <button class="btn btn-plain" @click="emit('close')">取消</button>
          <button class="btn primary" :disabled="busy" @click="save">保存</button>
        </span>
      </div>
    </div>
  </div>
</template>
