"""Global registry for analysis tools."""
from typing import Any, Dict, List, Optional

from .base import BaseTool


class ToolRegistry:
    _tools: Dict[str, BaseTool] = {}

    @classmethod
    def register(cls, tool_instance: BaseTool) -> BaseTool:
        name = tool_instance.name
        if not name:
            raise ValueError("Tool must have a name")
        cls._tools[name] = tool_instance
        return tool_instance

    @classmethod
    def get(cls, name: str) -> Optional[BaseTool]:
        return cls._tools.get(name)

    @classmethod
    def list_tools(cls) -> Dict[str, BaseTool]:
        return dict(cls._tools)

    @classmethod
    async def call(cls, name: str, **kwargs) -> Any:
        tool = cls.get(name)
        if not tool:
            raise ValueError(f"Unknown tool '{name}', available: {list(cls._tools.keys())}")
        try:
            return await tool.execute(**kwargs)
        except Exception:
            for fb_name in tool.fallbacks:
                fb_tool = cls.get(fb_name)
                if fb_tool:
                    try:
                        return await fb_tool.execute(**kwargs)
                    except Exception:
                        continue
            raise

    @classmethod
    def generate_skill_doc(cls) -> str:
        return "\n---\n".join(tool.get_skill_doc() for _, tool in sorted(cls._tools.items()))

    @classmethod
    def get_tool_summaries(cls) -> List[Dict]:
        return [
            {
                "name": t.name,
                "description": t.description,
                "parameters": t.parameters,
                "has_fallback": bool(t.fallbacks),
            }
            for t in cls._tools.values()
        ]


def tool(cls):
    ToolRegistry.register(cls())
    return cls
