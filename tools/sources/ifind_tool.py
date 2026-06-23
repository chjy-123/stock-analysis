"""iFinD MCP tool wrappers."""
from typing import Dict

from config import IFIND_MCP_KEY
from tools.base import BaseTool
from tools.registry import tool


@tool
class IFinDClientTool(BaseTool):
    name = "ifind_list_tools"
    description = "List available tools from the iFinD MCP service."
    parameters = {}

    async def execute(self):
        from .ifind_source import get_ifind_client
        client = get_ifind_client(IFIND_MCP_KEY)
        if not client:
            return {"connected": False, "tools": [], "message": "IFIND_MCP_KEY is not set"}
        tools = await client.list_tools()
        return {"connected": len(tools) > 0, "tools": tools, "count": len(tools)}


@tool
class IFinDStockInfoTool(BaseTool):
    name = "ifind_stock_info"
    description = "Fetch stock information through iFinD MCP."
    parameters = {"ts_code": {"type": "string", "description": "Stock code, e.g. 000725.SZ", "required": True}}
    fallbacks = ["akshare_spot"]

    async def execute(self, ts_code: str):
        from .ifind_source import get_ifind_client
        client = get_ifind_client(IFIND_MCP_KEY)
        if not client:
            raise ConnectionError("IFIND_MCP_KEY is not set")
        return await client.get_stock_info(ts_code)


@tool
class IFinDDailyTool(BaseTool):
    name = "ifind_daily"
    description = "Fetch daily stock bars through iFinD MCP."
    parameters = {
        "ts_code": {"type": "string", "description": "Stock code, e.g. 000725.SZ", "required": True},
        "start_date": {"type": "string", "description": "Start date YYYYMMDD"},
        "end_date": {"type": "string", "description": "End date YYYYMMDD"},
    }

    async def execute(self, ts_code: str, start_date: str = None, end_date: str = None):
        from .ifind_source import get_ifind_client
        client = get_ifind_client(IFIND_MCP_KEY)
        if not client:
            raise ConnectionError("IFIND_MCP_KEY is not set")
        return await client.get_stock_daily(ts_code, start_date, end_date)


@tool
class IFinDScreenerTool(BaseTool):
    name = "ifind_screener"
    description = "Run an iFinD MCP stock screener."
    parameters = {"conditions": {"type": "object", "description": "Screening conditions", "required": True}}

    async def execute(self, conditions: Dict):
        from .ifind_source import get_ifind_client
        client = get_ifind_client(IFIND_MCP_KEY)
        if not client:
            raise ConnectionError("IFIND_MCP_KEY is not set")
        return await client.stock_screener(conditions)


@tool
class IFinDSentimentTool(BaseTool):
    name = "ifind_sentiment"
    description = "Fetch market sentiment through iFinD MCP."
    parameters = {}

    async def execute(self):
        from .ifind_source import get_ifind_client
        client = get_ifind_client(IFIND_MCP_KEY)
        if not client:
            raise ConnectionError("IFIND_MCP_KEY is not set")
        return await client.get_market_sentiment()
