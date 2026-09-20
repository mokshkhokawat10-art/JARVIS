/* panels/calendar.js — CALENDAR tab. Read-only agenda via REST; the
   feed itself is read-only end to end (no OAuth, no event creation). */
(function (global) {
  'use strict';

  function esc(s) {
    return String(s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  }
  function fmtTime(iso) {
    return new Date(iso).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  }
  function renderList(events) {
    if (!events.length) return '<div class="panel-empty">Nothing scheduled.</div>';
    return events.map((e) => `
      <div class="item-row"><div class="item-main">
        <div class="item-title">${esc(e.summary)}</div>
        <div class="item-meta">${fmtTime(e.start)}</div>
      </div></div>`).join('');
  }

  async function refresh(api) {
    const el = document.getElementById('calendarContent');
    if (!el) return;
    try {
      const data = await api.get('/api/calendar/agenda');
      if (!data.configured) {
        el.innerHTML = '<div class="panel-empty">Calendar isn’t connected.<br>Set CALENDAR_ICS_URL in the .env file.</div>';
        return;
      }
      if (data.error) {
        el.innerHTML = '<div class="panel-error">' + esc(data.error) + '</div>';
        return;
      }
      el.innerHTML =
        '<div class="sec-title">TODAY</div>' + renderList(data.today) +
        '<div class="sec-title">TOMORROW</div>' + renderList(data.tomorrow) +
        '<div class="panel-hint">Say "what\'s on my calendar" or "am I free at 3pm?"</div>';
    } catch (e) {
      el.innerHTML = '<div class="panel-error">Could not load calendar.</div>';
    }
  }

  global.Panels = global.Panels || {};
  global.Panels.calendar = { refresh };
})(window);
