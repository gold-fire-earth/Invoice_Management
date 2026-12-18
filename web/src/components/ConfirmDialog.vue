<script setup>
import { ref, watch, nextTick, onMounted, onBeforeUnmount } from "vue";
import { X } from "lucide-vue-next";
import { uiState, resolveConfirm } from "../ui";

const confirmBtn = ref(null);

function cancel() {
  resolveConfirm(false);
}
function confirm() {
  resolveConfirm(true);
}

watch(
  () => uiState.confirm,
  async (v) => {
    if (v) {
      await nextTick();
      confirmBtn.value?.focus();
    }
  }
);

function onKey(e) {
  if (!uiState.confirm) return;
  if (e.key === "Escape") {
    e.preventDefault();
    cancel();
  } else if (e.key === "Enter" && !e.isComposing) {
    if (e.target instanceof HTMLButtonElement) return; // 交给按钮自身 click 语义
    e.preventDefault();
    confirm();
  }
}

onMounted(() => window.addEventListener("keydown", onKey));
onBeforeUnmount(() => window.removeEventListener("keydown", onKey));
</script>

<template>
  <Teleport to="body">
    <div v-if="uiState.confirm" class="overlay open dialog-overlay" @click.self="cancel">
      <div
        class="modal dialog"
        role="alertdialog"
        aria-modal="true"
        aria-labelledby="confirm-dialog-title"
        :aria-describedby="uiState.confirm.message ? 'confirm-dialog-message' : undefined"
      >
        <div class="modal-head">
          <h2 id="confirm-dialog-title">{{ uiState.confirm.title }}</h2>
          <button type="button" class="iconbtn" aria-label="关闭" @click="cancel"><X /></button>
        </div>
        <div v-if="uiState.confirm.message" class="modal-body dialog-body">
          <p id="confirm-dialog-message" class="dialog-message">{{ uiState.confirm.message }}</p>
        </div>
        <div class="modal-foot dialog-foot">
          <button type="button" class="btn btn-plain" @click="cancel">{{ uiState.confirm.cancelText }}</button>
          <button
            ref="confirmBtn"
            type="button"
            :class="['btn', uiState.confirm.danger ? 'danger' : 'primary']"
            @click="confirm"
          >
            {{ uiState.confirm.confirmText }}
          </button>
        </div>
      </div>
    </div>
  </Teleport>
</template>
