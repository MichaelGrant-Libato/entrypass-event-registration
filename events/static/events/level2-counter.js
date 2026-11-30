/* Refresh check-in totals while a staff member is scanning. Manual check-in remains functional. */
(() => {
  const el = document.querySelector('[data-l2-counter]');
  if (!el || !window.fetch) return;
  const url = el.dataset.l2Counter;
  const registered = el.querySelector('[data-l2-registered]');
  const checked = el.querySelector('[data-l2-checked]');
  const refresh = async () => {
    if (document.hidden) return;
    try {
      const response = await fetch(url, { credentials: 'same-origin', cache: 'no-store' });
      if (!response.ok) return;
      const data = await response.json();
      if (typeof data.checked_in === 'number' && typeof data.registered === 'number') {
        checked.textContent = data.checked_in;
        registered.textContent = data.registered;
      }
    } catch (_) { /* check-in form remains usable offline or after transient errors */ }
  };
  window.setInterval(refresh, 8000);
})();
