"""Base class for registered analysis tools."""
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional


class BaseTool(ABC):
    name: str = ""
    description: str = ""
    parameters: Dict[str, Any] = {}
    fallbacks: List[str] = []
    ttl: Optional[int] = None

    @abstractmethod
    async def execute(self, **kwargs) -> Any:
        raise NotImplementedError

    def get_skill_doc(self) -> str:
        lines = [f"### {self.name}", "", self.description, "", "**Parameters:**"]
        for pname, pinfo in self.parameters.items():
            req = "required" if pinfo.get("required", False) else "optional"
            desc = pinfo.get("description", "")
            lines.append(f"- `{pname}` ({req}): {desc}")
        if self.fallbacks:
            lines.append("")
            lines.append(f"**Fallbacks:** {' -> '.join(self.fallbacks)}")
        lines.append("")
        return "\n".join(lines)
