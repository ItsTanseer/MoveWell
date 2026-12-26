document.addEventListener('submit', function (event) {
  const form = event.target.closest('[data-planning-form]');
  if (!form) return;
  form.querySelector('button[type="submit"]').disabled = true;
  form.querySelector('.planning-wait').hidden = false;
});
window.addEventListener('pageshow', function () {
  document.querySelectorAll('[data-planning-form]').forEach(function (form) {
    form.querySelector('button[type="submit"]').disabled = false;
    form.querySelector('.planning-wait').hidden = true;
  });
});
