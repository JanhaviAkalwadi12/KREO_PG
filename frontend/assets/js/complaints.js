import { apiFetch, escapeHtml, formatDateTime, showToast, statusBadge } from './api.js';
import { initAppShell } from './dashboard.js';

document.addEventListener('DOMContentLoaded', async () => {
  const role = document.body.dataset.role || 'ADMIN';
  const me = await initAppShell({
    expectedRole: role,
    pageTitle: role === 'ADMIN' ? 'Complaints & Maintenance' : 'My Complaints & Support',
    breadcrumb: role === 'ADMIN' ? 'Admin / Operations' : 'Guest Portal',
  });
  if (!me) return;

  let staffList = [];
  if (role === 'ADMIN') {
    staffList = await apiFetch('/api/staff');
  }

  const render = async () => {
    const listEl = document.getElementById('complaints-list');
    const q = new URLSearchParams();
    const st = document.getElementById('f-cmp-status')?.value;
    if (st) q.set('status_filter', st);
    const items = await apiFetch(`/api/complaints?${q.toString()}`);

    if (!items.length) {
      listEl.innerHTML = '<div class="empty-state card"><strong>No complaints found</strong>Everything looks peaceful right now.</div>';
      return;
    }

    listEl.innerHTML = items.map((c) => `
      <article class="card mb-2">
        <div class="flex-between">
          <div>
            <strong>${escapeHtml(c.complaint_code)} — ${escapeHtml(c.title)}</strong>
            <div class="hint">${escapeHtml(c.guest_code)} (${escapeHtml(c.guest_name)}) • Room ${escapeHtml(c.room_number || '-')} • ${escapeHtml(c.category)} • ${formatDateTime(c.created_at)}</div>
          </div>
          <div class="flex-row">
            ${statusBadge(c.priority)}
            ${statusBadge(c.status)}
          </div>
        </div>
        <p class="mt-1">${escapeHtml(c.description)}</p>
        ${c.has_image ? `<p><a href="/api/complaints/${c.id}/image" target="_blank" class="btn btn-sm btn-outline">View Attached Image</a></p>` : ''}
        ${role === 'ADMIN' ? `
          <div class="flex-row mt-1">
            <select class="input-control" style="max-inline-size:200px;" data-cmp-status="${c.id}">
              ${['Submitted', 'Acknowledged', 'In Progress', 'Waiting for Parts', 'Resolved', 'Closed'].map((s) => `<option value="${s}" ${c.status === s ? 'selected' : ''}>${s}</option>`).join('')}
            </select>
            <select class="input-control" style="max-inline-size:200px;" data-cmp-staff="${c.id}">
              <option value="">-- Assign Staff --</option>
              ${staffList.map((s) => `<option value="${s.id}" ${c.assigned_staff_id === s.id ? 'selected' : ''}>${escapeHtml(s.full_name)} (${escapeHtml(s.designation)})</option>`).join('')}
            </select>
            <button type="button" class="btn btn-sm btn-primary" data-save-cmp="${c.id}">Update</button>
          </div>
        ` : `<div class="hint">Assigned Staff: ${escapeHtml(c.assigned_staff_name || 'Pending assignment')}</div>`}
        <div class="mt-2" style="border-block-start:1px solid var(--border-subtle);padding-block-start:0.75rem;">
          <div class="hint mb-2">Updates & Comments (${c.comments.length})</div>
          ${c.comments.map((cm) => `<div class="hint" style="margin-block-end:0.35rem;"><strong>${escapeHtml(cm.author_role)}:</strong> ${escapeHtml(cm.comment_text)} (${formatDateTime(cm.created_at)})</div>`).join('')}
          <form class="flex-row mt-1" data-comment-form="${c.id}">
            <input type="text" class="input-control" placeholder="Add comment or update..." required style="flex:1;">
            <button type="submit" class="btn btn-sm btn-outline">Post</button>
          </form>
        </div>
      </article>
    `).join('');

    listEl.querySelectorAll('[data-save-cmp]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        const cid = btn.dataset.saveCmp;
        const stVal = listEl.querySelector(`[data-cmp-status="${cid}"]`).value;
        const staffVal = listEl.querySelector(`[data-cmp-staff="${cid}"]`).value;
        await apiFetch(`/api/complaints/${cid}`, {
          method: 'PUT',
          body: JSON.stringify({
            status: stVal,
            assigned_staff_id: staffVal ? Number(staffVal) : null,
          }),
        });
        showToast('Complaint updated', 'success');
        await render();
      });
    });

    listEl.querySelectorAll('[data-comment-form]').forEach((form) => {
      form.addEventListener('submit', async (e) => {
        e.preventDefault();
        const cid = form.dataset.commentForm;
        const txt = form.querySelector('input').value.trim();
        await apiFetch(`/api/complaints/${cid}/comments`, {
          method: 'POST',
          body: JSON.stringify({ comment_text: txt }),
        });
        showToast('Comment posted', 'success');
        await render();
      });
    });
  };

  document.getElementById('complaint-create-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const created = await apiFetch('/api/complaints', {
      method: 'POST',
      body: JSON.stringify({
        title: document.getElementById('cmp-title').value.trim(),
        category: document.getElementById('cmp-cat').value,
        priority: document.getElementById('cmp-priority').value,
        description: document.getElementById('cmp-desc').value.trim(),
      }),
    });
    const imgFile = document.getElementById('cmp-image')?.files?.[0];
    if (imgFile) {
      const fd = new FormData();
      fd.append('file', imgFile);
      await apiFetch(`/api/complaints/${created.id}/image`, { method: 'POST', body: fd });
    }
    showToast(`Complaint ${created.complaint_code} submitted`, 'success');
    e.target.reset();
    await render();
  });

  document.getElementById('cmp-filter-form')?.addEventListener('submit', (e) => {
    e.preventDefault();
    render();
  });

  await render();
});
