"""Chat page and JSON endpoints for the HELSIN assistant."""
import json
import logging

from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_GET, require_POST

from helsin import ratelimit

from .cards import build_cards
from .config import load_config
from .conversation import SessionConversation
from .security import AgentInputError, sanitize_user_message
from .service import build_orchestrator, current_mode
from .tools.base import ToolContext

logger = logging.getLogger('helsin.agent')
MAX_BODY_BYTES = 4096


def _error(message, status):
    return JsonResponse({'error': message}, status=status, json_dumps_params={'ensure_ascii': False})


def chat_page(request):
    return render(request, 'agent/chat.html', {'agent_mode': current_mode(), 'assistant_inline': True})


@require_GET
def api_history(request):
    config = load_config()
    store = SessionConversation(request.session, config.max_history_turns)
    items = store.for_display()
    all_ids = [i for item in items for i in item['products']]
    cards = {c['id']: c for c in build_cards(all_ids)}
    messages = [{'role': item['role'], 'content': item['content'],
                 'products': [cards[i] for i in item['products'] if i in cards]} for item in items]
    return JsonResponse({'mode': current_mode(config), 'messages': messages, 'max_chars': config.max_message_chars},
                        json_dumps_params={'ensure_ascii': False})


@require_POST
def api_chat(request):
    config = load_config()
    if len(request.body) > MAX_BODY_BYTES:
        return _error('درخواست بیش از حد بزرگ است.', 413)
    if 'application/json' not in request.content_type:
        return _error('نوع درخواست معتبر نیست.', 415)
    try:
        payload = json.loads(request.body or b'{}')
        raw_message = payload.get('message') if isinstance(payload, dict) else None
    except ValueError:
        return _error('درخواست نامعتبر است.', 400)

    limit_cfg = config.rate_user if request.user.is_authenticated else config.rate_anon
    limit = ratelimit.hit('agent', ratelimit.identity_for(request), *limit_cfg)
    if not limit.allowed:
        response = _error('تعداد پیام‌های شما زیاد بوده است. چند دقیقه بعد دوباره امتحان کن.', 429)
        response['Retry-After'] = str(limit.retry_after)
        return response

    try:
        message = sanitize_user_message(raw_message, config.max_message_chars)
    except AgentInputError as error:
        return _error(str(error), 400)

    store = SessionConversation(request.session, config.max_history_turns)
    context = ToolContext(user=request.user if request.user.is_authenticated else None)
    try:
        reply = build_orchestrator(config).run(message, context, store.messages())
    except Exception:
        logger.exception('agent turn crashed')          # no message content in the log record
        return _error('خطای داخلی رخ داد. دوباره تلاش کن.', 500)

    store.append_exchange(message, reply.text, reply.product_ids)
    return JsonResponse({
        'reply': reply.text,
        'products': build_cards(reply.product_ids),
        'mode': reply.mode,
        'notices': reply.notices,
    }, json_dumps_params={'ensure_ascii': False})


@require_POST
def api_reset(request):
    SessionConversation(request.session, load_config().max_history_turns).reset()
    return JsonResponse({'ok': True})
