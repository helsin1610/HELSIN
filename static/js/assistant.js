/* HELSIN assistant widget.  All dynamic text is inserted with textContent (never innerHTML) -> no XSS. */
(function () {
  'use strict';
  var root = document.getElementById('helsin-assistant');
  if (!root) { return; }

  var inline = root.dataset.inline === '1';
  var panel = root.querySelector('.assistant-panel');
  var launcher = root.querySelector('.assistant-launcher');
  var closeBtn = root.querySelector('.assistant-close');
  var resetBtn = root.querySelector('.assistant-reset');
  var log = root.querySelector('.assistant-log');
  var form = root.querySelector('.assistant-form');
  var input = root.querySelector('.assistant-input');
  var sendBtn = root.querySelector('.assistant-send');
  var modeLabel = root.querySelector('[data-mode-label]');
  var csrfInput = root.querySelector('input[name="csrfmiddlewaretoken"]');
  var loaded = false;
  var busy = false;

  function csrf() { return csrfInput ? csrfInput.value : ''; }

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) { node.className = className; }
    if (text !== undefined) { node.textContent = text; }
    return node;
  }

  function setMode(mode) {
    if (!modeLabel) { return; }
    modeLabel.textContent = mode === 'llm' ? 'متصل به مدل زبانی' : 'حالت نمایشی محلی (بدون مدل زبانی)';
    modeLabel.className = 'assistant-mode ' + (mode === 'llm' ? 'mode-llm' : 'mode-demo');
  }

  function scrollDown() { log.scrollTop = log.scrollHeight; }

  function safeInternalUrl(url) {
    return typeof url === 'string' && url.charAt(0) === '/' && url.charAt(1) !== '/';
  }

  function renderCard(card) {
    var link = el('a', 'assistant-card');
    if (safeInternalUrl(card.url)) { link.setAttribute('href', card.url); }
    if (card.image_url && (safeInternalUrl(card.image_url) || /^https?:\/\//.test(card.image_url))) {
      var img = el('img');
      img.setAttribute('src', card.image_url);
      img.setAttribute('alt', card.image_alt || card.name);
      img.setAttribute('loading', 'lazy');
      img.setAttribute('width', '56');
      img.setAttribute('height', '70');
      link.appendChild(img);
    }
    var body = el('span', 'assistant-card-body');
    body.appendChild(el('strong', '', card.name));
    body.appendChild(el('small', '', (card.brand ? card.brand + ' · ' : '') + card.category));
    var price = el('span', 'assistant-card-price', card.price_display + ' تومان');
    if (card.old_price_display) { price.appendChild(el('del', '', ' ' + card.old_price_display)); }
    body.appendChild(price);
    body.appendChild(el('span', card.in_stock ? 'stock-yes' : 'stock-no', card.in_stock ? 'موجود' : 'ناموجود'));
    link.appendChild(body);
    return link;
  }

  function addMessage(role, text, products, notices) {
    var bubble = el('div', 'assistant-msg assistant-' + role);
    String(text).split('\n').forEach(function (line) {
      if (line.trim()) { bubble.appendChild(el('p', '', line)); }
    });
    (notices || []).forEach(function (note) { bubble.appendChild(el('p', 'assistant-notice', note)); });
    if (products && products.length) {
      var wrap = el('div', 'assistant-cards');
      products.forEach(function (card) { wrap.appendChild(renderCard(card)); });
      bubble.appendChild(wrap);
    }
    log.appendChild(bubble);
    scrollDown();
    return bubble;
  }

  function showTyping() {
    var node = el('div', 'assistant-msg assistant-bot assistant-typing');
    node.setAttribute('aria-label', 'دستیار در حال نوشتن است');
    node.appendChild(el('span', 'dot')); node.appendChild(el('span', 'dot')); node.appendChild(el('span', 'dot'));
    log.appendChild(node);
    scrollDown();
    return node;
  }

  function welcome() {
    addMessage('bot', 'سلام! من دستیار خرید هلسین هستم. می‌توانم محصول پیشنهاد بدهم، چند محصول را مقایسه کنم، قیمت و موجودی را بگویم و درباره‌ٔ ارسال یا مراحل خرید راهنمایی کنم.');
  }

  function loadHistory() {
    if (loaded) { return Promise.resolve(); }
    loaded = true;
    return fetch(root.dataset.historyUrl, { credentials: 'same-origin', headers: { 'Accept': 'application/json' } })
      .then(function (r) { return r.json(); })
      .then(function (data) {
        setMode(data.mode);
        if (data.max_chars) { input.setAttribute('maxlength', String(data.max_chars)); }
        if (!data.messages.length) { welcome(); return; }
        data.messages.forEach(function (m) { addMessage(m.role === 'user' ? 'user' : 'bot', m.content, m.products); });
      })
      .catch(function () { setMode('demo'); welcome(); });
  }

  function send(text) {
    if (busy || !text.trim()) { return; }
    busy = true;
    sendBtn.disabled = true;
    addMessage('user', text);
    var typing = showTyping();
    fetch(root.dataset.chatUrl, {
      method: 'POST', credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json', 'Accept': 'application/json', 'X-CSRFToken': csrf() },
      body: JSON.stringify({ message: text })
    }).then(function (response) {
      return response.json().catch(function () { return {}; }).then(function (data) { return { ok: response.ok, status: response.status, data: data }; });
    }).then(function (result) {
      typing.remove();
      if (result.ok) {
        setMode(result.data.mode);
        addMessage('bot', result.data.reply, result.data.products, result.data.notices);
      } else {
        var msg = result.data.error || 'مشکلی پیش آمد. دوباره تلاش کن.';
        addMessage('bot', msg).classList.add('assistant-error');
      }
    }).catch(function () {
      typing.remove();
      addMessage('bot', 'ارتباط با سرور برقرار نشد. اتصال اینترنت را بررسی کن و دوباره تلاش کن.').classList.add('assistant-error');
    }).then(function () {
      busy = false; sendBtn.disabled = false; input.focus();
    });
  }

  function open() {
    panel.hidden = false;
    if (launcher) { launcher.setAttribute('aria-expanded', 'true'); }
    loadHistory().then(function () { input.focus(); });
  }
  function close() {
    panel.hidden = true;
    if (launcher) { launcher.setAttribute('aria-expanded', 'false'); launcher.focus(); }
  }

  if (launcher) { launcher.addEventListener('click', function () { if (panel.hidden) { open(); } else { close(); } }); }
  if (closeBtn) { closeBtn.addEventListener('click', close); }
  root.addEventListener('keydown', function (e) { if (e.key === 'Escape' && !inline && !panel.hidden) { close(); } });

  form.addEventListener('submit', function (e) {
    e.preventDefault();
    var text = input.value;
    input.value = '';
    send(text);
  });
  input.addEventListener('keydown', function (e) {
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); form.requestSubmit(); }
  });
  root.querySelectorAll('.assistant-chip').forEach(function (chip) {
    chip.addEventListener('click', function () { send(chip.dataset.text); });
  });
  resetBtn.addEventListener('click', function () {
    fetch(root.dataset.resetUrl, { method: 'POST', credentials: 'same-origin', headers: { 'X-CSRFToken': csrf() } })
      .then(function () { log.textContent = ''; welcome(); })
      .catch(function () { addMessage('bot', 'پاک‌کردن گفتگو انجام نشد. دوباره تلاش کن.').classList.add('assistant-error'); });
  });

  if (inline) { open(); }
})();
