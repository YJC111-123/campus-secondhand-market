/* 校园二手交易平台 · 轻量交互脚本（不改变任何业务逻辑） */
(function () {
  'use strict';

  // 移动端导航展开 / 收起
  var toggle = document.querySelector('[data-nav-toggle]');
  var links = document.getElementById('nav-links');
  if (toggle && links) {
    toggle.addEventListener('click', function () {
      links.classList.toggle('is-open');
      toggle.setAttribute('aria-expanded', links.classList.contains('is-open') ? 'true' : 'false');
    });
    links.addEventListener('click', function (e) {
      if (e.target.tagName === 'A' && window.innerWidth <= 768) {
        links.classList.remove('is-open');
      }
    });
  }

  // 图片加载失败统一回退到占位图（兜底，模板里也有 onerror）
  var placeholder = '/static/img/placeholder.svg';
  document.addEventListener('error', function (e) {
    var el = e.target;
    if (el && el.tagName === 'IMG' && !el.dataset.fallback) {
      el.dataset.fallback = '1';
      el.src = placeholder;
    }
  }, true);

  // 提示条自动淡出，也可点击关闭
  function dismiss(flash) {
    if (!flash) return;
    flash.classList.add('is-leaving');
    setTimeout(function () { flash.remove(); }, 220);
  }
  document.querySelectorAll('.flash').forEach(function (flash) {
    setTimeout(function () { dismiss(flash); }, 4200);
    flash.addEventListener('click', function () { dismiss(flash); });
  });

  // ------------------------------------------------------------------
  // AI 智能导购助手：打开/关闭、消息收发、商品卡片渲染
  // ------------------------------------------------------------------
  var fab = document.getElementById('chat-fab');
  var panel = document.getElementById('chat-panel');
  var closeBtn = document.getElementById('chat-close');
  var form = document.getElementById('chat-form');
  var input = document.getElementById('chat-input');
  var sendBtn = document.getElementById('chat-send');
  var body = document.getElementById('chat-body');
  var busy = false;

  function setOpen(open) {
    if (!panel || !fab) return;
    panel.classList.toggle('is-open', open);
    fab.classList.toggle('is-open', open);
    panel.setAttribute('aria-hidden', open ? 'false' : 'true');
    fab.setAttribute('aria-expanded', open ? 'true' : 'false');
    if (open) {
      body.scrollTop = body.scrollHeight;
      setTimeout(function () { input && input.focus(); }, 260);
    }
  }
  if (fab) fab.addEventListener('click', function () { setOpen(true); });
  if (closeBtn) closeBtn.addEventListener('click', function () { setOpen(false); });
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape' && panel && panel.classList.contains('is-open')) setOpen(false);
  });

  function scrollBottom() { body.scrollTop = body.scrollHeight; }

  function escapeHtml(s) {
    return String(s == null ? '' : s)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }

  function addBubble(text, who, isError) {
    var wrap = document.createElement('div');
    wrap.className = 'chat-msg ' + who;
    var bubble = document.createElement('div');
    bubble.className = 'chat-bubble' + (isError ? ' chat-error' : '');
    bubble.innerHTML = text;
    wrap.appendChild(bubble);
    body.appendChild(wrap);
    scrollBottom();
    return wrap;
  }

  function addTyping() {
    var wrap = document.createElement('div');
    wrap.className = 'chat-msg bot';
    wrap.innerHTML = '<div class="chat-bubble"><span class="chat-typing"><i></i><i></i><i></i></span></div>';
    body.appendChild(wrap);
    scrollBottom();
    return wrap;
  }

  function addCards(products) {
    if (!products || !products.length) return;
    var box = document.createElement('div');
    box.className = 'chat-cards';
    products.forEach(function (p) {
      var a = document.createElement('a');
      a.className = 'chat-card';
      a.href = '/item/' + p.id;
      a.innerHTML =
        '<img src="' + escapeHtml(p.image_url || placeholder) + '" alt="" ' +
        'onerror="this.onerror=null;this.src=\'' + placeholder + '\'">' +
        '<div class="chat-card-info">' +
        '<div class="chat-card-title">' + escapeHtml(p.title) + '</div>' +
        '<div class="chat-card-meta">' + escapeHtml(p.category || '商品') +
        ' · ' + escapeHtml(p.seller || '同学') + '</div>' +
        '</div><div class="chat-card-price">¥' + Number(p.price).toFixed(2) + '</div>';
      box.appendChild(a);
    });
    body.appendChild(box);
    scrollBottom();
  }

  function sendMessage(text) {
    text = (text || '').trim();
    if (!text || busy) return;
    busy = true;
    sendBtn.disabled = true;
    addBubble(escapeHtml(text), 'user');
    input.value = '';
    var typing = addTyping();

    fetch('/api/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ message: text })
    })
      .then(function (r) {
        if (!r.ok) throw new Error('HTTP ' + r.status);
        return r.json();
      })
      .then(function (data) {
        typing.remove();
        if (data.error) {
          addBubble('⚠ ' + escapeHtml(data.error), 'bot', true);
        } else {
          addBubble(escapeHtml(data.reply || '').replace(/\n/g, '<br>'), 'bot');
          addCards(data.products);
        }
      })
      .catch(function (err) {
        typing.remove();
        addBubble('网络开小差了（' + escapeHtml(err.message) + '），请稍后再试～', 'bot', true);
      })
      .finally(function () {
        busy = false;
        sendBtn.disabled = false;
        input.focus();
      });
  }

  if (form) form.addEventListener('submit', function (e) {
    e.preventDefault();
    sendMessage(input.value);
  });
  document.querySelectorAll('.chat-quick button').forEach(function (b) {
    b.addEventListener('click', function () { sendMessage(b.getAttribute('data-q')); });
  });
})();
