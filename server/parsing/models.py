"""解析结果模型。所有字段可空——解析失败只是退化成手动录入，绝不阻塞。"""
from pydantic import BaseModel, Field


def cross_check(r: "ParsedInvoice") -> list[str]:
    """字段间勾稽校验：机器带出的字段自相矛盾时，人最容易看走眼。"""
    warns = []
    if r.invoice_number and (not r.invoice_number.isdigit()
                             or len(r.invoice_number) not in (8, 10, 12, 20)):
        warns.append("发票号码位数异常（数电票常见为 20 位）")
    if (r.total_amount is not None and r.amount_excl_tax is not None
            and r.tax_amount is not None
            and abs(r.amount_excl_tax + r.tax_amount - r.total_amount) > 0.02):
        warns.append("金额勾稽不平：不含税 + 税额 ≠ 价税合计")
    return warns


class ParsedInvoice(BaseModel):
    ok: bool = False               # 是否带出任何核心字段
    source: str | None = None      # qr / text / railway / none
    invoice_number: str | None = None
    invoice_code: str | None = None
    type: str | None = None        # 普票/专票/铁路电子客票…
    seller_name: str | None = None
    buyer_name: str | None = None
    amount_excl_tax: float | None = None
    tax_amount: float | None = None
    total_amount: float | None = None
    issue_date: str | None = None  # YYYY-MM-DD
    notes: str | None = None       # 铁路票自动行程备注，如「金山北—杭州东 D381」
    needs_review: bool = True      # 机器结果一律待人工核对
    warnings: list[str] = Field(default_factory=list)  # 勾稽/口径矛盾提醒

    def finalize(self) -> "ParsedInvoice":
        self.ok = bool(self.invoice_number or self.total_amount or self.issue_date)
        self.needs_review = True
        for w in cross_check(self):
            if w not in self.warnings:
                self.warnings.append(w)
        return self
