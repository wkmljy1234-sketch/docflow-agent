from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class LineItem(BaseModel):
    description: str
    quantity: float | None = None
    unit_price: float | None = None
    amount: float | None = None


class InvoiceFields(BaseModel):
    supplier_name: str = ""
    invoice_number: str = ""
    invoice_date: str = ""
    currency: str = ""
    tax_id: str = ""
    po_number: str = ""
    net_amount: float | None = None
    tax_amount: float | None = None
    total_amount: float | None = None
    line_items: list[LineItem] = Field(default_factory=list)


class PolicyEvidence(BaseModel):
    policy_id: str
    title: str
    section: str
    content: str
    similarity: float


class PurchaseOrder(BaseModel):
    po_number: str
    supplier_name: str
    tax_id: str
    authorized_amount: float
    currency: str
    cost_center: str
    status: str


class CheckFinding(BaseModel):
    code: str
    severity: Literal["info", "warning", "critical"]
    passed: bool
    message: str


class RiskReview(BaseModel):
    risk_level: Literal["low", "medium", "high"] = Field(
        description="Overall financial-control risk after considering the checks and policy evidence"
    )
    summary: str = Field(description="Two-sentence plain-language summary for the human reviewer")
    policy_findings: list[str] = Field(description="Policy points that apply to this invoice")
    recommended_action: Literal["approve_for_payment", "hold_for_review", "return_to_vendor"]


class DecisionRequest(BaseModel):
    decision: Literal["approve", "reject"]
    reviewer: str = Field(min_length=2, max_length=80)
    comment: str = Field(default="", max_length=500)
