<script setup>
/**
 * 通用附件预览器（T2.4）
 * - 图片：真实预览，点击切换放大 / 缩小
 * - PDF：内嵌 iframe，提供新窗口打开 / 下载兜底
 * - OFD 或其他不支持格式：诚实提示卡片 + 下载
 * - 加载失败：友好错误态 + 重试
 */
import { computed, ref, watch, onBeforeUnmount } from "vue";
import {
  AlertTriangle,
  Download,
  ExternalLink,
  FileText,
  Image as ImageIcon,
  RefreshCw,
  ZoomIn,
  ZoomOut,
} from "lucide-vue-next";

const props = defineProps({
  fileId: { type: [Number, String], required: true },
  filename: { type: String, default: "" },
  mimeType: { type: String, default: "" },
});

const IMAGE_EXTS = new Set(["png", "jpg", "jpeg", "webp", "heic"]);
const PDF_EXTS = new Set(["pdf"]);
const OFD_EXTS = new Set(["ofd"]);

const ext = computed(() => {
  const name = props.filename || "";
  const i = name.lastIndexOf(".");
  return i >= 0 ? name.slice(i + 1).toLowerCase() : "";
});
const mime = computed(() => (props.mimeType || "").toLowerCase());

const kind = computed(() => {
  const e = ext.value;
  if (e) {
    if (PDF_EXTS.has(e)) return "pdf";
    if (IMAGE_EXTS.has(e)) return "image";
    if (OFD_EXTS.has(e)) return "ofd";
    return "unsupported";
  }
  if (mime.value === "application/pdf") return "pdf";
  if (mime.value.startsWith("image/") && !mime.value.includes("svg")) return "image";
  if (mime.value.includes("ofd")) return "ofd";
  return "unsupported";
});
const kindLabel = computed(() => ({
  image: "图片",
  pdf: "PDF",
  ofd: "OFD",
  unsupported: "附件",
}[kind.value] || "附件"));

const validId = computed(() => props.fileId !== null && props.fileId !== undefined && String(props.fileId) !== "");
const previewUrl = computed(() => `/api/files/${encodeURIComponent(String(props.fileId))}/preview`);
const downloadUrl = computed(() => `/api/files/${encodeURIComponent(String(props.fileId))}/download`);

const status = ref("idle"); // idle | loading | ready | error
const objectUrl = ref("");
const errorMessage = ref("");
const errorCanDownload = ref(false);
const zoomed = ref(false);

let seq = 0;
let activeUrl = "";

function revokeObjectUrl() {
  if (activeUrl) {
    URL.revokeObjectURL(activeUrl);
    activeUrl = "";
  }
  objectUrl.value = "";
}

function errorForStatus(code) {
  if (code === 404) return "无权访问该附件，或附件不存在";
  if (code === 410) return "原件已从磁盘丢失（备份或迁移不完整）";
  if (code === 401) return "登录状态已失效，请重新登录后再试";
  return `加载原件失败（HTTP ${code}）`;
}

async function load() {
  const my = ++seq;
  revokeObjectUrl();
  zoomed.value = false;
  errorMessage.value = "";
  errorCanDownload.value = false;
  if (!validId.value) {
    status.value = "error";
    errorMessage.value = "缺少附件编号，无法加载原件";
    return;
  }
  // OFD / 不支持类型不请求预览，直接展示诚实提示卡片
  if (kind.value === "ofd" || kind.value === "unsupported") {
    status.value = "idle";
    return;
  }
  status.value = "loading";
  try {
    const res = await fetch(previewUrl.value, { credentials: "same-origin" });
    if (seq !== my) return;
    if (!res.ok) {
      status.value = "error";
      errorMessage.value = errorForStatus(res.status);
      return;
    }
    const blob = await res.blob();
    if (seq !== my) return;
    if (!blob.size) {
      status.value = "error";
      errorMessage.value = "原件内容为空，请重新上传";
      return;
    }
    const url = URL.createObjectURL(blob);
    activeUrl = url;
    objectUrl.value = url;
    status.value = "ready";
  } catch {
    if (seq !== my) return;
    status.value = "error";
    errorMessage.value = "无法连接服务，请检查网络或稍后重试";
  }
}

function onImageError() {
  if (status.value !== "ready") return;
  status.value = "error";
  errorCanDownload.value = true;
  errorMessage.value = "浏览器无法解码这张图片（格式可能不受支持），请下载原件查看";
}

watch(
  () => [props.fileId, props.filename, props.mimeType],
  () => load(),
  { immediate: true }
);

onBeforeUnmount(() => {
  seq += 1;
  revokeObjectUrl();
});
</script>

<template>
  <div class="file-previewer">
    <div class="fp-head">
      <span class="fp-name" :title="filename || '未命名附件'">
        <ImageIcon v-if="kind === 'image'" class="fp-kind-icon" />
        <FileText v-else class="fp-kind-icon" />
        <span class="fp-name-text">{{ filename || "未命名附件" }}</span>
      </span>
      <span class="fp-kind">{{ kindLabel }}</span>
    </div>

    <!-- OFD：诚实提示卡片 -->
    <div v-if="kind === 'ofd'" class="fp-card">
      <AlertTriangle class="fp-card-icon" />
      <div class="fp-card-main">
        <div class="fp-card-title">OFD 版式文件</div>
        <p class="fp-card-text">浏览器暂不支持直接渲染 OFD 格式，请下载后使用 OFD 阅读器打开核对票面。</p>
      </div>
      <a class="fp-btn" :href="downloadUrl" target="_blank" rel="noopener">
        <Download /> 下载原件
      </a>
    </div>

    <!-- 其它不支持类型 -->
    <div v-else-if="kind === 'unsupported'" class="fp-card">
      <FileText class="fp-card-icon" />
      <div class="fp-card-main">
        <div class="fp-card-title">暂不支持在线预览</div>
        <p class="fp-card-text">该文件类型无法在浏览器内直接预览，请下载原件查看。</p>
      </div>
      <a class="fp-btn" :href="downloadUrl" target="_blank" rel="noopener">
        <Download /> 下载原件
      </a>
    </div>

    <!-- 加载中 -->
    <div v-else-if="status === 'loading' || status === 'idle'" class="fp-loading" role="status">
      <span class="fp-spinner" aria-hidden="true"></span>
      正在加载原件…
    </div>

    <!-- 错误态 -->
    <div v-else-if="status === 'error'" class="fp-card fp-error" role="alert">
      <AlertTriangle class="fp-card-icon" />
      <div class="fp-card-main">
        <div class="fp-card-title">原件加载失败</div>
        <p class="fp-card-text">{{ errorMessage }}</p>
      </div>
      <div class="fp-error-actions">
        <button type="button" class="fp-btn" @click="load">
          <RefreshCw /> 重试
        </button>
        <a v-if="errorCanDownload" class="fp-btn" :href="downloadUrl" target="_blank" rel="noopener">
          <Download /> 下载原件
        </a>
      </div>
    </div>

    <!-- 图片预览：点击缩放 -->
    <template v-else-if="status === 'ready' && kind === 'image'">
      <div class="fp-image-wrap" :class="{ zoomed }">
        <button
          type="button"
          class="fp-image-btn"
          :aria-label="zoomed ? '缩小图片' : '放大图片'"
          @click="zoomed = !zoomed"
        >
          <img
            :src="objectUrl"
            :alt="filename || '附件预览'"
            class="fp-image"
            :class="{ zoomed }"
            @error="onImageError"
          >
        </button>
      </div>
      <div class="fp-foot">
        <span class="fp-hint">
          <ZoomOut v-if="zoomed" /><ZoomIn v-else />
          {{ zoomed ? "点击图片缩小" : "点击图片放大" }}
        </span>
        <a class="fp-link" :href="downloadUrl" target="_blank" rel="noopener">
          <Download /> 下载原件
        </a>
      </div>
    </template>

    <!-- PDF 预览：内嵌 iframe + 新窗口/下载兜底 -->
    <template v-else-if="status === 'ready' && kind === 'pdf'">
      <div class="fp-pdf">
        <div class="fp-pdf-bar">
          <a class="fp-link" :href="objectUrl" target="_blank" rel="noopener">
            <ExternalLink /> 新窗口打开
          </a>
          <a class="fp-link" :href="downloadUrl" target="_blank" rel="noopener">
            <Download /> 下载原件
          </a>
        </div>
        <iframe
          :src="objectUrl"
          :title="filename ? `PDF 预览：${filename}` : 'PDF 预览'"
          class="fp-frame"
        ></iframe>
      </div>
    </template>
  </div>
</template>

<style scoped>
.file-previewer {
  display: flex;
  flex-direction: column;
  min-width: 0;
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--radius);
  overflow: hidden;
  color: var(--ink);
  font-size: 13px;
}

.fp-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 9px 12px;
  border-bottom: 1px solid var(--line);
  background: var(--surface-alt);
}
.fp-name {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
  color: var(--ink);
}
.fp-kind-icon {
  width: 14px;
  height: 14px;
  flex: none;
  color: var(--ink-2);
}
.fp-name-text {
  font-family: var(--mono);
  font-size: 12px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.fp-kind {
  flex: none;
  font-family: var(--serif);
  font-size: 11.5px;
  letter-spacing: 0.08em;
  color: var(--ink-2);
  padding: 1px 6px;
  border: 1px solid var(--line);
  border-radius: var(--radius-sm);
}

.fp-card {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
  padding: 26px 18px;
  text-align: center;
  background: var(--paper);
}
.fp-card-icon {
  width: 28px;
  height: 28px;
  color: var(--ink-2);
}
.fp-error .fp-card-icon { color: var(--seal); }
.fp-card-main { max-width: 340px; }
.fp-card-title {
  font-family: var(--serif);
  font-size: 14.5px;
  font-weight: 700;
  letter-spacing: 0.06em;
  color: var(--ink);
}
.fp-card-text {
  margin-top: 5px;
  font-size: 12.5px;
  line-height: 1.7;
  color: var(--ink-2);
}
.fp-error-actions {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  flex-wrap: wrap;
}

.fp-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 30px;
  padding: 0 11px;
  border: 1px solid var(--ink);
  border-radius: var(--radius);
  background: var(--surface);
  color: var(--ink);
  font-size: 13px;
  white-space: nowrap;
  transition: background-color var(--dur-fast) var(--ease-out);
}
.fp-btn:hover { background: var(--hover); }
.fp-btn svg { width: 14px; height: 14px; }

.fp-loading {
  min-height: 190px;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 9px;
  padding: 24px;
  background: var(--paper);
  color: var(--ink-2);
  font-family: var(--serif);
  font-size: 12.5px;
  letter-spacing: 0.06em;
}
.fp-spinner {
  width: 15px;
  height: 15px;
  border: 2px solid var(--line);
  border-top-color: var(--ink);
  border-radius: 50%;
  animation: fp-spin 0.7s linear infinite;
}
@keyframes fp-spin {
  to { transform: rotate(360deg); }
}

.fp-image-wrap {
  background: var(--paper);
  padding: 10px;
  overflow: hidden;
}
.fp-image-wrap.zoomed {
  overflow: auto;
  max-height: 520px;
}
.fp-image-btn {
  display: block;
  width: 100%;
  padding: 0;
  text-align: center;
  cursor: zoom-in;
}
.fp-image-wrap.zoomed .fp-image-btn {
  width: auto;
  text-align: left;
  cursor: zoom-out;
}
.fp-image {
  display: block;
  max-width: 100%;
  max-height: 430px;
  margin: 0 auto;
  object-fit: contain;
  background: var(--surface);
}
.fp-image.zoomed {
  max-width: none;
  max-height: none;
  width: auto;
  height: auto;
  margin: 0;
}

.fp-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 8px 12px;
  border-top: 1px solid var(--line);
  flex-wrap: wrap;
}
.fp-hint {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 12px;
  color: var(--ink-2);
}
.fp-hint svg { width: 13px; height: 13px; }

.fp-pdf { background: var(--paper); }
.fp-pdf-bar {
  display: flex;
  align-items: center;
  gap: 14px;
  padding: 7px 12px;
  border-bottom: 1px solid var(--line);
  background: var(--surface);
  flex-wrap: wrap;
}
.fp-link {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 12.5px;
  color: var(--ink-2);
  text-decoration: none;
  border-bottom: 1px solid var(--line);
  padding: 1px 0;
}
.fp-link:hover { color: var(--ink); border-bottom-color: var(--ink); }
.fp-link svg { width: 13px; height: 13px; }
.fp-frame {
  display: block;
  width: 100%;
  height: 420px;
  max-height: 60vh;
  border: none;
  background: var(--surface);
}

@media (max-width: 720px) {
  .fp-image { max-height: 320px; }
  .fp-frame { height: 360px; }
}
</style>
