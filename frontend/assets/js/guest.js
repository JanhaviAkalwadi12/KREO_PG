import { apiFetch, escapeHtml, formatDate, formatDateTime, formatINR, showToast, statusBadge } from './api.js';
import { setThemePreference } from './config.js';
import { initAppShell } from './dashboard.js';

const GUEST_TITLES = {
  dashboard: 'My Dashboard',
  profile: 'My Profile',
  room: 'My Room, Bed & Requests',
  rent: 'My Rent & Invoices',
  payments: 'My Payments',
  deposit: 'Security Deposit',
  food: 'Food Menu & Feedback',
  visitors: 'Visitor Requests & History',
  documents: 'My Documents & Agreements',
  announcements: 'Announcements & Feedback',
  settings: 'Account Security & Preferences',
};

document.addEventListener('DOMContentLoaded', async () => {
  const page = document.body.dataset.page || 'dashboard';
  const me = await initAppShell({
    expectedRole: 'GUEST',
    pageTitle: GUEST_TITLES[page] || 'Guest Portal',
    breadcrumb: 'Guest Portal',
  });
  if (!me) return;

  if (page === 'dashboard') await loadGuestDashboard();
  else if (page === 'profile') await loadGuestProfile();
  else if (page === 'room') await loadGuestRoomPage();
  else if (page === 'rent') await loadGuestRentPage();
  else if (page === 'payments') await loadGuestPaymentsPage();
  else if (page === 'deposit') await loadGuestDepositPage();
  else if (page === 'food') await loadGuestFoodPage();
  else if (page === 'visitors') await loadGuestVisitorsPage();
  else if (page === 'documents') await loadGuestDocumentsPage();
  else if (page === 'announcements') await loadGuestAnnouncementsPage();
  else if (page === 'settings') await loadGuestSettingsPage();
});

async function loadGuestDashboard() {
  const data = await apiFetch('/api/guests/me/dashboard');
  const g = data.guest;

  document.getElementById('gh-name').textContent = `Welcome, ${g.full_name}`;
  document.getElementById('gh-code').textContent = g.guest_code;
  document.getElementById('gh-status').innerHTML = statusBadge(g.status);
  document.getElementById('gh-room').textContent = g.room_number ? `Room ${g.room_number} • Bed ${g.bed_label}` : 'Room allocation pending';

  const kpis = [
    ['Monthly Rent', formatINR(g.monthly_rent), 'kpi-accent-navy'],
    ['Pending Rent', formatINR(g.pending_rent), g.pending_rent > 0 ? 'kpi-accent-amber' : 'kpi-accent-green'],
    ['Next Due Date', data.next_due_date ? formatDate(data.next_due_date) : 'No dues', 'kpi-accent-gold'],
    ['Security Deposit', formatINR(data.security_deposit_balance), 'kpi-accent-navy'],
    ['Joining Date', g.actual_joining_date ? formatDate(g.actual_joining_date) : formatDate(g.expected_joining_date), 'kpi-accent-green'],
    ['Last Payment', data.last_payment ? `${formatINR(data.last_payment.amount)} (${formatDate(data.last_payment.payment_date)})` : 'None yet', 'kpi-accent-gold'],
  ];

  document.getElementById('guest-kpis').innerHTML = kpis.map(([l, v, c]) => `
    <div class="kpi-card ${c}">
      <span class="kpi-label">${escapeHtml(l)}</span>
      <span class="kpi-value">${escapeHtml(v)}</span>
    </div>
  `).join('');

  const nList = document.getElementById('guest-recent-notifs');
  nList.innerHTML = data.recent_notifications.length
    ? data.recent_notifications.map((n) => `<div style="padding:0.5rem 0;border-block-end:1px solid var(--border-subtle);"><strong>${escapeHtml(n.title)}</strong><div class="hint">${escapeHtml(n.message)}</div></div>`).join('')
    : '<p class="muted">No recent notifications.</p>';

  const cList = document.getElementById('guest-recent-complaints');
  cList.innerHTML = data.recent_complaints.length
    ? data.recent_complaints.map((c) => `<div class="flex-between" style="padding:0.5rem 0;border-block-end:1px solid var(--border-subtle);"><span>${escapeHtml(c.complaint_code)} — ${escapeHtml(c.title)}</span>${statusBadge(c.status)}</div>`).join('')
    : '<p class="muted">No complaints raised.</p>';
}

async function loadGuestProfile() {
  const g = await apiFetch('/api/guests/me/profile');
  document.getElementById('gp-code').textContent = g.guest_code;
  document.getElementById('gp-status').innerHTML = statusBadge(g.status);
  document.getElementById('gp-name').value = g.full_name;
  document.getElementById('gp-mobile').value = g.mobile;
  document.getElementById('gp-email').value = g.email || '';
  document.getElementById('gp-address').value = g.permanent_address || '';
  document.getElementById('gp-emergency').value = g.emergency_contact || '';
  document.getElementById('gp-guardian').value = g.parent_guardian_contact || '';
  document.getElementById('gp-org').value = g.organization_name || '';

  document.getElementById('guest-profile-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    await apiFetch('/api/guests/me/profile', {
      method: 'PUT',
      body: JSON.stringify({
        mobile: document.getElementById('gp-mobile').value.trim(),
        email: document.getElementById('gp-email').value.trim() || null,
        permanent_address: document.getElementById('gp-address').value.trim(),
        emergency_contact: document.getElementById('gp-emergency').value.trim(),
        parent_guardian_contact: document.getElementById('gp-guardian').value.trim(),
        organization_name: document.getElementById('gp-org').value.trim() || null,
      }),
    });
    showToast('Profile updated successfully', 'success');
  });
}

async function loadGuestRoomPage() {
  const rm = await apiFetch('/api/guests/me/room');
  const card = document.getElementById('my-room-summary');
  if (!rm.allocated) {
    card.innerHTML = `<div class="empty-state"><strong>No Room Allocated Yet</strong>${escapeHtml(rm.message)}</div>`;
  } else {
    card.innerHTML = `
      <div class="kpi-grid" style="margin-block-end:0;">
        <div class="kpi-card kpi-accent-navy"><span class="kpi-label">Building & Room</span><span class="kpi-value">${escapeHtml(rm.building_name || '')} • ${escapeHtml(rm.room_number)}</span></div>
        <div class="kpi-card kpi-accent-gold"><span class="kpi-label">Bed Number</span><span class="kpi-value">Bed ${escapeHtml(rm.bed_label)}</span></div>
        <div class="kpi-card kpi-accent-green"><span class="kpi-label">Monthly Rent</span><span class="kpi-value">${formatINR(rm.agreed_rent)}</span></div>
        <div class="kpi-card kpi-accent-navy"><span class="kpi-label">Room Specs</span><span class="kpi-value">${escapeHtml(rm.room_type)} • ${rm.is_ac ? 'AC' : 'Non-AC'}</span></div>
      </div>
    `;
  }

  const renderRequests = async () => {
    const [leaves, rchanges] = await Promise.all([
      apiFetch('/api/guests/me/leave-requests'),
      apiFetch('/api/guests/me/room-change-requests'),
    ]);
    document.getElementById('my-leaves-body').innerHTML = leaves.length
      ? leaves.map((l) => `<tr><td data-label="Dates">${formatDate(l.from_date)} to ${formatDate(l.to_date)}</td><td data-label="Reason">${escapeHtml(l.reason)}</td><td data-label="Status">${statusBadge(l.status)}</td></tr>`).join('')
      : '<tr><td colspan="3" class="empty-state">No leave requests submitted.</td></tr>';
    document.getElementById('my-rc-body').innerHTML = rchanges.length
      ? rchanges.map((r) => `<tr><td data-label="Type">${escapeHtml(r.preferred_room_type)}</td><td data-label="Reason">${escapeHtml(r.reason)}</td><td data-label="Status">${statusBadge(r.status)}</td></tr>`).join('')
      : '<tr><td colspan="3" class="empty-state">No room change requests.</td></tr>';
  };

  document.getElementById('leave-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    await apiFetch('/api/guests/me/leave-requests', {
      method: 'POST',
      body: JSON.stringify({
        from_date: document.getElementById('lv-from').value,
        to_date: document.getElementById('lv-to').value,
        reason: document.getElementById('lv-reason').value.trim(),
      }),
    });
    showToast('Leave request submitted', 'success');
    e.target.reset();
    await renderRequests();
  });

  document.getElementById('room-change-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    await apiFetch('/api/guests/me/room-change-requests', {
      method: 'POST',
      body: JSON.stringify({
        preferred_room_type: document.getElementById('rc-type').value,
        reason: document.getElementById('rc-reason').value.trim(),
      }),
    });
    showToast('Room change request submitted', 'success');
    e.target.reset();
    await renderRequests();
  });

  document.getElementById('checkout-req-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    await apiFetch('/api/guests/me/checkout-request', {
      method: 'POST',
      body: JSON.stringify({
        planned_checkout_date: document.getElementById('co-date').value,
        settlement_notes: document.getElementById('co-notes').value.trim() || null,
      }),
    });
    showToast('Checkout request submitted for notice period review', 'success');
    e.target.reset();
  });

  await renderRequests();
}

async function loadGuestRentPage() {
  const rows = await apiFetch('/api/rent/my-invoices');
  const tbody = document.getElementById('my-invoices-body');
  tbody.innerHTML = rows.length ? rows.map((i) => `
    <tr>
      <td data-label="Invoice #"><strong>${escapeHtml(i.invoice_number)}</strong></td>
      <td data-label="Month">${escapeHtml(i.billing_month)}</td>
      <td data-label="Due Date">${formatDate(i.due_date)}</td>
      <td data-label="Total">${formatINR(i.total_amount)}</td>
      <td data-label="Paid">${formatINR(i.paid_amount)}</td>
      <td data-label="Balance"><strong>${formatINR(i.balance_due)}</strong></td>
      <td data-label="Status">${statusBadge(i.status)}</td>
    </tr>
  `).join('') : '<tr><td colspan="7" class="empty-state">No rent invoices generated yet.</td></tr>';
}

async function loadGuestPaymentsPage() {
  const dateInp = document.getElementById('gp-pay-date');
  if (dateInp && !dateInp.value) dateInp.value = new Date().toISOString().slice(0, 10);

  const [invs, pays] = await Promise.all([apiFetch('/api/rent/my-invoices'), apiFetch('/api/payments/my')]);
  const open = invs.filter((i) => i.balance_due > 0);
  const invSel = document.getElementById('gp-pay-invoice');
  if (invSel) {
    invSel.innerHTML = `<option value="">-- General / Advance --</option>` + open.map((i) =>
      `<option value="${i.id}">${escapeHtml(i.invoice_number)} (${escapeHtml(i.billing_month)} • Bal ${formatINR(i.balance_due)})</option>`
    ).join('');
  }

  const tbody = document.getElementById('my-payments-body');
  tbody.innerHTML = pays.length ? pays.map((p) => `
    <tr>
      <td data-label="Code">${escapeHtml(p.payment_code)}</td>
      <td data-label="Date">${formatDate(p.payment_date)}</td>
      <td data-label="Mode">${escapeHtml(p.payment_mode)}<div class="hint">${escapeHtml(p.reference_number || '')}</div></td>
      <td data-label="Amount"><strong>${formatINR(p.amount)}</strong></td>
      <td data-label="Status">${statusBadge(p.status)}</td>
    </tr>
  `).join('') : '<tr><td colspan="5" class="empty-state">No payments submitted yet.</td></tr>';

  document.getElementById('guest-payment-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const invVal = invSel.value;
    const res = await apiFetch('/api/payments', {
      method: 'POST',
      body: JSON.stringify({
        invoice_id: invVal ? Number(invVal) : null,
        payment_type: 'Rent',
        amount: Number(document.getElementById('gp-pay-amount').value),
        payment_mode: document.getElementById('gp-pay-mode').value,
        reference_number: document.getElementById('gp-pay-ref').value.trim(),
        payment_date: document.getElementById('gp-pay-date').value,
      }),
    });
    showToast(`Payment ${res.payment_code} submitted for admin verification`, 'success');
    window.location.reload();
  });
}

async function loadGuestDepositPage() {
  const rows = await apiFetch('/api/payments/deposits/my');
  const tbody = document.getElementById('my-deposits-body');
  tbody.innerHTML = rows.length ? rows.map((d) => `
    <tr>
      <td data-label="Code">${escapeHtml(d.deposit_code)}</td>
      <td data-label="Collected">${formatINR(d.amount_collected)}<div class="hint">${formatDate(d.collected_date)}</div></td>
      <td data-label="Deductions">${formatINR(d.deductions_amount + d.damage_charges + d.outstanding_dues_adjusted)}</td>
      <td data-label="Refunded">${formatINR(d.refunded_amount)}</td>
      <td data-label="Status">${statusBadge(d.status)}</td>
      <td data-label="Statement"><a class="btn btn-sm btn-outline" href="/api/payments/deposits/${d.id}/pdf" target="_blank">Download PDF</a></td>
    </tr>
  `).join('') : '<tr><td colspan="6" class="empty-state">No security deposit records yet.</td></tr>';
}

async function loadGuestFoodPage() {
  const dateInp = document.getElementById('gf-date');
  if (dateInp && !dateInp.value) dateInp.value = new Date().toISOString().slice(0, 10);

  const [menu, fbs] = await Promise.all([apiFetch('/api/food/menu'), apiFetch('/api/food/feedback')]);
  document.getElementById('guest-food-body').innerHTML = menu.length ? menu.map((m) => `
    <tr>
      <td data-label="Day"><strong>${escapeHtml(m.day_of_week)}</strong></td>
      <td data-label="Meal">${escapeHtml(m.meal_type)} ${m.is_special ? '<span class="badge badge-gold">Special</span>' : ''}</td>
      <td data-label="Items">${escapeHtml(m.items)}</td>
      <td data-label="Timings">${escapeHtml(m.timings || '-')}</td>
    </tr>
  `).join('') : '<tr><td colspan="4" class="empty-state">Weekly menu will be published shortly.</td></tr>';

  document.getElementById('guest-food-feedback-body').innerHTML = fbs.length ? fbs.map((f) => `
    <tr><td data-label="Date">${formatDate(f.meal_date)}</td><td data-label="Meal">${escapeHtml(f.meal_type)}</td><td data-label="Type">${escapeHtml(f.feedback_type)} (${f.rating}/5)</td><td data-label="Notes">${escapeHtml(f.comments || '-')}</td></tr>
  `).join('') : '<tr><td colspan="4" class="empty-state">No meal feedback submitted.</td></tr>';

  document.getElementById('guest-food-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    await apiFetch('/api/food/feedback', {
      method: 'POST',
      body: JSON.stringify({
        meal_date: document.getElementById('gf-date').value,
        meal_type: document.getElementById('gf-meal').value,
        feedback_type: document.getElementById('gf-type').value,
        rating: Number(document.getElementById('gf-rating').value),
        comments: document.getElementById('gf-comments').value.trim() || null,
      }),
    });
    showToast('Meal preference / feedback submitted', 'success');
    window.location.reload();
  });
}

async function loadGuestVisitorsPage() {
  const data = await apiFetch('/api/visitors/my');
  document.getElementById('gv-requests-body').innerHTML = data.requests.length ? data.requests.map((r) => `
    <tr><td data-label="Visitor">${escapeHtml(r.visitor_name)} (${escapeHtml(r.visitor_mobile)})</td><td data-label="Purpose">${escapeHtml(r.purpose)}</td><td data-label="Date">${formatDate(r.expected_date)} ${escapeHtml(r.expected_time || '')}</td><td data-label="Status">${statusBadge(r.status)}</td></tr>
  `).join('') : '<tr><td colspan="4" class="empty-state">No visitor requests submitted.</td></tr>';

  document.getElementById('gv-history-body').innerHTML = data.history.length ? data.history.map((v) => `
    <tr><td data-label="Visitor">${escapeHtml(v.visitor_name)}</td><td data-label="Purpose">${escapeHtml(v.purpose)}</td><td data-label="Entry">${formatDateTime(v.entry_time)}</td><td data-label="Exit">${v.exit_time ? formatDateTime(v.exit_time) : 'Inside'}</td></tr>
  `).join('') : '<tr><td colspan="4" class="empty-state">No visitor history yet.</td></tr>';

  document.getElementById('guest-visitor-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    await apiFetch('/api/visitors/requests', {
      method: 'POST',
      body: JSON.stringify({
        visitor_name: document.getElementById('gv-name').value.trim(),
        visitor_mobile: document.getElementById('gv-mobile').value.trim(),
        purpose: document.getElementById('gv-purpose').value.trim(),
        expected_date: document.getElementById('gv-date').value,
        expected_time: document.getElementById('gv-time').value.trim() || null,
      }),
    });
    showToast('Visitor approval request sent', 'success');
    window.location.reload();
  });
}

async function loadGuestDocumentsPage() {
  const [docs, agrs] = await Promise.all([apiFetch('/api/documents'), apiFetch('/api/documents/agreements')]);
  document.getElementById('my-docs-body').innerHTML = docs.length ? docs.map((d) => `
    <tr>
      <td data-label="Type">${escapeHtml(d.document_type)}</td>
      <td data-label="Filename">${escapeHtml(d.original_filename)}</td>
      <td data-label="Status">${statusBadge(d.verification_status)}</td>
      <td data-label="Download"><a class="btn btn-sm btn-outline" href="/api/documents/${d.id}/download" target="_blank">View Securely</a></td>
    </tr>
  `).join('') : '<tr><td colspan="4" class="empty-state">No documents uploaded yet.</td></tr>';

  document.getElementById('my-agreements-body').innerHTML = agrs.length ? agrs.map((a) => `
    <tr><td data-label="Number">${escapeHtml(a.agreement_number)}</td><td data-label="Term">${formatDate(a.start_date)} to ${formatDate(a.expiry_date)}</td><td data-label="Rent">${formatINR(a.monthly_rent)}</td><td data-label="Status">${statusBadge(a.status)}</td></tr>
  `).join('') : '<tr><td colspan="4" class="empty-state">No agreements on file.</td></tr>';

  document.getElementById('guest-doc-upload-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const fd = new FormData();
    fd.append('document_type', document.getElementById('gd-type').value);
    fd.append('file', document.getElementById('gd-file').files[0]);
    await apiFetch('/api/documents/upload', { method: 'POST', body: fd });
    showToast('Document uploaded securely', 'success');
    window.location.reload();
  });
}

async function loadGuestAnnouncementsPage() {
  const anns = await apiFetch('/api/guests/me/announcements');
  document.getElementById('guest-announcements-list').innerHTML = anns.length ? anns.map((a) => `
    <article class="card mb-2">
      <div class="flex-between">
        <strong>${escapeHtml(a.title)}</strong>
        <span class="badge badge-gold">${escapeHtml(a.category)}</span>
      </div>
      <p class="mt-1">${escapeHtml(a.message)}</p>
      <div class="hint">${formatDateTime(a.created_at)}</div>
    </article>
  `).join('') : '<div class="empty-state card"><strong>No announcements</strong>Notice board updates will appear here.</div>';

  document.getElementById('guest-feedback-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    await apiFetch('/api/guests/me/feedback', {
      method: 'POST',
      body: JSON.stringify({
        category: document.getElementById('gfb-cat').value,
        rating: Number(document.getElementById('gfb-rating').value),
        comments: document.getElementById('gfb-comments').value.trim(),
      }),
    });
    showToast('Thank you for your feedback!', 'success');
    e.target.reset();
  });
}

async function loadGuestSettingsPage() {
  const pref = await apiFetch('/api/notifications/preferences');
  document.getElementById('np-inapp').checked = pref.in_app_enabled;
  document.getElementById('np-email').checked = pref.email_enabled;
  document.getElementById('np-whatsapp').checked = pref.whatsapp_enabled;
  document.getElementById('np-sms').checked = pref.sms_enabled;

  document.getElementById('guest-notif-pref-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    await apiFetch('/api/notifications/preferences', {
      method: 'PUT',
      body: JSON.stringify({
        in_app_enabled: document.getElementById('np-inapp').checked,
        email_enabled: document.getElementById('np-email').checked,
        whatsapp_enabled: document.getElementById('np-whatsapp').checked,
        sms_enabled: document.getElementById('np-sms').checked,
      }),
    });
    showToast('Notification preferences updated', 'success');
  });

  document.getElementById('guest-change-pwd-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    await apiFetch('/api/auth/change-password', {
      method: 'POST',
      body: JSON.stringify({
        current_password: document.getElementById('gs-cur-pwd').value,
        new_password: document.getElementById('gs-new-pwd').value,
      }),
    });
    showToast('Password updated successfully', 'success');
    e.target.reset();
  });

  document.querySelectorAll('input[name="theme-choice"]').forEach((r) => {
    r.addEventListener('change', () => setThemePreference(r.value));
  });
}
