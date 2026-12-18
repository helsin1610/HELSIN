"""Conversation memory.

Privacy design: the chat history lives ONLY in the visitor's server-side session (bounded to a few turns and
a few characters per message).  It is never written to a separate table or to logs, it is deleted by the reset
button, and it disappears when the session ends or the user logs out (logout flushes the session).
Tool results are not stored.
"""
from .schemas import Message

SESSION_KEY = 'agent_chat'
MAX_STORED_CHARS = 1500


class SessionConversation:
    def __init__(self, session, max_turns):
        self._session = session
        self._max_messages = max_turns * 2

    def _raw(self):
        data = self._session.get(SESSION_KEY, [])
        if not isinstance(data, list):
            return []
        clean = []
        for item in data:
            if isinstance(item, dict) and item.get('role') in {'user', 'assistant'} and isinstance(item.get('content'), str):
                clean.append({'role': item['role'], 'content': item['content'][:MAX_STORED_CHARS],
                              'products': [i for i in item.get('products', []) if isinstance(i, int)][:4]})
        return clean[-self._max_messages:]

    def messages(self):
        return [Message(item['role'], item['content']) for item in self._raw()]

    def for_display(self):
        return self._raw()

    def append_exchange(self, user_text, reply_text, product_ids):
        data = self._raw()
        data.append({'role': 'user', 'content': user_text[:MAX_STORED_CHARS], 'products': []})
        data.append({'role': 'assistant', 'content': reply_text[:MAX_STORED_CHARS], 'products': list(product_ids)})
        self._session[SESSION_KEY] = data[-self._max_messages:]
        self._session.modified = True

    def reset(self):
        self._session.pop(SESSION_KEY, None)
        self._session.modified = True
