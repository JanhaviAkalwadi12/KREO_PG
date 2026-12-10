import { APP_CONFIG } from './config.js';

export function escapeHtml(str) {
  if (str === null || str === undefined) return '';
  return String(str)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

export function formatINR(amount) {
  const num = Number(amount || 0);
  return new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    maximumFractionDigits: 2,
  }).format(num);
}

export function formatDate(iso) {
  if (!iso) return '-';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return escapeHtml(iso);
  return d.toLocaleDateString('en-IN', { day: '2-digit', month: 'short', year: 'numeric' });
}

export function formatDateTime(iso) {
  if (!iso) return '-';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return escapeHtml(iso);
  return d.toLocaleString('en-IN', {
    day: '2-digit', month: 'short', year: 'numeric',
    hour: '2-digit', minute: '2-digit',
  });
}

export function getCookie(name) {
  const prefix = `${name}=`;
  const parts = document.cookie.split(';');
  for (let p of parts) {
    p = p.trim();
    if (p.startsWith(prefix)) {
      return decodeURIComponent(p.slice(prefix.length));
    }
  }
  return null;
}

export function showToast(message, type = 'info') {
  let stack = document.getElementById('toast-stack');
  if (!stack) {
    stack = document.createElement('div');
    stack.id = 'toast-stack';
    stack.className = 'toast-stack';
    stack.setAttribute('aria-live', 'polite');
    document.body.appendChild(stack);
  }
  const el = document.createElement('div');
  el.className = `toast ${type === 'success' ? 'toast-success' : type === 'error' ? 'toast-error' : ''}`;
  el.textContent = message;
  stack.appendChild(el);
  setTimeout(() => el.remove(), 4200);
}

export async function apiFetch(path, options = {}) {
  const method = (options.method || 'GET').toUpperCase();
  const headers = new Headers(options.headers || {});
  const isFormData = options.body instanceof FormData;

  if (!isFormData && options.body && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }
  if (['POST', 'PUT', 'PATCH', 'DELETE'].includes(method)) {
    const csrf = getCookie('csrf_token');
    if (csrf) headers.set('X-CSRF-Token', csrf);
  }

  const resp = await fetch(`${APP_CONFIG.API_BASE}${path}`, {
    ...options,
    method,
    headers,
    credentials: 'same-origin',
  });

  if (resp.status === 401 && !path.startsWith('/api/auth/login')) {
    if (!window.location.pathname.endsWith('/login.html') && window.location.pathname !== '/') {
      window.location.href = '/login.html';
    }
    throw new Error('Authentication required');
  }

  if (!resp.ok) {
    let errMsg = `Request failed (${resp.status})`;
    let detailObj = null;
    try {
      const data = await resp.json();
      detailObj = data.detail;
      if (typeof data.detail === 'string') errMsg = data.detail;
      else if (data.detail?.message) errMsg = data.detail.message;
      else if (Array.isArray(data.detail)) errMsg = data.detail.map((e) => e.msg).join(', ');
    } catch {
      // ignore parse failure
    }
    const err = new Error(errMsg);
    err.status = resp.status;
    err.detail = detailObj;
    throw err;
  }

  const ctype = resp.headers.get('content-type') || '';
  if (ctype.includes('application/json')) {
    return resp.json();
  }
  return resp;
}

export function statusBadge(statusText) {
  const s = String(statusText || '');
  const l = s.toLowerCase();
  let cls = 'badge-neutral';
  if (['active tenant', 'approved', 'paid', 'verified', 'resolved', 'closed', 'available', 'present', 'completed', 'issued', 'held'].some((k) => l.includes(k))) {
    cls = 'badge-success';
  } else if (['pending', 'under verification', 'in progress', 'reserved', 'notice period', 'partial', 'waiting'].some((k) => l.includes(k))) {
    cls = 'badge-warning';
  } else if (['overdue', 'rejected', 'failed', 'cancelled', 'emergency', 'maintenance', 'absent', 'damaged'].some((k) => l.includes(k))) {
    cls = 'badge-danger';
  } else if (['occupied', 'submitted', 'acknowledged'].some((k) => l.includes(k))) {
    cls = 'badge-info';
  }
  return `<span class="badge ${cls}">${escapeHtml(s)}</span>`;
}

export function initDialogLightDismissFallback() {
  if ('closedBy' in HTMLDialogElement.prototype) return;
  for (const dialog of document.querySelectorAll('dialog[closedby="any"]')) {
    let pressedOutside = false;
    const isOutside = (e) => {
      const r = dialog.getBoundingClientRect();
      return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
    };
    dialog.addEventListener('pointerdown', (e) => { pressedOutside = isOutside(e); });
    dialog.addEventListener('pointerup', (e) => { if (pressedOutside && isOutside(e)) dialog.close(); });
  }
}

export function confirmAction(title, message, confirmLabel = 'Confirm') {
  return new Promise((resolve) => {
    let dlg = document.getElementById('pgms-confirm-dialog');
    if (!dlg) {
      dlg = document.createElement('dialog');
      dlg.id = 'pgms-confirm-dialog';
      dlg.setAttribute('aria-labelledby', 'pgms-confirm-title');
      dlg.innerHTML = `
        <div class="dialog-head"><h1 id="pgms-confirm-title"></h1></div>
        <div class="dialog-body"><p id="pgms-confirm-msg"></p></div>
        <form method="dialog" class="dialog-foot">
          <button type="submit" value="cancel" class="btn btn-outline" autofocus>Cancel</button>
          <button type="submit" value="confirm" id="pgms-confirm-ok" class="btn btn-primary"></button>
        </form>
      `;
      document.body.appendChild(dlg);
    }
    dlg.querySelector('#pgms-confirm-title').textContent = title;
    dlg.querySelector('#pgms-confirm-msg').textContent = message;
    dlg.querySelector('#pgms-confirm-ok').textContent = confirmLabel;
    dlg.returnValue = '';

    const onClose = () => {
      const val = dlg.returnValue === 'confirm';
      dlg.returnValue = '';
      dlg.removeEventListener('close', onClose);
      resolve(val);
    };
    dlg.addEventListener('close', onClose);
    dlg.showModal();
  });
}
