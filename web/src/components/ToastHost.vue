<script setup>
import { Info, CheckCircle2, AlertTriangle, XCircle, X } from "lucide-vue-next";
import { uiState, dismissToast } from "../ui";

const ICONS = {
  info: Info,
  success: CheckCircle2,
  warning: AlertTriangle,
  error: XCircle,
};
function iconFor(type) {
  return ICONS[type] || Info;
}
</script>

<template>
  <Teleport to="body">
    <div class="toast-host" aria-live="polite" aria-atomic="false">
      <TransitionGroup name="toast">
        <div
          v-for="t in uiState.toasts"
          :key="t.id"
          class="toast-item"
          :class="t.type"
          :role="t.type === 'error' ? 'alert' : 'status'"
        >
          <component :is="iconFor(t.type)" class="toast-icon" />
          <span class="toast-msg">{{ t.message }}</span>
          <button type="button" class="iconbtn toast-close" aria-label="关闭提示" @click="dismissToast(t.id)">
            <X />
          </button>
        </div>
      </TransitionGroup>
    </div>
  </Teleport>
</template>
