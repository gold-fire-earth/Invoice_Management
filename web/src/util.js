const CN_DIGITS = "〇一二三四五六七八九";
const CN_MONTHS = ["", "一", "二", "三", "四", "五", "六", "七", "八", "九", "十", "十一", "十二"];

/** "2026-11" → "二〇二六年十一月" */
export function cnMonth(ym) {
  const [y, m] = ym.split("-");
  const yy = [...y].map((c) => CN_DIGITS[+c]).join("");
  return `${yy}年${CN_MONTHS[+m]}月`;
}

export function fmtMoney(n) {
  return (n ?? 0).toLocaleString("zh-CN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

export function todayCN() {
  const d = new Date();
  const w = "日一二三四五六"[d.getDay()];
  return `${d.getFullYear()}年${d.getMonth() + 1}月${d.getDate()}日 · 星期${w}`;
}

export function nowMonth() {
  return new Date().toISOString().slice(0, 7);
}

/** 发票类型 → 方标单字 */
export function typeChar(type) {
  return { "普票": "普", "专票": "专", "铁路电子客票": "铁", "航空行程单": "航" }[type] || "他";
}
