import { apiFetch, escapeHtml, formatDate, formatINR, showToast, statusBadge } from './api.js';
import { initAppShell } from './dashboard.js';

document.addEventListener('DOMContentLoaded', async () => {
  const page = document.body.dataset.page || 'rooms';
  const me = await initAppShell({
    expectedRole: 'ADMIN',
    pageTitle: page === 'beds' ? 'Bed Allocation & Check-in' : 'Room & Bed Management',
    breadcrumb: 'Admin / Property',
  });
  if (!me) return;

  await loadBuildingsAndRooms();
  if (page === 'beds') {
    await loadAllocationForms();
  }
});

async function loadBuildingsAndRooms() {
  const buildings = await apiFetch('/api/rooms/buildings');
  const floors = await apiFetch('/api/rooms/floors');
  const rooms = await apiFetch('/api/rooms');

  const bSel1 = document.getElementById('fl-building-id');
  const bSel2 = document.getElementById('rm-building-id');
  const bOpts = buildings.map((b) => `<option value="${b.id}">${escapeHtml(b.name)} (${escapeHtml(b.code)})</option>`).join('');
  if (bSel1) bSel1.innerHTML = bOpts;
  if (bSel2) bSel2.innerHTML = bOpts;

  const fSel = document.getElementById('rm-floor-id');
  if (fSel) {
    fSel.innerHTML = floors.map((f) => `<option value="${f.id}">${escapeHtml(f.label)} (Bldg #${f.building_id})</option>`).join('');
  }

  const matrix = document.getElementById('room-occupancy-matrix');
  if (matrix) {
    if (!rooms.length) {
      matrix.innerHTML = '<div class="empty-state card"><strong>No rooms configured yet</strong>Create a Building, Floor, and Room above to visualize bed occupancy.</div>';
    } else {
      matrix.innerHTML = rooms.map((r) => `
        <article class="room-card">
          <div class="flex-between">
            <div>
              <strong>Room ${escapeHtml(r.room_number)}</strong>
              <div class="hint">${escapeHtml(r.building_name || '')} • ${escapeHtml(r.floor_label || '')}</div>
            </div>
            ${statusBadge(r.status)}
          </div>
          <div class="hint mt-1">${escapeHtml(r.room_type)} • ${r.is_ac ? 'AC' : 'Non-AC'} • ${escapeHtml(r.bathroom_type)} • ${formatINR(r.base_rent)}/mo</div>
          <div class="bed-grid">
            ${r.beds.map((b) => {
              const cls = b.status === 'Available' ? 'bed-available' : b.status === 'Occupied' ? 'bed-occupied' : b.status === 'Reserved' ? 'bed-reserved' : 'bed-maintenance';
              return `
                <div class="bed-tile ${cls}">
                  <div><strong>Bed ${escapeHtml(b.bed_label)}</strong></div>
                  <div>${escapeHtml(b.status)}</div>
                  <div>${b.guest_code ? escapeHtml(b.guest_code) : formatINR(b.monthly_rent)}</div>
                </div>
              `;
            }).join('')}
          </div>
        </article>
      `).join('');
    }
  }

  document.getElementById('building-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    await apiFetch('/api/rooms/buildings', {
      method: 'POST',
      body: JSON.stringify({
        name: document.getElementById('bl-name').value.trim(),
        code: document.getElementById('bl-code').value.trim(),
        gender_policy: document.getElementById('bl-policy').value,
      }),
    });
    showToast('Building added', 'success');
    window.location.reload();
  });

  document.getElementById('floor-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    await apiFetch('/api/rooms/floors', {
      method: 'POST',
      body: JSON.stringify({
        building_id: Number(document.getElementById('fl-building-id').value),
        floor_number: Number(document.getElementById('fl-num').value),
        label: document.getElementById('fl-label').value.trim(),
      }),
    });
    showToast('Floor added', 'success');
    window.location.reload();
  });

  document.getElementById('room-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    await apiFetch('/api/rooms', {
      method: 'POST',
      body: JSON.stringify({
        building_id: Number(document.getElementById('rm-building-id').value),
        floor_id: Number(document.getElementById('rm-floor-id').value),
        room_number: document.getElementById('rm-num').value.trim(),
        room_type: document.getElementById('rm-type').value,
        capacity: Number(document.getElementById('rm-cap').value),
        is_ac: document.getElementById('rm-ac').checked,
        bathroom_type: document.getElementById('rm-bath').value,
        base_rent: Number(document.getElementById('rm-rent').value),
        auto_create_beds: true,
      }),
    });
    showToast('Room & beds created', 'success');
    window.location.reload();
  });

  await loadCheckoutsTable();
}

async function loadAllocationForms() {
  const [guests, rooms] = await Promise.all([apiFetch('/api/guests?page_size=200'), apiFetch('/api/rooms')]);
  const gSel = document.getElementById('alloc-guest-id');
  const bSel = document.getElementById('alloc-bed-id');
  if (gSel) {
    gSel.innerHTML = guests.items.map((g) => `<option value="${g.id}">${escapeHtml(g.guest_code)} - ${escapeHtml(g.full_name)} (${escapeHtml(g.status)})</option>`).join('');
  }
  const availableBeds = [];
  rooms.forEach((r) => {
    r.beds.filter((b) => b.status === 'Available').forEach((b) => {
      availableBeds.push({ roomId: r.id, bedId: b.id, label: `Room ${r.room_number} - Bed ${b.bed_label} (${formatINR(b.monthly_rent)})`, rent: b.monthly_rent });
    });
  });
  if (bSel) {
    bSel.innerHTML = availableBeds.length
      ? availableBeds.map((x) => `<option value="${x.bedId}" data-room="${x.roomId}" data-rent="${x.rent}">${escapeHtml(x.label)}</option>`).join('')
      : '<option value="">No vacant beds available</option>';
  }

  document.getElementById('allocate-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const opt = bSel.selectedOptions[0];
    if (!opt || !opt.value) {
      showToast('Select an available bed.', 'error');
      return;
    }
    const depAmt = Number(document.getElementById('alloc-deposit').value || 0);
    const rentVal = Number(document.getElementById('alloc-rent').value || opt.dataset.rent);
    if (depAmt > 0) {
      await apiFetch('/api/rooms/checkin', {
        method: 'POST',
        body: JSON.stringify({
          guest_id: Number(gSel.value),
          room_id: Number(opt.dataset.room),
          bed_id: Number(opt.value),
          checkin_date: document.getElementById('alloc-date').value,
          agreed_rent: rentVal,
          deposit_collected: depAmt,
        }),
      });
    } else {
      await apiFetch('/api/rooms/allocate', {
        method: 'POST',
        body: JSON.stringify({
          guest_id: Number(gSel.value),
          bed_id: Number(opt.value),
          start_date: document.getElementById('alloc-date').value,
          agreed_rent: rentVal,
        }),
      });
    }
    showToast('Bed allocated successfully!', 'success');
    window.location.reload();
  });
}

async function loadCheckoutsTable() {
  const tbody = document.getElementById('checkouts-body');
  if (!tbody) return;
  const rows = await apiFetch('/api/rooms/checkouts');
  tbody.innerHTML = rows.length ? rows.map((c) => `
    <tr>
      <td data-label="Guest">${escapeHtml(c.guest_code)} - ${escapeHtml(c.guest_name)}</td>
      <td data-label="Planned Date">${formatDate(c.planned_checkout_date)}</td>
      <td data-label="Refund">${formatINR(c.deposit_refund_amount)}</td>
      <td data-label="Status">${statusBadge(c.status)}</td>
      <td data-label="Action">
        ${c.status !== 'Completed' ? `<button type="button" class="btn btn-sm btn-primary" data-complete-co="${c.id}">Complete Checkout</button>` : '-'}
      </td>
    </tr>
  `).join('') : '<tr><td colspan="5" class="empty-state">No checkout requests.</td></tr>';

  tbody.addEventListener('click', async (e) => {
    const btn = e.target.closest('[data-complete-co]');
    if (!btn) return;
    const cond = window.prompt('Room condition notes:', 'Good - no damages');
    const ded = Number(window.prompt('Deductions (INR):', '0') || '0');
    const ref = Number(window.prompt('Deposit refund amount (INR):', '0') || '0');
    await apiFetch(`/api/rooms/checkouts/${btn.dataset.completeCo}/process`, {
      method: 'POST',
      body: JSON.stringify({ status: 'Completed', room_condition: cond, deductions: ded, deposit_refund_amount: ref }),
    });
    showToast('Checkout completed and bed released!', 'success');
    await loadCheckoutsTable();
  });
}
