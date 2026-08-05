from dataclasses import dataclass, field
from datetime import datetime, date
from typing import List, Optional

# ── Roles ─────────────────────────────────────────────────────────────────────
ROLES = [
    "admin", "manager", "accountant", "sales", "inventory", "hr",
    "restaurant_cashier", "restaurant_waiter", "restaurant_kitchen",
]

ROLE_LABELS = {
    "admin":     "Administrator",
    "manager":   "Manager",
    "accountant":"Accountant",
    "sales":     "Sales Staff",
    "inventory": "Inventory Staff",
    "hr":        "HR Staff",
    "restaurant_cashier": "Restaurant Cashier",
    "restaurant_waiter":  "Restaurant Waiter",
    "restaurant_kitchen": "Kitchen Staff",
}

# Module access per role: {role: [allowed modules]}
ROLE_ACCESS = {
    "admin":     ["dashboard","manager","inventory","sales","crm","expenses","invoices",
                  "accounts","hr","settings","documents","claims","users","restaurant","services"],
    "manager":   ["dashboard","manager","inventory","sales","crm","expenses","invoices",
                  "accounts","hr","documents","claims","users","restaurant","services"],
    "accountant":["dashboard","expenses","invoices","accounts",
                  "documents","claims"],
    "sales":     ["dashboard","sales","crm","invoices","documents","claims","restaurant"],
    "inventory": ["dashboard","inventory","documents","claims","restaurant"],
    "hr":        ["dashboard","hr","documents","claims"],
    "restaurant_cashier": ["dashboard","restaurant","sales","documents","claims"],
    "restaurant_waiter":  ["dashboard","restaurant","documents","claims"],
    "restaurant_kitchen": ["dashboard","restaurant","documents","claims"],
}

EXPENSE_CATEGORIES = [
    "Rent","Utilities","Salaries","Supplies",
    "Marketing","Transport","Maintenance","Other",
]

# Hybrid finance: tag expenses to inventory, service, or both (shared).
EXPENSE_BUSINESS_LINES = ("inventory", "service", "shared")
EXPENSE_BUSINESS_LINE_LABELS = {
    "inventory": "Inventory",
    "service": "Service",
    "shared": "Both",
}

ACCOUNT_TYPES = ["asset","liability","equity","revenue","expense"]
CURRENCIES = ["USD","TZS","KES","UGX","ZAR","NGN","GHS","EUR","GBP","INR"]
TIMEZONES = [
    "UTC",
    "Africa/Nairobi",
    "Africa/Dar_es_Salaam",
    "Africa/Kampala",
    "Africa/Lagos",
    "Africa/Johannesburg",
    "Europe/London",
    "Europe/Berlin",
    "Asia/Dubai",
    "Asia/Kolkata",
    "Asia/Singapore",
    "America/New_York",
    "America/Chicago",
    "America/Los_Angeles",
]
BUSINESS_TYPES = [
    "Retail","Wholesale","Restaurant / Food",
    "Services","Manufacturing","Freelance","Other",
]


@dataclass
class User:
    full_name: str
    email: str
    password_hash: str
    role: str = "sales"
    id: int = None
    is_active: bool = True
    discount_percentage: float = 0.0
    discount_enabled: bool = False
    created_at: datetime = field(default_factory=datetime.now)

    @property
    def role_label(self): return ROLE_LABELS.get(self.role, self.role)

    @property
    def handle(self):
        base = self.email.split("@")[0].strip().replace(" ", "").lower()
        return f"@{base}" if base else f"@user{self.id or ''}"

    @property
    def allowed_modules(self):
        # Unknown / legacy roles still get a usable shell (not an empty sidebar).
        return ROLE_ACCESS.get(self.role, ["dashboard", "settings"])

    def can_access(self, module): return module in self.allowed_modules

    def __post_init__(self):
        if not self.full_name.strip(): raise ValueError("Full name required.")
        if "@" not in self.email: raise ValueError("Invalid email.")
        if self.role not in ROLES: raise ValueError(f"Invalid role: {self.role}")


@dataclass
class BusinessProfile:
    user_id: int
    business_name: str
    business_type: str
    currency: str
    timezone: str = "UTC"
    vat_percent: float = 16.0
    default_invoice_due_days: int = 30
    id: int = None
    created_at: datetime = field(default_factory=datetime.now)


@dataclass
class ExpenseLimit:
    category: str = "all"
    daily: float = 0.0
    monthly: float = 0.0
    yearly: float = 0.0
    user_id: int = None
    role: str = None
    id: int = None


# ── Core Business ─────────────────────────────────────────────────────────────

@dataclass
class Product:
    name: str; price: float; cost_price: float
    stock: int; min_stock: int
    product_type: str = "storable"
    stock_bucket: str = "sales"
    initial_stock: int = 0
    service_definition: dict = field(default_factory=dict)
    id: int = None
    created_at: datetime = field(default_factory=datetime.now)

    @property
    def margin(self): return round(self.price - self.cost_price, 2)
    @property
    def is_low_stock(self): return self.stock <= self.min_stock

    def __post_init__(self):
        if not self.name.strip(): raise ValueError("Name required.")
        if self.price < 0: raise ValueError("Price cannot be negative.")
        if self.stock < 0: raise ValueError("Stock cannot be negative.")
        if self.service_definition is None:
            self.service_definition = {}
        bucket = str(self.stock_bucket or "sales").strip().lower() or "sales"
        if bucket not in ("sales", "materials"):
            bucket = "sales"
        self.stock_bucket = bucket


@dataclass
class Sale:
    product_id: int; product_name: str
    quantity: int; unit_price: float; unit_cost: float
    customer_id: Optional[int] = None
    invoice_id: Optional[int] = None
    created_by: int = None
    product_type: str = "storable"  # storable | service
    id: int = None
    created_at: datetime = field(default_factory=datetime.now)

    @property
    def total_revenue(self): return round(self.unit_price * self.quantity, 2)
    @property
    def total_cost(self): return round(self.unit_cost * self.quantity, 2)
    @property
    def profit(self): return round(self.total_revenue - self.total_cost, 2)


@dataclass
class DiscountRequest:
    product_id: int; product_name: str
    quantity: int; requested_price: float; regular_price: float
    discount_percentage: float
    requested_by: int
    status: str = "pending"  # pending, approved, rejected
    approved_by: int = None
    notes: str = ""
    id: int = None
    created_at: datetime = field(default_factory=datetime.now)

    @property
    def discount_amount(self): return round(self.regular_price - self.requested_price, 2)
    @property
    def total_requested(self): return round(self.requested_price * self.quantity, 2)
    @property
    def total_regular(self): return round(self.regular_price * self.quantity, 2)


@dataclass
class Expense:
    title: str; amount: float; category: str
    created_by: int = None
    id: int = None
    created_at: datetime = field(default_factory=datetime.now)
    business_line: str = "shared"

    def __post_init__(self):
        if not self.title.strip(): raise ValueError("Title required.")
        if self.amount <= 0: raise ValueError("Amount must be > 0.")
        if self.category not in EXPENSE_CATEGORIES: self.category = "Other"
        line = str(self.business_line or "shared").strip().lower() or "shared"
        if line not in EXPENSE_BUSINESS_LINES:
            line = "shared"
        self.business_line = line


@dataclass
class InvoiceLine:
    product_id: int; product_name: str
    quantity: float; unit_price: float
    description: str = ""
    id: int = None; invoice_id: int = None

    @property
    def subtotal(self): return round(self.quantity * self.unit_price, 2)


@dataclass
class Invoice:
    customer_name: str
    customer_email: str = ""; customer_address: str = ""
    invoice_number: str = ""; status: str = "Draft"
    vat_percent: float = 16.0
    discount_percent: float = 0.0
    notes: str = ""
    pdf_path: str = ""
    pdf_generated_at: Optional[datetime] = None
    lines: List[InvoiceLine] = field(default_factory=list)
    customer_id: Optional[int] = None
    amount_paid: float = 0.0
    affects_business: bool = True
    public_id: str = ""
    created_by: int = None
    id: int = None
    created_at: datetime = field(default_factory=datetime.now)
    due_date: Optional[date] = None

    @property
    def subtotal(self):
        cached = getattr(self, "_list_subtotal", None)
        if cached is not None and not self.lines:
            return float(cached)
        return round(sum(l.subtotal for l in self.lines), 2)

    @property
    def discount_amount(self):
        pct = float(self.discount_percent or 0)
        if pct <= 0:
            return 0.0
        return round(self.subtotal * pct / 100, 2)

    @property
    def net_subtotal(self):
        return round(self.subtotal - self.discount_amount, 2)

    @property
    def vat_amount(self):
        if not self.vat_percent or self.vat_percent <= 0:
            return 0.0
        return round(self.net_subtotal * self.vat_percent / 100, 2)

    @property
    def total(self):
        return round(self.net_subtotal + self.vat_amount, 2)


# ── Accounts ──────────────────────────────────────────────────────────────────

@dataclass
class Account:
    code: str; name: str; type: str
    currency: str = "USD"; notes: str = ""
    parent_id: int = None; is_active: bool = True
    id: int = None
    created_at: datetime = field(default_factory=datetime.now)


@dataclass
class JournalLine:
    account_id: int; label: str = ""
    debit: float = 0.0; credit: float = 0.0
    currency: str = "USD"
    id: int = None; entry_id: int = None

    @property
    def is_balanced(self): return self.debit == 0 or self.credit == 0


@dataclass
class JournalEntry:
    reference: str; date: date; description: str
    lines: List[JournalLine] = field(default_factory=list)
    status: str = "draft"; created_by: int = None
    id: int = None
    created_at: datetime = field(default_factory=datetime.now)

    @property
    def total_debit(self): return round(sum(l.debit for l in self.lines), 2)
    @property
    def total_credit(self): return round(sum(l.credit for l in self.lines), 2)
    @property
    def is_balanced(self): return abs(self.total_debit - self.total_credit) < 0.01


@dataclass
class Bill:
    bill_number: str; vendor_name: str; amount: float
    due_date: date = None; status: str = "unpaid"
    notes: str = ""; account_id: int = None
    created_by: int = None
    id: int = None
    created_at: datetime = field(default_factory=datetime.now)


@dataclass
class BankAccount:
    name: str; bank_name: str; account_no: str
    currency: str = "USD"; balance: float = 0.0
    is_active: bool = True
    id: int = None
    created_at: datetime = field(default_factory=datetime.now)


@dataclass
class BankTransaction:
    bank_account_id: int; date: date
    description: str; amount: float; type: str
    is_reconciled: bool = False
    id: int = None
    created_at: datetime = field(default_factory=datetime.now)


@dataclass
class Budget:
    name: str; amount: float; period: str
    start_date: date; end_date: date
    category: str = ""; account_id: int = None
    created_by: int = None
    id: int = None
    created_at: datetime = field(default_factory=datetime.now)


@dataclass
class Asset:
    name: str; asset_type: str; purchase_date: date
    purchase_price: float; salvage_value: float = 0.0
    useful_life_years: int = 5
    depreciation_method: str = "straight_line"
    account_id: int = None; status: str = "active"
    id: int = None
    created_at: datetime = field(default_factory=datetime.now)

    @property
    def annual_depreciation(self):
        if self.depreciation_method == "straight_line":
            return round((self.purchase_price - self.salvage_value)
                         / max(self.useful_life_years, 1), 2)
        return 0.0


DOCUMENT_AGENDAS = [
    "Bank Slips",
    "Bank Statements",
    "Invoices",
    "Receipts",
    "Tax",
    "Payroll",
    "Contracts",
    "Audit",
    "Other",
]


@dataclass
class Document:
    title: str
    agenda: str
    file_name: str
    file_ext: str
    stored_path: str
    notes: str = ""
    created_by: int = None
    id: int = None
    created_at: datetime = field(default_factory=datetime.now)


# ── HR ────────────────────────────────────────────────────────────────────────

@dataclass
class Department:
    name: str; manager_id: int = None
    id: int = None
    created_at: datetime = field(default_factory=datetime.now)


@dataclass
class Employee:
    first_name: str; last_name: str; email: str
    phone: str = ""; department_id: int = None
    job_title: str = ""; hire_date: date = None
    status: str = "active"; salary: float = 0.0
    user_id: int = None
    id: int = None
    created_at: datetime = field(default_factory=datetime.now)

    @property
    def full_name(self): return f"{self.first_name} {self.last_name}"


@dataclass
class Contract:
    employee_id: int; type: str
    start_date: date; salary: float
    end_date: date = None; status: str = "active"
    notes: str = ""
    id: int = None
    created_at: datetime = field(default_factory=datetime.now)


@dataclass
class Attendance:
    employee_id: int; date: date
    check_in: datetime = None; check_out: datetime = None
    hours: float = 0.0; status: str = "present"
    notes: str = ""
    id: int = None


@dataclass
class LeaveType:
    name: str; days_per_year: int = 0; is_paid: bool = True
    id: int = None


@dataclass
class LeaveRequest:
    employee_id: int; leave_type_id: int
    start_date: date; end_date: date; days: float
    reason: str = ""; status: str = "pending"
    approved_by: int = None
    id: int = None
    created_at: datetime = field(default_factory=datetime.now)


@dataclass
class PayrollRun:
    period: str; status: str = "draft"
    total: float = 0.0; created_by: int = None
    id: int = None
    created_at: datetime = field(default_factory=datetime.now)


@dataclass
class Payslip:
    payroll_id: int; employee_id: int
    basic_salary: float = 0.0; allowances: float = 0.0
    deductions: float = 0.0; net_pay: float = 0.0
    status: str = "draft"
    id: int = None
    created_at: datetime = field(default_factory=datetime.now)


@dataclass
class JobPosting:
    title: str; description: str = ""
    requirements: str = ""; status: str = "open"
    department_id: int = None; created_by: int = None
    id: int = None
    created_at: datetime = field(default_factory=datetime.now)


@dataclass
class Applicant:
    job_id: int; name: str; email: str
    phone: str = ""; stage: str = "new"; notes: str = ""
    id: int = None
    created_at: datetime = field(default_factory=datetime.now)


@dataclass
class Appraisal:
    employee_id: int; period: str
    score: float = 0.0; feedback: str = ""
    status: str = "draft"; reviewer_id: int = None
    id: int = None
    created_at: datetime = field(default_factory=datetime.now)


@dataclass
class ExpenseClaim:
    employee_id: int; title: str
    amount: float; category: str; date: date
    receipt_note: str = ""; status: str = "draft"
    approved_by: int = None
    id: int = None
    created_at: datetime = field(default_factory=datetime.now)


# ── Company & Documents ───────────────────────────────────────────────────────

@dataclass
class CompanyLogo:
    organization_id: int
    file_name: str
    stored_path: str
    id: int = None
    created_at: datetime = field(default_factory=datetime.now)


DOC_TYPES = ["Letter", "Receipt", "Bank Slip", "Report", "Contract", "Other"]
# Must match User.role values (ROLES), not module names — e.g. "accountant" not "accounts".
RECIPIENT_ROLES = [
    "hr",
    "accountant",
    "manager",
    "sales",
    "admin",
    "inventory",
    "restaurant_cashier",
    "restaurant_waiter",
    "restaurant_kitchen",
]


def normalize_doc_recipient_role(value: Optional[str]) -> Optional[str]:
    """Map UI/legacy values to keys in RECIPIENT_ROLES / User.role (lowercase)."""
    if value is None or not str(value).strip():
        return None
    v = str(value).strip().lower()
    if v in ("accounts", "account"):
        return "accountant"
    return v


TEMPLATE_TYPES = ["Offer Letter", "Termination", "Warning", "Leave Approval",
                   "Promotion", "Contract", "Other"]


@dataclass
class StaffDocument:
    title: str
    doc_type: str
    file_name: str
    stored_path: str
    notes: str = ""
    uploaded_by: int = None
    recipient_role: str = None
    status: str = "pending"
    id: int = None
    created_at: datetime = field(default_factory=datetime.now)


@dataclass
class LetterTemplate:
    title: str
    department: str
    template_type: str
    file_name: str
    stored_path: str
    notes: str = ""
    uploaded_by: int = None
    is_active: bool = True
    id: int = None
    created_at: datetime = field(default_factory=datetime.now)


@dataclass
class ClaimRouting:
    from_role: str
    to_role: str
    id: int = None
    created_at: datetime = field(default_factory=datetime.now)

