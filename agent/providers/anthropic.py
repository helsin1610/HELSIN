"""Adapter for the Anthropic Messages API (tool use).

STATUS: implemented and unit-tested against a mocked HTTP transport only.  It has NOT been verified against the
live service because no API key is available in this project.  It stays inactive unless
``HELSIN_AGENT_PROVIDER=anthropic`` and ``HELSIN_AGENT_API_KEY`` are both set; otherwise the local demo
provider is used and the UI says so.

Uses only the standard library (urllib) so no extra dependency is introduced.
"""
import json
import logging
import urllib.error
import urllib.request

from agent.schemas import ProviderError, ProviderRequest, ProviderStep, ToolCall
from agent.security import extract_product_markers, wrap_untrusted

from .base import LLMProvider

logger = logging.getLogger('helsin.agent')
API_URL = 'https://api.anthropic.com/v1/messages'
API_VERSION = '2023-06-01'
MAX_RESPONSE_BYTES = 256 * 1024


class AnthropicProvider(LLMProvider):
    name = 'anthropic'
    is_demo = False

    def __init__(self, api_key, model, transport=None):
        if not api_key:
            raise ProviderError('API key is not configured')
        self._api_key = api_key
        self._model = model
        self._transport = transport or self._http_post

    # ------------------------------------------------------------------ request building
    def build_payload(self, request: ProviderRequest):
        messages = [{'role': m.role, 'content': m.content} for m in request.history]
        for step in request.steps:
            messages.append({'role': 'assistant', 'content': [
                {'type': 'tool_use', 'id': c.id, 'name': c.name, 'input': c.arguments} for c in step.calls]})
            messages.append({'role': 'user', 'content': [
                {'type': 'tool_result', 'tool_use_id': c.id,
                 'content': wrap_untrusted(r.data if r.ok else {'error': r.error}),
                 **({} if r.ok else {'is_error': True})}
                for c, r in zip(step.calls, step.results)]})
        payload = {'model': self._model, 'max_tokens': request.max_tokens, 'system': request.system_prompt,
                   'messages': messages}
        if not request.force_final:
            payload['tools'] = [{'name': t.name, 'description': t.description, 'input_schema': t.input_schema}
                                for t in request.tool_specs]
        return payload

    # ------------------------------------------------------------------ provider API
    def next_step(self, request: ProviderRequest) -> ProviderStep:
        body = self._transport(self.build_payload(request), request.timeout)
        return self.parse_response(body)

    @staticmethod
    def parse_response(body):
        if not isinstance(body, dict) or not isinstance(body.get('content'), list):
            raise ProviderError('unexpected response shape')
        calls, texts = [], []
        for block in body['content']:
            if not isinstance(block, dict):
                continue
            if block.get('type') == 'tool_use':
                calls.append(ToolCall(id=str(block.get('id', '')), name=str(block.get('name', '')),
                                      arguments=block.get('input') if isinstance(block.get('input'), dict) else {}))
            elif block.get('type') == 'text':
                texts.append(str(block.get('text', '')))
        if calls:
            return ProviderStep(tool_calls=calls)
        text = '\n'.join(t for t in texts if t).strip()
        if not text:
            raise ProviderError('empty model answer')
        return ProviderStep(final_text=text, product_ids=extract_product_markers(text))

    # ------------------------------------------------------------------ transport
    def _http_post(self, payload, timeout):
        data = json.dumps(payload).encode('utf-8')
        req = urllib.request.Request(API_URL, data=data, method='POST', headers={
            'content-type': 'application/json', 'x-api-key': self._api_key, 'anthropic-version': API_VERSION})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as response:      # noqa: S310 - fixed https URL
                raw = response.read(MAX_RESPONSE_BYTES + 1)
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            logger.warning('provider transport error: %s', type(error).__name__)       # never log payloads or keys
            raise ProviderError('provider unreachable') from None
        if len(raw) > MAX_RESPONSE_BYTES:
            raise ProviderError('response too large')
        try:
            return json.loads(raw)
        except ValueError:
            raise ProviderError('invalid JSON from provider') from None
