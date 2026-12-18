"""Tool registry: the single gate every tool call passes through.

Enforced here, regardless of what any provider (local or LLM) asks for:
* allow-list  - only registered tool names can run,
* read-only   - the registry refuses to register a tool that is not read-only,
* validation  - arguments must match the tool's schema; unknown arguments are rejected,
* authorisation - tools with ``requires_auth`` need an authenticated server-side user,
* containment - exceptions become generic errors; results are neutralised and size-capped.
"""
import json
import logging

from agent.schemas import ToolCall, ToolResult
from agent.security import neutralize_structure

from .base import Tool, ToolContext
from .catalog import CompareProductsTool, GetCurrentStockTool, GetProductDetailsTool, SearchProductsTool
from .schema import ArgumentError, validate_arguments
from .store import GetOrderStatusTool, GetShippingInformationTool

logger = logging.getLogger('helsin.agent')
MAX_RESULT_CHARS = 12000


class ToolRegistry:
    def __init__(self, tools):
        self._tools = {}
        for tool in tools:
            if not isinstance(tool, Tool) or not tool.read_only:
                raise ValueError(f'{tool!r} is not a read-only Tool; the agent is read-only by design.')
            self._tools[tool.name] = tool

    def names(self):
        return list(self._tools)

    def specs(self):
        return [tool.spec() for tool in self._tools.values()]

    def execute(self, call: ToolCall, context: ToolContext) -> ToolResult:
        tool = self._tools.get(call.name)
        if tool is None:
            logger.warning('agent requested unknown tool name=%r', str(call.name)[:60])
            return ToolResult(ok=False, error='unknown_tool')
        try:
            arguments = validate_arguments(tool.input_schema, call.arguments)
        except ArgumentError as error:
            return ToolResult(ok=False, error=f'invalid_arguments: {error}')
        if tool.requires_auth and not context.is_authenticated:
            return ToolResult(ok=False, error='auth_required')
        try:
            result = tool.run(arguments, context)
        except Exception:                                   # a failing tool must never break the conversation
            logger.exception('tool %s failed', tool.name)
            return ToolResult(ok=False, error='tool_failed')
        return self._contain(result)

    @staticmethod
    def _contain(result):
        if result.data is not None:
            result.data = neutralize_structure(result.data)
            if len(json.dumps(result.data, ensure_ascii=False)) > MAX_RESULT_CHARS:
                result.data = {'truncated': True, 'note': 'result too large'}
        return result


def default_registry():
    return ToolRegistry([
        SearchProductsTool(), GetProductDetailsTool(), CompareProductsTool(),
        GetCurrentStockTool(), GetShippingInformationTool(), GetOrderStatusTool(),
    ])
