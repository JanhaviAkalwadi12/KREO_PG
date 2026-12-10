import { apiFetch, confirmAction, escapeHtml, formatDate, formatDateTime, formatINR, showToast, statusBadge } from './api.js';
import { setThemePreference } from './config.js';
import { initAppShell } from './dashboard.js';

const PAGE_TITLES = {
  dashboard: 'Owner Dashboard',
  guests: 'Guest Management',
  registrations: 'Registration Approvals',
  deposits: 'Security Deposits',
  complaints: 'Complaints & Maintenance',
  food: 'Food & Mess Management',
  visitors: 'Visitor Management',
  staff: 'Staff & Attendance',
  expenses: 'Expenses, Accounting & Utilities',
  inventory: 'Inventory Management',
  agreements: 'Documents & Agreements',
  notifications: 'Announcements & Notices',
  activities: 'Activity Logs & Audit Trail',
  settings: 'Settings & Security',
};

document.addEventListener('DOMContentLoaded', async () => {
  const page = document.body.dataset.page || 'dashboard';
  const me = await initAppShell({
    expectedRole: 'ADMIN',
    pageTitle: PAGE_TITLES[page] || 'Admin Console',
    breadcrumb: 'Admin',
  });
  if (!me) return;

  if (page === 'dashboard') await loadDashboard();
  else if (page === 'guests') await loadGuestsPage();
  else if (page === 'registrations') await loadRegistrationsPage();
  else if (page === 'deposits') await loadDepositsPage();
  else if (page === 'food') await loadFoodAdminPage();
  else if (page === 'visitors') await loadVisitorsAdminPage();
  else if (page === 'staff') await loadStaffAdminPage();
  else if (page === 'expenses') await loadExpensesAdminPage();
  else if (page === 'inventory') await loadInventoryAdminPage();
  else if (page === 'agreements') await loadAgreementsAdminPage();
  else if (page === 'notifications') await loadAnnouncementsAdminPage();
  else if (page === 'activities') await loadActivitiesPage();
  else if (page === 'settings') await loadSettingsPage();
});

// ==================== DASHBOARD ====================
async function loadDashboard() {
  const data = await apiFetch('/api/admin/dashboard');
  const k = data.kpis;

  const kpiCards = [
    ['Total Registered Guests', k.total_registered_guests, 'kpi-accent-navy'],
    ['Active Tenants', k.total_active_tenants, 'kpi-accent-green'],
    ['Pending Registrations', k.total_pending_registrations, 'kpi-accent-amber'],
    ['Total Rooms / Beds', `${k.total_rooms} / ${k.total_beds}`, 'kpi-accent-navy'],
    ['Occupied / Vacant Beds', `${k.occupied_beds} / ${k.vacant_beds} (${k.occupancy_percentage}%)`, 'kpi-accent-gold'],
    ['Monthly Rent Collected', formatINR(k.monthly_rent_collected), 'kpi-accent-green'],
    ['Pending Rent', formatINR(k.pending_rent), 'kpi-accent-amber'],
    ['Overdue Rent', formatINR(k.overdue_rent), 'kpi-accent-red'],
    ['Security Deposits Held', formatINR(k.total_security_deposits), 'kpi-accent-navy'],
    ['Monthly Expenses', formatINR(k.monthly_expenses), 'kpi-accent-amber'],
    ['Est. Monthly Profit', formatINR(k.estimated_monthly_profit), k.estimated_monthly_profit >= 0 ? 'kpi-accent-green' : 'kpi-accent-red'],
    ['Open / Resolved Complaints', `${k.open_complaints} / ${k.resolved_complaints}`, 'kpi-accent-gold'],
    ['Active Staff / Expiring Agreements', `${k.staff_count} / ${k.upcoming_agreement_expiries}`, 'kpi-accent-navy'],
  ];

  const kpiRoot = document.getElementById('dashboard-kpis');
  if (kpiRoot) {
    kpiRoot.innerHTML = kpiCards.map(([label, val, cls]) => `
      <div class="kpi-card ${cls}">
        <span class="kpi-label">${escapeHtml(label)}</span>
        <span class="kpi-value">${escapeHtml(val)}</span>
      </div>
    `).join('');
  }

  renderDashboardCharts(data.charts);
  renderRecentActivities(data.recent_activities);
}

function renderDashboardCharts(c) {
  if (typeof window.Chart === 'undefined') return;
  const navy = '#14243A';
  const blue = '#243F65';
  const gold = '#C6A66B';
  const green = '#23865B';
  const amber = '#D69B36';
  const red = '#C84D4D';

  const makeChart = (id, cfg) => {
    const ctx = document.getElementById(id);
    if (ctx) new window.Chart(ctx, cfg);
  };

  makeChart('chart-rent-collection', {
    type: 'bar',
    data: { labels: c.months, datasets: [{ label: 'Rent Collected (INR)', data: c.rent_collection, backgroundColor: blue, borderRadius: 6 }] },
    options: { responsive: true, maintainAspectRatio: false },
  });
  makeChart('chart-income-expense', {
    type: 'line',
    data: {
      labels: c.months,
      datasets: [
        { label: 'Income', data: c.rent_collection, borderColor: green, tension: 0.3 },
        { label: 'Expenses', data: c.expenses, borderColor: red, tension: 0.3 },
      ],
    },
    options: { responsive: true, maintainAspectRatio: false },
  });
  makeChart('chart-occupancy', {
    type: 'doughnut',
    data: {
      labels: ['Occupied', 'Vacant', 'Reserved/Maint'],
      datasets: [{ data: [c.occupancy.occupied, c.occupancy.vacant, c.occupancy.other], backgroundColor: [blue, green, amber] }],
    },
    options: { responsive: true, maintainAspectRatio: false },
  });
  makeChart('chart-payment-status', {
    type: 'pie',
    data: {
      labels: Object.keys(c.payment_status),
      datasets: [{ data: Object.values(c.payment_status), backgroundColor: [green, amber, gold, red] }],
    },
    options: { responsive: true, maintainAspectRatio: false },
  });
  makeChart('chart-admissions', {
    type: 'bar',
    data: { labels: c.months, datasets: [{ label: 'New Registrations', data: c.admissions, backgroundColor: gold, borderRadius: 6 }] },
    options: { responsive: true, maintainAspectRatio: false },
  });
  makeChart('chart-complaints', {
    type: 'doughnut',
    data: {
      labels: Object.keys(c.complaint_status),
      datasets: [{ data: Object.values(c.complaint_status), backgroundColor: [navy, amber, green] }],
    },
    options: { responsive: true, maintainAspectRatio: false },
  });
}

function renderRecentActivities(items) {
  const tbody = document.getElementById('recent-activities-body');
  if (!tbody) return;
  if (!items.length) {
    tbody.innerHTML = '<tr><td colspan="5" class="empty-state"><strong>No activities yet</strong>Operational events will appear here in real time.</td></tr>';
    return;
  }
  tbody.innerHTML = items.map((a) => `
    <tr>
      <td data-label="Guest ID">${escapeHtml(a.guest_code || a.role)}</td>
      <td data-label="Module">${escapeHtml(a.module)}</td>
      <td data-label="Description">${escapeHtml(a.description)}</td>
      <td data-label="Status">${statusBadge(a.status)}</td>
      <td data-label="Time">${formatDateTime(a.created_at)}</td>
    </tr>
  `).join('');
}

// ==================== GUEST MANAGEMENT & ENQUIRIES ====================
async function loadGuestsPage() {
  const tbody = document.getElementById('guests-table-body');
  const filterForm = document.getElementById('guest-filter-form');

  const fetchAndRender = async () => {
    const q = new URLSearchParams();
    const s = document.getElementById('f-guest-search')?.value.trim();
    const st = document.getElementById('f-guest-status')?.value;
    const ps = document.getElementById('f-guest-pay')?.value;
    const rm = document.getElementById('f-guest-room')?.value.trim();
    if (s) q.set('search', s);
    if (st) q.set('status', st);
    if (ps) q.set('payment_status', ps);
    if (rm) q.set('room_number', rm);

    const data = await apiFetch(`/api/guests?${q.toString()}`);
    if (!data.items.length) {
      tbody.innerHTML = '<tr><td colspan="7" class="empty-state"><strong>No guests found</strong>Add a guest or adjust your filters.</td></tr>';
      return;
    }
    tbody.innerHTML = data.items.map((g) => `
      <tr>
        <td data-label="Guest ID"><strong>${escapeHtml(g.guest_code)}</strong></td>
        <td data-label="Name">${escapeHtml(g.full_name)}<div class="hint">${escapeHtml(g.mobile)}</div></td>
        <td data-label="Room / Bed">${g.room_number ? `Rm ${escapeHtml(g.room_number)} (${escapeHtml(g.bed_label)})` : '<span class="muted">Unassigned</span>'}</td>
        <td data-label="Rent">${formatINR(g.monthly_rent)}</td>
        <td data-label="Payment">${statusBadge(g.payment_status)}<div class="hint">Due: ${formatINR(g.pending_rent)}</div></td>
        <td data-label="Status">${statusBadge(g.status)}</td>
        <td data-label="Actions">
          <div class="flex-row">
            <button type="button" class="btn btn-sm btn-outline" data-view-profile="${g.id}">Profile (9 Tabs)</button>
            <button type="button" class="btn btn-sm btn-primary" data-status-guest="${g.id}">Update Status</button>
          </div>
        </td>
      </tr>
    `).join('');
  };

  filterForm?.addEventListener('submit', (e) => { e.preventDefault(); fetchAndRender(); });
  document.getElementById('open-add-guest-btn')?.addEventListener('click', () => {
    document.getElementById('add-guest-dialog').showModal();
  });

  document.getElementById('add-guest-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const payload = {
      full_name: document.getElementById('ag-name').value.trim(),
      mobile: document.getElementById('ag-mobile').value.trim(),
      email: document.getElementById('ag-email').value.trim() || null,
      password: document.getElementById('ag-pwd').value,
      gender: document.getElementById('ag-gender').value,
      permanent_address: document.getElementById('ag-address').value.trim(),
      emergency_contact: document.getElementById('ag-emergency').value.trim(),
      parent_guardian_contact: document.getElementById('ag-guardian').value.trim(),
      organization_name: document.getElementById('ag-org').value.trim() || null,
      preferred_room_type: document.getElementById('ag-room-type').value,
      status: document.getElementById('ag-status').value,
    };
    const created = await apiFetch('/api/guests', { method: 'POST', body: JSON.stringify(payload) });
    showToast(`Created guest ${created.guest_code}`, 'success');
    document.getElementById('add-guest-dialog').close();
    e.target.reset();
    await fetchAndRender();
  });

  tbody.addEventListener('click', async (e) => {
    const viewBtn = e.target.closest('[data-view-profile]');
    if (viewBtn) await openGuestNineTabProfile(viewBtn.dataset.viewProfile);

    const stBtn = e.target.closest('[data-status-guest]');
    if (stBtn) {
      const nextStatus = window.prompt('Enter status (Approved, Active Tenant, Notice Period, Checked Out, Inactive):', 'Active Tenant');
      if (nextStatus) {
        await apiFetch(`/api/guests/${stBtn.dataset.statusGuest}`, { method: 'PUT', body: JSON.stringify({ status: nextStatus }) });
        showToast('Guest status updated', 'success');
        await fetchAndRender();
      }
    }
  });

  await fetchAndRender();
  await loadEnquiriesSection();

  const urlGuestId = new URLSearchParams(window.location.search).get('guest_id');
  if (urlGuestId) await openGuestNineTabProfile(urlGuestId);
}

async function openGuestNineTabProfile(guestId) {
  const data = await apiFetch(`/api/guests/${guestId}/full-profile`);
  const dlg = document.getElementById('guest-profile-dialog');
  const p = data.personal;
  document.getElementById('gp-title').textContent = `${p.guest_code} — ${p.full_name}`;

  const tabs = {
    personal: `<p><strong>Mobile:</strong> ${escapeHtml(p.mobile)} | <strong>Email:</strong> ${escapeHtml(p.email || '-')}</p>
      <p><strong>Address:</strong> ${escapeHtml(p.permanent_address)}</p>
      <p><strong>Emergency:</strong> ${escapeHtml(p.emergency_contact)} | <strong>Guardian:</strong> ${escapeHtml(p.parent_guardian_contact)}</p>
      <p><strong>Organization:</strong> ${escapeHtml(p.organization_name || '-')} | <strong>Status:</strong> ${statusBadge(p.status)}</p>`,
    room: data.room_allocations.length ? data.room_allocations.map((a) => `<p>Room ${escapeHtml(a.room_number)} Bed ${escapeHtml(a.bed_label)} (${formatINR(a.agreed_rent)}) — ${formatDate(a.start_date)} to ${a.end_date ? formatDate(a.end_date) : 'Present'}</p>`).join('') : '<p class="muted">No room allocations.</p>',
    payments: data.payments.length ? data.payments.map((x) => `<p>${escapeHtml(x.payment_code)} • ${formatINR(x.amount)} (${escapeHtml(x.payment_mode)}) on ${formatDate(x.payment_date)} ${statusBadge(x.status)}</p>`).join('') : '<p class="muted">No payments yet.</p>',
    deposit: data.deposits.length ? data.deposits.map((d) => `<p>${escapeHtml(d.deposit_code)} • Collected ${formatINR(d.amount_collected)} | Refunded ${formatINR(d.refunded_amount)} ${statusBadge(d.status)}</p>`).join('') : '<p class="muted">No security deposits.</p>',
    documents: data.documents.length ? data.documents.map((d) => `<p>${escapeHtml(d.document_type)}: <a href="/api/documents/${d.id}/download" target="_blank" class="text-gold">${escapeHtml(d.original_filename)}</a> ${statusBadge(d.verification_status)}</p>`).join('') : '<p class="muted">No documents uploaded.</p>',
    complaints: data.complaints.length ? data.complaints.map((c) => `<p>${escapeHtml(c.complaint_code)} (${escapeHtml(c.category)}): ${escapeHtml(c.title)} ${statusBadge(c.status)}</p>`).join('') : '<p class="muted">No complaints.</p>',
    visitors: data.visitors.length ? data.visitors.map((v) => `<p>${escapeHtml(v.visitor_name)} (${escapeHtml(v.purpose)}) — ${formatDateTime(v.entry_time)}</p>`).join('') : '<p class="muted">No visitor records.</p>',
    notifications: data.notifications.length ? data.notifications.map((n) => `<p><strong>${escapeHtml(n.title)}</strong>: ${escapeHtml(n.message)}</p>`).join('') : '<p class="muted">No notifications.</p>',
    activity: data.activities.length ? data.activities.map((a) => `<p>${formatDateTime(a.created_at)} — [${escapeHtml(a.module)}] ${escapeHtml(a.description)}</p>`).join('') : '<p class="muted">No logged activities.</p>',
  };

  const tabBody = document.getElementById('gp-tab-content');
  tabBody.innerHTML = tabs.personal;
  dlg.querySelectorAll('[data-gp-tab]').forEach((btn) => {
    btn.setAttribute('aria-selected', btn.dataset.gpTab === 'personal' ? 'true' : 'false');
    btn.onclick = () => {
      dlg.querySelectorAll('[data-gp-tab]').forEach((b) => b.setAttribute('aria-selected', 'false'));
      btn.setAttribute('aria-selected', 'true');
      tabBody.innerHTML = tabs[btn.dataset.gpTab] || '';
    };
  });
  dlg.showModal();
}

async function loadEnquiriesSection() {
  const tbody = document.getElementById('enquiries-table-body');
  if (!tbody) return;
  const render = async () => {
    const rows = await apiFetch('/api/admin/enquiries');
    tbody.innerHTML = rows.length ? rows.map((e) => `
      <tr>
        <td data-label="Name"><strong>${escapeHtml(e.full_name)}</strong><div class="hint">${escapeHtml(e.mobile)}</div></td>
        <td data-label="Preferred">${escapeHtml(e.preferred_room_type)}</td>
        <td data-label="Budget">${e.budget ? formatINR(e.budget) : '-'}</td>
        <td data-label="Status">${statusBadge(e.status)}</td>
        <td data-label="Action">
          ${e.converted_guest_id ? '<span class="badge badge-success">Converted</span>' : `<button type="button" class="btn btn-sm btn-gold" data-convert-enq="${e.id}">Convert to Guest</button>`}
        </td>
      </tr>
    `).join('') : '<tr><td colspan="5" class="empty-state">No admission enquiries yet.</td></tr>';
  };
  document.getElementById('enquiry-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    await apiFetch('/api/admin/enquiries', {
      method: 'POST',
      body: JSON.stringify({
        full_name: document.getElementById('enq-name').value.trim(),
        mobile: document.getElementById('enq-mobile').value.trim(),
        preferred_room_type: document.getElementById('enq-room-type').value,
        budget: document.getElementById('enq-budget').value || null,
        notes: document.getElementById('enq-notes').value.trim() || null,
      }),
    });
    showToast('Enquiry added', 'success');
    e.target.reset();
    await render();
  });
  tbody.addEventListener('click', async (e) => {
    const btn = e.target.closest('[data-convert-enq]');
    if (!btn) return;
    const pwd = window.prompt('Set temporary password for new Guest ID (min 8 chars):', 'Guest@1234');
    if (!pwd) return;
    const res = await apiFetch(`/api/admin/enquiries/${btn.dataset.convertEnq}/convert?temp_password=${encodeURIComponent(pwd)}`, { method: 'POST' });
    showToast(`Converted to Guest ${res.guest_code}`, 'success');
    await render();
  });
  await render();
}

// ==================== REGISTRATIONS ====================
async function loadRegistrationsPage() {
  const tbody = document.getElementById('registrations-body');
  const render = async () => {
    const rows = await apiFetch('/api/guests/registrations/pending');
    tbody.innerHTML = rows.length ? rows.map((r) => `
      <tr>
        <td data-label="Guest ID"><strong>${escapeHtml(r.guest_code)}</strong></td>
        <td data-label="Applicant">${escapeHtml(r.full_name)}<div class="hint">${escapeHtml(r.mobile)} • ${escapeHtml(r.organization_name || '-')}</div></td>
        <td data-label="Room Pref">${escapeHtml(r.preferred_room_type || '-')}</td>
        <td data-label="Submitted">${formatDateTime(r.submitted_at)}</td>
        <td data-label="Status">${statusBadge(r.status)}</td>
        <td data-label="Decision">
          <div class="flex-row">
            <button type="button" class="btn btn-sm btn-outline" data-reg-act="Under Verification" data-gid="${r.guest_id}">Verify</button>
            <button type="button" class="btn btn-sm btn-success" data-reg-act="Approved" data-gid="${r.guest_id}">Approve</button>
            <button type="button" class="btn btn-sm btn-danger" data-reg-act="Rejected" data-gid="${r.guest_id}">Reject</button>
          </div>
        </td>
      </tr>
    `).join('') : '<tr><td colspan="6" class="empty-state">No registrations found.</td></tr>';
  };
  tbody.addEventListener('click', async (e) => {
    const btn = e.target.closest('[data-reg-act]');
    if (!btn) return;
    await apiFetch(`/api/guests/${btn.dataset.gid}/review-registration`, {
      method: 'POST',
      body: JSON.stringify({ status: btn.dataset.regAct }),
    });
    showToast(`Registration marked ${btn.dataset.regAct}`, 'success');
    await render();
  });
  await render();
}

// ==================== DEPOSITS ====================
async function loadDepositsPage() {
  const tbody = document.getElementById('deposits-body');
  const guests = await apiFetch('/api/guests?page_size=200');
  const sel = document.getElementById('dep-guest-id');
  if (sel) {
    sel.innerHTML = guests.items.map((g) => `<option value="${g.id}">${escapeHtml(g.guest_code)} - ${escapeHtml(g.full_name)}</option>`).join('');
  }
  const render = async () => {
    const rows = await apiFetch('/api/payments/deposits');
    tbody.innerHTML = rows.length ? rows.map((d) => `
      <tr>
        <td data-label="Code">${escapeHtml(d.deposit_code)}</td>
        <td data-label="Guest">${escapeHtml(d.guest_code)} - ${escapeHtml(d.guest_name)}</td>
        <td data-label="Collected">${formatINR(d.amount_collected)}<div class="hint">${formatDate(d.collected_date)}</div></td>
        <td data-label="Deductions">${formatINR(d.deductions_amount + d.damage_charges + d.outstanding_dues_adjusted)}</td>
        <td data-label="Refunded">${formatINR(d.refunded_amount)}</td>
        <td data-label="Status">${statusBadge(d.status)}</td>
        <td data-label="Actions">
          <div class="flex-row">
            <a class="btn btn-sm btn-outline" href="/api/payments/deposits/${d.id}/pdf" target="_blank">Statement PDF</a>
            <button type="button" class="btn btn-sm btn-primary" data-settle-dep="${d.id}" data-max="${d.amount_collected}">Settle</button>
          </div>
        </td>
      </tr>
    `).join('') : '<tr><td colspan="7" class="empty-state">No security deposits recorded.</td></tr>';
  };
  document.getElementById('deposit-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    await apiFetch('/api/payments/deposits', {
      method: 'POST',
      body: JSON.stringify({
        guest_id: Number(document.getElementById('dep-guest-id').value),
        amount_collected: Number(document.getElementById('dep-amount').value),
        collected_date: document.getElementById('dep-date').value,
        payment_mode: document.getElementById('dep-mode').value,
        payment_reference: document.getElementById('dep-ref').value.trim() || null,
      }),
    });
    showToast('Security deposit recorded', 'success');
    e.target.reset();
    await render();
  });
  tbody.addEventListener('click', async (e) => {
    const btn = e.target.closest('[data-settle-dep]');
    if (!btn) return;
    const damage = Number(window.prompt('Damage charges (INR):', '0') || '0');
    const dues = Number(window.prompt('Outstanding rent dues adjusted (INR):', '0') || '0');
    const max = Number(btn.dataset.max);
    const refund = Math.max(max - damage - dues, 0);
    await apiFetch(`/api/payments/deposits/${btn.dataset.settleDep}/settle`, {
      method: 'POST',
      body: JSON.stringify({ damage_charges: damage, outstanding_dues_adjusted: dues, refunded_amount: refund }),
    });
    showToast(`Deposit settled with refund ${formatINR(refund)}`, 'success');
    await render();
  });
  await render();
}

// ==================== FOOD, VISITORS, STAFF, EXPENSES, INVENTORY, AGREEMENTS, ANNOUNCEMENTS, ACTIVITIES, SETTINGS ====================
async function loadFoodAdminPage() {
  const tbody = document.getElementById('food-menu-body');
  const fbBody = document.getElementById('food-feedback-body');
  const render = async () => {
    const [menu, fbs] = await Promise.all([apiFetch('/api/food/menu'), apiFetch('/api/food/feedback')]);
    tbody.innerHTML = menu.length ? menu.map((m) => `
      <tr>
        <td data-label="Day"><strong>${escapeHtml(m.day_of_week)}</strong></td>
        <td data-label="Meal">${escapeHtml(m.meal_type)} ${m.is_special ? '<span class="badge badge-gold">Special</span>' : ''}</td>
        <td data-label="Items">${escapeHtml(m.items)}</td>
        <td data-label="Timings">${escapeHtml(m.timings || '-')}</td>
      </tr>
    `).join('') : '<tr><td colspan="4" class="empty-state">No menu items configured yet.</td></tr>';
    if (fbBody) {
      fbBody.innerHTML = fbs.length ? fbs.map((f) => `
        <tr>
          <td data-label="Guest">${escapeHtml(f.guest_code)}</td>
          <td data-label="Meal">${formatDate(f.meal_date)} (${escapeHtml(f.meal_type)})</td>
          <td data-label="Type">${escapeHtml(f.feedback_type)} • ${f.rating}/5</td>
          <td data-label="Notes">${escapeHtml(f.comments || '-')}</td>
        </tr>
      `).join('') : '<tr><td colspan="4" class="empty-state">No guest food feedback yet.</td></tr>';
    }
  };
  document.getElementById('food-menu-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    await apiFetch('/api/food/menu', {
      method: 'POST',
      body: JSON.stringify({
        day_of_week: document.getElementById('fm-day').value,
        meal_type: document.getElementById('fm-meal').value,
        items: document.getElementById('fm-items').value.trim(),
        timings: document.getElementById('fm-timings').value.trim() || null,
        is_special: document.getElementById('fm-special').checked,
      }),
    });
    showToast('Weekly menu updated', 'success');
    await render();
  });
  await render();
}

async function loadVisitorsAdminPage() {
  const tbody = document.getElementById('visitors-body');
  const reqBody = document.getElementById('visitor-req-body');
  const guests = await apiFetch('/api/guests?page_size=200');
  const sel = document.getElementById('vis-guest-id');
  if (sel) sel.innerHTML = guests.items.map((g) => `<option value="${g.id}">${escapeHtml(g.guest_code)} - ${escapeHtml(g.full_name)}</option>`).join('');

  const render = async () => {
    const [vis, reqs] = await Promise.all([apiFetch('/api/visitors'), apiFetch('/api/visitors/requests')]);
    tbody.innerHTML = vis.length ? vis.map((v) => `
      <tr>
        <td data-label="Visitor"><strong>${escapeHtml(v.visitor_name)}</strong><div class="hint">${escapeHtml(v.visitor_mobile)}</div></td>
        <td data-label="Visiting">${escapeHtml(v.guest_code)} - ${escapeHtml(v.guest_name)}</td>
        <td data-label="Purpose">${escapeHtml(v.purpose)}</td>
        <td data-label="Entry">${formatDateTime(v.entry_time)}</td>
        <td data-label="Exit">${v.exit_time ? formatDateTime(v.exit_time) : `<button type="button" class="btn btn-sm btn-outline" data-vis-exit="${v.id}">Mark Exit</button>`}</td>
      </tr>
    `).join('') : '<tr><td colspan="5" class="empty-state">No visitor logs yet.</td></tr>';

    if (reqBody) {
      reqBody.innerHTML = reqs.length ? reqs.map((r) => `
        <tr>
          <td data-label="Guest">${escapeHtml(r.guest_code)}</td>
          <td data-label="Visitor">${escapeHtml(r.visitor_name)} (${escapeHtml(r.visitor_mobile)})</td>
          <td data-label="When">${formatDate(r.expected_date)} ${escapeHtml(r.expected_time || '')}</td>
          <td data-label="Status">${statusBadge(r.status)}</td>
          <td data-label="Action">
            ${r.status === 'Pending' ? `<button type="button" class="btn btn-sm btn-success" data-vreq="approve" data-id="${r.id}">Approve</button> <button type="button" class="btn btn-sm btn-danger" data-vreq="reject" data-id="${r.id}">Reject</button>` : '-'}
          </td>
        </tr>
      `).join('') : '<tr><td colspan="5" class="empty-state">No visitor pre-approval requests.</td></tr>';
    }
  };
  document.getElementById('visitor-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    await apiFetch('/api/visitors', {
      method: 'POST',
      body: JSON.stringify({
        guest_id: Number(document.getElementById('vis-guest-id').value),
        visitor_name: document.getElementById('vis-name').value.trim(),
        visitor_mobile: document.getElementById('vis-mobile').value.trim(),
        purpose: document.getElementById('vis-purpose').value.trim(),
      }),
    });
    showToast('Visitor checked in', 'success');
    e.target.reset();
    await render();
  });
  tbody.addEventListener('click', async (e) => {
    const btn = e.target.closest('[data-vis-exit]');
    if (!btn) return;
    await apiFetch(`/api/visitors/${btn.dataset.visExit}/exit`, { method: 'POST' });
    showToast('Visitor exit logged', 'success');
    await render();
  });
  reqBody?.addEventListener('click', async (e) => {
    const btn = e.target.closest('[data-vreq]');
    if (!btn) return;
    await apiFetch(`/api/visitors/requests/${btn.dataset.id}/${btn.dataset.vreq}`, { method: 'POST' });
    await render();
  });
  await render();
}

async function loadStaffAdminPage() {
  const tbody = document.getElementById('staff-body');
  const attBody = document.getElementById('attendance-body');
  const taskBody = document.getElementById('tasks-body');

  const render = async () => {
    const [staff, att, tasks] = await Promise.all([apiFetch('/api/staff'), apiFetch('/api/staff/attendance'), apiFetch('/api/staff/tasks')]);
    const opts = staff.map((s) => `<option value="${s.id}">${escapeHtml(s.staff_code)} - ${escapeHtml(s.full_name)}</option>`).join('');
    if (document.getElementById('att-staff-id')) document.getElementById('att-staff-id').innerHTML = opts;
    if (document.getElementById('task-staff-id')) document.getElementById('task-staff-id').innerHTML = opts;

    tbody.innerHTML = staff.length ? staff.map((s) => `
      <tr>
        <td data-label="Code">${escapeHtml(s.staff_code)}</td>
        <td data-label="Name"><strong>${escapeHtml(s.full_name)}</strong><div class="hint">${escapeHtml(s.phone)}</div></td>
        <td data-label="Role">${escapeHtml(s.designation)}</td>
        <td data-label="Salary">${formatINR(s.monthly_salary)}</td>
        <td data-label="Status">${statusBadge(s.is_active ? 'Active' : 'Inactive')}</td>
      </tr>
    `).join('') : '<tr><td colspan="5" class="empty-state">No staff members added.</td></tr>';

    attBody.innerHTML = att.length ? att.map((a) => `
      <tr>
        <td data-label="Staff">${escapeHtml(a.staff_name)}</td>
        <td data-label="Date">${formatDate(a.attendance_date)}</td>
        <td data-label="Status">${statusBadge(a.status)}</td>
        <td data-label="Shift">${escapeHtml(a.check_in_time || '-')} / ${escapeHtml(a.check_out_time || '-')}</td>
      </tr>
    `).join('') : '<tr><td colspan="4" class="empty-state">No attendance marked yet.</td></tr>';

    taskBody.innerHTML = tasks.length ? tasks.map((t) => `
      <tr>
        <td data-label="Staff">${escapeHtml(t.staff_name)}</td>
        <td data-label="Task">${escapeHtml(t.title)}</td>
        <td data-label="Priority">${escapeHtml(t.priority)}</td>
        <td data-label="Status">${statusBadge(t.status)}</td>
      </tr>
    `).join('') : '<tr><td colspan="4" class="empty-state">No tasks assigned.</td></tr>';
  };

  document.getElementById('staff-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    await apiFetch('/api/staff', {
      method: 'POST',
      body: JSON.stringify({
        full_name: document.getElementById('st-name').value.trim(),
        designation: document.getElementById('st-role').value.trim(),
        phone: document.getElementById('st-phone').value.trim(),
        joining_date: document.getElementById('st-join').value,
        monthly_salary: Number(document.getElementById('st-salary').value),
        duty_schedule: document.getElementById('st-shift').value.trim() || null,
      }),
    });
    showToast('Staff member added', 'success');
    e.target.reset();
    await render();
  });

  document.getElementById('attendance-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    await apiFetch('/api/staff/attendance', {
      method: 'POST',
      body: JSON.stringify({
        staff_id: Number(document.getElementById('att-staff-id').value),
        attendance_date: document.getElementById('att-date').value,
        status: document.getElementById('att-status').value,
        check_in_time: document.getElementById('att-in').value || null,
      }),
    });
    showToast('Attendance saved', 'success');
    await render();
  });

  document.getElementById('task-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    await apiFetch('/api/staff/tasks', {
      method: 'POST',
      body: JSON.stringify({
        staff_id: Number(document.getElementById('task-staff-id').value),
        title: document.getElementById('task-title').value.trim(),
        priority: document.getElementById('task-priority').value,
      }),
    });
    showToast('Task assigned', 'success');
    e.target.reset();
    await render();
  });

  await render();
}

async function loadExpensesAdminPage() {
  const tbody = document.getElementById('expenses-body');
  const utilBody = document.getElementById('utilities-body');
  const render = async () => {
    const [exps, acc, utils] = await Promise.all([
      apiFetch('/api/expenses'),
      apiFetch('/api/expenses/accounting/summary'),
      apiFetch('/api/expenses/utilities'),
    ]);
    document.getElementById('acc-income').textContent = formatINR(acc.operating_income);
    document.getElementById('acc-expense').textContent = formatINR(acc.total_expenses);
    document.getElementById('acc-profit').textContent = formatINR(acc.net_operating_profit);
    document.getElementById('acc-deposits').textContent = formatINR(acc.refundable_security_deposits_held);

    tbody.innerHTML = exps.length ? exps.map((x) => `
      <tr>
        <td data-label="Code">${escapeHtml(x.expense_code)}</td>
        <td data-label="Category">${escapeHtml(x.category)}</td>
        <td data-label="Title">${escapeHtml(x.title)}<div class="hint">${escapeHtml(x.vendor_name || '-')}</div></td>
        <td data-label="Date">${formatDate(x.expense_date)}</td>
        <td data-label="Amount"><strong>${formatINR(x.amount)}</strong></td>
      </tr>
    `).join('') : '<tr><td colspan="5" class="empty-state">No expenses recorded yet.</td></tr>';

    if (utilBody) {
      utilBody.innerHTML = utils.length ? utils.map((u) => `
        <tr>
          <td data-label="Type">${escapeHtml(u.utility_type)}</td>
          <td data-label="Month">${escapeHtml(u.billing_month)}</td>
          <td data-label="Units">${u.units_consumed !== null ? escapeHtml(u.units_consumed) : '-'}</td>
          <td data-label="Amount">${formatINR(u.amount)}</td>
          <td data-label="Status">${statusBadge(u.status)}</td>
        </tr>
      `).join('') : '<tr><td colspan="5" class="empty-state">No utility bills recorded.</td></tr>';
    }
  };
  document.getElementById('expense-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    await apiFetch('/api/expenses', {
      method: 'POST',
      body: JSON.stringify({
        category: document.getElementById('exp-cat').value,
        title: document.getElementById('exp-title').value.trim(),
        vendor_name: document.getElementById('exp-vendor').value.trim() || null,
        amount: Number(document.getElementById('exp-amount').value),
        expense_date: document.getElementById('exp-date').value,
        payment_mode: document.getElementById('exp-mode').value,
      }),
    });
    showToast('Expense recorded', 'success');
    e.target.reset();
    await render();
  });
  document.getElementById('utility-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    await apiFetch('/api/expenses/utilities', {
      method: 'POST',
      body: JSON.stringify({
        utility_type: document.getElementById('ut-type').value,
        billing_month: document.getElementById('ut-month').value,
        previous_reading: document.getElementById('ut-prev').value || null,
        current_reading: document.getElementById('ut-curr').value || null,
        amount: Number(document.getElementById('ut-amount').value),
        status: 'Unpaid',
      }),
    });
    showToast('Utility bill added', 'success');
    e.target.reset();
    await render();
  });
  await render();
}

async function loadInventoryAdminPage() {
  const tbody = document.getElementById('inventory-body');
  const render = async () => {
    const items = await apiFetch('/api/expenses/inventory');
    tbody.innerHTML = items.length ? items.map((i) => `
      <tr>
        <td data-label="Item"><strong>${escapeHtml(i.item_name)}</strong><div class="hint">${escapeHtml(i.category)}</div></td>
        <td data-label="Qty">${i.quantity} ${i.is_low_stock ? '<span class="badge badge-danger">Low Stock</span>' : ''}</td>
        <td data-label="Location">${escapeHtml(i.location)}</td>
        <td data-label="Condition">${statusBadge(i.condition)}</td>
        <td data-label="Cost">${formatINR(i.purchase_cost)}</td>
      </tr>
    `).join('') : '<tr><td colspan="5" class="empty-state">No inventory assets added.</td></tr>';
  };
  document.getElementById('inventory-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    await apiFetch('/api/expenses/inventory', {
      method: 'POST',
      body: JSON.stringify({
        item_name: document.getElementById('inv-name').value.trim(),
        category: document.getElementById('inv-cat').value,
        quantity: Number(document.getElementById('inv-qty').value),
        min_threshold: Number(document.getElementById('inv-min').value),
        purchase_cost: Number(document.getElementById('inv-cost').value || 0),
        location: document.getElementById('inv-loc').value.trim(),
        condition: document.getElementById('inv-cond').value,
      }),
    });
    showToast('Asset saved', 'success');
    e.target.reset();
    await render();
  });
  await render();
}

async function loadAgreementsAdminPage() {
  const docsBody = document.getElementById('documents-body');
  const agrBody = document.getElementById('agreements-body');
  const guests = await apiFetch('/api/guests?page_size=200');
  const opts = guests.items.map((g) => `<option value="${g.id}">${escapeHtml(g.guest_code)} - ${escapeHtml(g.full_name)}</option>`).join('');
  if (document.getElementById('doc-guest-id')) document.getElementById('doc-guest-id').innerHTML = opts;
  if (document.getElementById('agr-guest-id')) document.getElementById('agr-guest-id').innerHTML = opts;

  const render = async () => {
    const [docs, agrs] = await Promise.all([apiFetch('/api/documents'), apiFetch('/api/documents/agreements')]);
    docsBody.innerHTML = docs.length ? docs.map((d) => `
      <tr>
        <td data-label="Guest">${escapeHtml(d.guest_code)} - ${escapeHtml(d.guest_name)}</td>
        <td data-label="Type">${escapeHtml(d.document_type)}</td>
        <td data-label="File">${escapeHtml(d.original_filename)}</td>
        <td data-label="Status">${statusBadge(d.verification_status)}</td>
        <td data-label="Action">
          <a class="btn btn-sm btn-outline" href="/api/documents/${d.id}/download" target="_blank">View Securely</a>
          ${d.verification_status === 'Pending' ? `<button type="button" class="btn btn-sm btn-success" data-verify-doc="${d.id}">Verify</button>` : ''}
        </td>
      </tr>
    `).join('') : '<tr><td colspan="5" class="empty-state">No documents uploaded.</td></tr>';

    agrBody.innerHTML = agrs.length ? agrs.map((a) => `
      <tr>
        <td data-label="Agreement #">${escapeHtml(a.agreement_number)}</td>
        <td data-label="Guest">${escapeHtml(a.guest_code)} - ${escapeHtml(a.guest_name)}</td>
        <td data-label="Term">${formatDate(a.start_date)} to ${formatDate(a.expiry_date)} ${a.expiring_soon ? '<span class="badge badge-warning">Expiring Soon</span>' : ''}</td>
        <td data-label="Rent / Deposit">${formatINR(a.monthly_rent)} / ${formatINR(a.security_deposit)}</td>
        <td data-label="Status">${statusBadge(a.status)}</td>
      </tr>
    `).join('') : '<tr><td colspan="5" class="empty-state">No rental agreements recorded.</td></tr>';
  };

  document.getElementById('admin-doc-upload-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const fd = new FormData();
    fd.append('guest_id', document.getElementById('doc-guest-id').value);
    fd.append('document_type', document.getElementById('doc-type').value);
    fd.append('file', document.getElementById('doc-file').files[0]);
    await apiFetch('/api/documents/upload', { method: 'POST', body: fd });
    showToast('Document uploaded to private storage', 'success');
    e.target.reset();
    await render();
  });

  document.getElementById('agreement-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    await apiFetch('/api/documents/agreements', {
      method: 'POST',
      body: JSON.stringify({
        guest_id: Number(document.getElementById('agr-guest-id').value),
        start_date: document.getElementById('agr-start').value,
        expiry_date: document.getElementById('agr-end').value,
        monthly_rent: Number(document.getElementById('agr-rent').value),
        security_deposit: Number(document.getElementById('agr-dep').value),
      }),
    });
    showToast('Agreement created', 'success');
    e.target.reset();
    await render();
  });

  docsBody.addEventListener('click', async (e) => {
    const btn = e.target.closest('[data-verify-doc]');
    if (!btn) return;
    await apiFetch(`/api/documents/${btn.dataset.verifyDoc}/verify?status_val=Verified`, { method: 'POST' });
    showToast('Document verified', 'success');
    await render();
  });

  await render();
}

async function loadAnnouncementsAdminPage() {
  const tbody = document.getElementById('announcements-body');
  const render = async () => {
    const rows = await apiFetch('/api/admin/announcements');
    tbody.innerHTML = rows.length ? rows.map((a) => `
      <tr>
        <td data-label="Title"><strong>${escapeHtml(a.title)}</strong></td>
        <td data-label="Category">${escapeHtml(a.category)}</td>
        <td data-label="Scope">${escapeHtml(a.target_scope)}</td>
        <td data-label="Message">${escapeHtml(a.message)}</td>
        <td data-label="Published">${formatDateTime(a.created_at)}</td>
      </tr>
    `).join('') : '<tr><td colspan="5" class="empty-state">No announcements published.</td></tr>';
  };
  document.getElementById('announcement-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const res = await apiFetch('/api/admin/announcements', {
      method: 'POST',
      body: JSON.stringify({
        title: document.getElementById('ann-title').value.trim(),
        category: document.getElementById('ann-cat').value,
        target_scope: document.getElementById('ann-scope').value,
        message: document.getElementById('ann-msg').value.trim(),
      }),
    });
    showToast(`Announcement published to ${res.notified_count} guest(s)`, 'success');
    e.target.reset();
    await render();
  });
  await render();
}

async function loadActivitiesPage() {
  const tbody = document.getElementById('activities-body');
  const render = async () => {
    const q = new URLSearchParams();
    const mod = document.getElementById('act-module')?.value;
    const gc = document.getElementById('act-guest')?.value.trim();
    const df = document.getElementById('act-from')?.value;
    if (mod) q.set('module', mod);
    if (gc) q.set('guest_code', gc);
    if (df) q.set('date_from', df);
    const rows = await apiFetch(`/api/admin/activities?${q.toString()}`);
    tbody.innerHTML = rows.length ? rows.map((a) => `
      <tr>
        <td data-label="Time">${formatDateTime(a.created_at)}</td>
        <td data-label="Actor">${escapeHtml(a.guest_code || a.role)}</td>
        <td data-label="Module">${escapeHtml(a.module)}</td>
        <td data-label="Action">${escapeHtml(a.action)}</td>
        <td data-label="Description">${escapeHtml(a.description)}</td>
        <td data-label="Status">${statusBadge(a.status)}</td>
      </tr>
    `).join('') : '<tr><td colspan="6" class="empty-state">No activity logs match filter.</td></tr>';
  };
  document.getElementById('activity-filter-form')?.addEventListener('submit', (e) => { e.preventDefault(); render(); });
  await render();
}

async function loadSettingsPage() {
  const settingsMap = await apiFetch('/api/admin/settings');
  const container = document.getElementById('settings-fields');
  if (container) {
    container.innerHTML = Object.entries(settingsMap).map(([k, obj]) => `
      <div class="field">
        <label for="set-${escapeHtml(k)}">${escapeHtml(k.replaceAll('_', ' ').toUpperCase())}</label>
        <span class="hint">${escapeHtml(obj.description || '')}</span>
        <input id="set-${escapeHtml(k)}" name="${escapeHtml(k)}" value="${escapeHtml(obj.value)}">
      </div>
    `).join('');
  }
  document.getElementById('settings-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const payload = {};
    container.querySelectorAll('input').forEach((inp) => { payload[inp.name] = inp.value; });
    await apiFetch('/api/admin/settings', { method: 'PUT', body: JSON.stringify({ settings: payload }) });
    showToast('System settings saved', 'success');
  });

  document.getElementById('admin-change-pwd-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    await apiFetch('/api/auth/change-password', {
      method: 'POST',
      body: JSON.stringify({
        current_password: document.getElementById('sec-cur-pwd').value,
        new_password: document.getElementById('sec-new-pwd').value,
      }),
    });
    showToast('Password updated', 'success');
    e.target.reset();
  });

  document.querySelectorAll('input[name="theme-choice"]').forEach((r) => {
    r.addEventListener('change', () => setThemePreference(r.value));
  });
}
