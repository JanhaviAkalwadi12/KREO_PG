import { apiFetch, escapeHtml, formatDateTime, showToast } from './api.js';

export function initTopbarInteractiveFeatures() {
  initNotificationBell();
  initGlobalSearch();
}

async function initNotificationBell() {
  const badge = document.getElementById('notif-badge');
  const listEl = document.getElementById('notif-popover-list');
  const markAllBtn = document.getElementById('mark-all-read-btn');
  if (!badge || !listEl) return;

  const refresh = async () => {
    try {
      const data = await apiFetch('/api/notifications?limit=12');
      if (data.unread_count > 0) {
        badge.textContent = data.unread_count > 99 ? '99+' : String(data.unread_count);
        badge.hidden = false;
      } else {
        badge.hidden = true;
      }

      if (!data.items.length) {
        listEl.innerHTML = '<div class="empty-state"><strong>No notifications</strong>You are all caught up.</div>';
        return;
      }

      listEl.innerHTML = data.items.map((n) => `
        <div class="search-result-item" style="border-block-end:1px solid var(--border-subtle);${n.is_read ? 'opacity:0.7;' : 'font-weight:600;'}">
          <div class="flex-between">
            <span>${escapeHtml(n.title)}</span>
            ${n.is_read ? '' : `<button type="button" class="btn btn-sm btn-outline" data-mark-read="${n.id}">Read</button>`}
          </div>
          <div class="hint">${escapeHtml(n.message)}</div>
          <div class="hint">${formatDateTime(n.created_at)}</div>
        </div>
      `).join('');
    } catch {
      // ignore background poll failures
    }
  };

  listEl.addEventListener('click', async (e) => {
    const btn = e.target.closest('[data-mark-read]');
    if (!btn) return;
    await apiFetch(`/api/notifications/${btn.dataset.markRead}/read`, { method: 'POST' });
    await refresh();
  });

  if (markAllBtn) {
    markAllBtn.addEventListener('click', async () => {
      await apiFetch('/api/notifications/read-all', { method: 'POST' });
      showToast('All notifications marked as read.', 'success');
      await refresh();
    });
  }

  await refresh();
  setInterval(refresh, 45000);
}

function initGlobalSearch() {
  const input = document.getElementById('global-search-input');
  const panel = document.getElementById('global-search-results');
  if (!input || !panel) return;

  let timer;
  input.addEventListener('input', () => {
    clearTimeout(timer);
    const q = input.value.trim();
    if (!q) {
      panel.hidden = true;
      panel.innerHTML = '';
      return;
    }
    timer = setTimeout(async () => {
      try {
        const res = await apiFetch(`/api/search?q=${encodeURIComponent(q)}`);
        const sections = [
          ['Guests', res.guests],
          ['Rooms', res.rooms],
          ['Receipts', res.receipts],
          ['Complaints', res.complaints],
        ].filter(([, items]) => items && items.length > 0);

        if (!sections.length) {
          panel.innerHTML = '<div class="hint" style="padding:0.5rem;">No matching records found.</div>';
        } else {
          panel.innerHTML = sections.map(([label, items]) => `
            <div class="hint" style="padding:0.35rem 0.5rem;font-weight:700;">${escapeHtml(label)}</div>
            ${items.map((it) => `<a class="search-result-item" href="${escapeHtml(it.url)}">${escapeHtml(it.label)}</a>`).join('')}
          `).join('');
        }
        panel.hidden = false;
      } catch {
        panel.hidden = true;
      }
    }, 260);
  });

  document.addEventListener('click', (e) => {
    if (!e.target.closest('.global-search')) {
      panel.hidden = true;
    }
  });
}
