# Posting, Exceptions, and Vendor Communication

Policy owner: Finance Operations
Policy ID: FIN-03

## Approved invoices

After a human approves an invoice, the agent may post the approved invoice record to the simulated ERP exactly once. Repeating the same posting request must return the existing posting record instead of creating a duplicate.

## Invoices requiring investigation

For critical mismatches such as an amount above the authorized purchase order, an unknown purchase order, or mismatched supplier tax data, the reviewer should normally hold the invoice for investigation or return it to the vendor. Payment must not proceed until the exception is resolved and a human explicitly approves the corrected case.

## Exception notification and audit trail

The system records a notification for the reviewer and an audit event for every analysis, approval, rejection, notification, and ERP posting action. Notifications in this demonstration are simulated and stored in the local database; no real email is sent.
