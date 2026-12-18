"""Provider factory: the only place that maps configuration to a concrete provider class."""
from .base import LLMProvider
from .local import LocalDemoProvider


def build_provider(config):
    """Return ``(primary, fallback)``.  The local provider is always the fallback."""
    local = LocalDemoProvider()
    if config.external_enabled and config.provider == 'anthropic':
        from .anthropic import AnthropicProvider
        return AnthropicProvider(config.api_key, config.model), local
    return local, local


__all__ = ['LLMProvider', 'LocalDemoProvider', 'build_provider']
