from __future__ import annotations

import json
from typing import Any

from redis.asyncio import Redis


class DashboardCache:
    def __init__(self, url: str) -> None:
        self.client = Redis.from_url(url, decode_responses=True, socket_connect_timeout=2, socket_timeout=2)

    async def ping(self) -> bool:
        try:
            return bool(await self.client.ping())
        except Exception:
            return False

    async def get_json(self, key: str) -> dict[str, Any] | None:
        try:
            raw = await self.client.get(key)
            return json.loads(raw) if raw else None
        except Exception:
            return None

    async def set_json(self, key: str, value: dict[str, Any], ttl_seconds: int = 15) -> bool:
        try:
            await self.client.set(key, json.dumps(value, ensure_ascii=False), ex=ttl_seconds)
            return True
        except Exception:
            return False

    async def invalidate(self, *keys: str) -> None:
        try:
            if keys:
                await self.client.delete(*keys)
        except Exception:
            pass

    async def close(self) -> None:
        await self.client.aclose()
