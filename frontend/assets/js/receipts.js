import { apiFetch, escapeHtml, formatDateTime, formatINR, showToast, statusBadge } from './api.js';
import { initAppShell } from './dashboard.js';

document.addEventListener('DOMContentLoaded', async () => {
  const role = document.body.dataset.role || 'ADMIN';
  const me = await initAppShell({
    expectedRole: role,
    pageTitle: role === 'ADMIN' ? 'Receipts & Invoices' : 'Download Receipts',
    breadcrumb: role === 'ADMIN' ? 'Admin / Finance' : 'Guest Portal',
  });
  if (!me) return;

  await loadReceipts(role);
  document.getElementById('receipt-filter-form')?.addEventListener('submit', (e) => {
    e.preventDefault();
    loadReceipts(role);
  });
});

async function loadReceipts(role) {
  const tbody = document.getElementById('receipts-body');
  const gc = document.getElementById('f-rcp-guest')?.value.trim();
  const url = gc ? `/api/receipts?guest_code=${encodeURIComponent(gc)}` : '/api/receipts';
  const rows = await apiFetch(url);

  tbody.innerHTML = rows.length ? rows.map((r) => `
    <tr>
      <td data-label="Receipt #"><strong>${escapeHtml(r.receipt_number)}</strong></td>
      <td data-label="Guest">${escapeHtml(r.guest_code)} - ${escapeHtml(r.guest_name)}</td>
      <td data-label="Period">${escapeHtml(r.payment_period)}<div class="hint">Room ${escapeHtml(r.room_number || '-')}</div></td>
      <td data-label="Amount Paid"><strong>${formatINR(r.amount_paid)}</strong><div class="hint">Bal: ${formatINR(r.remaining_balance)}</div></td>
      <td data-label="Mode">${escapeHtml(r.payment_mode)}<div class="hint">${formatDateTime(r.issued_at)}</div></td>
      <td data-label="Status">${statusBadge(r.status)}</td>
      <td data-label="Actions">
        <div class="flex-row">
          <a class="btn btn-sm btn-primary" href="/api/receipts/${r.id}/pdf" target="_blank">PDF</a>
          <button type="button" class="btn btn-sm btn-outline" data-email-rcp="${r.id}">Email</button>
          ${role === 'ADMIN' && r.status === 'Issued' ? `<button type="button" class="btn btn-sm btn-danger" data-cancel-rcp="${r.id}">Cancel</button>` : ''}
        </div>
      </td>
    </tr>
  `).join('') : '<tr><td colspan="7" class="empty-state"><strong>No receipts available</strong>Verified rent payments automatically generate PDF receipts here.</td></tr>';

  tbody.onclick = async (e) => {
    const emailBtn = e.target.closest('[data-email-rcp]');
    if (emailBtn) {
      const res = await apiFetch(`/api/receipts/${emailBtn.dataset.emailRcp}/email`, { method: 'POST' });
      showToast(`${res.status}: ${res.detail}`, res.status === 'Sent' ? 'success' : 'info');
    }
    const cancelBtn = e.target.closest('[data-cancel-rcp]');
    if (cancelBtn) {
      const reason = window.prompt('Enter cancellation reason (audit trail requires >= 5 chars):');
      if (!reason || reason.trim().length < 5) return;
      await apiFetch(`/api/receipts/${cancelBtn.dataset.cancelRcp}/cancel`, {
        method: 'POST',
        body: JSON.stringify({ reason: reason.trim() }),
      });
      showToast('Receipt cancelled with audit log', 'success');
      await loadReceipts(role);
    }
  };
}
