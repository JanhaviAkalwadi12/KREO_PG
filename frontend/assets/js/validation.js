// Accessible form validation syncing :user-invalid with aria-invalid + polite live region
export function initAccessibleValidation(root = document) {
  const linkError = (el, shown) => {
    const errorId = el.dataset.error;
    if (!errorId) return;
    const ids = (el.getAttribute('aria-describedby') || '')
      .split(/\s+/)
      .filter((id) => id && id !== errorId);
    if (shown) ids.push(errorId);
    if (ids.length) el.setAttribute('aria-describedby', ids.join(' '));
    else el.removeAttribute('aria-describedby');
  };

  let announcer = document.getElementById('pgms-form-announcer');
  if (!announcer) {
    announcer = document.createElement('div');
    announcer.id = 'pgms-form-announcer';
    announcer.setAttribute('aria-live', 'polite');
    announcer.classList.add('visually-hidden');
    document.body.append(announcer);
  }
  let announceTimer;
  let announcedField;

  const flagged = new WeakSet();
  const announced = new WeakSet();
  const supportsUserInvalid = CSS.supports('selector(:user-invalid)');
  const dirtyMap = new WeakMap();

  const announceError = (el) => {
    const errorEl = el.dataset.error ? document.getElementById(el.dataset.error) : null;
    if (!errorEl) return;
    const label = el.labels?.[0]?.textContent?.trim() || '';
    clearTimeout(announceTimer);
    announcer.textContent = '';
    announcedField = el;
    announceTimer = setTimeout(() => {
      announcer.textContent = (label ? `${label}: ` : '') + errorEl.textContent.trim();
    }, 450);
  };

  const syncAria = (el, shouldAnnounce = false) => {
    if (!el.matches?.('input, select, textarea')) return;
    let invalid = false;
    if (supportsUserInvalid) {
      invalid = el.matches(':user-invalid');
    } else {
      const state = dirtyMap.get(el);
      invalid = Boolean(state?.interacted && !el.validity.valid);
      el.classList.toggle('user-invalid-fallback', invalid);
      el.classList.toggle('user-valid-fallback', Boolean(state?.interacted && el.validity.valid));
    }

    if (invalid) {
      if (shouldAnnounce && !announced.has(el)) {
        announceError(el);
        announced.add(el);
      }
      el.setAttribute('aria-invalid', 'true');
      linkError(el, true);
      flagged.add(el);
    } else if (flagged.has(el) || el.getAttribute('aria-invalid') !== 'true') {
      el.setAttribute('aria-invalid', 'false');
      linkError(el, false);
      flagged.delete(el);
      announced.delete(el);
      if (announcedField === el) {
        clearTimeout(announceTimer);
        announcer.textContent = '';
      }
    }
  };

  root.querySelectorAll('input, select, textarea').forEach((el) => syncAria(el));

  root.addEventListener('blur', (e) => {
    if (!supportsUserInvalid && e.target.matches?.('input, select, textarea')) {
      dirtyMap.set(e.target, { interacted: true });
    }
    syncAria(e.target, true);
  }, true);

  root.addEventListener('input', (e) => {
    if (e.target.hasAttribute?.('aria-invalid')) syncAria(e.target);
  });

  root.addEventListener('change', (e) => {
    if (!supportsUserInvalid && e.target.matches?.('input, select, textarea')) {
      dirtyMap.set(e.target, { interacted: true });
    }
    syncAria(e.target, true);
  }, true);

  root.addEventListener('invalid', (e) => {
    if (!supportsUserInvalid) dirtyMap.set(e.target, { interacted: true });
    announced.add(e.target);
    syncAria(e.target);
  }, true);

  root.addEventListener('reset', (e) => {
    setTimeout(() => {
      [...(e.target.elements || [])].forEach((el) => {
        dirtyMap.delete(el);
        el.classList.remove('user-invalid-fallback', 'user-valid-fallback');
        syncAria(el);
      });
    });
  }, true);
}
