/* panels/smarthome.js — HOME tab. Entity state is pushed live over the
   existing /telemetry socket (2s cadence, cached server-side) rather
   than its own REST poll, to keep the connection count low. Tapping a
   tile sends a plain-language command through api.submit(), so every
   safety gate (JARVIS_ALLOW_SMARTHOME / _LOCKS) still applies exactly
   as it does from voice or typing. */
(function (global) {
  'use strict';

  function esc(s) {
    return String(s).replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  }

  let configured = null; // null = not yet known

  function setConfigured(v) {
    configured = v;
    if (v === false) render(undefined, null);
  }

  function render(entities, api) {
    const el = document.getElementById('homeContent');
    if (!el) return;
    if (configured === false) {
      el.innerHTML = '<div class="panel-empty">Home Assistant isn’t configured.<br>Set HA_BASE_URL and HA_TOKEN in the .env file.</div>';
      return;
    }
    if (!entities) {
      el.innerHTML = '<div class="panel-empty">Waiting for telemetry…</div>';
      return;
    }
    if (!entities.length) {
      el.innerHTML = '<div class="panel-empty">No entities found.</div>';
      return;
    }
    el.innerHTML = '<div class="tile-grid">' + entities.map((e) => {
      const isOn = e.state === 'on' || e.state === 'unlocked';
      return `<button class="tile${isOn ? ' on' : ''}" data-name="${esc(e.friendly_name)}" data-state="${esc(e.state)}">
        <div class="tile-name">${esc(e.friendly_name)}</div>
        <div class="tile-state">${esc((e.state || 'unknown').toUpperCase())}</div>
      </button>`;
    }).join('') + '</div><div class="panel-hint">Tap a tile to toggle it. Locks need extra authorization on top of general smart-home control.</div>';

    if (!api) return;
    el.querySelectorAll('.tile').forEach((btn) => {
      btn.addEventListener('click', () => {
        const name = btn.dataset.name, st = btn.dataset.state;
        if (st === 'locked' || st === 'unlocked') {
          api.submit((st === 'locked' ? 'unlock ' : 'lock ') + name);
        } else {
          api.submit((st === 'on' ? 'turn off ' : 'turn on ') + name);
        }
      });
    });
  }

  global.Panels = global.Panels || {};
  global.Panels.smarthome = { render, setConfigured };
})(window);
