(() => {
  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)');
  if (reduced.matches || !('IntersectionObserver' in window)) return;

  const seen = new WeakSet();
  const observer = new IntersectionObserver((entries) => {
    for (const entry of entries) {
      if (!entry.isIntersecting) continue;
      entry.target.classList.add('is-visible');
      observer.unobserve(entry.target);
    }
  }, { threshold: 0.08, rootMargin: '0px 0px 40px 0px' });

  function prepare(root) {
    const items = [];
    if (root.matches?.('.panel, .page-heading, .section-title')) items.push(root);
    items.push(...root.querySelectorAll('.panel, .page-heading, .section-title'));
    items.forEach((item, index) => {
      if (seen.has(item)) return;
      seen.add(item);
      item.style.setProperty('--reveal-delay', `${Math.min(index % 3, 2) * 90}ms`);
      item.classList.add('reveal-ready');
      observer.observe(item);
    });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', () => prepare(document), { once: true });
  } else {
    prepare(document);
  }
  document.addEventListener('htmx:afterSwap', (event) => prepare(event.detail.target));
})();
