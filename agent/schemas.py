"""Plain data structures shared by the agent components (no Django, no I/O)."""
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Message:
    role: str                    # 'user' | 'assistant'
    content: str


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    arguments: dict


@dataclass
class ToolResult:
    ok: bool
    data: dict | None = None
    error: str = ''
    product_ids: list = field(default_factory=list)      # products legitimately referenced by this result


@dataclass
class StepRecord:
    calls: list
    results: list


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    input_schema: dict


@dataclass
class ProviderRequest:
    system_prompt: str
    history: list                      # list[Message]; the last item is the current user message
    steps: list                        # list[StepRecord] executed so far in this turn
    tool_specs: list                   # list[ToolSpec]
    is_authenticated: bool = False
    max_tokens: int = 700
    timeout: float = 15.0
    force_final: bool = False          # last allowed step: the provider must answer without calling tools


@dataclass
class ProviderStep:
    tool_calls: list = field(default_factory=list)
    final_text: str | None = None
    product_ids: list = field(default_factory=list)


@dataclass
class AgentReply:
    text: str
    product_ids: list = field(default_factory=list)
    provider: str = ''
    mode: str = 'demo'                 # 'demo' (local deterministic) | 'llm'
    notices: list = field(default_factory=list)
    tools_used: list = field(default_factory=list)
    flagged_injection: bool = False
    steps: int = 0


class ProviderError(Exception):
    """The AI provider failed (network, timeout, malformed answer, not configured)."""
