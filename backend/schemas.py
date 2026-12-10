from datetime import date, datetime
from decimal import Decimal
from typing import Any, List, Optional
from pydantic import BaseModel, Field, field_validator

from backend.utils.validators import (
    validate_billing_month,
    validate_mobile,
    validate_password_strength,
)


class LoginRequest(BaseModel):
    identifier: str = Field(..., min_length=2, max_length=80)  # 'admin' or Guest ID 'PG0001'
    password: str = Field(..., min_length=1, max_length=128)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=128)
    new_password: str = Field(..., min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def check_pwd(cls, v: str) -> str:
        return validate_password_strength(v)


class PasswordResetRequest(BaseModel):
    guest_code: str = Field(..., min_length=3, max_length=20)
    channel: str = Field(default="email", pattern="^(email|mobile)$")


class PasswordResetConfirm(BaseModel):
    guest_code: str = Field(..., min_length=3, max_length=20)
    otp: str = Field(..., min_length=6, max_length=12)
    new_password: str = Field(..., min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def check_pwd(cls, v: str) -> str:
        return validate_password_strength(v)


class GuestRegistrationRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=150)
    mobile: str = Field(..., min_length=8, max_length=20)
    email: Optional[str] = Field(default=None, max_length=160)
    password: str = Field(..., min_length=8, max_length=128)
    confirm_password: str = Field(..., min_length=8, max_length=128)
    gender: str = Field(..., pattern="^(Male|Female|Other)$")
    date_of_birth: Optional[date] = None
    permanent_address: str = Field(..., min_length=5, max_length=500)
    emergency_contact: str = Field(..., min_length=5, max_length=120)
    parent_guardian_contact: str = Field(..., min_length=5, max_length=120)
    organization_name: Optional[str] = Field(default=None, max_length=160)
    preferred_room_type: Optional[str] = Field(default="Double Sharing", max_length=60)
    expected_joining_date: Optional[date] = None

    @field_validator("mobile")
    @classmethod
    def check_mobile(cls, v: str) -> str:
        return validate_mobile(v)

    @field_validator("password")
    @classmethod
    def check_pwd(cls, v: str) -> str:
        return validate_password_strength(v)


class AdminCreateGuestRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=150)
    mobile: str = Field(..., min_length=8, max_length=20)
    email: Optional[str] = Field(default=None, max_length=160)
    password: str = Field(..., min_length=8, max_length=128)
    gender: str = Field(..., pattern="^(Male|Female|Other)$")
    date_of_birth: Optional[date] = None
    permanent_address: str = Field(..., min_length=5, max_length=500)
    emergency_contact: str = Field(..., min_length=5, max_length=120)
    parent_guardian_contact: str = Field(..., min_length=5, max_length=120)
    organization_name: Optional[str] = Field(default=None, max_length=160)
    preferred_room_type: Optional[str] = None
    expected_joining_date: Optional[date] = None
    status: str = Field(default="Approved")
    monthly_rent_override: Optional[Decimal] = None
    rent_due_day: int = Field(default=5, ge=1, le=28)

    @field_validator("mobile")
    @classmethod
    def check_mobile(cls, v: str) -> str:
        return validate_mobile(v)

    @field_validator("password")
    @classmethod
    def check_pwd(cls, v: str) -> str:
        return validate_password_strength(v)


class GuestUpdateRequest(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=150)
    mobile: Optional[str] = None
    email: Optional[str] = None
    gender: Optional[str] = None
    date_of_birth: Optional[date] = None
    permanent_address: Optional[str] = None
    emergency_contact: Optional[str] = None
    parent_guardian_contact: Optional[str] = None
    organization_name: Optional[str] = None
    preferred_room_type: Optional[str] = None
    expected_joining_date: Optional[date] = None
    monthly_rent_override: Optional[Decimal] = None
    rent_due_day: Optional[int] = Field(default=None, ge=1, le=28)
    status: Optional[str] = None
    notes: Optional[str] = None


class RegistrationReviewRequest(BaseModel):
    status: str = Field(..., pattern="^(Under Verification|Approved|Rejected|Active Tenant)$")
    remarks: Optional[str] = Field(default=None, max_length=500)


class BuildingCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    code: str = Field(..., min_length=1, max_length=20)
    address: Optional[str] = None
    gender_policy: str = Field(default="Co-Living", pattern="^(Men|Women|Co-Living)$")


class FloorCreate(BaseModel):
    building_id: int
    floor_number: int = Field(..., ge=0, le=50)
    label: str = Field(..., min_length=1, max_length=60)


class RoomCreate(BaseModel):
    building_id: int
    floor_id: int
    room_number: str = Field(..., min_length=1, max_length=30)
    room_type: str = Field(..., pattern="^(Single|Double|Triple|Four)$")
    capacity: int = Field(..., ge=1, le=6)
    is_ac: bool = False
    bathroom_type: str = Field(default="Attached", pattern="^(Attached|Common)$")
    base_rent: Decimal = Field(..., gt=0)
    status: str = Field(default="Available", pattern="^(Available|Occupied|Reserved|Under Maintenance)$")
    amenities: Optional[str] = None
    auto_create_beds: bool = True


class RoomUpdate(BaseModel):
    room_type: Optional[str] = None
    capacity: Optional[int] = Field(default=None, ge=1, le=6)
    is_ac: Optional[bool] = None
    bathroom_type: Optional[str] = None
    base_rent: Optional[Decimal] = Field(default=None, gt=0)
    status: Optional[str] = Field(default=None, pattern="^(Available|Occupied|Reserved|Under Maintenance)$")
    amenities: Optional[str] = None


class BedCreate(BaseModel):
    room_id: int
    bed_label: str = Field(..., min_length=1, max_length=20)
    monthly_rent: Decimal = Field(..., gt=0)
    status: str = Field(default="Available", pattern="^(Available|Occupied|Reserved|Under Maintenance)$")


class BedUpdate(BaseModel):
    monthly_rent: Optional[Decimal] = Field(default=None, gt=0)
    status: Optional[str] = Field(default=None, pattern="^(Available|Occupied|Reserved|Under Maintenance)$")


class AllocateBedRequest(BaseModel):
    guest_id: int
    bed_id: int
    start_date: date
    agreed_rent: Optional[Decimal] = Field(default=None, gt=0)
    notes: Optional[str] = None


class RentPlanCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    room_type: str
    is_ac: bool = False
    monthly_amount: Decimal = Field(..., gt=0)
    security_deposit_amount: Decimal = Field(..., ge=0)
    late_fee_per_day: Decimal = Field(default=Decimal("0.00"), ge=0)
    grace_days: int = Field(default=3, ge=0, le=30)
    due_day_of_month: int = Field(default=5, ge=1, le=28)


class GenerateInvoicesRequest(BaseModel):
    billing_month: str
    utility_charges: Decimal = Field(default=Decimal("0.00"), ge=0)

    @field_validator("billing_month")
    @classmethod
    def check_month(cls, v: str) -> str:
        return validate_billing_month(v)


class InvoiceAdjustRequest(BaseModel):
    late_fee: Optional[Decimal] = Field(default=None, ge=0)
    discount_amount: Optional[Decimal] = Field(default=None, ge=0)
    adjustment_amount: Optional[Decimal] = None
    utility_charges: Optional[Decimal] = Field(default=None, ge=0)
    due_date: Optional[date] = None
    notes: Optional[str] = None


class PaymentCreateRequest(BaseModel):
    guest_id: Optional[int] = None  # Admin provides; Guest route overrides with own guest.id
    invoice_id: Optional[int] = None
    payment_type: str = Field(default="Rent", pattern="^(Rent|Advance|Deposit|Laundry)$")
    amount: Decimal = Field(..., gt=0)
    payment_mode: str = Field(..., pattern="^(Cash|UPI|Bank Transfer|Online Gateway)$")
    reference_number: Optional[str] = Field(default=None, max_length=120)
    payment_date: date
    verify_immediately: bool = False
    notes: Optional[str] = None


class RazorpayOrderRequest(BaseModel):
    invoice_id: Optional[int] = None
    amount: Decimal = Field(..., gt=0)


class RazorpayVerifyRequest(BaseModel):
    razorpay_order_id: str
    razorpay_payment_id: str
    razorpay_signature: str


class ReceiptCancelRequest(BaseModel):
    reason: str = Field(..., min_length=5, max_length=400)


class SecurityDepositCreate(BaseModel):
    guest_id: int
    amount_collected: Decimal = Field(..., gt=0)
    collected_date: date
    payment_mode: str = Field(..., pattern="^(Cash|UPI|Bank Transfer|Online Gateway)$")
    payment_reference: Optional[str] = None


class SecurityDepositSettle(BaseModel):
    deductions_amount: Decimal = Field(default=Decimal("0.00"), ge=0)
    damage_charges: Decimal = Field(default=Decimal("0.00"), ge=0)
    outstanding_dues_adjusted: Decimal = Field(default=Decimal("0.00"), ge=0)
    refunded_amount: Decimal = Field(default=Decimal("0.00"), ge=0)
    refund_eligible: bool = True
    settlement_notes: Optional[str] = None
    reference_number: Optional[str] = None


class ComplaintCreate(BaseModel):
    title: str = Field(..., min_length=3, max_length=180)
    description: str = Field(..., min_length=5, max_length=2000)
    category: str = Field(..., min_length=2, max_length=50)
    priority: str = Field(default="Medium", pattern="^(Low|Medium|High|Emergency)$")


class ComplaintUpdate(BaseModel):
    status: Optional[str] = Field(
        default=None,
        pattern="^(Submitted|Acknowledged|In Progress|Waiting for Parts|Resolved|Closed)$",
    )
    priority: Optional[str] = Field(default=None, pattern="^(Low|Medium|High|Emergency)$")
    assigned_staff_id: Optional[int] = None


class ComplaintCommentCreate(BaseModel):
    comment_text: str = Field(..., min_length=1, max_length=1000)


class FoodMenuUpsert(BaseModel):
    day_of_week: str = Field(..., pattern="^(Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)$")
    meal_type: str = Field(..., pattern="^(Breakfast|Lunch|Evening Snacks|Dinner)$")
    items: str = Field(..., min_length=2, max_length=1000)
    timings: Optional[str] = Field(default=None, max_length=60)
    is_special: bool = False


class FoodFeedbackCreate(BaseModel):
    meal_date: date
    meal_type: str = Field(..., pattern="^(Breakfast|Lunch|Evening Snacks|Dinner)$")
    rating: int = Field(..., ge=1, le=5)
    feedback_type: str = Field(default="Rating", pattern="^(Rating|Complaint|Opt-Out|Opt-In)$")
    comments: Optional[str] = Field(default=None, max_length=500)


class VisitorCreate(BaseModel):
    guest_id: int
    visitor_name: str = Field(..., min_length=2, max_length=120)
    visitor_mobile: str = Field(..., min_length=8, max_length=20)
    purpose: str = Field(..., min_length=2, max_length=160)
    notes: Optional[str] = None


class VisitorRequestCreate(BaseModel):
    visitor_name: str = Field(..., min_length=2, max_length=120)
    visitor_mobile: str = Field(..., min_length=8, max_length=20)
    purpose: str = Field(..., min_length=2, max_length=160)
    expected_date: date
    expected_time: Optional[str] = None


class StaffCreate(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    designation: str = Field(..., min_length=2, max_length=80)
    phone: str = Field(..., min_length=8, max_length=20)
    email: Optional[str] = None
    joining_date: date
    monthly_salary: Decimal = Field(..., ge=0)
    duty_schedule: Optional[str] = None


class StaffAttendanceCreate(BaseModel):
    staff_id: int
    attendance_date: date
    status: str = Field(..., pattern="^(Present|Absent|Half Day|Leave)$")
    check_in_time: Optional[str] = None
    check_out_time: Optional[str] = None
    remarks: Optional[str] = None


class StaffTaskCreate(BaseModel):
    staff_id: int
    title: str = Field(..., min_length=2, max_length=160)
    description: Optional[str] = None
    due_date: Optional[date] = None
    priority: str = Field(default="Normal", pattern="^(Low|Normal|High|Urgent)$")


class VendorCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=140)
    category: str = Field(..., min_length=2, max_length=60)
    contact_person: Optional[str] = None
    phone: str = Field(..., min_length=8, max_length=20)
    email: Optional[str] = None
    address: Optional[str] = None


class ExpenseCreate(BaseModel):
    category: str = Field(..., min_length=2, max_length=50)
    title: str = Field(..., min_length=2, max_length=160)
    vendor_id: Optional[int] = None
    vendor_name: Optional[str] = None
    amount: Decimal = Field(..., gt=0)
    expense_date: date
    payment_mode: str = Field(..., pattern="^(Cash|UPI|Bank Transfer|Card|Online)$")
    notes: Optional[str] = None


class InventoryCreate(BaseModel):
    item_name: str = Field(..., min_length=2, max_length=120)
    category: str = Field(..., min_length=2, max_length=60)
    quantity: int = Field(..., ge=0)
    min_threshold: int = Field(default=2, ge=0)
    purchase_date: Optional[date] = None
    purchase_cost: Decimal = Field(default=Decimal("0.00"), ge=0)
    location: str = Field(..., min_length=2, max_length=120)
    condition: str = Field(default="Good", pattern="^(Good|Fair|Damaged|Needs Replacement)$")
    maintenance_status: str = Field(default="Operational")


class LaundryCreate(BaseModel):
    guest_id: int
    vendor_id: Optional[int] = None
    clothes_count: int = Field(..., ge=1, le=200)
    received_date: date
    charge_amount: Decimal = Field(default=Decimal("0.00"), ge=0)
    notes: Optional[str] = None


class UtilityBillCreate(BaseModel):
    utility_type: str = Field(..., pattern="^(Electricity|Water|Internet|Generator)$")
    building_id: Optional[int] = None
    room_id: Optional[int] = None
    billing_month: str
    previous_reading: Optional[Decimal] = None
    current_reading: Optional[Decimal] = None
    amount: Decimal = Field(..., ge=0)
    due_date: Optional[date] = None
    status: str = Field(default="Unpaid", pattern="^(Unpaid|Paid)$")
    notes: Optional[str] = None


class AgreementCreate(BaseModel):
    guest_id: int
    room_id: Optional[int] = None
    start_date: date
    expiry_date: date
    monthly_rent: Decimal = Field(..., gt=0)
    security_deposit: Decimal = Field(..., ge=0)
    notice_period_days: int = Field(default=30, ge=0, le=180)
    document_id: Optional[int] = None


class CheckinCreate(BaseModel):
    guest_id: int
    room_id: int
    bed_id: int
    checkin_date: date
    documents_verified: bool = True
    agreed_rent: Decimal = Field(..., gt=0)
    deposit_collected: Decimal = Field(default=Decimal("0.00"), ge=0)
    deposit_mode: str = Field(default="UPI")
    deposit_reference: Optional[str] = None
    remarks: Optional[str] = None


class CheckoutRequestCreate(BaseModel):
    planned_checkout_date: date
    settlement_notes: Optional[str] = None


class CheckoutProcessRequest(BaseModel):
    status: str = Field(..., pattern="^(Under Review|Approved|Completed|Rejected)$")
    actual_checkout_date: Optional[date] = None
    notice_period_met: bool = True
    room_condition: Optional[str] = None
    outstanding_rent: Decimal = Field(default=Decimal("0.00"), ge=0)
    deductions: Decimal = Field(default=Decimal("0.00"), ge=0)
    deposit_refund_amount: Decimal = Field(default=Decimal("0.00"), ge=0)
    settlement_notes: Optional[str] = None


class EnquiryCreate(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=150)
    mobile: str = Field(..., min_length=8, max_length=20)
    email: Optional[str] = None
    preferred_room_type: str = Field(..., min_length=2, max_length=60)
    expected_joining_date: Optional[date] = None
    budget: Optional[Decimal] = Field(default=None, ge=0)
    follow_up_date: Optional[date] = None
    booking_advance: Decimal = Field(default=Decimal("0.00"), ge=0)
    is_waitlisted: bool = False
    notes: Optional[str] = None


class AnnouncementCreate(BaseModel):
    title: str = Field(..., min_length=3, max_length=180)
    message: str = Field(..., min_length=3, max_length=3000)
    category: str = Field(default="General")
    target_scope: str = Field(default="all_active", pattern="^(all_active|building|room|selected_guests)$")
    target_building_id: Optional[int] = None
    target_room_id: Optional[int] = None
    target_guest_ids: Optional[List[int]] = None
    scheduled_for: Optional[datetime] = None


class NotificationPreferenceUpdate(BaseModel):
    in_app_enabled: bool = True
    email_enabled: bool = True
    whatsapp_enabled: bool = False
    sms_enabled: bool = False
    rent_reminder_days_csv: str = "5,2,0"


class SettingsUpdate(BaseModel):
    settings: dict[str, Any]


class LeaveRequestCreate(BaseModel):
    from_date: date
    to_date: date
    reason: str = Field(..., min_length=3, max_length=500)
    emergency_contact: Optional[str] = None


class RoomChangeRequestCreate(BaseModel):
    preferred_room_type: str = Field(..., min_length=2, max_length=60)
    reason: str = Field(..., min_length=3, max_length=500)


class GuestFeedbackCreate(BaseModel):
    category: str = Field(..., min_length=2, max_length=60)
    rating: int = Field(..., ge=1, le=5)
    comments: str = Field(..., min_length=3, max_length=1000)
