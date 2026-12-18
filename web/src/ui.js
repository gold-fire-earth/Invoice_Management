import { reactive } from "vue";

/** 响应式全局 UI 状态：由 App.vue 挂载的 ToastHost / ConfirmDialog / PasswordDialog 消费 */
export const uiState = reactive({
  toasts: [],
  confirm: null,
  password: null,
});

let toastSeq = 0;
const toastTimers = new Map();

export function dismissToast(id) {
  const timer = toastTimers.get(id);
  if (timer) {
    clearTimeout(timer);
    toastTimers.delete(id);
  }
  const i = uiState.toasts.findIndex((t) => t.id === id);
  if (i !== -1) uiState.toasts.splice(i, 1);
}

/**
 * 轻量提示。toast("已保存") / toast("同号提醒", { type: "warning", duration: 4000 })
 * type: info | success | warning | error
 */
export function toast(message, options = {}) {
  const opts = typeof options === "string" ? { type: options } : (options || {});
  const type = ["info", "success", "warning", "error"].includes(opts.type) ? opts.type : "info";
  const duration = opts.duration === undefined ? 3500 : Number(opts.duration);
  const id = ++toastSeq;
  uiState.toasts.push({
    id,
    type,
    message: String(message ?? ""),
    duration,
  });
  if (Number.isFinite(duration) && duration > 0) {
    toastTimers.set(id, setTimeout(() => dismissToast(id), duration));
  }
  return id;
}

function settleConfirm(value) {
  const cur = uiState.confirm;
  if (!cur) return;
  uiState.confirm = null;
  cur.resolve(!!value);
}

export function resolveConfirm(value) {
  settleConfirm(value);
}

/**
 * 纸墨风确认框（替代原生 confirm）。返回 Promise<boolean>。
 * confirmDialog("删除？") / confirmDialog({ title, message, confirmText, cancelText, danger })
 */
export function confirmDialog(options = {}) {
  const opts = typeof options === "string" ? { message: options } : (options || {});
  if (uiState.confirm) settleConfirm(false);
  return new Promise((resolve) => {
    uiState.confirm = {
      title: opts.title || "请确认",
      message: String(opts.message ?? ""),
      confirmText: opts.confirmText || opts.okText || "确认",
      cancelText: opts.cancelText || "取消",
      danger: !!opts.danger,
      resolve,
    };
  });
}

function settlePassword(value) {
  const cur = uiState.password;
  if (!cur) return;
  uiState.password = null;
  cur.resolve(value === null || value === undefined ? null : String(value));
}

export function resolvePassword(value) {
  settlePassword(value);
}

/**
 * 密文密码框（替代原生 prompt）。返回 Promise<string|null>，取消为 null。
 * passwordDialog({ title, message, label, placeholder, minLength, allowEmpty, confirmText, cancelText, danger })
 */
export function passwordDialog(options = {}) {
  const opts = typeof options === "string" ? { message: options } : (options || {});
  if (uiState.password) settlePassword(null);
  return new Promise((resolve) => {
    uiState.password = {
      title: opts.title || "输入密码",
      message: String(opts.message ?? ""),
      label: opts.label || "密码",
      placeholder: opts.placeholder || "请输入密码",
      confirmText: opts.confirmText || "确定",
      cancelText: opts.cancelText || "取消",
      minLength: Number(opts.minLength) || 0,
      allowEmpty: opts.allowEmpty !== false,
      autocomplete: opts.autocomplete || "off",
      danger: !!opts.danger,
      resolve,
    };
  });
}
