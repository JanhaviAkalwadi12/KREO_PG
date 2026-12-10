# PGMS Database Schema Reference

The relational database is defined in [backend/models.py](file:///backend/models.py) and managed with Alembic migrations in `migrations/`.

## Core Identity & Auth
- `users`: Central authentication records (`id`, `username`, `role` [`ADMIN`|`GUEST`], `password_hash` [Argon2], `is_active`, `must_change_password`, `failed_login_attempts`, `locked_until`, `token_version`, `last_login_at`).
- `admin_profiles`: Administrator contact and designation metadata (`user_id` FK -> `users.id`).
- `guest_id_sequences`: Atomic counter guaranteeing unique, never-reused permanent Guest IDs (`PG0001`, `PG0002`, ...).
- `guest_profiles`: Resident details (`user_id` FK, unique `guest_code`, `status`, contacts, organization, `monthly_rent_override`, `rent_due_day`).
- `guest_registrations`: Onboarding workflow & admin verification decisions.
- `guest_documents`: Private document metadata (`storage_backend`, `storage_key`, `verification_status`) — never exposed via public URLs.
- `password_reset_tokens`: Hashed OTP tokens with expiration and one-time `used_at` tracking.

## Property, Rooms & Allocations
- `buildings`: Building/wing definitions and gender policies.
- `floors`: Unique `(building_id, floor_number)` floors.
- `rooms`: Room type (`Single`|`Double`|`Triple`|`Four`), capacity, AC flag, bathroom type, base rent, status.
- `beds`: Individual beds (`room_id`, `bed_label`, `monthly_rent`, `status`, `current_guest_id`).
- `room_allocations`: Historical and active bed assignments (`is_active`, `agreed_rent`, `start_date`, `end_date`).
- `checkin_records` & `checkout_records`: Check-in onboarding and checkout notice/settlement records.

## Billing, Payments, Receipts & Deposits
- `rent_plans`: Reusable rent and late-fee policy templates.
- `rent_invoices`: Monthly invoices with unique constraint `(guest_id, billing_month)` preventing duplicate billing.
- `reminder_dispatches`: Unique `(invoice_id, reminder_stage, channel)` audit log preventing duplicate reminders.
- `payments`: Payment records (`Cash`, `UPI`, `Bank Transfer`, `Online Gateway`) with verification state.
- `payment_transactions`: Gateway order/payment/webhook audit trail (e.g., Razorpay).
- `receipts`: Immutable issued receipts (`receipt_number`, financial snapshot, status `Issued`|`Cancelled`, cancellation audit fields).
- `security_deposits` & `deposit_transactions`: Refundable deposit tracking separated from operating revenue.

## Operations, Accounting & Audit
- `complaints` & `complaint_comments`: Ticket lifecycle, staff assignment, and conversation thread.
- `food_menus` & `food_feedback`: Weekly schedule and meal opt-in/opt-out/rating logs.
- `visitors` & `visitor_requests`: Security entry/exit logs and guest pre-approval requests.
- `staff`, `staff_attendance`, `staff_tasks`: Staff directory, daily attendance, and task tracking.
- `vendors`, `expenses`, `inventory`, `laundry_requests`, `utility_bills`, `agreements`: Full operational ledgers.
- `admission_enquiries`, `announcements`, `notifications`, `notification_preferences`, `leave_requests`, `room_change_requests`, `guest_feedback`, `system_settings`, `activity_logs`.
