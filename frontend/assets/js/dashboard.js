import { apiFetch, escapeHtml, showToast } from './api.js';
import { initThemeManager, toggleThemeQuick } from './config.js';
import { initTopbarInteractiveFeatures } from './notifications.js';
import { initAccessibleValidation } from './validation.js';

initThemeManager();

const ADMIN_NAV = [
  { group: 'Overview', items: [
    { label: 'Dashboard', href: '/admin/dashboard.html' },
    { label: 'Admission Enquiries', href: '/admin/guests.html#enquiries' },
    { label: 'Registration Approvals', href: '/admin/registrations.html' },
  ]},
  { group: 'Residents & Rooms', items: [
    { label: 'Guest Management', href: '/admin/guests.html' },
    { label: 'Room Management', href: '/admin/rooms.html' },
    { label: 'Bed Allocation', href: '/admin/beds.html' },
    { label: 'Check-in / Check-out', href: '/admin/rooms.html#checkins' },
  ]},
  { group: 'Finance & Billing', items: [
    { label: 'Rent Management', href: '/admin/rent.html' },
    { label: 'Payments', href: '/admin/payments.html' },
    { label: 'Receipts & Invoices', href: '/admin/receipts.html' },
    { label: 'Security Deposit', href: '/admin/deposits.html' },
    { label: 'Expenses & Accounting', href: '/admin/expenses.html' },
  ]},
  { group: 'Operations', items: [
    { label: 'Complaints & Maintenance', href: '/admin/complaints.html' },
    { label: 'Food & Mess', href: '/admin/food.html' },
    { label: 'Visitor Management', href: '/admin/visitors.html' },
    { label: 'Staff & Attendance', href: '/admin/staff.html' },
    { label: 'Inventory', href: '/admin/inventory.html' },
    { label: 'Laundry & Utilities', href: '/admin/expenses.html#utilities' },
    { label: 'Documents & Agreements', href: '/admin/agreements.html' },
  ]},
  { group: 'Insights & System', items: [
    { label: 'Announcements & Notices', href: '/admin/notifications.html' },
    { label: 'Reports & Analytics', href: '/admin/reports.html' },
    { label: 'Activity Logs', href: '/admin/activities.html' },
    { label: 'Settings & Security', href: '/admin/settings.html' },
  ]},
];

const GUEST_NAV = [
  { group: 'My Residence', items: [
    { label: 'My Dashboard', href: '/guest/dashboard.html' },
    { label: 'My Profile', href: '/guest/profile.html' },
    { label: 'My Room & Bed', href: '/guest/my-room.html' },
    { label: 'My Documents', href: '/guest/documents.html' },
  ]},
  { group: 'Rent & Receipts', items: [
    { label: 'My Rent', href: '/guest/my-rent.html' },
    { label: 'My Payments', href: '/guest/payments.html' },
    { label: 'Download Receipts', href: '/guest/receipts.html' },
    { label: 'Security Deposit', href: '/guest/deposit.html' },
  ]},
  { group: 'Services & Requests', items: [
    { label: 'Food Menu', href: '/guest/food-menu.html' },
    { label: 'Complaints', href: '/guest/complaints.html' },
    { label: 'Visitor Request', href: '/guest/visitors.html' },
    { label: 'Leave & Room Change', href: '/guest/my-room.html#requests' },
    { label: 'Checkout Request', href: '/guest/my-room.html#checkout' },
  ]},
  { group: 'Updates & Account', items: [
    { label: 'Announcements', href: '/guest/announcements.html' },
    { label: 'Feedback & Support', href: '/guest/announcements.html#feedback' },
    { label: 'Account Security', href: '/guest/settings.html' },
  ]},
];

export async function initAppShell({ expectedRole, pageTitle, breadcrumb }) {
  initAccessibleValidation(document);

  let me;
  try {
    me = await apiFetch('/api/auth/me');
  } catch {
    window.location.href = '/login.html';
    return null;
  }

  if (expectedRole && me.role !== expectedRole) {
    window.location.href = me.role === 'ADMIN' ? '/admin/dashboard.html' : '/guest/dashboard.html';
    return null;
  }

  if (me.role === 'ADMIN' && me.must_change_password) {
    renderForcedPasswordModal();
  }

  const shell = document.getElementById('app-shell');
  const currentPath = window.location.pathname;
  const navGroups = me.role === 'ADMIN' ? ADMIN_NAV : GUEST_NAV;

  const sidebarHtml = `
    <aside class="sidebar" aria-label="Primary">
      <div class="sidebar-brand">
        <div class="brand-mark">
          <div class="brand-crest">PG</div>
          <div class="brand-text">
            <div class="brand-title" data-pg-name>Royal Haven PG</div>
            <div class="brand-sub">${me.role === 'ADMIN' ? 'Owner Console' : escapeHtml(me.guest_code || 'Resident')}</div>
          </div>
        </div>
        <button type="button" id="collapse-sidebar-btn" class="icon-btn" aria-label="Toggle sidebar" style="background:rgba(255,255,255,0.1);color:#fff;border-color:rgba(255,255,255,0.2);">⇄</button>
      </div>
      <nav class="sidebar-nav" aria-label="Module navigation">
        ${navGroups.map((grp) => `
          <div class="nav-group-label">${escapeHtml(grp.group)}</div>
          ${grp.items.map((item) => {
            const baseHref = item.href.split('#')[0];
            const isCurrent = currentPath === baseHref && !item.href.includes('#');
            return `<a class="nav-link" href="${item.href}" ${isCurrent ? 'aria-current="page"' : ''}>
              <span class="nav-icon" aria-hidden="true">•</span>
              <span class="nav-text">${escapeHtml(item.label)}</span>
            </a>`;
          }).join('')}
        `).join('')}
        <div class="nav-group-label">Session</div>
        <button type="button" id="sidebar-logout-btn" class="nav-link" style="background:none;border:none;width:100%;text-align:start;cursor:pointer;">
          <span class="nav-icon" aria-hidden="true">⎋</span>
          <span class="nav-text">Logout</span>
        </button>
      </nav>
    </aside>
    <div class="sidebar-backdrop" id="sidebar-backdrop"></div>
  `;

  const topbarHtml = `
    <header class="topbar">
      <div class="topbar-left">
        <button type="button" id="mobile-nav-btn" class="icon-btn mobile-menu-btn" aria-label="Open navigation">☰</button>
        <div>
          <div class="breadcrumbs">${escapeHtml(breadcrumb || (me.role === 'ADMIN' ? 'Admin' : 'Guest Portal'))} / ${escapeHtml(pageTitle)}</div>
          <h1 class="page-heading">${escapeHtml(pageTitle)}</h1>
        </div>
      </div>
      <div class="topbar-actions">
        <search class="global-search">
          <label for="global-search-input" class="visually-hidden">Global search</label>
          <input type="search" id="global-search-input" placeholder="Search rooms, receipts, complaints..." autocomplete="off">
          <div id="global-search-results" class="search-results-panel" hidden></div>
        </search>
        <button type="button" id="theme-toggle-btn" class="icon-btn" aria-label="Toggle color theme" title="Switch light or dark theme">◐</button>
        <button type="button" popovertarget="notif-popover" class="icon-btn" aria-label="Notifications">
          🔔
          <span id="notif-badge" class="notif-badge" hidden>0</span>
        </button>
        <div id="notif-popover" popover class="popover-panel">
          <div class="flex-between mb-2">
            <strong>Notifications</strong>
            <button type="button" id="mark-all-read-btn" class="btn btn-sm btn-outline">Mark all read</button>
          </div>
          <div id="notif-popover-list"></div>
        </div>
        <button type="button" popovertarget="profile-popover" class="btn btn-outline btn-sm">
          <span>${escapeHtml(me.display_name || me.username)}</span>
        </button>
        <div id="profile-popover" popover class="popover-panel" style="inline-size:230px;">
          <div style="margin-block-end:0.65rem;padding-block-end:0.65rem;border-block-end:1px solid var(--border-subtle);">
            <strong>${escapeHtml(me.display_name || me.username)}</strong>
            <div class="hint">${escapeHtml(me.guest_code || me.role)}</div>
          </div>
          <div style="display:flex;flex-direction:column;gap:0.35rem;">
            <a class="search-result-item" href="${me.role === 'ADMIN' ? '/admin/settings.html' : '/guest/profile.html'}">My Profile</a>
            <a class="search-result-item" href="${me.role === 'ADMIN' ? '/admin/settings.html#security' : '/guest/settings.html'}">Change Password & Security</a>
            <button type="button" id="profile-logout-btn" class="btn btn-danger btn-sm mt-1">Logout</button>
          </div>
        </div>
      </div>
    </header>
  `;

  if (shell) {
    const mainCol = shell.querySelector('.main-column');
    shell.insertAdjacentHTML('afterbegin', sidebarHtml);
    if (mainCol) mainCol.insertAdjacentHTML('afterbegin', topbarHtml);

    if (me.role === 'ADMIN') {
      shell.insertAdjacentHTML('beforeend', `
        <div class="quick-action-fab no-print">
          <button type="button" class="btn btn-gold" popovertarget="quick-actions-menu">+ Quick Action</button>
          <div id="quick-actions-menu" popover class="quick-action-menu">
            <a href="/admin/guests.html?action=new">Add Guest</a>
            <a href="/admin/payments.html?action=new">Record Payment</a>
            <a href="/admin/rent.html">Generate Monthly Rent</a>
            <a href="/admin/beds.html">Allocate Bed</a>
            <a href="/admin/expenses.html?action=new">Log Expense</a>
            <a href="/admin/notifications.html">Publish Announcement</a>
          </div>
        </div>
      `);
    }
  }

  document.getElementById('collapse-sidebar-btn')?.addEventListener('click', () => {
    shell?.classList.toggle('sidebar-collapsed');
  });
  document.getElementById('mobile-nav-btn')?.addEventListener('click', () => {
    shell?.classList.toggle('mobile-nav-open');
  });
  document.getElementById('sidebar-backdrop')?.addEventListener('click', () => {
    shell?.classList.remove('mobile-nav-open');
  });
  document.getElementById('theme-toggle-btn')?.addEventListener('click', toggleThemeQuick);

  const doLogout = async () => {
    try {
      await apiFetch('/api/auth/logout', { method: 'POST' });
    } finally {
      window.location.href = '/login.html';
    }
  };
  document.getElementById('sidebar-logout-btn')?.addEventListener('click', doLogout);
  document.getElementById('profile-logout-btn')?.addEventListener('click', doLogout);

  initTopbarInteractiveFeatures();
  loadPublicBranding();
  return me;
}

async function loadPublicBranding() {
  try {
    const b = await apiFetch('/api/public/branding');
    document.querySelectorAll('[data-pg-name]').forEach((el) => { el.textContent = b.pg_name; });
  } catch {
    // ignore
  }
}

function renderForcedPasswordModal() {
  if (document.getElementById('admin-force-pwd-modal')) return;
  const dlg = document.createElement('dialog');
  dlg.id = 'admin-force-pwd-modal';
  dlg.setAttribute('closedby', 'none');
  dlg.innerHTML = `
    <div class="dialog-head"><h1>Security Requirement: Change Default Password</h1></div>
    <form id="admin-force-pwd-form">
      <div class="dialog-body">
        <p class="muted">You must replace the bootstrap password before accessing owner modules.</p>
        <div class="field"><label for="af-cur">Current Password</label><input id="af-cur" type="password" required autocomplete="current-password"></div>
        <div class="field"><label for="af-new">New Password</label><span class="hint">Min 8 chars with uppercase, lowercase, and number.</span><input id="af-new" type="password" minlength="8" required autocomplete="new-password"></div>
        <div class="field"><label for="af-cnf">Confirm New Password</label><input id="af-cnf" type="password" minlength="8" required autocomplete="new-password"></div>
        <div id="af-err" class="error-msg" style="display:block;" hidden></div>
      </div>
      <div class="dialog-foot">
        <button type="submit" class="btn btn-primary">Update Password</button>
      </div>
    </form>
  `;
  document.body.appendChild(dlg);
  dlg.addEventListener('cancel', (e) => e.preventDefault());
  dlg.querySelector('form').addEventListener('submit', async (e) => {
    e.preventDefault();
    const cur = document.getElementById('af-cur').value;
    const nw = document.getElementById('af-new').value;
    const cnf = document.getElementById('af-cnf').value;
    const err = document.getElementById('af-err');
    if (nw !== cnf) {
      err.textContent = 'Passwords do not match.';
      err.hidden = false;
      return;
    }
    try {
      await apiFetch('/api/auth/change-password', { method: 'POST', body: JSON.stringify({ current_password: cur, new_password: nw }) });
      showToast('Administrator password updated!', 'success');
      dlg.close();
      window.location.reload();
    } catch (ex) {
      err.textContent = ex.message;
      err.hidden = false;
    }
  });
  dlg.showModal();
}
