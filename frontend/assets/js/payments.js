import { apiFetch, escapeHtml, formatDate, formatINR, showToast, statusBadge } from './api.js';
import { initAppShell } from './dashboard.js';

document.addEventListener('DOMContentLoaded', async () => {
  const me = await initAppShell({
    expectedRole: 'ADMIN',
    pageTitle: 'Payment Management',
    breadcrumb: 'Admin / Finance',
  });
  if (!me) return;

  const dateInp = document.getElementById('pay-date');
  if (dateInp && !dateInp.value) dateInp.value = new Date().toISOString().slice(0, 10);

  const guests = await apiFetch('/api/guests?page_size=200');
  const gSel = document.getElementById('pay-guest-id');
  if (gSel) {
    gSel.innerHTML = guests.items.map((g) => `<option value="${g.id}">${escapeHtml(g.guest_code)} - ${escapeHtml(g.full_name)}</option>`).join('');
    gSel.addEventListener('change', () => loadGuestOpenInvoices(gSel.value));
    if (guests.items.length) await loadGuestOpenInvoices(guests.items[0].id);
  }

  document.getElementById('record-payment-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const invVal = document.getElementById('pay-invoice-id').value;
    const res = await apiFetch('/api/payments', {
      method: 'POST',
      body: JSON.stringify({
        guest_id: Number(gSel.value),
        invoice_id: invVal ? Number(invVal) : null,
        payment_type: document.getElementById('pay-type').value,
        amount: Number(document.getElementById('pay-amount').value),
        payment_mode: document.getElementById('pay-mode').value,
        reference_number: document.getElementById('pay-ref').value.trim() || null,
        payment_date: document.getElementById('pay-date').value,
        verify_immediately: document.getElementById('pay-verify-now').checked,
        notes: document.getElementById('pay-notes').value.trim() || null,
      }),
    });
    showToast(`Payment ${res.payment_code} (${res.status}) saved`, 'success');
    e.target.reset();
    if (dateInp) dateInp.value = new Date().toISOString().slice(0, 10);
    await loadPayments();
  });

  document.getElementById('pay-filter-form')?.addEventListener('submit', (e) => {
    e.preventDefault();
    loadPayments();
  });

  await loadPayments();
});

async function loadGuestOpenInvoices(guestId) {
  const sel = document.getElementById('pay-invoice-id');
  if (!sel || !guestId) return;
  const prof = await apiFetch(`/api/guests/${guestId}/full-profile`);
  const open = prof.invoices.filter((i) => i.balance_due > 0);
  sel.innerHTML = `<option value="">-- General / Advance --</option>` + open.map((i) =>
    `<option value="${i.id}">${escapeHtml(i.invoice_number)} (${escapeHtml(i.billing_month)} • Bal ${formatINR(i.balance_due)})</option>`
  ).join('');
}

async function loadPayments() {
  const tbody = document.getElementById('payments-body');
  const q = new URLSearchParams();
  const st = document.getElementById('f-pay-status')?.value;
  const md = document.getElementById('f-pay-mode')?.value;
  const gc = document.getElementById('f-pay-guest')?.value.trim();
  if (st) q.set('status_filter', st);
  if (md) q.set('payment_mode', md);
  if (gc) q.set('guest_code', gc);

  const rows = await apiFetch(`/api/payments?${q.toString()}`);
  tbody.innerHTML = rows.length ? rows.map((p) => `
    <tr>
      <td data-label="Payment Code"><strong>${escapeHtml(p.payment_code)}</strong><div class="hint">${escapeHtml(p.reference_number || '-')}</div></td>
      <td data-label="Guest">${escapeHtml(p.guest_code)} - ${escapeHtml(p.guest_name)}</td>
      <td data-label="Type / Mode">${escapeHtml(p.payment_type)} • ${escapeHtml(p.payment_mode)}</td>
      <td data-label="Date">${formatDate(p.payment_date)}</td>
      <td data-label="Amount"><strong>${formatINR(p.amount)}</strong></td>
      <td data-label="Status">${statusBadge(p.status)}</td>
      <td data-label="Actions">
        ${p.status === 'Pending Verification' ? `
          <div class="flex-row">
            <button type="button" class="btn btn-sm btn-success" data-verify-pay="${p.id}">Verify & Receipt</button>
            <button type="button" class="btn btn-sm btn-danger" data-reject-pay="${p.id}">Reject</button>
          </div>
        ` : '-'}
      </td>
    </tr>
  `).join('') : '<tr><td colspan="7" class="empty-state">No payments recorded.</td></tr>';

  tbody.onclick = async (e) => {
    const vBtn = e.target.closest('[data-verify-pay]');
    if (vBtn) {
      const res = await apiFetch(`/api/payments/${vBtn.dataset.verifyPay}/verify`, { method: 'POST' });
      showToast(`Verified! Receipt ${res.receipt_number} issued`, 'success');
      await loadPayments();
    }
    const rBtn = e.target.closest('[data-reject-pay]');
    if (rBtn) {
      await apiFetch(`/api/payments/${rBtn.dataset.rejectPay}/reject`, { method: 'POST' });
      showToast('Payment marked Failed', 'error');
      await loadPayments();
    }
  };
}
