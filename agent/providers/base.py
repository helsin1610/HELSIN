"""Provider abstraction (Dependency Inversion): the orchestrator depends on this interface only.

Adding another language-model vendor means writing one class that implements :meth:`next_step`;
no orchestration, tool, security or view code changes.
"""
from abc import ABC, abstractmethod

from agent.schemas import ProviderRequest, ProviderStep


class LLMProvider(ABC):
    name: str = 'abstract'
    is_demo: bool = False

    @abstractmethod
    def next_step(self, request: ProviderRequest) -> ProviderStep:
        """Return either tool calls to execute or the final customer-facing text.

        Raises :class:`agent.schemas.ProviderError` on any failure.
        """
