from __future__ import annotations

import re
from datetime import datetime

from .schemas import CheckFinding, InvoiceFields, PurchaseOrder


SEVERITY_RANK = {"info": 0, "low": 0, "warning": 1, "medium": 1, "critical": 2, "high": 2}


def _normalize_name(value: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", value.lower()))


def _finding(code: str, passed: bool, message: str, *, severity: str = "info") -> CheckFinding:
    return CheckFinding(
        code=code,
        severity="info" if passed else severity,
        passed=passed,
        message=message,
    )


def validate_invoice(fields: InvoiceFields, purchase_order: PurchaseOrder | None) -> list[CheckFinding]:
    checks: list[CheckFinding] = []
    required_text = {
        "supplier name": fields.supplier_name,
        "invoice number": fields.invoice_number,
        "invoice date": fields.invoice_date,
        "currency": fields.currency,
        "supplier tax identifier": fields.tax_id,
    }
    missing = [name for name, value in required_text.items() if not value.strip()]
    for name, value in (("net amount", fields.net_amount), ("tax amount", fields.tax_amount), ("total amount", fields.total_amount)):
        if value is None:
            missing.append(name)
    checks.append(_finding("required_fields", not missing, "All required invoice fields are present." if not missing else "Missing required fields: " + ", ".join(missing) + ".", severity="critical"))

    date_valid = False
    if fields.invoice_date.strip():
        try:
            datetime.strptime(fields.invoice_date.strip(), "%Y-%m-%d")
            date_valid = True
        except ValueError:
            date_valid = False
    checks.append(_finding("valid_invoice_date", date_valid, "Invoice date uses a valid YYYY-MM-DD value." if date_valid else "Invoice date is missing or not a valid YYYY-MM-DD date.", severity="warning"))

    if fields.net_amount is not None and fields.tax_amount is not None and fields.total_amount is not None:
        arithmetic_ok = abs(fields.net_amount + fields.tax_amount - fields.total_amount) <= 0.011
        message = "Net amount plus tax equals the invoice total within 0.01 tolerance." if arithmetic_ok else f"Arithmetic mismatch: net {fields.net_amount:.2f} + tax {fields.tax_amount:.2f} does not equal total {fields.total_amount:.2f}."
        checks.append(_finding("invoice_arithmetic", arithmetic_ok, message, severity="critical"))

    total = fields.total_amount if fields.total_amount is not None else 0.0
    po_number = fields.po_number.strip()
    po_required = total > 1000.0
    if po_required:
        checks.append(_finding("purchase_order_required", bool(po_number), "A purchase order number is present for an invoice above 1,000." if po_number else "Invoices above 1,000 require a purchase order number, but none was found.", severity="critical"))
    if po_number:
        checks.append(_finding("purchase_order_exists", purchase_order is not None, f"Purchase order {po_number} was found in the ERP." if purchase_order else f"Purchase order {po_number} was not found in the ERP.", severity="critical"))

    if purchase_order is not None:
        supplier_ok = _normalize_name(fields.supplier_name) == _normalize_name(purchase_order.supplier_name)
        checks.append(_finding("supplier_match", supplier_ok, "Supplier name matches the purchase order." if supplier_ok else f"Supplier mismatch: invoice says {fields.supplier_name!r}; purchase order says {purchase_order.supplier_name!r}.", severity="critical"))
        tax_ok = fields.tax_id.strip().lower() == purchase_order.tax_id.strip().lower()
        checks.append(_finding("tax_id_match", tax_ok, "Supplier tax identifier matches the purchase order." if tax_ok else f"Tax identifier mismatch: invoice has {fields.tax_id}; purchase order has {purchase_order.tax_id}.", severity="critical"))
        currency_ok = fields.currency.strip().upper() == purchase_order.currency.strip().upper()
        checks.append(_finding("currency_match", currency_ok, "Invoice currency matches the purchase order." if currency_ok else f"Currency mismatch: invoice uses {fields.currency}; purchase order uses {purchase_order.currency}.", severity="critical"))
        if fields.total_amount is not None:
            amount_ok = fields.total_amount <= purchase_order.authorized_amount + 0.011
            if amount_ok:
                remaining = purchase_order.authorized_amount - fields.total_amount
                message = f"Invoice total is within the authorized amount; remaining authorized balance is {remaining:.2f} {purchase_order.currency}."
            else:
                excess = fields.total_amount - purchase_order.authorized_amount
                message = f"Invoice exceeds the authorized purchase order amount by {excess:.2f} {purchase_order.currency}."
            checks.append(_finding("authorized_amount", amount_ok, message, severity="critical"))
    return checks


def risk_floor(checks: list[CheckFinding]) -> str:
    if any(not check.passed and check.severity == "critical" for check in checks):
        return "high"
    if any(not check.passed and check.severity == "warning" for check in checks):
        return "medium"
    return "low"


def effective_risk(llm_risk: str, checks: list[CheckFinding]) -> str:
    floor = risk_floor(checks)
    return llm_risk if SEVERITY_RANK[llm_risk] >= SEVERITY_RANK[floor] else floor


def assign_approver(risk_level: str, total_amount: float | None) -> str:
    amount = total_amount or 0.0
    if amount > 25000.0:
        return "CFO"
    if risk_level in {"medium", "high"} or amount > 5000.0:
        return "Finance Manager"
    return "Department Head"
