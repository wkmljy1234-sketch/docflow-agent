#!/usr/bin/env python3
from __future__ import annotations

import argparse
import asyncio
import json

from docflow_agent.cache import DashboardCache
from docflow_agent.config import get_settings
from docflow_agent.db import Database
from docflow_agent.mcp_client import BusinessToolClient
from docflow_agent.services import WorkflowService


async def run(sample_id: str, approve: bool) -> None:
    settings = get_settings()
    db = Database(settings.database_url)
    cache = DashboardCache(settings.redis_url)
    manifest = json.loads((settings.data_dir / "sample_manifest.json").read_text(encoding="utf-8"))
    item = manifest[sample_id]
    data = (settings.data_dir / "sample_invoices" / item["filename"]).read_bytes()
    async with BusinessToolClient() as mcp:
        service = WorkflowService(settings, db, cache, mcp)
        detail = await service.analyze(item["filename"], data.decode("utf-8"), data)
        workflow = detail["workflow"]
        assessment = workflow["assessment"]
        print("workflow:", workflow["id"])
        print("risk:", workflow["risk_level"], "action:", workflow["recommended_action"], "assignee:", assessment["assigned_to"])
        print("summary:", assessment["summary"])
        for check in workflow["checks"]:
            print(" ", "PASS" if check["passed"] else "FAIL", check["code"], "-", check["message"])
        if approve:
            completed = await service.decide(workflow["id"], "approve", "Demo Finance Reviewer", "Checked against source documents.")
            print("final status:", completed["workflow"]["status"])
            print("erp posting:", completed["workflow"]["erp_posting"]["id"])
    await cache.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Run a sample invoice through the complete human-in-the-loop flow.")
    parser.add_argument("sample", choices=["clean", "overcharge", "missing_po", "tax_mismatch"])
    parser.add_argument("--approve", action="store_true")
    args = parser.parse_args()
    asyncio.run(run(args.sample, args.approve))


if __name__ == "__main__":
    main()
