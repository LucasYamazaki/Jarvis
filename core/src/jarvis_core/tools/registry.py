from __future__ import annotations

from .base import ToolSpec
from .builtin import BUILTIN
from .spotify import SPOTIFY


class ToolRegistry:
    def __init__(self, tools: list[ToolSpec]) -> None:
        self._tools = {t.name: t for t in tools}

    def get(self, name: str) -> ToolSpec | None:
        return self._tools.get(name)

    def all(self) -> list[ToolSpec]:
        return list(self._tools.values())


def default_registry() -> ToolRegistry:
    return ToolRegistry([*BUILTIN, *SPOTIFY])
