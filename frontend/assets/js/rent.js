import { apiFetch, escapeHtml, formatDate, formatDateTime, formatINR, showToast, statusBadge } from './api.js';
import { initAppShell } from './dashboard.js';

document.addEventListener('DOMContentLoaded', async () => {
  const me = await initAppShell({
    expectedRole: 'ADMIN',
    pageTitle: 'Rent Management & Automation',
    breadcrumb: 'Admin / Finance',
  });
  if (!me) return;

  const todayMonth = new Date().toISOString().slice(0, 7);
  const genMonth = document.getElementById('gen-month');
  if (genMonth && !genMonth.value) genMonth.value = todayMonth;

  await Promise.all([loadPlans(), loadInvoices(), loadReminderHistory()]);

  document.getElementById('plan-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    await apiFetch('/api/rent/plans', {
      method: 'POST',
      body: JSON.stringify({
        name: document.getElementById('pl-name').value.trim(),
        room_type: document.getElementById('pl-type').value,
        is_ac: document.getElementById('pl-ac').checked,
        monthly_amount: Number(document.getElementById('pl-rent').value),
        security_deposit_amount: Number(document.getElementById('pl-dep').value),
        late_fee_per_day: Number(document.getElementById('pl-late').value || 0),
        grace_days: Number(document.getElementById('pl-grace').value || 3),
        due_day_of_month: Number(document.getElementById('pl-due').value || 5),
      }),
    });
    showToast('Rent plan created', 'success');
    e.target.reset();
    await loadPlans();
  });

  document.getElementById('generate-invoices-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const res = await apiFetch('/api/rent/invoices/generate', {
      method: 'POST',
      body: JSON.stringify({
        billing_month: document.getElementById('gen-month').value,
        utility_charges: Number(document.getElementById('gen-utils').value || 0),
      }),
    });
    showToast(`Generated ${res.created_count} invoices (skipped ${res.skipped_count})`, 'success');
    await loadInvoices();
  });

  document.getElementById('run-reminders-btn')?.addEventListener('click', async () => {
    const res = await apiFetch('/api/rent/reminders/run', { method: 'POST' });
    showToast(`Processed ${res.processed} invoices: ${res.reminders_sent} reminders sent, ${res.marked_overdue} overdue`, 'success');
    await Promise.all([loadInvoices(), loadReminderHistory()]);
  });

  document.getElementById('invoice-filter-form')?.addEventListener('submit', (e) => {
    e.preventDefault();
    loadInvoices();
  });
});

async function loadPlans() {
  const tbody = document.getElementById('plans-body');
  if (!tbody) return;
  const rows = await apiFetch('/api/rent/plans');
  tbody.innerHTML = rows.length ? rows.map((p) => `
    <tr>
      <td data-label="Plan"><strong>${escapeHtml(p.name)}</strong></td>
      <td data-label="Room">${escapeHtml(p.room_type)} (${p.is_ac ? 'AC' : 'Non-AC'})</td>
      <td data-label="Monthly">${formatINR(p.monthly_amount)}</td>
      <td data-label="Deposit">${formatINR(p.security_deposit_amount)}</td>
      <td data-label="Late Fee">${formatINR(p.late_fee_per_day)}/day after ${p.grace_days}d</td>
    </tr>
  `).join('') : '<tr><td colspan="5" class="empty-state">No rent plans configured yet.</td></tr>';
}

async function loadInvoices() {
  const tbody = document.getElementById('invoices-body');
  if (!tbody) return;
  const q = new URLSearchParams();
  const m = document.getElementById('f-inv-month')?.value;
  const s = document.getElementById('f-inv-status')?.value;
  const g = document.getElementById('f-inv-guest')?.value.trim();
  if (m) q.set('billing_month', m);
  if (s) q.set('status_filter', s);
  if (g) q.set('guest_code', g);

  const rows = await apiFetch(`/api/rent/invoices?${q.toString()}`);
  tbody.innerHTML = rows.length ? rows.map((i) => `
    <tr>
      <td data-label="Invoice #"><strong>${escapeHtml(i.invoice_number)}</strong></td>
      <td data-label="Guest">${escapeHtml(i.guest_code)} - ${escapeHtml(i.guest_name)}</td>
      <td data-label="Month">${escapeHtml(i.billing_month)}<div class="hint">Due ${formatDate(i.due_date)}</div></td>
      <td data-label="Total">${formatINR(i.total_amount)}</td>
      <td data-label="Paid / Bal">${formatINR(i.paid_amount)} / <strong>${formatINR(i.balance_due)}</strong></td>
      <td data-label="Status">${statusBadge(i.status)}</td>
      <td data-label="Adjust">
        <button type="button" class="btn btn-sm btn-outline" data-adj-inv="${i.id}" data-disc="${i.discount_amount}" data-late="${i.late_fee}">Adjust</button>
      </td>
    </tr>
  `).join('') : '<tr><td colspan="7" class="empty-state">No rent invoices found.</td></tr>';

  tbody.onclick = async (e) => {
    const btn = e.target.closest('[data-adj-inv]');
    if (!btn) return;
    const disc = Number(window.prompt('Discount amount (INR):', btn.dataset.disc) ?? btn.dataset.disc);
    const late = Number(window.prompt('Late fee (INR):', btn.dataset.late) ?? btn.dataset.late);
    await apiFetch(`/api/rent/invoices/${btn.dataset.adjInv}`, {
      method: 'PUT',
      body: JSON.stringify({ discount_amount: disc, late_fee: late }),
    });
    showToast('Invoice adjusted', 'success');
    await loadInvoices();
  };
}

async function loadReminderHistory() {
  const tbody = document.getElementById('reminders-body');
  if (!tbody) return;
  const rows = await apiFetch('/api/rent/reminders/history');
  tbody.innerHTML = rows.length ? rows.map((r) => `
    <tr>
      <td data-label="Invoice">${escapeHtml(r.invoice_number)}</td>
      <td data-label="Guest">${escapeHtml(r.guest_code)}</td>
      <td data-label="Stage">${escapeHtml(r.stage)}</td>
      <td data-label="Channel">${escapeHtml(r.channel)}</td>
      <td data-label="Delivery">${statusBadge(r.delivery_status)}<div class="hint">${escapeHtml(r.error_detail || '')}</div></td>
      <td data-label="Time">${formatDateTime(r.dispatched_at)}</td>
    </tr>
  `).join('') : '<tr><td colspan="6" class="empty-state">No reminders dispatched yet.</td></tr>';
}
