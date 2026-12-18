"""Typed access to ``settings.HELSIN_AGENT`` (the only place the agent reads configuration)."""
from dataclasses import dataclass

from django.conf import settings


@dataclass(frozen=True)
class AgentConfig:
    provider: str
    api_key: str
    model: str
    timeout: float
    max_steps: int
    max_tool_calls: int
    max_message_chars: int
    max_history_turns: int
    max_output_tokens: int
    rate_user: tuple
    rate_anon: tuple

    @property
    def external_enabled(self):
        return self.provider != 'local' and bool(self.api_key)


def load_config():
    cfg = settings.HELSIN_AGENT
    return AgentConfig(
        provider=cfg.get('PROVIDER', 'local'), api_key=cfg.get('API_KEY', ''), model=cfg.get('MODEL', ''),
        timeout=float(cfg.get('TIMEOUT_SECONDS', 15)), max_steps=int(cfg.get('MAX_STEPS', 4)),
        max_tool_calls=int(cfg.get('MAX_TOOL_CALLS', 6)), max_message_chars=int(cfg.get('MAX_MESSAGE_CHARS', 500)),
        max_history_turns=int(cfg.get('MAX_HISTORY_TURNS', 8)), max_output_tokens=int(cfg.get('MAX_OUTPUT_TOKENS', 700)),
        rate_user=tuple(cfg.get('RATE_LIMIT_USER', (20, 300))), rate_anon=tuple(cfg.get('RATE_LIMIT_ANON', (10, 300))),
    )
