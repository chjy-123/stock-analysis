"""Expose stock-analysis tools through a small MCP-compatible JSON-RPC server."""
import asyncio
import json
import logging
import os
import sys
from typing import Any, Dict, Optional

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger("mcp-server")

PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)


def _import_tools():
    import tools.sources.akshare_tools  # noqa: F401
    import tools.sources.ifind_tool  # noqa: F401
    import tools.analysis.screening_tool  # noqa: F401
    import tools.analysis.diagnosis_tool  # noqa: F401
    import tools.analysis.scoring_tool  # noqa: F401
    import tools.ai.deepseek_tool  # noqa: F401


class MCPServer:
    ERR_PARSE_ERROR = -32700
    ERR_INVALID_REQUEST = -32600
    ERR_METHOD_NOT_FOUND = -32601
    ERR_INVALID_PARAMS = -32602
    ERR_INTERNAL = -32603
    ERR_TOOL_EXEC = -32000

    def __init__(self, transport: str = "stdio"):
        self.transport = transport
        self.capabilities = {
            "protocolVersion": "2024-11-05",
            "capabilities": {"tools": {}, "resources": {}, "prompts": {}},
            "serverInfo": {"name": "a-stock-analyst", "version": "2.1.0"},
        }

    def _error(self, code: int, message: str, id_: Any = None) -> Dict:
        return {"jsonrpc": "2.0", "id": id_, "error": {"code": code, "message": message}}

    def _result(self, result: Any, id_: Any = None) -> Dict:
        return {"jsonrpc": "2.0", "id": id_, "result": result}

    async def handle_request(self, request: Dict) -> Optional[Dict]:
        method = request.get("method", "")
        params = request.get("params", {}) or {}
        req_id = request.get("id")

        if method == "initialize":
            return self._result(self.capabilities, req_id)
        if method == "ping":
            return self._result({}, req_id)
        if method == "notifications/initialized":
            return None
        if method == "tools/list":
            return self._result(await self._list_tools(), req_id)
        if method == "tools/call":
            name = params.get("name", "")
            args = params.get("arguments", {}) or {}
            if not name:
                return self._error(self.ERR_INVALID_PARAMS, "missing tool name", req_id)
            try:
                result = await self._call_tool(name, args)
                text = json.dumps(result, ensure_ascii=False, default=str)
                return self._result({"content": [{"type": "text", "text": text}]}, req_id)
            except ValueError as exc:
                return self._error(self.ERR_METHOD_NOT_FOUND, str(exc), req_id)
            except ConnectionError as exc:
                return self._error(self.ERR_TOOL_EXEC, f"data source connection failed: {exc}", req_id)
            except Exception as exc:
                logger.exception("tools/call failed")
                return self._error(self.ERR_INTERNAL, str(exc)[:200], req_id)
        if method == "resources/list":
            return self._result({"resources": []}, req_id)
        if method == "prompts/list":
            return self._result({"prompts": []}, req_id)
        return self._error(self.ERR_METHOD_NOT_FOUND, f"unknown method: {method}", req_id)

    async def _list_tools(self) -> Dict:
        from tools.registry import ToolRegistry
        items = []
        for name, tool in ToolRegistry.list_tools().items():
            items.append({
                "name": name,
                "description": tool.description,
                "inputSchema": {
                    "type": "object",
                    "properties": tool.parameters,
                    "required": [k for k, v in tool.parameters.items() if v.get("required", False)],
                },
            })
        return {"tools": items}

    async def _call_tool(self, name: str, args: Dict) -> Any:
        from tools.registry import ToolRegistry
        return await ToolRegistry.call(name, **args)

    async def run_stdio(self):
        if sys.platform == "win32" and hasattr(sys.stdout, "buffer"):
            import io
            sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
        _import_tools()
        from tools.registry import ToolRegistry
        logger.info("MCP Server starting (stdio transport)")
        logger.info("Tools loaded: %s", ", ".join(ToolRegistry.list_tools().keys()))

        buffer = ""
        while True:
            chunk = sys.stdin.read(4096)
            if not chunk:
                break
            buffer += chunk
            while "\n" in buffer:
                line, buffer = buffer.split("\n", 1)
                line = line.strip()
                if not line:
                    continue
                try:
                    request = json.loads(line)
                    response = await self.handle_request(request)
                    if response:
                        sys.stdout.write(json.dumps(response, ensure_ascii=False) + "\n")
                        sys.stdout.flush()
                except json.JSONDecodeError as exc:
                    err = self._error(self.ERR_PARSE_ERROR, str(exc), None)
                    sys.stdout.write(json.dumps(err, ensure_ascii=False) + "\n")
                    sys.stdout.flush()

    def run(self):
        asyncio.run(self.run_stdio())


if __name__ == "__main__":
    MCPServer().run()
