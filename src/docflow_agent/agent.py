from __future__ import annotations

import json
import time
from typing import Any, TypedDict
from uuid import uuid4

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.graph import END, START, StateGraph

from .config import Settings
from .db import Database
from .llm import StructuredLLM
from .mcp_client import BusinessToolClient
from .schemas import CheckFinding, InvoiceFields, PolicyEvidence, PurchaseOrder, RiskReview
from .validation import assign_approver, effective_risk, validate_invoice


class WorkflowState(TypedDict, total=False):
    workflow_id: str
    filename: str
    document_text: str
    extracted_fields: dict[str, Any]
    purchase_order: dict[str, Any] | None
    policy_evidence: list[dict[str, Any]]
    checks: list[dict[str, Any]]
    risk_assessment: dict[str, Any]
    risk_level: str
    recommended_action: str
    approval_task_id: str
    status: str


EXTRACT_SYSTEM = """You extract accounts-payable data from supplier invoices.
Copy values exactly from the document. Do not invent missing data: use an empty string for a missing
text field and null for a missing numeric field. Keep the supplier name and tax identifier as written;
do not silently correct a mismatch. Convert dates to YYYY-MM-DD, currency to an uppercase code, and
monetary values to plain decimal numbers without separators. You must call InvoiceFields."""

RISK_SYSTEM = """You are an accounts-payable risk reviewer. Use the programmatic checks as authoritative
facts and the retrieved policy sections as the rulebook. Explain which policy points apply. If all checks
pass and the amount is within the authorized purchase order, suggest low risk and approve_for_payment
(this means prepare for human approval, never approve autonomously). Any failed critical check means
high risk. For critical mismatches prefer hold_for_review or return_to_vendor, never approve_for_payment.
Every payment still needs an explicit human decision. You must call RiskReview."""


class InvoiceWorkflowAgent:
    def __init__(self, settings: Settings, db: Database, mcp: BusinessToolClient) -> None:
        self.settings = settings
        self.db = db
        self.mcp = mcp
        self.usage: dict[str, Any] = {
            "llm_calls": 0,
            "tool_calls": 0,
            "input_tokens": 0,
            "output_tokens": 0,
            "reasoning_tokens": 0,
            "llm_latency_ms": 0.0,
            "tool_latency_ms": 0.0,
        }
        self.trace: list[dict[str, Any]] = []
        self.llm = StructuredLLM(settings, self.usage)
        self.graph = self._compile()

    def _compile(self):
        graph = StateGraph(WorkflowState)
        graph.add_node("extract_invoice", self._extract_invoice)
        graph.add_node("gather_context", self._gather_context)
        graph.add_node("validate", self._validate)
        graph.add_node("assess_risk", self._assess_risk)
        graph.add_node("open_approval", self._open_approval)
        graph.add_edge(START, "extract_invoice")
        graph.add_edge("extract_invoice", "gather_context")
        graph.add_edge("gather_context", "validate")
        graph.add_edge("validate", "assess_risk")
        graph.add_edge("assess_risk", "open_approval")
        graph.add_edge("open_approval", END)
        return graph.compile()

    async def _tool(self, name: str, arguments: dict[str, Any], node: str) -> dict[str, Any]:
        payload, elapsed_ms = await self.mcp.call_tool(name, arguments)
        self.usage["tool_calls"] += 1
        self.usage["tool_latency_ms"] += elapsed_ms
        self.trace.append({"node": node, "type": "tool", "tool": name, "latency_ms": round(elapsed_ms, 2)})
        return payload

    async def _extract_invoice(self, state: WorkflowState) -> dict[str, Any]:
        started = time.perf_counter()
        fields, _ = await self.llm.invoke_structured(
            [SystemMessage(content=EXTRACT_SYSTEM), HumanMessage(content=state["document_text"])],
            InvoiceFields,
        )
        self.trace.append({"node": "extract_invoice", "type": "graph_node", "latency_ms": round((time.perf_counter() - started) * 1000, 2)})
        return {"extracted_fields": fields.model_dump()}

    async def _gather_context(self, state: WorkflowState) -> dict[str, Any]:
        started = time.perf_counter()
        fields = InvoiceFields.model_validate(state["extracted_fields"])
        query = "invoice verification supplier tax identifier purchase order authorized amount approval authority exception handling"
        payload = await self._tool("search_policies", {"query": query, "top_k": 4}, "gather_context")
        evidence = [PolicyEvidence.model_validate(row).model_dump() for row in payload.get("evidence", [])]
        purchase_order: dict[str, Any] | None = None
        if fields.po_number.strip():
            po_payload = await self._tool("lookup_purchase_order", {"po_number": fields.po_number}, "gather_context")
            if po_payload.get("found"):
                purchase_order = PurchaseOrder.model_validate(po_payload["purchase_order"]).model_dump()
        self.trace.append({"node": "gather_context", "type": "graph_node", "latency_ms": round((time.perf_counter() - started) * 1000, 2)})
        return {"policy_evidence": evidence, "purchase_order": purchase_order}

    async def _validate(self, state: WorkflowState) -> dict[str, Any]:
        started = time.perf_counter()
        fields = InvoiceFields.model_validate(state["extracted_fields"])
        po = PurchaseOrder.model_validate(state["purchase_order"]) if state.get("purchase_order") else None
        checks = validate_invoice(fields, po)
        self.trace.append({"node": "validate", "type": "graph_node", "latency_ms": round((time.perf_counter() - started) * 1000, 2)})
        return {"checks": [check.model_dump() for check in checks]}

    async def _assess_risk(self, state: WorkflowState) -> dict[str, Any]:
        started = time.perf_counter()
        prompt = {
            "invoice": state["extracted_fields"],
            "purchase_order": state.get("purchase_order"),
            "programmatic_checks": state["checks"],
            "policy_evidence": state["policy_evidence"],
        }
        review, _ = await self.llm.invoke_structured(
            [SystemMessage(content=RISK_SYSTEM), HumanMessage(content=json.dumps(prompt, ensure_ascii=False))],
            RiskReview,
        )
        checks = [CheckFinding.model_validate(row) for row in state["checks"]]
        final_risk = effective_risk(review.risk_level, checks)
        action = review.recommended_action
        if final_risk == "high" and action == "approve_for_payment":
            action = "hold_for_review"
        if final_risk == "low" and action != "approve_for_payment":
            action = "approve_for_payment"
        fields = InvoiceFields.model_validate(state["extracted_fields"])
        approver = assign_approver(final_risk, fields.total_amount)
        assessment = {
            **review.model_dump(),
            "llm_suggested_risk": review.risk_level,
            "llm_suggested_action": review.recommended_action,
            "risk_level": final_risk,
            "recommended_action": action,
            "assigned_to": approver,
            "guardrail_applied": final_risk != review.risk_level or action != review.recommended_action,
        }
        self.trace.append({"node": "assess_risk", "type": "graph_node", "latency_ms": round((time.perf_counter() - started) * 1000, 2)})
        return {"risk_assessment": assessment, "risk_level": final_risk, "recommended_action": action}

    async def _open_approval(self, state: WorkflowState) -> dict[str, Any]:
        started = time.perf_counter()
        assessment = state["risk_assessment"]
        fields = InvoiceFields.model_validate(state["extracted_fields"])
        payload = await self._tool(
            "create_approval_task",
            {
                "workflow_id": state["workflow_id"],
                "invoice_number": fields.invoice_number,
                "risk_level": state["risk_level"],
                "assignee": assessment["assigned_to"],
                "summary": assessment["summary"],
            },
            "open_approval",
        )
        if not payload.get("ok"):
            raise RuntimeError(f"could not open approval task: {payload.get('error')}")
        self.trace.append({"node": "open_approval", "type": "graph_node", "latency_ms": round((time.perf_counter() - started) * 1000, 2)})
        return {"approval_task_id": str(payload["task"]["id"]), "status": "pending_approval"}

    async def process(self, filename: str, document_text: str) -> dict[str, Any]:
        workflow_id = str(uuid4())
        self.db.create_workflow(workflow_id, filename, document_text)
        try:
            final = await self.graph.ainvoke(
                {"workflow_id": workflow_id, "filename": filename, "document_text": document_text},
                config={"recursion_limit": 20},
            )
            result = {
                "status": final["status"],
                "extracted_fields": final["extracted_fields"],
                "purchase_order": final.get("purchase_order"),
                "policy_evidence": final["policy_evidence"],
                "checks": final["checks"],
                "assessment": final["risk_assessment"],
                "risk_level": final["risk_level"],
                "recommended_action": final["recommended_action"],
                "approval_task_id": final["approval_task_id"],
                "trace": self.trace,
                "usage": self.usage,
            }
            self.db.save_agent_result(workflow_id, result)
            detail = self.db.get_workflow_detail(workflow_id)
            assert detail is not None
            return detail
        except Exception as error:
            self.db.mark_failed(workflow_id, str(error))
            raise
