import { apiFetch, escapeHtml } from './api.js';
import { initAppShell } from './dashboard.js';

document.addEventListener('DOMContentLoaded', async () => {
  const me = await initAppShell({
    expectedRole: 'ADMIN',
    pageTitle: 'Reports & Analytics',
    breadcrumb: 'Admin / Insights',
  });
  if (!me) return;

  const getQuery = () => {
    const q = new URLSearchParams();
    q.set('report_type', document.getElementById('rep-type').value);
    const df = document.getElementById('rep-from').value;
    const dt = document.getElementById('rep-to').value;
    const gc = document.getElementById('rep-guest').value.trim();
    const rm = document.getElementById('rep-room').value.trim();
    if (df) q.set('date_from', df);
    if (dt) q.set('date_to', dt);
    if (gc) q.set('guest_code', gc);
    if (rm) q.set('room_number', rm);
    return q;
  };

  const preview = async () => {
    const q = getQuery();
    const data = await apiFetch(`/api/reports/preview?${q.toString()}`);
    document.getElementById('rep-title').textContent = `${data.title} (${data.count} rows)`;
    document.getElementById('rep-head').innerHTML = `<tr>${data.headers.map((h) => `<th>${escapeHtml(h)}</th>`).join('')}</tr>`;
    document.getElementById('rep-body').innerHTML = data.rows.length
      ? data.rows.map((r) => `<tr>${r.map((c, idx) => `<td data-label="${escapeHtml(data.headers[idx] || '')}">${escapeHtml(c)}</td>`).join('')}</tr>`).join('')
      : `<tr><td colspan="${data.headers.length}" class="empty-state">No records match these filters.</td></tr>`;
  };

  document.getElementById('report-filter-form')?.addEventListener('submit', (e) => {
    e.preventDefault();
    preview();
  });

  ['csv', 'xlsx', 'pdf'].forEach((fmt) => {
    document.getElementById(`export-${fmt}-btn`)?.addEventListener('click', () => {
      const q = getQuery();
      q.set('fmt', fmt);
      window.open(`/api/reports/export?${q.toString()}`, '_blank');
    });
  });

  await preview();
});
