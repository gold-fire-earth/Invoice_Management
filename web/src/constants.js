/** 全局业务枚举与筛选选项（唯一事实源，避免各页面重复定义） */

export const INVOICE_TYPES = ["普票", "专票", "铁路电子客票", "航空行程单", "其他"];

export const REIMBURSE_STATUSES = ["未报销", "报销中", "已报销"];

export const TYPE_CHAR_MAP = {
  普票: "普",
  专票: "专",
  铁路电子客票: "铁",
  航空行程单: "航",
  其他: "他",
};

export const STATUS_CLASS_MAP = {
  未报销: "todo",
  报销中: "doing",
  已报销: "done",
};

export const INVOICE_TYPE_OPTIONS = INVOICE_TYPES.map((t) => ({ value: t, label: t }));
export const REIMBURSE_STATUS_OPTIONS = REIMBURSE_STATUSES.map((s) => ({ value: s, label: s }));

export const FILTER_TYPE_OPTIONS = [
  { value: "", label: "类型 · 全部" },
  ...INVOICE_TYPE_OPTIONS,
];

export const FILTER_STATUS_OPTIONS = [
  { value: "", label: "状态 · 全部" },
  ...REIMBURSE_STATUS_OPTIONS,
];

export const FILTER_SUBSTITUTE_OPTIONS = [
  { value: "", label: "替代票 · 全部" },
  { value: "true", label: "仅替代票" },
  { value: "false", label: "仅正式票" },
];

export const BATCH_STATUS_OPTIONS = [
  { value: "", label: "改状态…" },
  ...REIMBURSE_STATUS_OPTIONS,
];
