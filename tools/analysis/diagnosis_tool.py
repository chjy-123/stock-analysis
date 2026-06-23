"""Diagnosis and market sentiment tools."""
from tools.base import BaseTool
from tools.registry import tool


@tool
class StockDiagnosisTool(BaseTool):
    name = "stock_diagnosis"
    description = "Diagnose a stock with moving averages, volume-price signals, and technical notes."
    parameters = {
        "code": {"type": "string", "description": "Stock code, e.g. 000725", "required": True},
        "days": {"type": "integer", "description": "Lookback calendar days", "default": 60},
    }

    async def execute(self, code: str, days: int = 60):
        from analyst import AStockAnalyst
        result = AStockAnalyst().diagnose(code, days=days)
        if result is None:
            return None
        return {
            "ts_code": result["ts_code"],
            "name": result["name"],
            "price": result["price"],
            "mas": {k: float(v) for k, v in result.get("mas", {}).items()},
            "signals": [{"name": s[0], "description": s[1]} for s in result.get("signals", [])],
        }


@tool
class MarketSentimentTool(BaseTool):
    name = "market_sentiment"
    description = "Get realtime market breadth, limit-up/down counts, and a 0-100 sentiment score."
    parameters = {}

    async def execute(self):
        from analyst import AStockAnalyst
        return AStockAnalyst().market_sentiment()
