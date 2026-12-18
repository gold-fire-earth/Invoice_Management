<script setup>
import { ref, watch, nextTick, onMounted, onBeforeUnmount } from "vue";
import { X, Eye, EyeOff } from "lucide-vue-next";
import { uiState, resolvePassword } from "../ui";

const password = ref("");
const visible = ref(false);
const error = ref("");
const input = ref(null);

function cancel() {
  resolvePassword(null);
}
function submit() {
  const d = uiState.password;
  if (!d) return;
  if (!d.allowEmpty && !password.value) {
    error.value = "请输入密码";
    return;
  }
  if (d.minLength && password.value.length < d.minLength) {
    error.value = `密码至少 ${d.minLength} 位`;
    return;
  }
  resolvePassword(password.value);
}

watch(
  () => uiState.password,
  async (v) => {
    password.value = "";
    visible.value = false;
    error.value = "";
    if (v) {
      await nextTick();
      input.value?.focus();
    }
  }
);

function onKey(e) {
  if (!uiState.password) return;
  if (e.key === "Escape") {
    e.preventDefault();
    cancel();
  } else if (e.key === "Enter" && !e.isComposing) {
    if (e.target instanceof HTMLButtonElement) return; // 按钮自身处理
    e.preventDefault();
    submit();
  }
}

onMounted(() => window.addEventListener("keydown", onKey));
onBeforeUnmount(() => window.removeEventListener("keydown", onKey));
</script>

<template>
  <Teleport to="body">
    <div v-if="uiState.password" class="overlay open dialog-overlay" @click.self="cancel">
      <div
        class="modal dialog"
        role="dialog"
        aria-modal="true"
        aria-labelledby="password-dialog-title"
      >
        <div class="modal-head">
          <h2 id="password-dialog-title">{{ uiState.password.title }}</h2>
          <button type="button" class="iconbtn" aria-label="关闭" @click="cancel"><X /></button>
        </div>
        <div class="modal-body dialog-body">
          <p v-if="uiState.password.message" class="dialog-message">{{ uiState.password.message }}</p>
          <div class="password-field">
            <label for="password-dialog-input">{{ uiState.password.label }}</label>
            <div class="pwd-wrap">
              <input
                id="password-dialog-input"
                ref="input"
                v-model="password"
                :type="visible ? 'text' : 'password'"
                :placeholder="uiState.password.placeholder"
                autocomplete="off"
                @input="error = ''"
              >
              <button
                type="button"
                class="iconbtn pwd-toggle"
                :aria-label="visible ? '隐藏密码' : '显示密码'"
                :title="visible ? '隐藏密码' : '显示密码'"
                :aria-pressed="visible"
                @click="visible = !visible"
              >
                <EyeOff v-if="visible" />
                <Eye v-else />
              </button>
            </div>
            <p v-if="error" class="dialog-error">{{ error }}</p>
          </div>
        </div>
        <div class="modal-foot dialog-foot">
          <button type="button" class="btn btn-plain" @click="cancel">{{ uiState.password.cancelText }}</button>
          <button
            type="button"
            :class="['btn', uiState.password.danger ? 'danger' : 'primary']"
            @click="submit"
          >
            {{ uiState.password.confirmText }}
          </button>
        </div>
      </div>
    </div>
  </Teleport>
</template>
