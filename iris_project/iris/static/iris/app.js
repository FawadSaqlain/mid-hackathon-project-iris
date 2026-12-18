// Progressive enhancement only; core workflows use standard Django forms.
document.querySelectorAll('form').forEach(form => {
  form.addEventListener('submit', () => {
    const button = form.querySelector('button[type="submit"],button:not([type])');
    if (button && !button.dataset.noBusy) { button.dataset.originalText = button.textContent; button.textContent = 'Working…'; button.disabled = true; }
  });
});
