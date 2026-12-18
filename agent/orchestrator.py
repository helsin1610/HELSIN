"""Agent orchestration: a bounded tool-calling loop around an :class:`LLMProvider`.

Responsibilities (and nothing else): ask the provider for the next step, run requested tools through the
:class:`ToolRegistry`, enforce step / tool-call budgets, fall back to the local provider when the external one fails,
and validate the final answer before it reaches the customer.
"""
import logging
import time

from .config import AgentConfig
from .prompts import SYSTEM_PROMPT
from .providers.base import LLMProvider
from .schemas import AgentReply, Message, ProviderError, ProviderRequest, StepRecord
from .security import log_safe_summary, looks_like_injection, sanitize_reply, ungrounded_prices
from .tools.base import ToolContext
from .tools.registry import ToolRegistry

logger = logging.getLogger('helsin.agent')

FALLBACK_NOTICE = 'سرویس هوش مصنوعی در دسترس نبود؛ پاسخ با حالت نمایشی محلی ساخته شد.'
EXHAUSTED_TEXT = 'نتوانستم پاسخ کامل را آماده کنم. لطفاً سؤالت را کوتاه‌تر و دقیق‌تر بنویس.'
MAX_CARDS = 4


def _numbers_in(value):
    """All integers found anywhere in a JSON-like structure (used by the price-grounding check)."""
    if isinstance(value, bool):
        return
    if isinstance(value, int):
        yield value
    elif isinstance(value, dict):
        for v in value.values():
            yield from _numbers_in(v)
    elif isinstance(value, (list, tuple)):
        for v in value:
            yield from _numbers_in(v)


class AgentOrchestrator:
    def __init__(self, provider: LLMProvider, registry: ToolRegistry, config: AgentConfig, fallback: LLMProvider | None = None):
        self._provider = provider
        self._fallback = fallback
        self._registry = registry
        self._config = config

    def run(self, user_message: str, context: ToolContext, history=()) -> AgentReply:
        started = time.monotonic()
        messages = list(history)[-(self._config.max_history_turns * 2):] + [Message('user', user_message)]
        flagged = looks_like_injection(user_message)
        provider, notices = self._provider, []
        steps, tools_used, seen_ids, total_calls = [], [], [], 0
        reply_text, reply_ids, outcome = None, [], 'ok'

        iteration = 0
        while iteration < self._config.max_steps:
            force_final = iteration == self._config.max_steps - 1 or total_calls >= self._config.max_tool_calls
            request = ProviderRequest(
                system_prompt=SYSTEM_PROMPT, history=messages, steps=steps, tool_specs=self._registry.specs(),
                is_authenticated=context.is_authenticated, max_tokens=self._config.max_output_tokens,
                timeout=self._config.timeout, force_final=force_final)
            try:
                step = provider.next_step(request)
            except ProviderError:
                logger.warning('provider %s failed; using fallback', provider.name)
                if self._fallback is None or provider is self._fallback:
                    reply_text, outcome = EXHAUSTED_TEXT, 'provider_error'
                    break
                provider, steps, tools_used, seen_ids, total_calls, iteration = self._fallback, [], [], [], 0, 0
                notices.append(FALLBACK_NOTICE)
                continue

            if step.final_text is not None:
                reply_text, reply_ids = step.final_text, list(step.product_ids)
                break
            if not step.tool_calls or force_final:
                reply_text, outcome = EXHAUSTED_TEXT, 'no_answer'
                break

            calls = step.tool_calls[:max(self._config.max_tool_calls - total_calls, 0)]
            results = [self._registry.execute(call, context) for call in calls]
            total_calls += len(calls)
            tools_used.extend(c.name for c in calls)
            for result in results:
                seen_ids.extend(i for i in result.product_ids if i not in seen_ids)
            steps.append(StepRecord(calls=calls, results=results))
            iteration += 1
        else:
            reply_text, outcome = EXHAUSTED_TEXT, 'step_limit'

        if reply_text is None:
            reply_text, outcome = EXHAUSTED_TEXT, 'no_answer'

        text = sanitize_reply(reply_text)
        if not provider.is_demo:
            allowed = {n for s in steps for r in s.results if r.data for n in _numbers_in(r.data)}
            if ungrounded_prices(text, allowed):
                notices.append('بعضی اعداد در پاسخ با اطلاعات فروشگاه تأیید نشدند؛ قیمت دقیق را از کارت محصول بخوان.')
        product_ids = [i for i in dict.fromkeys(reply_ids) if i in seen_ids][:MAX_CARDS]     # cards only for products tools returned

        reply = AgentReply(text=text, product_ids=product_ids, provider=provider.name,
                           mode='demo' if provider.is_demo else 'llm', notices=notices,
                           tools_used=tools_used, flagged_injection=flagged, steps=len(steps))
        latency = int((time.monotonic() - started) * 1000)
        logger.info('agent_turn %s', log_safe_summary(context.user, reply.mode, provider.name, tools_used, len(steps),
                                                       latency, flagged, outcome, len(user_message)))
        return reply
