"""Minimal iFinD MCP HTTP client helpers."""
import logging
from typing import Any, Dict, List, Optional

from config import IFIND_MCP_ENDPOINT

logger = logging.getLogger(__name__)


class IFinDClient:
    def __init__(self, api_key: str, endpoint: str = None):
        self.api_key = api_key
        self.endpoint = (endpoint or IFIND_MCP_ENDPOINT or "https://api-mcp.51ifind.com").rstrip("/")
        self._http_client = None

    async def _client(self):
        if self._http_client is None:
            import httpx
            self._http_client = httpx.AsyncClient(
                headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
                timeout=30.0,
            )
        return self._http_client

    async def close(self):
        if self._http_client is not None:
            await self._http_client.aclose()
            self._http_client = None

    async def _rpc(self, method: str, params: Dict = None) -> Any:
        client = await self._client()
        payload = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}
        response = await client.post(f"{self.endpoint}/mcp", json=payload)
        response.raise_for_status()
        data = response.json()
        if "error" in data:
            raise ConnectionError(data["error"])
        return data.get("result")

    async def connect(self) -> bool:
        try:
            await self.list_tools()
            return True
        except Exception as exc:
            logger.warning("iFinD connect failed: %s", exc)
            return False

    async def list_tools(self) -> List[Dict]:
        result = await self._rpc("tools/list")
        return result.get("tools", []) if isinstance(result, dict) else []

    async def call_tool(self, name: str, arguments: Dict = None) -> Any:
        return await self._rpc("tools/call", {"name": name, "arguments": arguments or {}})

    async def get_stock_info(self, ts_code: str) -> Optional[Dict]:
        return await self.call_tool("stock_info", {"ts_code": ts_code})

    async def get_stock_daily(self, ts_code: str, start_date: str = None, end_date: str = None) -> Optional[Dict]:
        args = {"ts_code": ts_code}
        if start_date:
            args["start_date"] = start_date
        if end_date:
            args["end_date"] = end_date
        return await self.call_tool("stock_daily", args)

    async def stock_screener(self, conditions: Dict) -> Optional[Dict]:
        return await self.call_tool("stock_screener", {"conditions": conditions})

    async def get_market_sentiment(self) -> Optional[Dict]:
        return await self.call_tool("market_sentiment", {})


def get_ifind_client(api_key: str = None) -> Optional[IFinDClient]:
    if not api_key:
        return None
    return IFinDClient(api_key)


def sync_call(func, *args, **kwargs):
    import asyncio
    return asyncio.run(func(*args, **kwargs))
