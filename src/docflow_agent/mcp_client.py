from __future__ import annotations

import json
import os
import sys
import time
from typing import Any

from mcp import Client, StdioServerParameters

from .config import PROJECT_ROOT


class BusinessToolClient:
    def __init__(self) -> None:
        env = os.environ.copy()
        env["PYTHONPATH"] = str(PROJECT_ROOT / "src") + os.pathsep + env.get("PYTHONPATH", "")
        self.parameters = StdioServerParameters(
            command=sys.executable,
            args=["-m", "docflow_agent.mcp_server"],
            env=env,
            cwd=str(PROJECT_ROOT),
        )
        self._client: Client | None = None
        self.tool_names: list[str] = []

    async def __aenter__(self) -> "BusinessToolClient":
        self._client = Client(self.parameters, raise_exceptions=False, read_timeout_seconds=180)
        await self._client.__aenter__()
        listed = await self._client.list_tools()
        self.tool_names = [tool.name for tool in listed.tools]
        return self

    async def __aexit__(self, exc_type: object, exc: object, traceback: object) -> None:
        if self._client is not None:
            await self._client.__aexit__(exc_type, exc, traceback)
            self._client = None

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> tuple[dict[str, Any], float]:
        if self._client is None:
            raise RuntimeError("MCP client is not connected")
        started = time.perf_counter()
        result = await self._client.call_tool(name, arguments)
        elapsed_ms = (time.perf_counter() - started) * 1000
        if result.is_error:
            raise RuntimeError(f"MCP tool {name} failed")
        if isinstance(result.structured_content, dict):
            return result.structured_content, elapsed_ms
        for block in result.content:
            text = getattr(block, "text", None)
            if text is not None:
                try:
                    parsed = json.loads(text)
                    if isinstance(parsed, dict):
                        return parsed, elapsed_ms
                except json.JSONDecodeError:
                    return {"text": text}, elapsed_ms
        return {}, elapsed_ms
