"""Composition root of the agent module: wires configuration, provider, tools and orchestrator."""
from .config import load_config
from .orchestrator import AgentOrchestrator
from .providers import build_provider
from .tools.registry import default_registry


def build_orchestrator(config=None, registry=None, provider=None, fallback=None):
    config = config or load_config()
    if provider is None:
        provider, fallback = build_provider(config)
    return AgentOrchestrator(provider=provider, registry=registry or default_registry(), config=config, fallback=fallback)


def current_mode(config=None):
    """What the UI must tell the customer: is a real language model connected?"""
    config = config or load_config()
    return 'llm' if config.external_enabled and config.provider == 'anthropic' else 'demo'
