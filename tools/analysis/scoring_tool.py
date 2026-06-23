"""Multi-factor scoring tool."""
from tools.base import BaseTool
from tools.registry import tool


@tool
class DeepScoreTool(BaseTool):
    name = "deep_score"
    description = "Collect multi-factor data, compute rule-based scores, and optionally run AI analysis."
    parameters = {
        "code": {"type": "string", "description": "Stock code, e.g. 000725", "required": True},
        "run_ai": {"type": "boolean", "description": "Whether to run AI synthesis", "default": True},
    }

    async def execute(self, code: str, run_ai: bool = True):
        from analyst import AStockAnalyst
        result = AStockAnalyst().deep_analyze(code, run_ai=run_ai)
        return {
            "code": code,
            "name": result["data"].get("name", ""),
            "overall": result["overall"],
            "scores": result["scores"],
            "grades": [
                {
                    "dimension": g["dim"],
                    "label": g["label"],
                    "score": g["score"],
                    "strengths": g.get("pass", []),
                    "weaknesses": g.get("fail", []),
                }
                for g in result["grades"]
            ],
            "ai_report": result.get("ai_report", ""),
        }
