/* Small progressive enhancements. No tracking, third-party services, or JS-only navigation. */
(() => {
  'use strict';
  const menuButton = document.querySelector('[data-menu-toggle]');
  const menu = document.getElementById('primary-navigation');
  if (menuButton && menu) {
    const setOpen = (isOpen) => {
      menu.classList.toggle('is-open', isOpen);
      menuButton.setAttribute('aria-expanded', String(isOpen));
    };
    menuButton.addEventListener('click', () => setOpen(menuButton.getAttribute('aria-expanded') !== 'true'));
    menu.addEventListener('click', (e) => { if (e.target.closest('a')) setOpen(false); });
    document.addEventListener('keydown', (e) => { if (e.key === 'Escape') setOpen(false); });
  }
  document.querySelectorAll('[data-toggle-password]').forEach((button) => {
    button.addEventListener('click', () => {
      const input = button.parentElement.querySelector('input');
      if (!input) return;
      const reveal = input.type === 'password';
      input.type = reveal ? 'text' : 'password';
      button.textContent = reveal ? 'Hide' : 'Show';
      button.setAttribute('aria-pressed', String(reveal));
      button.setAttribute('aria-label', reveal ? 'Hide password' : 'Show password');
    });
  });
  document.querySelectorAll('[data-copy-target]').forEach((button) => {
    button.addEventListener('click', async () => {
      const id = button.getAttribute('data-copy-target');
      const target = document.getElementById(id);
      if (!target) return;
      const original = button.textContent;
      try {
        await navigator.clipboard.writeText(target.textContent.trim());
        button.textContent = 'Copied!';
      } catch (_) {
        button.textContent = 'Select code to copy';
      }
      setTimeout(() => { button.textContent = original; }, 2300);
    });
  });
  document.querySelectorAll('[data-print-ticket]').forEach(button => button.addEventListener('click', () => window.print()));
  document.querySelectorAll('[data-loading-form]').forEach(form => {
    form.addEventListener('submit', () => form.classList.add('is-submitting'));
  });
})();
