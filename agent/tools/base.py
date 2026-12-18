"""Tool abstraction.

A tool is a narrowly scoped, READ-ONLY capability.  Tools receive a :class:`ToolContext` that carries the
*server-side* identity of the caller; identity is never taken from tool arguments.
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass

from agent.schemas import ToolResult, ToolSpec


@dataclass(frozen=True)
class ToolContext:
    user: object | None = None

    @property
    def is_authenticated(self):
        return bool(self.user is not None and getattr(self.user, 'is_authenticated', False))


class Tool(ABC):
    name: str = ''
    description: str = ''
    input_schema: dict = {'type': 'object', 'properties': {}, 'additionalProperties': False}
    requires_auth: bool = False
    read_only: bool = True

    @abstractmethod
    def run(self, arguments: dict, context: ToolContext) -> ToolResult:
        """Execute with already-validated arguments."""

    def spec(self):
        return ToolSpec(name=self.name, description=self.description, input_schema=self.input_schema)
