from __future__ import annotations

from typing import Any

from mcp.server import MCPServer

from .config import Settings, get_settings
from .db import Database, WorkflowStateError
from .policy import LocalPolicyEmbedder


def build_server(settings: Settings | None = None) -> MCPServer:
    settings = settings or get_settings()
    db = Database(settings.database_url)
    mcp = MCPServer(
        name="docflow-business-tools",
        instructions=("Tools for policy retrieval, ERP read-only lookups, approval tasks, simulated notifications, and approval-gated ERP posting."),
        version="0.1.0",
        log_level="WARNING",
    )
    embedder_holder: dict[str, LocalPolicyEmbedder] = {}

    def embedder() -> LocalPolicyEmbedder:
        if "value" not in embedder_holder:
            embedder_holder["value"] = LocalPolicyEmbedder(settings)
        return embedder_holder["value"]

    @mcp.tool(description="Search company procurement, verification, and approval policies with pgvector semantic retrieval.")
    def search_policies(query: str, top_k: int = 4) -> dict[str, Any]:
        try:
            rows = db.search_policies(embedder().query(query), max(1, min(top_k, 8)))
            return {"query": query, "evidence": rows}
        except Exception as error:
            return {"query": query, "evidence": [], "error": str(error)}

    @mcp.tool(description="Read an authorized purchase order from the simulated ERP by exact PO number.")
    def lookup_purchase_order(po_number: str) -> dict[str, Any]:
        try:
            order = db.lookup_purchase_order(po_number)
            return {"found": order is not None, "purchase_order": order}
        except Exception as error:
            return {"found": False, "purchase_order": None, "error": str(error)}

    @mcp.tool(description="Create or refresh the single human approval task associated with an analyzed invoice workflow.")
    def create_approval_task(
        workflow_id: str, invoice_number: str, risk_level: str, assignee: str, summary: str
    ) -> dict[str, Any]:
        try:
            task = db.create_approval_task(workflow_id, invoice_number, risk_level, assignee, summary)
            return {"ok": True, "task": task}
        except Exception as error:
            return {"ok": False, "error": str(error)}

    @mcp.tool(description="Record a simulated notification. This demo never sends real email.")
    def send_notification(workflow_id: str, recipient: str, subject: str, body: str) -> dict[str, Any]:
        try:
            notification = db.send_notification(workflow_id, recipient, subject, body)
            return {"ok": True, "notification": notification}
        except Exception as error:
            return {"ok": False, "error": str(error)}

    @mcp.tool(description="Post an approved invoice to the simulated ERP. The server checks the recorded human approval; the agent cannot bypass this gate.")
    def post_invoice_to_erp(workflow_id: str, approval_task_id: str) -> dict[str, Any]:
        try:
            posting = db.post_approved_invoice(workflow_id, approval_task_id)
            return {"ok": True, "posting": posting}
        except WorkflowStateError as error:
            return {"ok": False, "error": str(error), "code": "approval_gate"}
        except Exception as error:
            return {"ok": False, "error": str(error)}

    return mcp


def main() -> None:
    build_server().run(transport="stdio")


if __name__ == "__main__":
    main()
