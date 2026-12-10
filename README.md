# PG Management System (PGMS) — Royal Modern Luxury Edition

A complete, production-oriented Paying Guest accommodation management platform built with **HTML5, CSS3, Vanilla ES6+ JavaScript, FastAPI, SQLAlchemy, PostgreSQL/SQLite, Argon2, JWT (HttpOnly cookies + CSRF), and ReportLab PDF generation**, structured for **Vercel** serverless deployment.

## Key Features
- **Two Strict Account Roles**: `ADMIN` (single bootstrapped owner console, no public admin signup) and `GUEST` (permanent auto-generated Guest IDs `PG0001`, `PG0002`, ... with strict backend data isolation).
- **Security Hardening**: Argon2 password hashing, HttpOnly/SameSite cookies, `X-CSRF-Token` double-submit validation, forced default password change on first admin login, 5-attempt lockout, immutable activity audit logs, private authenticated document downloads, and backend Razorpay signature/webhook verification.
- **Complete Admin Modules**: Dashboard with 6 Chart.js analytics charts, Guest Management & 9-tab profiles, Registration Approvals, Building/Floor/Room/Bed visual occupancy matrix, Monthly Rent Invoice generation & deduplicated automated reminders, Payment verification, Automatic PDF Receipts, Security Deposit settlements, Complaints, Food & Mess, Visitors, Staff & Attendance, Expenses & P/L Accounting, Inventory low-stock alerts, Laundry & Utilities, Agreements, Enquiries CRM, Announcements, 16 CSV/Excel/PDF Reports, and System Settings.
- **Complete Guest Portal**: Personal dashboard, Profile editor, Room & Bed view, Leave/Room-Change/Checkout requests, Rent invoices, Payment submission, Official PDF Receipt downloads, Security Deposit statements, Private Documents, Weekly Food Menu, Complaints, Visitor Requests, Announcements, and Security Settings.

---

## Local Development Setup

### 1. Prerequisites
- Python 3.11+
- `pip`

### 2. Install Dependencies
```bash
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
# source .venv/bin/activate

pip install -r requirements.txt
```

### 3. Configure Environment
```bash
copy .env.example .env   # On Linux/macOS: cp .env.example .env
```
Update `JWT_SECRET_KEY` in `.env` with a strong random string (`python -c "import secrets; print(secrets.token_hex(32))"`).

### 4. Run Database Migrations & Initialize Admin
```bash
alembic upgrade head
python -m backend.init_db
```
Initial bootstrap administrator credentials (only created once when no admin exists):
- **Username**: `admin`
- **Initial Password**: `admin123`
- On first login, you will be **forced immediately** to change this password before any admin APIs become accessible.

### 5. Start the Application Locally
```bash
uvicorn backend.main:app --reload --port 8000
```
Open `http://127.0.0.1:8000` in your browser.

---

## Running Automated Tests
```bash
pytest -v
```
Tests verify forced admin password change, login rate-limiting/lockout, CSRF enforcement, unique Guest IDs, room capacity & bed double-booking prevention, invoice & reminder deduplication, partial payment + PDF receipt generation, strict guest-to-guest data isolation, private document protection, and CSV/Excel/PDF report exports.

---

## Vercel Deployment Instructions

1. **Provision Managed PostgreSQL**: Create a PostgreSQL database on **Neon** or **Supabase** and copy its connection string (`postgresql+psycopg2://...?sslmode=require`).
2. **Provision Private Storage**: Create a **private** Supabase Storage bucket (e.g., `pgms-documents`) and set `STORAGE_BACKEND=supabase`, `SUPABASE_URL`, and `SUPABASE_SERVICE_ROLE_KEY`. (Do not use local filesystem storage on Vercel serverless functions.)
3. **Set Vercel Environment Variables**:
   - `ENVIRONMENT=production`
   - `SERVE_STATIC_FRONTEND=false`
   - `DATABASE_URL=<your-postgres-url>`
   - `JWT_SECRET_KEY=<strong-random-64-char-hex>`
   - `COOKIE_SECURE=true`
   - `CORS_ORIGINS=https://your-domain.vercel.app`
   - `CRON_SECRET=<strong-random-secret>` (Vercel automatically sends `Authorization: Bearer <CRON_SECRET>` to `/api/cron/rent-reminders`)
   - Optional integrations: `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET`, `SMTP_*`, `WHATSAPP_*`, `SMS_*`.
4. **Run Migrations Against Production DB**:
   ```bash
   DATABASE_URL="postgresql+psycopg2://..." alembic upgrade head
   DATABASE_URL="postgresql+psycopg2://..." python -m backend.init_db
   ```
   After `init_db` creates the initial admin, set `ADMIN_AUTO_BOOTSTRAP=false` in Vercel environment variables and immediately sign in to change `admin123`.
5. **Deploy to Vercel**:
   ```bash
   vercel --prod
   ```
   `vercel.json` routes `/api/(.*)` to `api/index.py` (FastAPI ASGI serverless function) and rewrites `/`, `/login.html`, `/register.html`, `/admin/*`, `/guest/*`, and `/assets/*` to `/frontend/*`. It also schedules `/api/cron/rent-reminders` daily at `08:00 UTC`.

---

## Troubleshooting
- **403 `PASSWORD_CHANGE_REQUIRED` on Admin APIs**: Sign in at `/login.html` and complete the forced password change dialog.
- **403 `Invalid or missing CSRF token`**: Ensure cookies are enabled and `CORS_ORIGINS` matches the exact browser origin (`http://localhost:8000` vs `http://127.0.0.1:8000`).
- **WhatsApp / Email / SMS shows `Skipped_Unconfigured`**: External messaging providers are intentionally not faked; configure `SMTP_*`, `WHATSAPP_*`, or `SMS_*` environment variables to enable live delivery.
- **Razorpay returns 503**: Configure `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, and `RAZORPAY_WEBHOOK_SECRET`, or use UPI/Bank Transfer manual verification.
