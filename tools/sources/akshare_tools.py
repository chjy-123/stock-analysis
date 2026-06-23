"""AkShare-backed source tools."""
import logging

import akshare as ak

from tools.base import BaseTool
from tools.registry import tool

logger = logging.getLogger(__name__)


@tool
class AkShareSpotTool(BaseTool):
    name = "akshare_spot"
    description = "Fetch realtime A-share spot quotes from AkShare."
    parameters = {"force": {"type": "boolean", "description": "Refresh cache", "default": False}}

    async def execute(self, force: bool = False):
        from analyst import AkShareSource
        df = AkShareSource.get_spot_all()
        return {"total": len(df), "columns": list(df.columns), "sample": df.head(5).to_dict("records")}


@tool
class AkShareLimitPoolTool(BaseTool):
    name = "akshare_limit_pool"
    description = "Fetch limit-up or limit-down stock pool from AkShare."
    parameters = {"type": {"type": "string", "description": "up or down", "enum": ["up", "down"], "default": "up"}}

    async def execute(self, type: str = "up"):
        try:
            df = ak.stock_zt_pool_em() if type == "up" else ak.stock_dt_pool_em()
            return {"count": len(df) if df is not None else 0, "data": df.to_dict("records") if df is not None else []}
        except Exception as exc:
            logger.warning("limit pool failed: %s", exc)
            return {"count": 0, "data": [], "error": str(exc)}


@tool
class AkShareFundFlowTool(BaseTool):
    name = "akshare_fund_flow"
    description = "Fetch individual stock fund flow from AkShare."
    parameters = {"code": {"type": "string", "description": "Stock code, e.g. 000725", "required": True}}

    async def execute(self, code: str):
        from analyst import AStockAnalyst
        return AStockAnalyst()._collect_fund_flow(code)
