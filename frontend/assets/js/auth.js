import { apiFetch, escapeHtml, showToast } from './api.js';
import { initThemeManager } from './config.js';
import { initAccessibleValidation } from './validation.js';

initThemeManager();

document.addEventListener('DOMContentLoaded', () => {
  initAccessibleValidation(document);
  loadBranding();
  wirePasswordToggles();

  const loginForm = document.getElementById('login-form');
  if (loginForm) {
    wireLoginForm(loginForm);
  }

  const registerForm = document.getElementById('register-form');
  if (registerForm) {
    wireRegisterForm(registerForm);
  }

  const resetReqForm = document.getElementById('reset-request-form');
  if (resetReqForm) {
    wirePasswordReset(resetReqForm);
  }
});

async function loadBranding() {
  try {
    const b = await apiFetch('/api/public/branding');
    document.querySelectorAll('[data-pg-name]').forEach((el) => { el.textContent = b.pg_name; });
    document.querySelectorAll('[data-pg-tagline]').forEach((el) => { el.textContent = b.pg_tagline; });
    document.querySelectorAll('[data-pg-address]').forEach((el) => { el.textContent = b.pg_address; });
    document.querySelectorAll('[data-pg-phone]').forEach((el) => { el.textContent = b.pg_phone; });
  } catch {
    // keep default branding
  }
}

function wirePasswordToggles() {
  document.querySelectorAll('[data-toggle-password]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const targetId = btn.dataset.togglePassword;
      const input = document.getElementById(targetId);
      if (!input) return;
      const showing = input.type === 'text';
      input.type = showing ? 'password' : 'text';
      btn.setAttribute('aria-pressed', showing ? 'false' : 'true');
      btn.textContent = showing ? 'Show' : 'Hide';
    });
  });
}

function wireLoginForm(form) {
  const alertBox = document.getElementById('login-alert');
  const submitBtn = form.querySelector('button[type="submit"]');

  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    if (!form.reportValidity()) return;

    if (alertBox) alertBox.hidden = true;
    submitBtn.disabled = true;
    submitBtn.textContent = 'Signing in...';

    try {
      const identifier = document.getElementById('identifier').value.trim();
      const password = document.getElementById('password').value;
      const res = await apiFetch('/api/auth/login', {
        method: 'POST',
        body: JSON.stringify({ identifier, password }),
      });

      if (res.must_change_password) {
        const forceDialog = document.getElementById('force-password-dialog');
        if (forceDialog) {
          wireForcePasswordDialog(forceDialog, res.redirect_url);
          forceDialog.showModal();
          return;
        }
      }
      window.location.href = res.redirect_url;
    } catch (err) {
      if (alertBox) {
        alertBox.textContent = err.message;
        alertBox.hidden = false;
      } else {
        showToast(err.message, 'error');
      }
    } finally {
      submitBtn.disabled = false;
      submitBtn.textContent = 'Sign In';
    }
  });
}

function wireForcePasswordDialog(dialog, redirectUrl) {
  const form = dialog.querySelector('form');
  const errEl = dialog.querySelector('#force-pwd-error');
  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    const cur = document.getElementById('force-cur-pwd').value;
    const nw = document.getElementById('force-new-pwd').value;
    const cf = document.getElementById('force-conf-pwd').value;
    if (nw !== cf) {
      errEl.textContent = 'New password and confirmation do not match.';
      errEl.hidden = false;
      return;
    }
    try {
      await apiFetch('/api/auth/change-password', {
        method: 'POST',
        body: JSON.stringify({ current_password: cur, new_password: nw }),
      });
      showToast('Password updated. Redirecting...', 'success');
      window.location.href = redirectUrl;
    } catch (err) {
      errEl.textContent = err.message;
      errEl.hidden = false;
    }
  });
}

function wireRegisterForm(form) {
  const submitBtn = form.querySelector('button[type="submit"]');
  const errBox = document.getElementById('register-error');

  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    if (!form.reportValidity()) return;

    const pwd = document.getElementById('reg-password').value;
    const cpwd = document.getElementById('reg-confirm-password').value;
    if (pwd !== cpwd) {
      errBox.textContent = 'Password and Confirm Password must match.';
      errBox.hidden = false;
      return;
    }
    errBox.hidden = true;
    submitBtn.disabled = true;
    submitBtn.textContent = 'Creating Guest Account...';

    try {
      const payload = {
        full_name: document.getElementById('reg-full-name').value.trim(),
        mobile: document.getElementById('reg-mobile').value.trim(),
        email: document.getElementById('reg-email').value.trim() || null,
        password: pwd,
        confirm_password: cpwd,
        gender: document.getElementById('reg-gender').value,
        date_of_birth: document.getElementById('reg-dob').value || null,
        permanent_address: document.getElementById('reg-address').value.trim(),
        emergency_contact: document.getElementById('reg-emergency').value.trim(),
        parent_guardian_contact: document.getElementById('reg-guardian').value.trim(),
        organization_name: document.getElementById('reg-org').value.trim() || null,
        preferred_room_type: document.getElementById('reg-room-type').value,
        expected_joining_date: document.getElementById('reg-joining-date').value || null,
      };

      const res = await apiFetch('/api/auth/register', {
        method: 'POST',
        body: JSON.stringify(payload),
      });

      // If profile photo or ID document was selected, log in silently for session & upload securely
      const photoFile = document.getElementById('reg-photo')?.files?.[0];
      const idFile = document.getElementById('reg-id-doc')?.files?.[0];
      if (photoFile || idFile) {
        await apiFetch('/api/auth/login', {
          method: 'POST',
          body: JSON.stringify({ identifier: res.guest_code, password: pwd }),
        });
        if (photoFile) {
          const fd = new FormData();
          fd.append('document_type', 'Profile Photo');
          fd.append('file', photoFile);
          await apiFetch('/api/documents/upload', { method: 'POST', body: fd });
        }
        if (idFile) {
          const fd2 = new FormData();
          fd2.append('document_type', 'ID Proof');
          fd2.append('file', idFile);
          await apiFetch('/api/documents/upload', { method: 'POST', body: fd2 });
        }
      }

      const successDlg = document.getElementById('reg-success-dialog');
      document.getElementById('generated-guest-id').textContent = res.guest_code;
      document.getElementById('reg-status-badge').innerHTML = escapeHtml(res.status);
      successDlg.showModal();
      form.reset();
    } catch (err) {
      errBox.textContent = err.message;
      errBox.hidden = false;
    } finally {
      submitBtn.disabled = false;
      submitBtn.textContent = 'Submit Registration';
    }
  });
}

function wirePasswordReset(reqForm) {
  const confirmForm = document.getElementById('reset-confirm-form');
  const msgEl = document.getElementById('reset-msg');

  reqForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    const guestCode = document.getElementById('reset-guest-id').value.trim();
    const channel = document.getElementById('reset-channel').value;
    try {
      const res = await apiFetch('/api/auth/password-reset/request', {
        method: 'POST',
        body: JSON.stringify({ guest_code: guestCode, channel }),
      });
      msgEl.textContent = `${res.message} (${res.delivery_status}: ${res.delivery_detail})`;
      msgEl.hidden = false;
      if (confirmForm) {
        document.getElementById('confirm-guest-id').value = guestCode.toUpperCase();
        confirmForm.hidden = false;
      }
    } catch (err) {
      msgEl.textContent = err.message;
      msgEl.hidden = false;
    }
  });

  if (confirmForm) {
    confirmForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      try {
        await apiFetch('/api/auth/password-reset/confirm', {
          method: 'POST',
          body: JSON.stringify({
            guest_code: document.getElementById('confirm-guest-id').value.trim(),
            otp: document.getElementById('reset-otp').value.trim(),
            new_password: document.getElementById('reset-new-pwd').value,
          }),
        });
        showToast('Password reset successful! You can sign in now.', 'success');
        document.getElementById('reset-dialog')?.close();
      } catch (err) {
        msgEl.textContent = err.message;
        msgEl.hidden = false;
      }
    });
  }
}
