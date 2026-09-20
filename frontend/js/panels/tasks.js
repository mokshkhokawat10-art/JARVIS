/* panels/tasks.js — reminders + to-do + notes tab. Reads via REST
   (backend/memory.py's read-only endpoints); actions (cancel, mark
   done) go through api.submit(), the same chat pipeline typing or
   voice would use, so every safety/dispatch rule stays in one place. */
(function (global) {
  'use strict';

  function esc(s) {
    return String(s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  }
  function fmtWhen(ts) {
    return new Date(ts * 1000).toLocaleString([], { weekday: 'short', hour: '2-digit', minute: '2-digit' });
  }

  function renderReminders(el, items, api) {
    if (!items.length) { el.innerHTML = '<div class="panel-empty">No upcoming reminders.</div>'; return; }
    el.innerHTML = items.map((r) => `
      <div class="item-row">
        <div class="item-main">
          <div class="item-title">${esc(r.text)}</div>
          <div class="item-meta">${fmtWhen(r.due_ts)}${r.recurring ? ' · ' + esc(r.recurring) : ''}</div>
        </div>
        <button class="item-action" data-cancel="${esc(r.text)}">CANCEL</button>
      </div>`).join('');
    el.querySelectorAll('[data-cancel]').forEach((btn) => {
      btn.addEventListener('click', () => {
        btn.disabled = true;
        api.submit('cancel the reminder about ' + btn.dataset.cancel);
      });
    });
  }

  function renderTodos(el, items, api) {
    if (!items.length) { el.innerHTML = '<div class="panel-empty">Nothing on your to-do list.</div>'; return; }
    el.innerHTML = items.map((t) => `
      <div class="item-row">
        <button class="item-check${t.done ? ' done' : ''}" ${t.done ? 'disabled' : ''} data-done="${esc(t.text)}" aria-label="Mark done">
          ${t.done ? '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3"><path d="M5 13l4 4L19 7"/></svg>' : ''}
        </button>
        <div class="item-main"><div class="item-title">${esc(t.text)}</div></div>
      </div>`).join('');
    el.querySelectorAll('[data-done]:not([disabled])').forEach((btn) => {
      btn.addEventListener('click', () => {
        btn.disabled = true;
        api.submit('mark ' + btn.dataset.done + ' done');
      });
    });
  }

  function renderNotes(el, items) {
    if (!items.length) { el.innerHTML = '<div class="panel-empty">No notes yet.</div>'; return; }
    el.innerHTML = items.map((n) => `
      <div class="item-row"><div class="item-main"><div class="item-title">${esc(n.body)}</div></div></div>`).join('');
  }

  async function refresh(api) {
    const remEl = document.getElementById('remindersList');
    const todoEl = document.getElementById('todosList');
    const noteEl = document.getElementById('notesList');
    try {
      const [rem, todos, notes] = await Promise.all([
        api.get('/api/reminders'), api.get('/api/todos'), api.get('/api/notes'),
      ]);
      renderReminders(remEl, rem.reminders, api);
      renderTodos(todoEl, todos.todos, api);
      renderNotes(noteEl, notes.notes);
    } catch (e) {
      remEl.innerHTML = '<div class="panel-error">Could not load tasks.</div>';
      todoEl.innerHTML = ''; noteEl.innerHTML = '';
    }
  }

  global.Panels = global.Panels || {};
  global.Panels.tasks = { refresh };
})(window);
