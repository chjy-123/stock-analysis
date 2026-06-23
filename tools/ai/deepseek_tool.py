"""DeepSeek AI analysis tools."""
from typing import Dict, List

from tools.base import BaseTool
from tools.registry import tool


@tool
class AIAnalyzeTool(BaseTool):
    name = "ai_analyze"
    description = "Run DeepSeek-powered stock analysis with optional deep scoring mode."
    parameters = {
        "code": {"type": "string", "description": "Stock code, e.g. 000725", "required": True},
        "question": {"type": "string", "description": "Analysis question", "default": "Please analyze this stock."},
        "mode": {"type": "string", "description": "standard or deep", "enum": ["standard", "deep"], "default": "standard"},
    }

    async def execute(self, code: str, question: str = "Please analyze this stock.", mode: str = "standard"):
        from analyst import AStockAnalyst
        ana = AStockAnalyst()
        if mode == "deep":
            result = ana.deep_analyze(code, run_ai=True)
            return {"code": code, "name": result["data"].get("name", ""), "overall": result["overall"], "scores": result["scores"], "ai_report": result.get("ai_report", ""), "mode": "deep"}
        diag = ana.diagnose(code)
        sentiment = ana.market_sentiment()
        result = ana.ai_analyze(code=code, diag=diag, sentiment=sentiment, question=question)
        return {"code": code, "content": result["content"], "mode": "standard"}


@tool
class AIFollowUpTool(BaseTool):
    name = "ai_followup"
    description = "Continue an AI analysis conversation."
    parameters = {
        "code": {"type": "string", "description": "Stock code", "required": True},
        "question": {"type": "string", "description": "Follow-up question", "required": True},
        "history": {"type": "array", "description": "Conversation history"},
    }

    async def execute(self, code: str, question: str, history: List[Dict] = None):
        from analyst import AStockAnalyst
        result = AStockAnalyst().ai_analyze(code=code, question=question, history=history or [])
        return {"content": result["content"], "history": result["history"]}
