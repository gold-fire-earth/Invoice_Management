<script setup>
/**
 * 自绘下拉：原生 <select> 的 option 弹层是操作系统控件（深色面板/系统蓝高亮），
 * CSS 管不到、和纸墨体系完全打架——所以手绘。
 * 浮层 Teleport 到 body + fixed 定位，避免被弹窗 overflow 裁切。
 */
import { ref, computed, onMounted, onBeforeUnmount, nextTick } from "vue";
import { ChevronDown } from "lucide-vue-next";

const props = defineProps({
  modelValue: { default: "" },
  options: { type: Array, required: true },   // [{value, label}]
  placeholder: { type: String, default: "" },
  size: { type: String, default: "md" },      // md=34px / sm=29px / xs=报头公司切换
  ariaLabel: { type: String, default: "" },
});
const emit = defineEmits(["update:modelValue"]);

const open = ref(false);
const trigger = ref(null);
const pop = ref(null);
const popStyle = ref({});
const active = ref(-1);

const current = computed(() => props.options.find((o) => o.value === props.modelValue));

async function openList() {
  open.value = true;
  active.value = props.options.findIndex((o) => o.value === props.modelValue);
  await nextTick();
  const r = trigger.value.getBoundingClientRect();
  // 窄屏兜底：浮层不超出视口左右边缘；下方空间不够时向上展开
  const vw = window.innerWidth;
  const vh = window.innerHeight;
  const minW = Math.min(Math.max(r.width, 120), vw - 16);
  const left = Math.min(Math.max(8, r.left), vw - minW - 8);
  let top = r.bottom + 2;
  let maxH = Math.min(280, vh - top - 8);
  if (maxH < 120 && r.top > 160) {
    maxH = Math.min(280, r.top - 10);
    top = r.top - maxH - 2;
  }
  popStyle.value = {
    left: `${left}px`,
    top: `${top}px`,
    minWidth: `${minW}px`,
    maxWidth: `${vw - 16}px`,
    maxHeight: `${Math.max(120, maxH)}px`,
  };
}
function close() {
  open.value = false;
  trigger.value?.focus();
}
function toggle() {
  open.value ? close() : openList();
}
function pick(o) {
  emit("update:modelValue", o.value);
  close();
}
function onKey(e) {
  if (!open.value) {
    if (e.key === "Enter" || e.key === " " || e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      openList();
    }
    return;
  }
  if (e.key === "Escape") {
    e.preventDefault();
    e.stopPropagation();
    close();
  } else if (e.key === "ArrowDown") {
    e.preventDefault();
    active.value = Math.min(active.value + 1, props.options.length - 1);
  } else if (e.key === "ArrowUp") {
    e.preventDefault();
    active.value = Math.max(active.value - 1, 0);
  } else if (e.key === "Enter" && !e.isComposing) {
    e.preventDefault();
    if (active.value >= 0) pick(props.options[active.value]);
  }
}
function onDoc(e) {
  if (open.value && !trigger.value?.contains(e.target) && !pop.value?.contains(e.target)) {
    open.value = false;
  }
}
function onWin() { if (open.value) open.value = false; }

onMounted(() => {
  document.addEventListener("mousedown", onDoc);
  window.addEventListener("scroll", onWin, true);
  window.addEventListener("resize", onWin);
});
onBeforeUnmount(() => {
  document.removeEventListener("mousedown", onDoc);
  window.removeEventListener("scroll", onWin, true);
  window.removeEventListener("resize", onWin);
});
</script>

<template>
  <div class="appselect" :class="size">
    <button
      ref="trigger"
      type="button"
      class="as-trigger"
      :aria-label="ariaLabel"
      aria-haspopup="listbox"
      :aria-expanded="open"
      @click="toggle"
      @keydown="onKey"
    >
      <span :class="{ dim: !current }">{{ current ? current.label : placeholder }}</span>
      <ChevronDown class="as-caret" :class="{ flip: open }" />
    </button>
    <Teleport to="body">
      <div v-if="open" ref="pop" class="as-pop" role="listbox" :aria-label="ariaLabel" :style="popStyle" @keydown="onKey">
        <button
          v-for="(o, i) in options"
          :key="String(o.value)"
          type="button"
          role="option"
          :aria-selected="o.value === modelValue"
          class="as-opt"
          :class="{ cur: o.value === modelValue, act: i === active }"
          @click="pick(o)"
          @mousemove="active = i"
        >
          {{ o.label }}
        </button>
      </div>
    </Teleport>
  </div>
</template>
