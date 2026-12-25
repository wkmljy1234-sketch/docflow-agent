from docflow_agent.schemas import InvoiceFields, PurchaseOrder
from docflow_agent.validation import assign_approver, effective_risk, risk_floor, validate_invoice


PO = PurchaseOrder(
    po_number="PO-1042",
    supplier_name="Northwind Office Supplies",
    tax_id="US-TAX-8842",
    authorized_amount=4520.0,
    currency="USD",
    cost_center="WORKPLACE",
    status="open",
)


def clean_invoice(**overrides):
    values = dict(
        supplier_name="Northwind Office Supplies",
        invoice_number="INV-1",
        invoice_date="2026-12-10",
        currency="USD",
        tax_id="US-TAX-8842",
        po_number="PO-1042",
        net_amount=4000.0,
        tax_amount=520.0,
        total_amount=4520.0,
    )
    values.update(overrides)
    return InvoiceFields(**values)


def failed_codes(checks):
    return {check.code for check in checks if not check.passed}


def test_clean_invoice_passes_all_checks_and_stays_low_risk():
    checks = validate_invoice(clean_invoice(), PO)
    assert failed_codes(checks) == set()
    assert len(checks) == 9
    assert risk_floor(checks) == "low"
    assert effective_risk("high", checks) == "high"  # The model may escalate but cannot lower the rule floor.
    assert assign_approver("low", 4520.0) == "Department Head"


def test_amount_above_purchase_order_is_critical():
    checks = validate_invoice(clean_invoice(total_amount=5520.0, net_amount=5000.0), PO)
    assert failed_codes(checks) == {"authorized_amount"}
    assert risk_floor(checks) == "high"
    assert assign_approver("high", 5520.0) == "Finance Manager"


def test_missing_po_and_tax_identifier_mismatch_are_detected():
    missing_po = validate_invoice(clean_invoice(po_number="", total_amount=3390.0, net_amount=3000.0, tax_amount=390.0), None)
    assert "purchase_order_required" in failed_codes(missing_po)
    mismatch = validate_invoice(clean_invoice(tax_id="US-TAX-9999"), PO)
    assert failed_codes(mismatch) == {"tax_id_match"}
    assert risk_floor(mismatch) == "high"


def test_arithmetic_mismatch_and_approval_thresholds():
    checks = validate_invoice(clean_invoice(tax_amount=400.0), PO)
    assert "invoice_arithmetic" in failed_codes(checks)
    assert assign_approver("low", 5000.0) == "Department Head"
    assert assign_approver("low", 5001.0) == "Finance Manager"
    assert assign_approver("low", 25001.0) == "CFO"
