"""Volume and amount screening tool."""
from tools.base import BaseTool
from tools.registry import tool


@tool
class VolumeScreenerTool(BaseTool):
    name = "volume_screener"
    description = "Screen stocks that stay in the top N by amount or volume for consecutive trading days."
    parameters = {
        "top_n": {"type": "integer", "description": "Top N stocks per day", "default": 100},
        "lookback": {"type": "integer", "description": "Consecutive trading days", "default": 3},
        "by": {"type": "string", "description": "amount or vol", "enum": ["amount", "vol"], "default": "amount"},
    }

    async def execute(self, top_n: int = 100, lookback: int = 3, by: str = "amount"):
        from analyst import AStockAnalyst
        result = AStockAnalyst().screen_volume(top_n=top_n, lookback=lookback, by=by, save=True)
        if result is None:
            return {"error": "data unavailable", "stocks": [], "total": 0}
        stocks = []
        for s in result["stocks"]:
            ranks = s.get("ranks", [])
            trend = "up" if len(ranks) >= 2 and ranks[0] < ranks[-1] else "down" if len(ranks) >= 2 and ranks[0] > ranks[-1] else "stable"
            stocks.append({**s, "trend": trend})
        return {**result, "stocks": stocks}
