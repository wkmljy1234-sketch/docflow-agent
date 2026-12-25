from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from .agent import InvoiceWorkflowAgent
from .cache import DashboardCache
from .config import Settings
from .db import Database, WorkflowStateError
from .mcp_client import BusinessToolClient


class WorkflowService:
    def __init__(self, settings: Settings, db: Database, cache: DashboardCache, mcp: BusinessToolClient) -> None:
        self.settings = settings
        self.db = db
        self.cache = cache
        self.mcp = mcp

    async def analyze(self, filename: str, document_text: str, raw_bytes: bytes | None = None) -> dict[str, Any]:
        agent = InvoiceWorkflowAgent(self.settings, self.db, self.mcp)
        detail = await agent.process(filename, document_text)
        if raw_bytes is not None:
            self.settings.upload_dir.mkdir(parents=True, exist_ok=True)
            suffix = Path(filename).suffix.lower() or ".txt"
            (self.settings.upload_dir / f"{detail['workflow']['id']}{suffix}").write_bytes(raw_bytes)
        await self.cache.invalidate("docflow:dashboard")
        return detail

    async def decide(
        self, workflow_id: str, decision: str, reviewer: str, comment: str
    ) -> dict[str, Any]:
        task = await asyncio.to_thread(self.db.decide_approval, workflow_id, decision, reviewer, comment)
        workflow = await asyncio.to_thread(self.db.get_workflow, workflow_id)
        if workflow is None:
            raise WorkflowStateError("workflow not found")
        invoice = (workflow.get("extracted_fields") or {}).get("invoice_number", workflow_id[:8])
        recipient = task["assignee"].lower().replace(" ", ".") + "@demo.local"
        if decision == "reject":
            await self.mcp.call_tool(
                "send_notification",
                {
                    "workflow_id": workflow_id,
                    "recipient": recipient,
                    "subject": f"Invoice {invoice} rejected",
                    "body": f"{reviewer} rejected invoice {invoice}. Comment: {comment or 'No comment provided.'}",
                },
            )
        else:
            payload, _ = await self.mcp.call_tool(
                "post_invoice_to_erp",
                {"workflow_id": workflow_id, "approval_task_id": task["id"]},
            )
            if not payload.get("ok"):
                error = str(payload.get("error", "ERP posting failed"))
                await asyncio.to_thread(self.db.mark_posting_failed, workflow_id, error)
                await self.cache.invalidate("docflow:dashboard")
                raise WorkflowStateError(error)
            posting = payload["posting"]
            await asyncio.to_thread(self.db.finish_posting, workflow_id, posting)
            await self.mcp.call_tool(
                "send_notification",
                {
                    "workflow_id": workflow_id,
                    "recipient": recipient,
                    "subject": f"Invoice {invoice} posted to simulated ERP",
                    "body": f"{reviewer} approved invoice {invoice}. Simulated ERP posting {posting['id']} was recorded once.",
                },
            )
        await self.cache.invalidate("docflow:dashboard")
        detail = await asyncio.to_thread(self.db.get_workflow_detail, workflow_id)
        if detail is None:
            raise WorkflowStateError("workflow not found")
        return detail
