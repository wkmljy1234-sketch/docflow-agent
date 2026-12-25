# Invoice Verification and Purchase Order Matching Policy

Policy owner: Accounts Payable
Policy ID: PROC-01

## Required invoice details

Every supplier invoice must show a supplier name, unique invoice number, invoice date, currency, supplier tax identifier, net amount, tax amount, total amount, and itemized charges. Missing required fields must be returned to the vendor or investigated before payment.

## Purchase order requirement

An approved purchase order is mandatory for every invoice with a total greater than 1,000 in the invoice currency. If the purchase order number is absent, or the number cannot be found in the ERP, the invoice is a critical exception and must be held for investigation.

## Three-way match and amount checks

Accounts Payable must compare the invoice with the approved purchase order before payment. The supplier legal name, supplier tax identifier, and currency must match the purchase order. The invoice total must not exceed the authorized purchase order amount. Net amount plus tax amount must equal the invoice total within a rounding tolerance of 0.01. Any mismatch in supplier, tax identifier, currency, arithmetic, or an amount above the authorized amount is a critical discrepancy and requires escalation.

## Partial invoices

An invoice below the authorized purchase order amount may be a valid partial delivery. It still requires arithmetic, supplier, tax identifier, and currency checks. The human reviewer confirms that the goods or services were received before approving payment.
