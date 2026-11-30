/* EntryPass upcoming-event preview: rotates in place, keeps the event list unchanged. */
(() => {
    'use strict';
    const root = document.querySelector('[data-featured-carousel]');
    if (!root) return;
    const slides = Array.from(root.querySelectorAll('[data-featured-slide]'));
    if (slides.length < 2) return; // No autoplay or controls for one event.

    const controls = root.querySelector('[data-featured-controls]');
    const previous = root.querySelector('[data-featured-previous]');
    const next = root.querySelector('[data-featured-next]');
    const counter = root.querySelector('[data-featured-counter]');
    const viewLink = root.querySelector('[data-featured-link]');
    if (!controls || !previous || !next || !counter || !viewLink) return;
    controls.hidden = false;

    const INTERVAL_MS = 4500;
    const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)');
    let current = 0;
    let pausedOnHover = false;
    let timer = null;

    function show(index) {
        current = (index + slides.length) % slides.length;
        slides.forEach((slide, i) => {
            const selected = i === current;
            slide.hidden = !selected;
            slide.classList.toggle('is-active', selected);
            slide.setAttribute('aria-hidden', String(!selected));
        });
        counter.textContent = `${current + 1} / ${slides.length}`;
        viewLink.href = slides[current].dataset.eventUrl;
    }

    function shouldPause() {
        return pausedOnHover || root.contains(document.activeElement)
            || document.hidden || reducedMotion.matches;
    }
    function syncTimer() {
        if (timer !== null) { window.clearInterval(timer); timer = null; }
        if (!shouldPause()) {
            timer = window.setInterval(() => show(current + 1), INTERVAL_MS);
        }
    }
    function change(delta) { show(current + delta); syncTimer(); }

    previous.addEventListener('click', () => change(-1));
    next.addEventListener('click', () => change(1));
    root.addEventListener('mouseenter', () => { pausedOnHover = true; syncTimer(); });
    root.addEventListener('mouseleave', () => { pausedOnHover = false; syncTimer(); });
    root.addEventListener('focusin', syncTimer);
    root.addEventListener('focusout', () => window.setTimeout(syncTimer, 0));
    document.addEventListener('visibilitychange', syncTimer);
    if (typeof reducedMotion.addEventListener === 'function') {
        reducedMotion.addEventListener('change', syncTimer);
    } else if (typeof reducedMotion.addListener === 'function') {
        reducedMotion.addListener(syncTimer);
    }
    show(0);
    syncTimer();
})();
