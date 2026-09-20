/* panels/email.js — MAIL tab. Read-only summary via REST; composing and
   sending stay a chat/voice interaction (the compose-then-confirm flow
   needs a real back-and-forth, which a tile grid can't express safely). */
(function (global) {
  'use strict';

  function esc(s) {
    return String(s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  }

  async function refresh(api) {
    const el = document.getElementById('mailContent');
    if (!el) return;
    try {
      const data = await api.get('/api/email/summary');
      if (!data.configured) {
        el.innerHTML = '<div class="panel-empty">Email isn’t configured.<br>Set EMAIL_ADDRESS and EMAIL_APP_PASSWORD in the .env file.</div>';
        return;
      }
      if (data.error) {
        el.innerHTML = '<div class="panel-error">' + esc(data.error) + '</div>';
        return;
      }
      if (!data.count) {
        el.innerHTML = '<div class="panel-empty">No unread email.</div>' +
          '<div class="panel-hint">Say "check my email" any time, or "email x@y.com saying …" to compose.</div>';
        return;
      }
      el.innerHTML = '<div class="sec-title">' + data.count + ' UNREAD</div>' +
        data.items.map((i) => `
          <div class="item-row"><div class="item-main">
            <div class="item-title">${esc(i.subject)}</div>
            <div class="item-meta">${esc(i.from)}</div>
          </div></div>`).join('') +
        '<div class="panel-hint">Say "read my latest email" for the full message, or "email x@y.com saying …" to compose.</div>';
    } catch (e) {
      el.innerHTML = '<div class="panel-error">Could not load email.</div>';
    }
  }

  global.Panels = global.Panels || {};
  global.Panels.email = { refresh };
})(window);
