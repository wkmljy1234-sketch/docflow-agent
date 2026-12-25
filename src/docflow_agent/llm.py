from __future__ import annotations

import json
import re
import time
from typing import Any, TypeVar

from langchain_core.messages import AIMessage, BaseMessage
from langchain_openai import ChatOpenAI
from pydantic import BaseModel

from .config import Settings


SchemaT = TypeVar("SchemaT", bound=BaseModel)


class StructuredLLM:
    def __init__(self, settings: Settings, usage: dict[str, Any]) -> None:
        self.usage = usage
        self.model = ChatOpenAI(
            model=settings.deepseek_chat_model,
            api_key=settings.deepseek_api_key,
            base_url=settings.deepseek_base_url,
            temperature=0,
            timeout=settings.llm_timeout_seconds,
            max_retries=settings.llm_max_retries,
        )

    async def invoke_structured(self, messages: list[BaseMessage], schema: type[SchemaT]) -> tuple[SchemaT, float]:
        started = time.perf_counter()
        ai = await self.model.bind_tools([schema]).ainvoke(messages)
        elapsed_ms = (time.perf_counter() - started) * 1000
        if not isinstance(ai, AIMessage):
            raise TypeError(f"expected AIMessage, got {type(ai).__name__}")
        meta = ai.usage_metadata or {}
        output_details = meta.get("output_token_details") or {}
        self.usage["llm_calls"] = int(self.usage.get("llm_calls", 0)) + 1
        self.usage["input_tokens"] = int(self.usage.get("input_tokens", 0)) + int(meta.get("input_tokens", 0) or 0)
        self.usage["output_tokens"] = int(self.usage.get("output_tokens", 0)) + int(meta.get("output_tokens", 0) or 0)
        self.usage["reasoning_tokens"] = int(self.usage.get("reasoning_tokens", 0)) + int(output_details.get("reasoning", 0) or 0)
        self.usage["llm_latency_ms"] = float(self.usage.get("llm_latency_ms", 0.0)) + elapsed_ms
        tool_calls = list(ai.tool_calls or [])
        if tool_calls:
            arguments: Any = tool_calls[0].get("args", {})
            if isinstance(arguments, str):
                arguments = json.loads(arguments)
            return schema.model_validate(arguments), elapsed_ms
        raw = ai.content if isinstance(ai.content, str) else str(ai.content)
        fenced = re.search(r"\x60\x60\x60(?:json)?\s*(\{.*?\})\s*\x60\x60\x60", raw, flags=re.DOTALL)
        if fenced:
            raw = fenced.group(1)
        return schema.model_validate_json(raw), elapsed_ms
