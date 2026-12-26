(() => {
  const easeTime = 1000;
  const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)');

  function storageKey(nav) {
    return `movewell-nav:${nav.dataset.navGroup}:${nav.dataset.moveId || 'global'}`;
  }

  function boundsWithin(nav, element) {
    const outer = nav.getBoundingClientRect();
    const inner = element.getBoundingClientRect();
    return {
      left: inner.left - outer.left + nav.scrollLeft,
      top: inner.top - outer.top + nav.scrollTop,
      width: inner.width,
      height: inner.height,
    };
  }

  function place(marker, bounds) {
    marker.style.left = `${bounds.left}px`;
    marker.style.top = `${bounds.top}px`;
    marker.style.width = `${bounds.width}px`;
    marker.style.height = `${bounds.height}px`;
  }

  function showActiveTab(nav, active) {
    if (nav.dataset.navGroup !== 'move') return;
    const viewport = nav.getBoundingClientRect();
    const tab = active.getBoundingClientRect();
    if (tab.left < viewport.left || tab.right > viewport.right) {
      nav.scrollLeft += tab.left - viewport.left - (viewport.width - tab.width) / 2;
    }
  }

  function initialize(nav) {
    const active = nav.querySelector('a.is-active');
    const marker = nav.querySelector('.nav-highlight');
    if (!active || !marker) return;

    showActiveTab(nav, active);
    const destination = boundsWithin(nav, active);
    let previous = null;
    try {
      previous = JSON.parse(sessionStorage.getItem(storageKey(nav)) || 'null');
      sessionStorage.removeItem(storageKey(nav));
    } catch (_) { /* Navigation works without session storage. */ }
    const canShift = previous && previous.path === location.pathname &&
      Date.now() - previous.time < 12000 &&
      Math.abs(previous.viewportWidth - innerWidth) < 20 && !reducedMotion.matches;

    marker.style.transition = 'none';
    place(marker, canShift ? previous.bounds : destination);
    nav.classList.add('nav-animated');
    marker.getBoundingClientRect();
    if (canShift) {
      requestAnimationFrame(() => requestAnimationFrame(() => {
        marker.style.transition = '';
        marker.classList.add('is-shifting');
        place(marker, destination);
        setTimeout(() => marker.classList.remove('is-shifting'), easeTime);
      }));
    } else {
      marker.style.transition = '';
    }

    nav.addEventListener('click', (event) => {
      const link = event.target.closest('a[href]');
      if (!link || link.classList.contains('is-active') || event.button !== 0 ||
          event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
      const target = new URL(link.href);
      if (target.origin !== location.origin) return;
      try {
        sessionStorage.setItem(storageKey(nav), JSON.stringify({
          path: target.pathname,
          bounds: boundsWithin(nav, active),
          viewportWidth: innerWidth,
          time: Date.now(),
        }));
      } catch (_) { /* The active state still works without animation. */ }
    });

    let resizeFrame = 0;
    window.addEventListener('resize', () => {
      cancelAnimationFrame(resizeFrame);
      resizeFrame = requestAnimationFrame(() => {
        showActiveTab(nav, active);
        marker.style.transition = 'none';
        place(marker, boundsWithin(nav, active));
        marker.getBoundingClientRect();
        marker.style.transition = '';
      });
    });
  }

  document.querySelectorAll('[data-nav-group]').forEach(initialize);
})();
