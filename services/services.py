import os
import re
import shutil
import uuid
import bcrypt
from datetime import datetime, date, timedelta
from sqlalchemy import case, func, or_, desc
from sqlalchemy.orm import aliased
from database.db import (
    get_session,
    engine,
    UserRow,
    BusinessProfileRow,
    OrganizationRow,
    OrganizationMemberRow,
    ExpenseLimitRow,
    ProductRow,
    InventoryTransferRow,
    InventoryTransferLineRow,
    SaleRow,
    DiscountRequestRow,
    ExpenseRow,
    InvoiceRow,
    InvoiceLineRow,
    AccountRow,
    JournalEntryRow,
    JournalLineRow,
    BillRow,
    BankAccountRow,
    BankTransactionRow,
    BudgetRow,
    AssetRow,
    DocumentRow,
    CompanyLogoRow,
    StaffDocumentRow,
    LetterTemplateRow,
    ClaimRoutingRow,
    DepartmentRow,
    EmployeeRow,
    ContractRow,
    AttendanceRow,
    LeaveTypeRow,
    LeaveRequestRow,
    PayrollRunRow,
    PayslipRow,
    JobPostingRow,
    ApplicantRow,
    AppraisalRow,
    ExpenseClaimRow,
)
from models.models import (
    User, BusinessProfile, ExpenseLimit,
    Product, Sale, DiscountRequest, Expense, Invoice, InvoiceLine,
    Account, JournalEntry, JournalLine, Bill,
    BankAccount, BankTransaction, Budget, Asset, Document,
    Department, Employee, Contract, Attendance,
    LeaveType, LeaveRequest, PayrollRun, Payslip,
    JobPosting, Applicant, Appraisal, ExpenseClaim,
    ROLES, EXPENSE_CATEGORIES, EXPENSE_BUSINESS_LINES,
    CompanyLogo, StaffDocument, LetterTemplate,
    ClaimRouting, DOC_TYPES, RECIPIENT_ROLES, DOCUMENT_AGENDAS,
    normalize_doc_recipient_role,
)
from zoneinfo import ZoneInfo

from utils.pdf_generator import generate_pdf
from utils.pagination import Page, clamp_page, clamp_page_size, DEFAULT_PAGE_SIZE
from utils.storage import get_storage, storage_key, resolve_stored_path
from utils.file_limits import check_size, check_path_size, LOGO_MAX_BYTES, DOCUMENT_MAX_BYTES
from services.job_service import JobService, jobs_enabled
from utils.security import (
    public_registration_allowed,
    check_login_rate_limit,
    record_login_failure,
    clear_login_attempts,
    require_workspace_roles,
    require_module_access,
    validate_upload_extension,
)
from database.tenant_context import set_tenant_org_id, clear_tenant_org_id
from utils.audit import audit_log
from utils.service_guard import guarded_service, audit_action
from utils.session_policy import touch_session, check_session_idle
from utils.mfa import verify_totp, mfa_required_globally
from utils.app_branding import APP_NAME


# ── Helpers ───────────────────────────────────────────────────────────────────

_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")


def _validate_email(email: str) -> str:
    e = (email or "").strip().lower()
    if not e:
        raise ValueError("Email is required.")
    if len(e) > 254:
        raise ValueError("Invalid email.")
    if not _EMAIL_RE.match(e):
        raise ValueError("Invalid email format.")
    local = e.split("@", 1)[0]
    if len(local) > 64:
        raise ValueError("Invalid email format.")
    return e


def _validate_password_rules(password: str):
    pw = password or ""
    if len(pw) < 8:
        raise ValueError("Password must be at least 8 characters.")
    if not re.search(r"[A-Z]", pw):
        raise ValueError("Password must include at least one uppercase letter.")
    if not re.search(r"[a-z]", pw):
        raise ValueError("Password must include at least one lowercase letter.")
    if not re.search(r"\d", pw):
        raise ValueError("Password must include at least one number.")
    if not re.search(r"[^A-Za-z0-9]", pw):
        raise ValueError("Password must include at least one special character.")

def _pw_hash(pw: str) -> str:
    _validate_password_rules(pw)
    return bcrypt.hashpw(pw.encode("utf-8"), bcrypt.gensalt(rounds=12)).decode(
        "ascii"
    )


def _pw_verify(pw: str, stored: str) -> bool:
    if not stored:
        return False
    if not stored.startswith("$2"):
        return False
    try:
        return bcrypt.checkpw(pw.encode("utf-8"), stored.encode("ascii"))
    except ValueError:
        return False


def _org_id(auth) -> int:
    if auth is None or getattr(auth, "organization_id", None) is None:
        raise ValueError("No workspace selected.")
    return auth.organization_id


def _slugify(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", (name or "workspace").lower()).strip("-")
    if not s:
        s = "workspace"
    return (s[:60] + "-" + uuid.uuid4().hex[:8])[:72]


def _u_from_row(r, workspace_role: str | None = None):
    role = (workspace_role or r.role or "sales").strip()
    if role not in ROLES:
        role = "sales"
    u = User(r.full_name, r.email, r.password_hash, role)
    u.id = r.id
    u.is_active = r.is_active
    u.discount_percentage = r.discount_percentage
    u.discount_enabled = r.discount_enabled
    u.created_at = r.created_at
    return u


def _u(r):
    return _u_from_row(r, None)


def _profile_from_org(org: OrganizationRow, user_id: int):
    if not org:
        return None
    p = BusinessProfile(
        user_id,
        org.name,
        org.business_type,
        org.currency,
        getattr(org, "timezone", "UTC") or "UTC",
        org.vat_percent,
        int(getattr(org, "default_invoice_due_days", 30) or 30),
    )
    p.id = org.id
    p.created_at = org.created_at
    return p


def _bp(r):
    p = BusinessProfile(
        r.user_id, r.business_name, r.business_type, r.currency, "UTC", r.vat_percent
    )
    p.id = r.id
    p.created_at = r.created_at
    return p

def _normalize_stock_bucket(value, *, default: str = "sales") -> str:
    bucket = str(value if value is not None else default).strip().lower() or default
    if bucket not in ("sales", "materials"):
        raise ValueError("stock_bucket must be 'sales' or 'materials'.")
    return bucket


def _prod(r):
    from utils.service_definitions import parse_service_definition

    raw_bucket = getattr(r, "stock_bucket", None) or "sales"
    try:
        bucket = _normalize_stock_bucket(raw_bucket)
    except ValueError:
        bucket = "sales"
    p = Product(
        r.name,
        r.price,
        r.cost_price,
        r.stock,
        r.min_stock,
        product_type=getattr(r, "product_type", "storable") or "storable",
        stock_bucket=bucket,
        initial_stock=int(getattr(r, "initial_stock", r.stock) or 0),
        service_definition=parse_service_definition(
            getattr(r, "service_definition_json", None)
        ),
    )
    p.id = r.id; p.created_at = r.created_at
    return p

def _sale(r, product_type: str | None = None):
    ptype = str(product_type or "storable").strip().lower() or "storable"
    if ptype not in ("storable", "service"):
        ptype = "storable"
    s = Sale(r.product_id, r.product_name, r.quantity,
             r.unit_price, r.unit_cost,
             customer_id=getattr(r, "customer_id", None),
             invoice_id=getattr(r, "invoice_id", None),
             created_by=r.created_by,
             product_type=ptype)
    s.id = r.id; s.created_at = r.created_at
    return s


def _sale_product_types(db, product_ids: set[int]) -> dict[int, str]:
    if not product_ids:
        return {}
    rows = (
        db.query(ProductRow.id, ProductRow.product_type)
        .filter(ProductRow.id.in_(list(product_ids)))
        .all()
    )
    out: dict[int, str] = {}
    for pid, ptype in rows:
        t = str(ptype or "storable").strip().lower() or "storable"
        out[int(pid)] = t if t in ("storable", "service") else "storable"
    return out

def _discount_request(r):
    d = DiscountRequest(r.product_id, r.product_name, r.quantity,
                        r.requested_price, r.regular_price,
                        r.discount_percentage, r.requested_by,
                        r.status, r.approved_by, r.notes)
    d.id = r.id; d.created_at = r.created_at
    return d

def _exp(r):
    e = Expense(
        r.title,
        r.amount,
        r.category,
        r.created_by,
        business_line=getattr(r, "business_line", None) or "shared",
    )
    e.id = r.id; e.created_at = r.created_at
    return e

def _inv(row, lines):
    i = Invoice(
        customer_name=row.customer_name,
        customer_email=row.customer_email or "",
        customer_address=row.customer_address or "",
        invoice_number=row.invoice_number,
        status=row.status,
        vat_percent=row.vat_percent,
        discount_percent=float(getattr(row, "discount_percent", 0) or 0),
        notes=row.notes or "",
        lines=[_line(l) for l in lines],
        customer_id=getattr(row, "customer_id", None),
        amount_paid=float(getattr(row, "amount_paid", 0.0) or 0.0),
        affects_business=bool(getattr(row, "affects_business", True)),
        public_id=str(getattr(row, "public_id", "") or ""),
        created_by=row.created_by,
        due_date=row.due_date,
    )
    i.id = row.id
    i.created_at = row.created_at
    i.pdf_path = getattr(row, "pdf_path", "") or ""
    i.pdf_generated_at = getattr(row, "pdf_generated_at", None)
    return i


def _inv_list_item(row, line_subtotal: float = 0.0):
    """Lightweight invoice for paginated lists (no line objects loaded)."""
    i = Invoice(
        customer_name=row.customer_name,
        customer_email=row.customer_email or "",
        customer_address=row.customer_address or "",
        invoice_number=row.invoice_number,
        status=row.status,
        vat_percent=row.vat_percent,
        discount_percent=float(getattr(row, "discount_percent", 0) or 0),
        notes=row.notes or "",
        lines=[],
        customer_id=getattr(row, "customer_id", None),
        amount_paid=float(getattr(row, "amount_paid", 0.0) or 0.0),
        affects_business=bool(getattr(row, "affects_business", True)),
        public_id=str(getattr(row, "public_id", "") or ""),
        created_by=row.created_by,
        due_date=row.due_date,
    )
    i.id = row.id
    i.created_at = row.created_at
    i.pdf_path = getattr(row, "pdf_path", "") or ""
    i.pdf_generated_at = getattr(row, "pdf_generated_at", None)
    i._list_subtotal = round(float(line_subtotal or 0), 2)
    return i

def _line(r):
    l = InvoiceLine(r.product_id, r.product_name, r.quantity,
                    r.unit_price, r.description or "")
    l.id = r.id; l.invoice_id = r.invoice_id
    return l

def _acc(r):
    a = Account(r.code, r.name, r.type, r.currency, r.notes or "",
                r.parent_id, r.is_active)
    a.id = r.id; a.created_at = r.created_at
    return a

def _je(row, lines):
    e = JournalEntry(row.reference, row.date, row.description,
                     [_jl(l) for l in lines], row.status, row.created_by)
    e.id = row.id; e.created_at = row.created_at
    return e

def _jl(r):
    l = JournalLine(r.account_id, r.label or "", r.debit, r.credit, r.currency)
    l.id = r.id; l.entry_id = r.entry_id
    return l

def _bill(r):
    b = Bill(r.bill_number, r.vendor_name, r.amount,
             r.due_date, r.status, r.notes or "", r.account_id, r.created_by)
    b.id = r.id; b.created_at = r.created_at
    return b

def _bank(r):
    b = BankAccount(r.name, r.bank_name, r.account_no,
                    r.currency, r.balance, r.is_active)
    b.id = r.id; b.created_at = r.created_at
    return b

def _btx(r):
    t = BankTransaction(r.bank_account_id, r.date, r.description,
                        r.amount, r.type, r.is_reconciled)
    t.id = r.id; t.created_at = r.created_at
    return t

def _budget(r):
    b = Budget(r.name, r.amount, r.period, r.start_date, r.end_date,
               r.category or "", r.account_id, r.created_by)
    b.id = r.id; b.created_at = r.created_at
    return b

def _asset(r):
    a = Asset(r.name, r.asset_type, r.purchase_date, r.purchase_price,
              r.salvage_value, r.useful_life_years, r.depreciation_method,
              r.account_id, r.status)
    a.id = r.id; a.created_at = r.created_at
    return a

def _doc(r):
    d = Document(r.title, r.agenda, r.file_name, r.file_ext,
                 r.stored_path, r.notes or "", r.created_by)
    d.id = r.id; d.created_at = r.created_at
    return d

def _dept(r):
    d = Department(r.name, r.manager_id)
    d.id = r.id; d.created_at = r.created_at
    return d

def _emp(r):
    e = Employee(r.first_name, r.last_name, r.email, r.phone or "",
                 r.department_id, r.job_title or "", r.hire_date,
                 r.status, r.salary, r.user_id)
    e.id = r.id; e.created_at = r.created_at
    return e

def _contract(r):
    c = Contract(r.employee_id, r.type, r.start_date, r.salary,
                 r.end_date, r.status, r.notes or "")
    c.id = r.id; c.created_at = r.created_at
    return c

def _att(r):
    a = Attendance(r.employee_id, r.date, r.check_in, r.check_out,
                   r.hours, r.status, r.notes or "")
    a.id = r.id
    return a

def _lt(r):
    l = LeaveType(r.name, r.days_per_year, r.is_paid)
    l.id = r.id
    return l

def _lr(r):
    l = LeaveRequest(r.employee_id, r.leave_type_id, r.start_date,
                     r.end_date, r.days, r.reason or "", r.status,
                     r.approved_by)
    l.id = r.id; l.created_at = r.created_at
    return l

def _pr(r):
    p = PayrollRun(r.period, r.status, r.total, r.created_by)
    p.id = r.id; p.created_at = r.created_at
    return p

def _ps(r):
    p = Payslip(r.payroll_id, r.employee_id, r.basic_salary,
                r.allowances, r.deductions, r.net_pay, r.status)
    p.id = r.id; p.created_at = r.created_at
    return p

def _jp(r):
    j = JobPosting(r.title, r.description or "", r.requirements or "",
                   r.status, r.department_id, r.created_by)
    j.id = r.id; j.created_at = r.created_at
    return j

def _app(r):
    a = Applicant(r.job_id, r.name, r.email, r.phone or "",
                  r.stage, r.notes or "")
    a.id = r.id; a.created_at = r.created_at
    return a

def _appr(r):
    a = Appraisal(r.employee_id, r.period, r.score, r.feedback or "",
                  r.status, r.reviewer_id)
    a.id = r.id; a.created_at = r.created_at
    return a

def _claim(r):
    c = ExpenseClaim(r.employee_id, r.title, r.amount, r.category,
                     r.date, r.receipt_note or "", r.status, r.approved_by)
    c.id = r.id; c.created_at = r.created_at
    return c


def _normalize_limit_category(category):
    category = (category or "all").strip()
    return "all" if category.lower() == "all" else category


# ── Auth Service ──────────────────────────────────────────────────────────────

class AuthService:
    """Global user identity + current workspace (organization)."""

    def __init__(self):
        self._user: User = None
        self._profile: BusinessProfile = None
        self._organization_id: int | None = None
        self._pending_mfa_secret: str = ""
        touch_session(self)

    @property
    def organization_id(self) -> int | None:
        return self._organization_id

    def public_registration_open(self) -> bool:
        return public_registration_allowed()

    def _sync_tenant_context(self) -> None:
        set_tenant_org_id(self._organization_id)

    def register(self, full_name, email, password, confirm,
                 role="admin") -> User:
        if not public_registration_allowed():
            raise ValueError("Registration is disabled on this server.")
        full_name = full_name.strip()
        email = _validate_email(email)
        if not full_name:
            raise ValueError("Full name required.")
        _validate_password_rules(password)
        if password != confirm:
            raise ValueError("Passwords don't match.")
        if role not in ROLES:
            raise ValueError("Invalid role.")
        with get_session() as db:
            if db.query(UserRow).filter_by(email=email).first():
                raise ValueError("Email already registered.")
            row = UserRow(
                full_name=full_name,
                email=email,
                password_hash=_pw_hash(password),
                role="sales",
            )
            db.add(row)
            db.commit()
            db.refresh(row)
            self._user = _u_from_row(row, None)
            self._profile = None
            self._organization_id = None
            clear_tenant_org_id()
            audit_log("user.register", user_id=row.id, details=email)
            return self._user

    def _apply_session_from_memberships(self, db, row: UserRow):
        members = (
            db.query(OrganizationMemberRow)
            .filter_by(user_id=row.id, is_active=True)
            .order_by(OrganizationMemberRow.id)
            .all()
        )
        if not members:
            self._organization_id = None
            self._profile = None
            self._user = _u_from_row(row, row.role or "sales")
            clear_tenant_org_id()
            return
        m0 = None
        org = None
        for m in members:
            candidate = db.get(OrganizationRow, m.organization_id)
            if candidate and candidate.is_active:
                m0 = m
                org = candidate
                break
        if not m0 or not org:
            raise ValueError("Your workspace is suspended or inactive. Contact your administrator.")
        self._organization_id = m0.organization_id
        self._user = _u_from_row(row, m0.role)
        self._profile = _profile_from_org(org, row.id)
        self._sync_tenant_context()

    def login(self, email, password, *, mfa_code: str = "") -> User:
        email = email.strip().lower()
        if not email or not password:
            raise ValueError("Email and password required.")
        check_login_rate_limit(email)
        try:
            with get_session() as db:
                row = db.query(UserRow).filter_by(email=email).first()
                if not row:
                    raise ValueError("Invalid email or password.")
                if not row.password_hash.startswith("$2"):
                    raise ValueError(
                        "Your password must be reset by a workspace administrator."
                    )
                if not _pw_verify(password, row.password_hash):
                    raise ValueError("Invalid email or password.")
                if not row.is_active:
                    raise ValueError("Account deactivated.")
                mfa_secret = (getattr(row, "mfa_secret", None) or "").strip()
                mfa_enabled = bool(getattr(row, "mfa_enabled", False))
                if mfa_enabled and mfa_secret:
                    if not mfa_code:
                        raise ValueError("MFA code required.")
                    if not verify_totp(mfa_secret, mfa_code):
                        record_login_failure(email)
                        audit_log("user.mfa_failed", details=email)
                        raise ValueError("Invalid MFA code.")
                elif mfa_required_globally():
                    raise ValueError(
                        "Multi-factor authentication must be enabled for your account."
                    )
                self._apply_session_from_memberships(db, row)
                touch_session(self)
                clear_login_attempts(email)
                audit_log(
                    "user.login",
                    user_id=row.id,
                    organization_id=self._organization_id,
                    details=email,
                )
                return self._user
        except ValueError as exc:
            msg = str(exc).lower()
            if msg in {"invalid email or password.",} or "invalid email or password" in msg:
                record_login_failure(email)
                audit_log("user.login_failed", details=email)
            raise

    def logout(self):
        audit_log(
            "user.logout",
            user_id=getattr(self._user, "id", None),
            organization_id=self._organization_id,
        )
        self._user = None
        self._profile = None
        self._organization_id = None
        clear_tenant_org_id()

    def list_my_organizations(self) -> list[tuple[int, str, str]]:
        """Return [(organization_id, name, your_role), ...]."""
        if not self._user:
            return []
        with get_session() as db:
            rows = (
                db.query(OrganizationRow, OrganizationMemberRow)
                .join(
                    OrganizationMemberRow,
                    OrganizationMemberRow.organization_id
                    == OrganizationRow.id,
                )
                .filter(
                    OrganizationMemberRow.user_id == self._user.id,
                    OrganizationMemberRow.is_active.is_(True),
                    OrganizationRow.is_active.is_(True),
                )
                .order_by(OrganizationRow.name)
                .all()
            )
            return [(o.id, o.name, m.role) for o, m in rows]

    def switch_organization(self, organization_id: int):
        check_session_idle(self)
        if not self._user:
            raise ValueError("Not logged in.")
        with get_session() as db:
            m = (
                db.query(OrganizationMemberRow)
                .filter_by(
                    organization_id=organization_id,
                    user_id=self._user.id,
                    is_active=True,
                )
                .first()
            )
            if not m:
                raise ValueError("You are not a member of that workspace.")
            org = db.get(OrganizationRow, organization_id)
            if not org or not org.is_active:
                raise ValueError("Workspace not found or inactive.")
            self._organization_id = organization_id
            self._user = _u_from_row(db.get(UserRow, self._user.id), m.role)
            self._profile = _profile_from_org(org, self._user.id) if org else None
            self._sync_tenant_context()
            audit_log("workspace.switch", user_id=self._user.id, organization_id=organization_id)

    def create_workspace(
        self, business_name, business_type, currency, vat_percent,
        timezone="UTC",
        default_invoice_due_days=30,
        workspace_mode=None,
        industry=None,
        inventory_mode=None,
    ) -> BusinessProfile:
        """First-time SaaS onboarding: new organization + admin membership."""
        from database.migrations import seed_org_defaults_session

        if not self._user:
            raise ValueError("Not logged in.")
        name = (business_name or "").strip()
        if not name:
            raise ValueError("Business name required.")
        tz_name = str(timezone or "UTC").strip() or "UTC"
        try:
            ZoneInfo(tz_name)
        except Exception:
            tz_name = "UTC"
        with get_session() as db:
            slug = _slugify(name)
            org = OrganizationRow(
                name=name,
                slug=slug,
                business_type=business_type or "Other",
                currency=currency or "USD",
                timezone=tz_name,
                vat_percent=float(vat_percent or 16),
                default_invoice_due_days=max(0, int(default_invoice_due_days or 30)),
            )
            db.add(org)
            db.commit()
            db.refresh(org)
            seed_org_defaults_session(db, org.id)
            db.add(
                OrganizationMemberRow(
                    organization_id=org.id,
                    user_id=self._user.id,
                    role="admin",
                    is_active=True,
                )
            )
            db.commit()
            org_id = org.id
            self._organization_id = org_id
            self._user = _u_from_row(db.get(UserRow, self._user.id), "admin")
            self._profile = _profile_from_org(org, self._user.id)
            self._sync_tenant_context()
            audit_log("workspace.create", user_id=self._user.id, organization_id=org_id)

        # Only when new clients send workspace_mode — old clients remain retail-equivalent.
        if workspace_mode is not None and str(workspace_mode).strip():
            from utils.org_settings import apply_workspace_template

            apply_workspace_template(
                org_id,
                str(workspace_mode).strip().lower(),
                industry,
                source="onboarding",
                inventory_mode=inventory_mode,
            )
        return self._profile

    def save_profile(self, business_name, business_type,
                     currency, vat_percent, default_invoice_due_days=30, timezone="UTC") -> BusinessProfile:
        if not self._user:
            raise ValueError("Not logged in.")
        tz_name = str(timezone or "UTC").strip() or "UTC"
        try:
            ZoneInfo(tz_name)
        except Exception:
            tz_name = "UTC"
        oid = self._organization_id
        if oid is None:
            return self.create_workspace(
                business_name, business_type, currency, vat_percent, tz_name, default_invoice_due_days
            )
        with get_session() as db:
            org = db.get(OrganizationRow, oid)
            if not org:
                raise ValueError("Workspace not found.")
            org.name = business_name.strip()
            org.business_type = business_type
            org.currency = currency
            org.timezone = tz_name
            org.vat_percent = float(vat_percent)
            org.default_invoice_due_days = max(0, int(default_invoice_due_days or 0))
            db.commit()
            db.refresh(org)
            self._profile = _profile_from_org(org, self._user.id)
            return self._profile

    @property
    def is_logged_in(self):
        return self._user is not None

    @property
    def current_user(self):
        check_session_idle(self)
        return self._user

    @property
    def current_profile(self):
        return self._profile

    @property
    def has_profile(self):
        return self._organization_id is not None

    def mfa_status(self) -> dict:
        if not self._user:
            raise ValueError("Not logged in.")
        with get_session() as db:
            row = db.get(UserRow, self._user.id)
            if not row:
                raise ValueError("User not found.")
            enabled = bool(getattr(row, "mfa_enabled", False))
        return {
            "enabled": enabled,
            "required_globally": mfa_required_globally(),
        }

    def begin_mfa_enrollment(self) -> dict:
        from utils.mfa import generate_totp_secret, provisioning_uri
        from utils.cache import cache_set

        if not self._user:
            raise ValueError("Not logged in.")
        secret = generate_totp_secret()
        # Save setup secret statelessly (expires in 10 minutes)
        cache_set(f"pending_mfa:{self._user.id}", secret, 600)
        return {
            "secret": secret,
            "provisioning_uri": provisioning_uri(secret, self._user.email),
        }

    def complete_mfa_enrollment(self, code: str) -> None:
        from utils.cache import cache_get, cache_delete

        if not self._user:
            raise ValueError("Not logged in.")
        secret = (cache_get(f"pending_mfa:{self._user.id}") or "").strip()
        if not secret:
            raise ValueError("Start MFA setup first.")
        if not verify_totp(secret, str(code or "").strip()):
            raise ValueError("Invalid authenticator code.")
        with get_session() as db:
            row = db.get(UserRow, self._user.id)
            if not row:
                raise ValueError("User not found.")
            row.mfa_secret = secret
            row.mfa_enabled = True
            db.commit()
        cache_delete(f"pending_mfa:{self._user.id}")
        audit_log(
            "user.mfa_enabled",
            user_id=self._user.id,
            organization_id=self._organization_id,
        )


    def disable_mfa(self, password: str, code: str = "") -> None:
        if not self._user:
            raise ValueError("Not logged in.")
        with get_session() as db:
            row = db.get(UserRow, self._user.id)
            if not row:
                raise ValueError("User not found.")
            if not _pw_verify(password, row.password_hash):
                raise ValueError("Invalid password.")
            secret = (getattr(row, "mfa_secret", None) or "").strip()
            if secret and not verify_totp(secret, str(code or "").strip()):
                raise ValueError("Invalid authenticator code.")
            row.mfa_secret = ""
            row.mfa_enabled = False
            db.commit()
        self._pending_mfa_secret = ""
        audit_log(
            "user.mfa_disabled",
            user_id=self._user.id,
            organization_id=self._organization_id,
        )


@guarded_service(
    "users",
    unguarded_methods=frozenset({
        "get_all_users",
        "get_by_id",
    }),
)
class UserManagementService:
    """Invite and manage members within the current workspace."""

    def __init__(self, auth: AuthService):
        self._auth = auth

    def create_user(self, full_name, email, password, role) -> User:
        require_workspace_roles(self._auth, "admin", "manager")
        if role not in ROLES:
            raise ValueError("Invalid role.")
        if role == "admin" and self._auth.current_user.role != "admin":
            raise ValueError("Only administrators can assign the admin role.")
        oid = _org_id(self._auth)
        email = _validate_email(email)
        with get_session() as db:
            existing = db.query(UserRow).filter_by(email=email).first()
            if existing:
                dup = (
                    db.query(OrganizationMemberRow)
                    .filter_by(organization_id=oid, user_id=existing.id)
                    .first()
                )
                if dup:
                    raise ValueError("This person is already in your workspace.")
                db.add(
                    OrganizationMemberRow(
                        organization_id=oid,
                        user_id=existing.id,
                        role=role,
                        is_active=True,
                    )
                )
                db.commit()
                audit_log("user.invite", organization_id=oid, user_id=existing.id, details=email)
                return _u_from_row(existing, role)
            row = UserRow(
                full_name=full_name.strip(),
                email=email,
                password_hash=_pw_hash(password),
                role="sales",
            )
            db.add(row)
            db.commit()
            db.refresh(row)
            db.add(
                OrganizationMemberRow(
                    organization_id=oid,
                    user_id=row.id,
                    role=role,
                    is_active=True,
                )
            )
            db.commit()
            audit_log("user.create", organization_id=oid, user_id=row.id, details=email)
            return _u_from_row(row, role)

    def get_all_users(self) -> list:
        oid = _org_id(self._auth)
        with get_session() as db:
            q = (
                db.query(UserRow, OrganizationMemberRow)
                .join(
                    OrganizationMemberRow,
                    OrganizationMemberRow.user_id == UserRow.id,
                )
                .filter(OrganizationMemberRow.organization_id == oid)
                .order_by(UserRow.full_name)
            )
            out = []
            for urow, mrow in q.all():
                u = _u_from_row(urow, mrow.role)
                u.is_active = mrow.is_active
                out.append(u)
            return out

    def get_by_id(self, user_id):
        oid = _org_id(self._auth)
        with get_session() as db:
            m = (
                db.query(OrganizationMemberRow)
                .filter_by(organization_id=oid, user_id=user_id)
                .first()
            )
            if not m:
                return None
            row = db.get(UserRow, user_id)
            if not row:
                return None
            return _u_from_row(row, m.role)

    def update_role(self, user_id, role):
        require_workspace_roles(self._auth, "admin", "manager")
        if role not in ROLES:
            raise ValueError("Invalid role.")
        oid = _org_id(self._auth)
        with get_session() as db:
            m = (
                db.query(OrganizationMemberRow)
                .filter_by(organization_id=oid, user_id=user_id)
                .first()
            )
            if not m:
                raise ValueError("User not found in this workspace.")
            m.role = role
            u = db.get(UserRow, user_id)
            if u:
                u.role = role
            db.commit()
        audit_action(
            self._auth,
            "user.role_change",
            resource_type="user",
            resource_id=str(user_id),
            details=role,
        )

    def toggle_active(self, user_id):
        require_workspace_roles(self._auth, "admin", "manager")
        oid = _org_id(self._auth)
        with get_session() as db:
            m = (
                db.query(OrganizationMemberRow)
                .filter_by(organization_id=oid, user_id=user_id)
                .first()
            )
            if not m:
                raise ValueError("User not found in this workspace.")
            m.is_active = not m.is_active
            db.commit()

    def reset_password(self, user_id, new_password):
        _validate_password_rules(new_password)
        oid = _org_id(self._auth)
        actor = self._auth.current_user
        with get_session() as db:
            m = (
                db.query(OrganizationMemberRow)
                .filter_by(organization_id=oid, user_id=user_id)
                .first()
            )
            if not m:
                raise ValueError("User not found in this workspace.")
            if actor.id != user_id:
                require_workspace_roles(self._auth, "admin", "manager")
            row = db.get(UserRow, user_id)
            if not row:
                raise ValueError("User not found.")
            row.password_hash = _pw_hash(new_password)
            db.commit()
        audit_log(
            "user.password_reset",
            user_id=user_id,
            organization_id=oid,
            details=f"by user {actor.id}",
        )

    def update_discount_settings(self, user_id, percentage, enabled):
        require_workspace_roles(self._auth, "admin", "manager")
        oid = _org_id(self._auth)
        with get_session() as db:
            m = (
                db.query(OrganizationMemberRow)
                .filter_by(organization_id=oid, user_id=user_id)
                .first()
            )
            if not m:
                raise ValueError("User not found in this workspace.")
            row = db.get(UserRow, user_id)
            if not row:
                raise ValueError("User not found.")
            row.discount_percentage = float(percentage)
            row.discount_enabled = bool(enabled)
            db.commit()


@guarded_service(
    "manager",
    "accounts",
    unguarded_methods=frozenset({"check_limit"}),
)
class ExpenseLimitService:
    def __init__(self, auth: AuthService):
        self._auth = auth

    def set_limit(self, category, daily, monthly, yearly,
                  user_id=None, role=None, created_by=None) -> ExpenseLimit:
        oid = _org_id(self._auth)
        category = _normalize_limit_category(category)
        daily = float(daily or 0)
        monthly = float(monthly or 0)
        yearly = float(yearly or 0)
        with get_session() as db:
            ex = (
                db.query(ExpenseLimitRow)
                .filter_by(
                    organization_id=oid,
                    user_id=user_id,
                    role=role,
                    category=category,
                )
                .first()
            )
            if ex:
                ex.daily = daily
                ex.monthly = monthly
                ex.yearly = yearly
                db.commit()
                db.refresh(ex)
            else:
                ex = ExpenseLimitRow(
                    organization_id=oid,
                    user_id=user_id,
                    role=role,
                    category=category,
                    daily=daily,
                    monthly=monthly,
                    yearly=yearly,
                )
                db.add(ex)
                db.commit()
                db.refresh(ex)
            l = ExpenseLimit(
                ex.category, ex.daily, ex.monthly, ex.yearly, ex.user_id, ex.role
            )
            l.id = ex.id
            return l

    def get_limits(self, user_id=None, role=None) -> list:
        oid = _org_id(self._auth)
        with get_session() as db:
            q = db.query(ExpenseLimitRow).filter_by(organization_id=oid)
            if user_id:
                q = q.filter_by(user_id=user_id)
            elif role:
                q = q.filter_by(role=role)
            rows = q.all()
            result = []
            for r in rows:
                l = ExpenseLimit(
                    r.category, r.daily, r.monthly, r.yearly, r.user_id, r.role
                )
                l.id = r.id
                result.append(l)
            return result

    def get_all(self) -> list:
        oid = _org_id(self._auth)
        with get_session() as db:
            rows = (
                db.query(ExpenseLimitRow)
                .filter_by(organization_id=oid)
                .order_by(ExpenseLimitRow.category)
                .all()
            )
            result = []
            for r in rows:
                l = ExpenseLimit(
                    r.category, r.daily, r.monthly, r.yearly, r.user_id, r.role
                )
                l.id = r.id
                result.append(l)
            return result

    def check_limit(self, user_id, role, category,
                    amount, currency_symbol="$") -> tuple:
        today = datetime.now().date()
        category = _normalize_limit_category(category)
        oid = _org_id(self._auth)
        with get_session() as db:
            limits = (
                db.query(ExpenseLimitRow)
                .filter(ExpenseLimitRow.organization_id == oid)
                .filter(
                    ExpenseLimitRow.category.in_([category, "all", "All"]),
                )
                .filter(
                    (ExpenseLimitRow.user_id == user_id)
                    | (ExpenseLimitRow.role == role)
                    | (
                        (ExpenseLimitRow.user_id.is_(None))
                        & (ExpenseLimitRow.role.is_(None))
                    )
                )
                .all()
            )

            if not limits:
                return True, ""

            q = db.query(ExpenseRow).filter_by(
                organization_id=oid, created_by=user_id
            )
            day_total = sum(
                e.amount
                for e in q.filter(
                    ExpenseRow.created_at
                    >= datetime.combine(today, datetime.min.time())
                ).all()
            )
            month_total = sum(
                e.amount
                for e in q.filter(
                    ExpenseRow.created_at
                    >= datetime(today.year, today.month, 1)
                ).all()
            )
            year_total = sum(
                e.amount
                for e in q.filter(
                    ExpenseRow.created_at >= datetime(today.year, 1, 1)
                ).all()
            )

            for lim in limits:
                if lim.daily > 0 and day_total + amount > lim.daily:
                    return (
                        False,
                        (
                            f"Daily limit {currency_symbol}{lim.daily:.2f} exceeded. "
                            f"Used: {currency_symbol}{day_total:.2f}"
                        ),
                    )
                if lim.monthly > 0 and month_total + amount > lim.monthly:
                    return (
                        False,
                        (
                            f"Monthly limit {currency_symbol}{lim.monthly:.2f} exceeded. "
                            f"Used: {currency_symbol}{month_total:.2f}"
                        ),
                    )
                if lim.yearly > 0 and year_total + amount > lim.yearly:
                    return (
                        False,
                        (
                            f"Yearly limit {currency_symbol}{lim.yearly:.2f} exceeded. "
                            f"Used: {currency_symbol}{year_total:.2f}"
                        ),
                    )

        return True, ""

    def delete_limit(self, limit_id):
        oid = _org_id(self._auth)
        with get_session() as db:
            row = db.get(ExpenseLimitRow, limit_id)
            if row and row.organization_id == oid:
                db.delete(row)
                db.commit()


# ── Inventory ─────────────────────────────────────────────────────────────────

@guarded_service(
    "inventory",
    unguarded_methods=frozenset({
        "get_all",
        "get_page",
        "count_all",
        "search_products",
        "get_by_id",
        "get_low_stock",
        "inventory_summary",
        "update_stock",
        # Manager approvals queue (HTTP still requires manager module)
        "list_pending_incoming_inventory_transfers",
        "list_pending_outgoing_inventory_transfers",
        "approve_inventory_transfer",
        "reject_inventory_transfer",
    }),
)
class InventoryService:
    def __init__(self, auth: AuthService):
        self._auth = auth

    def add_product(self, name, price, cost_price, stock, min_stock, product_type="storable", stock_bucket="sales"):
        oid = _org_id(self._auth)
        name = name.strip()
        if not name:
            raise ValueError("Name required.")
        if price < 0 or cost_price < 0:
            raise ValueError("No negative prices.")
        if stock < 0:
            raise ValueError("Stock cannot be negative.")
        ptype = str(product_type or "storable").strip().lower() or "storable"
        if ptype not in ("storable", "service"):
            raise ValueError("product_type must be 'storable' or 'service'.")
        # Service catalog items always live in the sales bucket.
        bucket = _normalize_stock_bucket("sales" if ptype == "service" else stock_bucket)
        if ptype == "service":
            stock = 0
            min_stock = 0
            cost_price = 0
        with get_session() as db:
            if (
                db.query(ProductRow)
                .filter_by(organization_id=oid, name=name)
                .first()
            ):
                raise ValueError(f"'{name}' already exists.")
            row = ProductRow(
                organization_id=oid,
                name=name,
                price=round(float(price), 2),
                cost_price=round(float(cost_price), 2),
                stock=int(stock),
                initial_stock=int(stock),
                min_stock=int(min_stock),
                product_type=ptype,
                stock_bucket=bucket,
            )
            db.add(row)
            db.flush()
            if int(stock) > 0 and ptype == "storable":
                from database.db import InventoryMovementRow
                db.add(
                    InventoryMovementRow(
                        organization_id=oid,
                        product_id=row.id,
                        quantity=float(stock),
                        type="OPENING_BALANCE",
                        reference="Initial stock creation",
                    )
                )
            db.commit()
            db.refresh(row)
            audit_action(
                self._auth,
                "inventory.product.create",
                resource_type="product",
                resource_id=str(row.id),
                details=name,
            )
            return _prod(row)

    def get_all(self):
        oid = _org_id(self._auth)
        with get_session() as db:
            return [
                _prod(r)
                for r in db.query(ProductRow)
                .filter_by(organization_id=oid)
                .order_by(ProductRow.name)
                .all()
            ]

    def count_all(self) -> int:
        oid = _org_id(self._auth)
        with get_session() as db:
            return (
                db.query(func.count(ProductRow.id))
                .filter_by(organization_id=oid)
                .scalar()
                or 0
            )

    def get_page(
        self,
        page: int = 1,
        page_size: int = DEFAULT_PAGE_SIZE,
        stock_bucket: str | None = None,
        exclude_materials: bool = False,
        product_type: str | None = None,
    ) -> Page:
        oid = _org_id(self._auth)
        page = clamp_page(page)
        page_size = clamp_page_size(page_size)
        offset = (page - 1) * page_size
        ptype = str(product_type or "").strip().lower() or None
        if ptype and ptype not in ("storable", "service"):
            raise ValueError("product_type must be 'storable' or 'service'.")
        with get_session() as db:
            q = (
                db.query(ProductRow)
                .filter_by(organization_id=oid)
                .order_by(ProductRow.name)
            )
            if stock_bucket:
                bucket = _normalize_stock_bucket(stock_bucket)
                q = q.filter(ProductRow.stock_bucket == bucket)
            elif exclude_materials:
                q = q.filter(
                    (ProductRow.stock_bucket == "sales")
                    | (ProductRow.stock_bucket.is_(None))
                )
            if ptype == "service":
                q = q.filter(ProductRow.product_type == "service")
            elif ptype == "storable":
                q = q.filter(
                    (ProductRow.product_type == "storable")
                    | (ProductRow.product_type.is_(None))
                )
            total = q.count()
            rows = q.offset(offset).limit(page_size).all()
            return Page(items=[_prod(r) for r in rows], total=total, page=page, page_size=page_size)

    def search_products(
        self,
        query: str = "",
        limit: int = 50,
        page: int | None = None,
        page_size: int | None = None,
        stock_bucket: str | None = None,
        exclude_materials: bool = False,
        product_type: str | None = None,
    ):
        oid = _org_id(self._auth)
        q = (query or "").strip().lower()
        ptype = str(product_type or "").strip().lower() or None
        if ptype and ptype not in ("storable", "service"):
            raise ValueError("product_type must be 'storable' or 'service'.")
        with get_session() as db:
            base = db.query(ProductRow).filter_by(organization_id=oid)
            if q:
                base = base.filter(func.lower(ProductRow.name).contains(q))
            if stock_bucket:
                bucket = _normalize_stock_bucket(stock_bucket)
                base = base.filter(ProductRow.stock_bucket == bucket)
            elif exclude_materials:
                # Treat missing/legacy as sales.
                base = base.filter(
                    (ProductRow.stock_bucket == "sales")
                    | (ProductRow.stock_bucket.is_(None))
                )
            if ptype == "service":
                base = base.filter(ProductRow.product_type == "service")
            elif ptype == "storable":
                base = base.filter(
                    (ProductRow.product_type == "storable")
                    | (ProductRow.product_type.is_(None))
                )
            base = base.order_by(ProductRow.name)
            
            if page is None and page_size is None:
                rows = base.limit(max(1, min(limit, 200))).all()
                return [_prod(r) for r in rows]
                
            p = clamp_page(page)
            ps = clamp_page_size(page_size)
            offset = (p - 1) * ps
            total = base.count()
            rows = base.offset(offset).limit(ps).all()
            return Page(items=[_prod(r) for r in rows], total=total, page=p, page_size=ps)

    def inventory_summary(self) -> dict:
        oid = _org_id(self._auth)
        with get_session() as db:
            total = (
                db.query(func.count(ProductRow.id))
                .filter_by(organization_id=oid)
                .scalar()
                or 0
            )
            low = (
                db.query(func.count(ProductRow.id))
                .filter_by(organization_id=oid)
                .filter(ProductRow.stock <= ProductRow.min_stock)
                .scalar()
                or 0
            )
            return {"total_products": total, "low_stock": low}

    def get_by_id(self, pid):
        oid = _org_id(self._auth)
        with get_session() as db:
            r = db.get(ProductRow, pid)
            if not r or r.organization_id != oid:
                raise ValueError("Product not found.")
            return _prod(r)

    def get_low_stock(self):
        oid = _org_id(self._auth)
        with get_session() as db:
            rows = (
                db.query(ProductRow)
                .filter_by(organization_id=oid)
                .filter(ProductRow.stock <= ProductRow.min_stock)
                .all()
            )
            # Valuation / reorder alerts apply to storable goods only.
            return [
                _prod(r)
                for r in rows
                if (getattr(r, "product_type", "storable") or "storable") == "storable"
            ]

    def update_stock(self, pid, delta):
        oid = _org_id(self._auth)
        with get_session() as db:
            r = db.query(ProductRow).filter_by(id=pid).with_for_update().first()
            if not r or r.organization_id != oid:
                raise ValueError("Product not found.")
            if (getattr(r, "product_type", "storable") or "storable") != "storable":
                raise ValueError("Stock cannot be adjusted for service products.")
            new = r.stock + delta
            if new < 0:
                raise ValueError(f"Insufficient stock. Available: {r.stock}")
            
            # Log movement if product tracks stock
            if delta != 0:
                from database.db import InventoryMovementRow
                db.add(
                    InventoryMovementRow(
                        organization_id=oid,
                        product_id=r.id,
                        quantity=float(delta),
                        type="ADJUSTMENT",
                        reference="Manual stock adjustment",
                    )
                )
            
            r.stock = new
            db.commit()
            db.refresh(r)
            return _prod(r)

    def set_stock(self, pid, absolute_qty):
        """Set on-hand quantity to an absolute value (not a delta)."""
        oid = _org_id(self._auth)
        qty = float(absolute_qty)
        if qty < 0:
            raise ValueError("Stock cannot be negative.")
        with get_session() as db:
            r = db.query(ProductRow).filter_by(id=pid).with_for_update().first()
            if not r or r.organization_id != oid:
                raise ValueError("Product not found.")
            if (getattr(r, "product_type", "storable") or "storable") != "storable":
                raise ValueError("Stock cannot be adjusted for service products.")
            delta = qty - r.stock
            if delta != 0:
                from database.db import InventoryMovementRow
                db.add(
                    InventoryMovementRow(
                        organization_id=oid,
                        product_id=r.id,
                        quantity=float(delta),
                        type="ADJUSTMENT",
                        reference="Manual stock override",
                    )
                )
            r.stock = qty
            db.commit()
            db.refresh(r)
            return _prod(r)

    def update_product(self, pid, name=None, price=None,
                       cost_price=None, stock=None, min_stock=None, product_type=None,
                       stock_bucket=None):
        oid = _org_id(self._auth)
        with get_session() as db:
            r = db.get(ProductRow, pid)
            if not r or r.organization_id != oid:
                raise ValueError("Product not found.")
            if name is not None:
                ex = (
                    db.query(ProductRow)
                    .filter_by(organization_id=oid, name=name.strip())
                    .first()
                )
                if ex and ex.id != pid:
                     raise ValueError(f"'{name}' already exists.")
                r.name = name.strip()
            if price is not None:
                r.price = round(float(price), 2)
            if product_type is not None:
                ptype = str(product_type).strip().lower()
                if ptype not in ("storable", "service"):
                    raise ValueError("product_type must be 'storable' or 'service'.")
                r.product_type = ptype
                if ptype == "service":
                    r.stock_bucket = "sales"
                    r.cost_price = 0.0
                    # Services do not track stock; clear thresholds without inventing movements.
                    if stock is None:
                        stock = 0
                    if min_stock is None:
                        min_stock = 0
            if stock_bucket is not None and (getattr(r, "product_type", "storable") or "storable") != "service":
                r.stock_bucket = _normalize_stock_bucket(stock_bucket)
            is_service = (getattr(r, "product_type", "storable") or "storable") != "storable"
            if is_service:
                # Sell price only — ignore/clear cost for service catalog items.
                r.cost_price = 0.0
            elif cost_price is not None:
                r.cost_price = round(float(cost_price), 2)
            if stock is not None:
                if is_service and int(stock) != 0:
                    raise ValueError("Stock cannot be set on service products.")
                delta = int(stock) - r.stock
                if r.stock + delta < 0:
                    raise ValueError("Stock cannot go negative.")
                if not is_service and delta != 0:
                    from database.db import InventoryMovementRow
                    db.add(
                        InventoryMovementRow(
                            organization_id=oid,
                            product_id=r.id,
                            quantity=float(delta),
                            type="ADJUSTMENT",
                            reference="Manual stock update",
                        )
                    )
                r.stock = r.stock + delta
            if min_stock is not None:
                if is_service and int(min_stock) != 0:
                    raise ValueError("Min stock cannot be set on service products.")
                r.min_stock = int(min_stock)
            db.commit()
            db.refresh(r)
            return _prod(r)

    def get_service_definition(self, pid: int) -> dict:
        oid = _org_id(self._auth)
        from utils.service_definitions import parse_service_definition

        with get_session() as db:
            r = db.get(ProductRow, pid)
            if not r or r.organization_id != oid:
                raise ValueError("Product not found.")
            return parse_service_definition(getattr(r, "service_definition_json", None))

    def set_service_definition(self, pid: int, definition: dict | None) -> dict:
        """
        Additive service BOM / labour metadata. Only valid on product_type=service.
        Empty/missing definition is a no-op for storable products (reject).
        """
        oid = _org_id(self._auth)
        from utils.service_definitions import dump_service_definition, parse_service_definition

        with get_session() as db:
            r = db.get(ProductRow, pid)
            if not r or r.organization_id != oid:
                raise ValueError("Product not found.")
            if (getattr(r, "product_type", "storable") or "storable") != "service":
                raise ValueError("Service definitions apply only to service products.")
            parsed = parse_service_definition(definition)
            # Validate material product IDs belong to this org and are storable.
            mat_ids = {
                m["product_id"]
                for m in (parsed["required_materials"] + parsed["optional_materials"])
            }
            for mid in mat_ids:
                mat = db.get(ProductRow, mid)
                if not mat or mat.organization_id != oid:
                    raise ValueError(f"Material product {mid} not found.")
                if (getattr(mat, "product_type", "storable") or "storable") != "storable":
                    raise ValueError(f"Material product {mid} must be storable inventory.")
            r.service_definition_json = dump_service_definition(parsed)
            db.commit()
            db.refresh(r)
            return parse_service_definition(r.service_definition_json)

    def consume_service_materials(
        self,
        db,
        oid: int,
        service_product_id: int,
        service_qty: int,
        *,
        reference: str = "",
    ) -> None:
        """
        Deduct required_materials for internal-consumption inventory mode.
        Called inside an open session (sale / job completion). No-op if no BOM.
        """
        from utils.org_settings import get_workspace_config
        from utils.service_definitions import parse_service_definition

        cfg = get_workspace_config(oid)
        if str(cfg.get("inventory_mode") or "sales") != "internal":
            return
        svc_row = db.get(ProductRow, service_product_id)
        if not svc_row or svc_row.organization_id != oid:
            return
        if (getattr(svc_row, "product_type", "storable") or "storable") != "service":
            return
        definition = parse_service_definition(getattr(svc_row, "service_definition_json", None))
        materials = definition.get("required_materials") or []
        if not materials:
            return
        from database.db import InventoryMovementRow

        qty_mult = max(1, int(service_qty or 1))
        for mat in materials:
            need = int(round(float(mat["qty"]) * qty_mult))
            if need <= 0:
                continue
            mat_row = (
                db.query(ProductRow)
                .filter_by(id=int(mat["product_id"]), organization_id=oid)
                .with_for_update()
                .first()
            )
            if not mat_row:
                raise ValueError(f"Required material product {mat['product_id']} not found.")
            if (getattr(mat_row, "product_type", "storable") or "storable") != "storable":
                continue
            if int(mat_row.stock or 0) < need:
                raise ValueError(
                    f"Insufficient stock for material '{mat_row.name}'. "
                    f"Need {need}, available {mat_row.stock}."
                )
            mat_row.stock = int(mat_row.stock or 0) - need
            db.add(
                InventoryMovementRow(
                    organization_id=oid,
                    product_id=mat_row.id,
                    quantity=-float(need),
                    type="INTERNAL_CONSUMPTION",
                    reference=reference or f"SVC-{service_product_id}",
                )
            )

    def delete_product(self, pid):
        oid = _org_id(self._auth)
        with get_session() as db:
            r = db.get(ProductRow, pid)
            if not r or r.organization_id != oid:
                raise ValueError("Product not found.")
            db.delete(r)
            db.commit()

    def _is_workspace_admin_for_inventory_transfer(self) -> bool:
        u = getattr(self._auth, "current_user", None)
        if not u:
            return False
        return (getattr(u, "role", None) or "").strip().lower() == "admin"

    def _is_workspace_manager_for_inventory_transfer(self) -> bool:
        u = getattr(self._auth, "current_user", None)
        if not u:
            return False
        return (getattr(u, "role", None) or "").strip().lower() == "manager"

    def _is_storekeeper_for_inventory_transfer(self) -> bool:
        """
        In this codebase, "storekeeper" maps to role "inventory".
        """
        u = getattr(self._auth, "current_user", None)
        if not u:
            return False
        return (getattr(u, "role", None) or "").strip().lower() == "inventory"

    def can_request_inter_workspace_inventory_transfer(self) -> bool:
        """Workspace admins and storekeepers (inventory role) can submit outbound requests."""
        return (
            self._is_workspace_admin_for_inventory_transfer()
            or self._is_storekeeper_for_inventory_transfer()
        )

    def can_approve_inter_workspace_inventory_transfers(self) -> bool:
        """Destination-side: workspace managers approve; admins may approve if no manager is available."""
        return (
            self._is_workspace_manager_for_inventory_transfer()
            or self._is_workspace_admin_for_inventory_transfer()
        )

    def can_view_cross_workspace_transfer_history(self) -> bool:
        return (
            self._is_workspace_admin_for_inventory_transfer()
            or self._is_workspace_manager_for_inventory_transfer()
        )

    def can_use_inter_workspace_inventory_transfer(self) -> bool:
        """True if the user can use any cross-workspace transfer UI (admin or manager)."""
        return (
            self.can_request_inter_workspace_inventory_transfer()
            or self.can_approve_inter_workspace_inventory_transfers()
        )

    def list_transfer_destination_workspaces(self) -> list[dict]:
        """Other registered workspaces (excluding current) — request targets."""
        return []

    def list_inventory_transfer_history(self, limit: int = 40) -> list[dict]:
        """Transfers where this workspace was sender or receiver (excludes pending)."""
        oid = _org_id(self._auth)
        if not oid or not self.can_view_cross_workspace_transfer_history():
            return []
        Fr = aliased(OrganizationRow)
        To = aliased(OrganizationRow)
        with get_session() as db:
            rows = (
                db.query(InventoryTransferRow, Fr.name, To.name)
                .join(Fr, Fr.id == InventoryTransferRow.from_organization_id)
                .join(To, To.id == InventoryTransferRow.to_organization_id)
                .filter(
                    or_(
                        InventoryTransferRow.from_organization_id == oid,
                        InventoryTransferRow.to_organization_id == oid,
                    ),
                    InventoryTransferRow.status != "pending",
                )
                .order_by(desc(InventoryTransferRow.created_at))
                .limit(int(limit))
                .all()
            )
            out: list[dict] = []
            for t, fn, tn in rows:
                lines = (
                    db.query(InventoryTransferLineRow)
                    .filter_by(transfer_id=t.id)
                    .all()
                )
                summary = ", ".join(
                    f"{L.product_name} x{L.quantity}" for L in lines
                ) or "—"
                direction = "out" if t.from_organization_id == oid else "in"
                out.append(
                    {
                        "id": t.id,
                        "created_at": t.created_at,
                        "from_name": fn,
                        "to_name": tn,
                        "direction": direction,
                        "summary": summary,
                        "note": (t.note or "").strip(),
                        "status": (t.status or "").strip(),
                    }
                )
            return out

    def list_pending_outgoing_inventory_transfers(self) -> list[dict]:
        """Pending requests sent from the current workspace (source requester)."""
        oid = _org_id(self._auth)
        if not oid or not self.can_request_inter_workspace_inventory_transfer():
            return []
        To = aliased(OrganizationRow)
        with get_session() as db:
            rows = (
                db.query(InventoryTransferRow, To.name)
                .join(To, To.id == InventoryTransferRow.to_organization_id)
                .filter(
                    InventoryTransferRow.from_organization_id == oid,
                    InventoryTransferRow.status == "pending",
                )
                .order_by(desc(InventoryTransferRow.created_at))
                .all()
            )
            return self._transfers_with_summary(db, rows)

    def list_pending_incoming_inventory_transfers(self) -> list[dict]:
        """Pending requests awaiting approval in the current workspace (manager or admin)."""
        oid = _org_id(self._auth)
        if not oid or not self.can_approve_inter_workspace_inventory_transfers():
            return []
        Fr = aliased(OrganizationRow)
        with get_session() as db:
            rows = (
                db.query(InventoryTransferRow, Fr.name)
                .join(Fr, Fr.id == InventoryTransferRow.from_organization_id)
                .filter(
                    InventoryTransferRow.to_organization_id == oid,
                    InventoryTransferRow.status == "pending",
                )
                .order_by(desc(InventoryTransferRow.created_at))
                .all()
            )
            return self._transfers_with_summary(db, rows, partner_key="from_name")

    def _transfers_with_summary(self, db, rows, partner_key="to_name") -> list[dict]:
        out = []
        for t, partner_name in rows:
            lines = (
                db.query(InventoryTransferLineRow)
                .filter_by(transfer_id=t.id)
                .all()
            )
            summary = ", ".join(
                f"{L.product_name} x{L.quantity}" for L in lines
            ) or "—"
            out.append(
                {
                    "id": t.id,
                    "created_at": t.created_at,
                    partner_key: partner_name,
                    "summary": summary,
                    "note": (t.note or "").strip(),
                }
            )
        return out

    def request_inventory_transfer_to_workspace(
        self,
        to_organization_id: int,
        lines: list[tuple[int, int]],
        note: str = "",
    ) -> int:
        """
        Source workspace requester (admin or storekeeper): submit a pending transfer. Stock moves only after
        a manager or admin in the destination workspace approves.
        """
        if not self.can_request_inter_workspace_inventory_transfer():
            raise ValueError(
                "Only workspace admins or storekeepers can request inventory transfers to another workspace."
            )
        from_oid = _org_id(self._auth)
        uid = getattr(self._auth.current_user, "id", None)
        if not from_oid:
            raise ValueError("No workspace selected.")
        try:
            to_oid = int(to_organization_id)
        except Exception:
            raise ValueError("Invalid destination workspace.")
        if to_oid == from_oid:
            raise ValueError("Choose a different workspace than the current one.")
        note = (note or "").strip()
        if not lines:
            raise ValueError("Add at least one product line.")
        with get_session() as db:
            dest_org = db.get(OrganizationRow, to_oid)
            if not dest_org or not getattr(dest_org, "is_active", True):
                raise ValueError("Destination workspace not found or inactive.")
            xfer = InventoryTransferRow(
                from_organization_id=from_oid,
                to_organization_id=to_oid,
                status="pending",
                note=note,
                created_by=uid,
            )
            db.add(xfer)
            db.flush()
            for product_id, qty in lines:
                try:
                    q = int(qty)
                except Exception:
                    raise ValueError("Invalid quantity.")
                if q <= 0:
                    raise ValueError("Quantity must be positive.")
                src = db.get(ProductRow, int(product_id))
                if not src or src.organization_id != from_oid:
                    raise ValueError("Product not found in this workspace.")
                if (getattr(src, "product_type", "storable") or "storable") != "storable":
                    raise ValueError(
                        f"'{src.name}' is a service and cannot be transferred as inventory."
                    )
                if int(src.stock) < q:
                    raise ValueError(
                        f"Insufficient stock for '{src.name}'. Available: {src.stock}"
                    )
                pname = (src.name or "").strip()
                db.add(
                    InventoryTransferLineRow(
                        transfer_id=xfer.id,
                        from_product_id=int(src.id),
                        product_name=pname,
                        quantity=q,
                        unit_price=float(src.price),
                        unit_cost_price=float(src.cost_price),
                    )
                )
            db.commit()
            return int(xfer.id)

    def approve_inventory_transfer(self, transfer_id: int) -> None:
        """Destination workspace: manager or admin approves pending transfer and moves stock."""
        if not self.can_approve_inter_workspace_inventory_transfers():
            raise ValueError(
                "Only a workspace manager or admin in the destination workspace can approve."
            )
        oid = _org_id(self._auth)
        uid = getattr(self._auth.current_user, "id", None)
        with get_session() as db:
            t = db.get(InventoryTransferRow, int(transfer_id))
            if not t or int(t.to_organization_id) != int(oid):
                raise ValueError("Transfer not found or not awaiting approval here.")
            if (t.status or "").strip() != "pending":
                raise ValueError("This transfer is no longer pending.")
            lines = (
                db.query(InventoryTransferLineRow)
                .filter_by(transfer_id=t.id)
                .all()
            )
            if not lines:
                raise ValueError("Transfer has no line items.")
            from_oid = int(t.from_organization_id)
            to_oid = int(t.to_organization_id)
            for L in lines:
                src = db.get(ProductRow, int(L.from_product_id))
                if not src or int(src.organization_id) != from_oid:
                    raise ValueError(
                        f"Source product missing for '{L.product_name}'. Cancel and resend."
                    )
                if int(src.stock) < int(L.quantity):
                    raise ValueError(
                        f"Insufficient stock for '{L.product_name}'. Available: {src.stock}"
                    )
            for L in lines:
                src = db.get(ProductRow, int(L.from_product_id))
                q = int(L.quantity)
                src.stock = int(src.stock) - q
                
                from database.db import InventoryMovementRow
                db.add(
                    InventoryMovementRow(
                        organization_id=from_oid,
                        product_id=src.id,
                        quantity=-float(q),
                        type="TRANSFER_OUT",
                        reference=f"TRF-LEGACY-{t.id}",
                    )
                )
                
                pname = (L.product_name or "").strip()
                dest = (
                    db.query(ProductRow)
                    .filter_by(organization_id=to_oid, name=pname)
                    .first()
                )
                if dest:
                    dest.stock = int(dest.stock) + q
                    dest_prod = dest
                else:
                    dest_prod = ProductRow(
                        organization_id=to_oid,
                        name=pname,
                        price=float(L.unit_price),
                        cost_price=float(L.unit_cost_price),
                        stock=q,
                        min_stock=0,
                    )
                    db.add(dest_prod)
                
                db.flush()
                db.add(
                    InventoryMovementRow(
                        organization_id=to_oid,
                        product_id=dest_prod.id,
                        quantity=float(q),
                        type="TRANSFER_IN",
                        reference=f"TRF-LEGACY-{t.id}",
                    )
                )
            t.status = "approved"
            t.approved_by = uid
            t.approved_at = datetime.now()
            db.commit()
            audit_action(
                self._auth,
                "inventory.transfer.approve",
                resource_type="inventory_transfer",
                resource_id=str(transfer_id),
            )

    def reject_inventory_transfer(self, transfer_id: int) -> None:
        """Destination workspace: manager or admin rejects a pending incoming transfer."""
        if not self.can_approve_inter_workspace_inventory_transfers():
            raise ValueError(
                "Only a workspace manager or admin in the destination workspace can reject."
            )
        oid = _org_id(self._auth)
        with get_session() as db:
            t = db.get(InventoryTransferRow, int(transfer_id))
            if not t or int(t.to_organization_id) != int(oid):
                raise ValueError("Transfer not found or not awaiting your decision.")
            if (t.status or "").strip() != "pending":
                raise ValueError("This transfer is no longer pending.")
            t.status = "rejected"
            t.approved_at = datetime.now()
            db.commit()
            audit_action(
                self._auth,
                "inventory.transfer.reject",
                resource_type="inventory_transfer",
                resource_id=str(transfer_id),
            )

    def cancel_inventory_transfer_request(self, transfer_id: int) -> None:
        """Source workspace admin: withdraw a pending outgoing request."""
        if not self._is_workspace_admin_for_inventory_transfer():
            raise ValueError("Only workspace admins can cancel transfer requests.")
        oid = _org_id(self._auth)
        with get_session() as db:
            t = db.get(InventoryTransferRow, int(transfer_id))
            if not t or int(t.from_organization_id) != int(oid):
                raise ValueError("Transfer not found or you cannot cancel it.")
            if (t.status or "").strip() != "pending":
                raise ValueError("This transfer is no longer pending.")
            t.status = "cancelled"
            t.approved_at = datetime.now()
            db.commit()
            audit_action(
                self._auth,
                "inventory.transfer.cancel",
                resource_type="inventory_transfer",
                resource_id=str(transfer_id),
            )


# ── Sales ─────────────────────────────────────────────────────────────────────

@guarded_service(
    "sales",
    "restaurant",
    unguarded_methods=frozenset({
        "_sales_aggregates",
        "total_revenue",
        "total_profit",
        "get_recent",
        "count_all",
        # Manager / Users discount queue (HTTP still module-gated)
        "get_discount_requests",
        "approve_discount_request",
        "reject_discount_request",
    }),
)
class SalesService:
    def __init__(self, inv: InventoryService, auth: AuthService, accounts=None):
        self._inv = inv
        self._auth = auth
        self._acc = accounts  # optional AccountsService — posts GL on cash sales

    def _compensate_failed_sale(self, sale_id: int, product_id: int, quantity: int, oid: int):
        """Restore stock and remove sale after GL failure — prevents orphaned sales."""
        with get_session() as db:
            sale_row = db.get(SaleRow, sale_id)
            if sale_row and sale_row.organization_id == oid:
                db.delete(sale_row)
            prod_row = db.get(ProductRow, product_id)
            # Only restore stock if this product tracks inventory (storable).
            if (
                prod_row
                and prod_row.organization_id == oid
                and (getattr(prod_row, "product_type", "storable") or "storable") == "storable"
            ):
                prod_row.stock = int(prod_row.stock or 0) + int(quantity)
            db.commit()

    def _require_sale_journal(self, sale: Sale, created_by=None):
        """Fail closed: GL must succeed when AccountsService is wired; else compensate."""
        if not self._acc or not sale or not sale.id:
            return
        oid = _org_id(self._auth)
        ok = False
        try:
            ok = bool(self._acc.post_sale_journal(sale, created_by=created_by))
        except ValueError:
            ok = False
        if not ok:
            self._compensate_failed_sale(
                sale.id, sale.product_id, sale.quantity, oid
            )
            raise ValueError(
                "Sale could not be posted to the ledger; stock was restored and the sale was not saved."
            )

    def create_sale(self, product_id, quantity, unit_price=None,
                    created_by=None, user_service=None):
        oid = _org_id(self._auth)
        product = self._inv.get_by_id(product_id)
        quantity = int(quantity)
        if quantity <= 0:
            raise ValueError("Quantity must be > 0.")
        is_storable = getattr(product, "product_type", "storable") == "storable"
        if is_storable and product.stock < quantity:
            raise ValueError(f"Insufficient stock. Available: {product.stock}")
        if unit_price is None:
            unit_price = product.price
        unit_price = round(float(unit_price), 2)

        if unit_price < product.price:
            discount_pct = ((product.price - unit_price) / product.price) * 100
            if user_service and created_by:
                user = user_service.get_by_id(created_by)
                if user and user.discount_enabled and discount_pct <= user.discount_percentage:
                    pass
                else:
                    return self.create_discount_request(
                        product_id, quantity, unit_price, product.price,
                        discount_pct, created_by)
            else:
                return self.create_discount_request(
                    product_id, quantity, unit_price, product.price,
                    discount_pct, created_by)

        # Single transaction: stock decrement + sale row (rollback together on failure).
        with get_session() as db:
            prod_row = db.query(ProductRow).filter_by(id=product_id).with_for_update().first()
            if not prod_row or prod_row.organization_id != oid:
                raise ValueError("Product not found.")
            is_storable_row = getattr(prod_row, "product_type", "storable") == "storable"
            if is_storable_row:
                if prod_row.stock < quantity:
                    raise ValueError(f"Insufficient stock. Available: {prod_row.stock}")
                prod_row.stock = prod_row.stock - quantity
            row = SaleRow(
                organization_id=oid,
                product_id=prod_row.id,
                product_name=prod_row.name,
                quantity=quantity,
                unit_price=unit_price,
                unit_cost=prod_row.cost_price if is_storable_row else 0.0,
                created_by=created_by,
            )
            db.add(row)
            db.flush()
            if is_storable_row:
                from database.db import InventoryMovementRow
                db.add(
                    InventoryMovementRow(
                        organization_id=oid,
                        product_id=prod_row.id,
                        quantity=-float(quantity),
                        type="SALE",
                        reference=f"POS-{row.id}",
                    )
                )
            else:
                # Service sale: optionally consume required materials (internal inventory mode).
                self._inv.consume_service_materials(
                    db,
                    oid,
                    prod_row.id,
                    quantity,
                    reference=f"POS-SVC-{row.id}",
                )
            db.commit()
            db.refresh(row)
            sale = _sale(row, product_type=getattr(prod_row, "product_type", "storable"))
        self._require_sale_journal(sale, created_by=created_by)
        return sale

    def get_all(self):
        oid = _org_id(self._auth)
        with get_session() as db:
            rows = (
                db.query(SaleRow)
                .filter_by(organization_id=oid)
                .order_by(SaleRow.created_at.desc())
                .all()
            )
            types = _sale_product_types(db, {int(r.product_id) for r in rows if r.product_id})
            return [
                _sale(r, product_type=types.get(int(r.product_id)))
                for r in rows
            ]

    def count_all(self) -> int:
        oid = _org_id(self._auth)
        with get_session() as db:
            return (
                db.query(func.count(SaleRow.id))
                .filter_by(organization_id=oid)
                .scalar()
                or 0
            )

    def get_page(self, page: int = 1, page_size: int = DEFAULT_PAGE_SIZE) -> Page:
        oid = _org_id(self._auth)
        page = clamp_page(page)
        page_size = clamp_page_size(page_size)
        offset = (page - 1) * page_size
        with get_session() as db:
            q = (
                db.query(SaleRow)
                .filter_by(organization_id=oid)
                .order_by(SaleRow.created_at.desc())
            )
            total = q.count()
            rows = q.offset(offset).limit(page_size).all()
            types = _sale_product_types(db, {int(r.product_id) for r in rows if r.product_id})
            return Page(
                items=[_sale(r, product_type=types.get(int(r.product_id))) for r in rows],
                total=total,
                page=page,
                page_size=page_size,
            )

    def _sales_aggregates(self) -> dict:
        return self._sales_aggregates_split()["combined"]

    def _sales_aggregates_split(self) -> dict:
        """Revenue/profit/count split by product type (inventory vs service) + combined."""
        oid = _org_id(self._auth)
        empty = {"count": 0, "revenue": 0.0, "profit": 0.0, "max_order": 0.0}
        out = {
            "inventory": dict(empty),
            "service": dict(empty),
            "combined": dict(empty),
        }
        with get_session() as db:
            ptype = func.lower(func.coalesce(ProductRow.product_type, "storable"))
            line_key = case(
                (ptype == "service", "service"),
                else_="inventory",
            )
            rows = (
                db.query(
                    line_key.label("line"),
                    func.count(SaleRow.id),
                    func.coalesce(func.sum(SaleRow.quantity * SaleRow.unit_price), 0),
                    func.coalesce(
                        func.sum(SaleRow.quantity * (SaleRow.unit_price - SaleRow.unit_cost)), 0
                    ),
                    func.coalesce(func.max(SaleRow.quantity * SaleRow.unit_price), 0),
                )
                .outerjoin(ProductRow, ProductRow.id == SaleRow.product_id)
                .filter(SaleRow.organization_id == oid)
                .group_by(line_key)
                .all()
            )
            for line, count, revenue, profit, max_order in rows:
                key = "service" if str(line or "").strip().lower() == "service" else "inventory"
                bucket = {
                    "count": int(count or 0),
                    "revenue": round(float(revenue or 0), 2),
                    "profit": round(float(profit or 0), 2),
                    "max_order": round(float(max_order or 0), 2),
                }
                out[key] = bucket
            out["combined"] = {
                "count": out["inventory"]["count"] + out["service"]["count"],
                "revenue": round(out["inventory"]["revenue"] + out["service"]["revenue"], 2),
                "profit": round(out["inventory"]["profit"] + out["service"]["profit"], 2),
                "max_order": max(out["inventory"]["max_order"], out["service"]["max_order"]),
            }
        return out

    def total_revenue(self):
        return self._sales_aggregates()["revenue"]

    def total_profit(self):
        return self._sales_aggregates()["profit"]

    def get_recent(self, limit=10):
        oid = _org_id(self._auth)
        with get_session() as db:
            rows = (
                db.query(SaleRow)
                .filter_by(organization_id=oid)
                .order_by(SaleRow.created_at.desc())
                .limit(limit)
                .all()
            )
            types = _sale_product_types(db, {int(r.product_id) for r in rows if r.product_id})
            return [
                _sale(r, product_type=types.get(int(r.product_id)))
                for r in rows
            ]

    def create_discount_request(self, product_id, quantity, requested_price,
                                regular_price, discount_percentage, requested_by):
        oid = _org_id(self._auth)
        product = self._inv.get_by_id(product_id)
        with get_session() as db:
            row = DiscountRequestRow(
                organization_id=oid,
                product_id=product.id,
                product_name=product.name,
                quantity=quantity,
                requested_price=requested_price,
                regular_price=regular_price,
                discount_percentage=discount_percentage,
                requested_by=requested_by,
            )
            db.add(row)
            db.commit()
            db.refresh(row)
            return _discount_request(row)

    def get_discount_requests(self, status="pending"):
        oid = _org_id(self._auth)
        with get_session() as db:
            return [
                _discount_request(r)
                for r in db.query(DiscountRequestRow)
                .filter_by(organization_id=oid, status=status)
                .order_by(DiscountRequestRow.created_at.desc())
                .all()
            ]

    def approve_discount_request(self, request_id, approved_by):
        require_workspace_roles(self._auth, "admin", "manager")
        oid = _org_id(self._auth)
        with get_session() as db:
            r = db.get(DiscountRequestRow, request_id)
            if not r or r.organization_id != oid:
                raise ValueError("Discount request not found.")
            if r.status != "pending":
                raise ValueError("Request already processed.")

            product = db.get(ProductRow, r.product_id)
            if not product or product.organization_id != oid:
                raise ValueError("Product not found.")
            if product.stock < r.quantity:
                raise ValueError(
                    f"Insufficient stock. Available: {product.stock}"
                )

            product.stock -= r.quantity
            sale_row = SaleRow(
                organization_id=oid,
                product_id=r.product_id,
                product_name=r.product_name,
                quantity=r.quantity,
                unit_price=r.requested_price,
                unit_cost=product.cost_price,
                created_by=r.requested_by,
            )
            db.add(sale_row)
            r.status = "approved"
            r.approved_by = approved_by
            db.commit()
            db.refresh(sale_row)
            sale = _sale(sale_row, product_type=getattr(product, "product_type", "storable"))
        try:
            self._require_sale_journal(sale, created_by=approved_by)
        except ValueError:
            with get_session() as db:
                req = db.get(DiscountRequestRow, request_id)
                if req and req.organization_id == oid:
                    req.status = "pending"
                    req.approved_by = None
                    db.commit()
            raise
        audit_action(
            self._auth,
            "sales.discount.approve",
            resource_type="discount_request",
            resource_id=str(request_id),
        )
        return sale

    def reject_discount_request(self, request_id, approved_by, notes=""):
        require_workspace_roles(self._auth, "admin", "manager")
        oid = _org_id(self._auth)
        with get_session() as db:
            r = db.get(DiscountRequestRow, request_id)
            if not r or r.organization_id != oid:
                raise ValueError("Discount request not found.")
            if r.status != "pending":
                raise ValueError("Request already processed.")

            r.status = "rejected"
            r.approved_by = approved_by
            r.notes = notes
            db.commit()
            return _discount_request(r)


# ── Expenses ──────────────────────────────────────────────────────────────────

@guarded_service("expenses")
class ExpenseService:
    def __init__(self, limit_svc: ExpenseLimitService, auth: AuthService):
        self._limits = limit_svc
        self._auth = auth

    def add_expense(self, title, amount, category,
                    created_by=None, user_role=None,
                    currency_symbol="$", business_line="shared"):
        oid = _org_id(self._auth)
        if not title.strip():
            raise ValueError("Title required.")
        amount = float(amount)
        if amount <= 0:
            raise ValueError("Amount must be > 0.")
        line = str(business_line or "shared").strip().lower() or "shared"
        if line not in EXPENSE_BUSINESS_LINES:
            raise ValueError("business_line must be 'inventory', 'service', or 'shared'.")
        try:
            from utils.org_settings import get_workspace_config
            mode = str((get_workspace_config(oid) or {}).get("mode") or "retail").strip().lower()
        except Exception:
            mode = "retail"
        if mode == "hybrid" and line not in ("inventory", "service"):
            raise ValueError("Hybrid expenses must specify Inventory or Service.")

        if self._limits and created_by:
            allowed, msg = self._limits.check_limit(
                created_by, user_role or "", category, amount, currency_symbol
            )
            if not allowed:
                raise ValueError(f"Expense limit exceeded: {msg}")

        with get_session() as db:
            row = ExpenseRow(
                organization_id=oid,
                title=title.strip(),
                amount=round(amount, 2),
                category=category,
                business_line=line,
                created_by=created_by,
            )
            db.add(row)
            db.commit()
            db.refresh(row)
            audit_action(
                self._auth,
                "expense.create",
                resource_type="expense",
                resource_id=str(row.id),
                details=f"{title.strip()}:{amount}:{line}",
            )
            return _exp(row)

    def get_all(self):
        oid = _org_id(self._auth)
        with get_session() as db:
            return [
                _exp(r)
                for r in db.query(ExpenseRow)
                .filter_by(organization_id=oid)
                .order_by(ExpenseRow.created_at.desc())
                .all()
            ]

    def count_all(self) -> int:
        oid = _org_id(self._auth)
        with get_session() as db:
            return (
                db.query(func.count(ExpenseRow.id))
                .filter_by(organization_id=oid)
                .scalar()
                or 0
            )

    def get_page(self, page: int = 1, page_size: int = DEFAULT_PAGE_SIZE) -> Page:
        oid = _org_id(self._auth)
        page = clamp_page(page)
        page_size = clamp_page_size(page_size)
        offset = (page - 1) * page_size
        with get_session() as db:
            q = (
                db.query(ExpenseRow)
                .filter_by(organization_id=oid)
                .order_by(ExpenseRow.created_at.desc())
            )
            total = q.count()
            rows = q.offset(offset).limit(page_size).all()
            return Page(items=[_exp(r) for r in rows], total=total, page=page, page_size=page_size)

    def get_recent(self, limit=10):
        oid = _org_id(self._auth)
        with get_session() as db:
            return [
                _exp(r)
                for r in db.query(ExpenseRow)
                .filter_by(organization_id=oid)
                .order_by(ExpenseRow.created_at.desc())
                .limit(limit)
                .all()
            ]

    def delete_expense(self, eid):
        oid = _org_id(self._auth)
        with get_session() as db:
            r = db.get(ExpenseRow, eid)
            if not r or r.organization_id != oid:
                raise ValueError("Expense not found.")
            db.delete(r)
            db.commit()
            audit_action(
                self._auth,
                "expense.delete",
                resource_type="expense",
                resource_id=str(eid),
            )

    def total(self):
        oid = _org_id(self._auth)
        with get_session() as db:
            val = (
                db.query(func.coalesce(func.sum(ExpenseRow.amount), 0))
                .filter_by(organization_id=oid)
                .scalar()
            )
            return round(float(val or 0), 2)

    def totals_by_business_line(self) -> dict:
        """Expense totals for inventory / service / shared / combined."""
        oid = _org_id(self._auth)
        out = {
            "inventory": 0.0,
            "service": 0.0,
            "shared": 0.0,
            "combined": 0.0,
            "inventory_count": 0,
            "service_count": 0,
            "shared_count": 0,
            "combined_count": 0,
        }
        with get_session() as db:
            line_key = func.lower(func.coalesce(ExpenseRow.business_line, "shared"))
            rows = (
                db.query(
                    line_key.label("line"),
                    func.coalesce(func.sum(ExpenseRow.amount), 0),
                    func.count(ExpenseRow.id),
                )
                .filter(ExpenseRow.organization_id == oid)
                .group_by(line_key)
                .all()
            )
            for line, amount, count in rows:
                key = str(line or "shared").strip().lower() or "shared"
                if key not in ("inventory", "service", "shared"):
                    key = "shared"
                out[key] = round(float(amount or 0), 2)
                out[f"{key}_count"] = int(count or 0)
            out["combined"] = round(out["inventory"] + out["service"] + out["shared"], 2)
            out["combined_count"] = (
                out["inventory_count"] + out["service_count"] + out["shared_count"]
            )
        return out

    def month_to_date_total(self) -> float:
        oid = _org_id(self._auth)
        today = date.today()
        start = datetime(today.year, today.month, 1)
        with get_session() as db:
            val = (
                db.query(func.coalesce(func.sum(ExpenseRow.amount), 0))
                .filter(
                    ExpenseRow.organization_id == oid,
                    ExpenseRow.created_at >= start,
                )
                .scalar()
            )
            return round(float(val or 0), 2)

    def by_category(self):
        oid = _org_id(self._auth)
        with get_session() as db:
            rows = (
                db.query(ExpenseRow.category, func.sum(ExpenseRow.amount))
                .filter_by(organization_id=oid)
                .group_by(ExpenseRow.category)
                .all()
            )
            return {cat: round(float(amt or 0), 2) for cat, amt in rows}

    @staticmethod
    def categories(): return EXPENSE_CATEGORIES


# ── Finance ───────────────────────────────────────────────────────────────────

@guarded_service("dashboard", auth_attr="_s._auth")
class FinanceService:
    def __init__(self, sales: SalesService, expenses: ExpenseService, hr=None):
        self._s = sales
        self._e = expenses
        self._hr = hr

    def summary(self):
        sales_split = self._s._sales_aggregates_split()
        sales_agg = sales_split["combined"]
        rev = sales_agg["revenue"]
        gross = sales_agg["profit"]
        exp_split = self._e.totals_by_business_line()
        exp = exp_split["combined"]
        net = round(gross - exp, 2)
        margin = round(net / rev * 100, 2) if rev else 0.0
        n_sales = sales_agg["count"]
        n_expenses = self._e.count_all()
        avg_order = round(rev / n_sales, 2) if n_sales else 0.0
        max_order = max(sales_agg["max_order"], 1.0)
        transactions = n_sales + n_expenses
        predictor = self.required_profit_predictor()

        def _line_block(sales_key: str, expense_amount: float, expense_count: int) -> dict:
            s = sales_split[sales_key]
            line_rev = s["revenue"]
            line_gross = s["profit"]
            line_net = round(line_gross - expense_amount, 2)
            line_margin = round(line_net / line_rev * 100, 2) if line_rev else 0.0
            return {
                "revenue": line_rev,
                "expenses": round(expense_amount, 2),
                "gross": line_gross,
                "gross_profit": line_gross,
                "net": line_net,
                "margin": line_margin,
                "sales_count": s["count"],
                "expense_count": expense_count,
            }

        by_line = {
            "inventory": _line_block(
                "inventory",
                exp_split["inventory"],
                exp_split["inventory_count"],
            ),
            "service": _line_block(
                "service",
                exp_split["service"],
                exp_split["service_count"],
            ),
            "combined": _line_block(
                "combined",
                exp_split["combined"],
                exp_split["combined_count"],
            ),
        }
        # Shared/operating expenses appear only in Combined (not double-counted in lines).
        by_line["shared_expenses"] = round(exp_split["shared"], 2)

        return {
            "revenue": rev,
            "expenses": exp,
            "gross": gross,
            "gross_profit": gross,
            "net": net,
            "net_after_recorded_expenses": net,
            "margin": margin,
            "avg_order": avg_order,
            "max_order": max_order,
            "transactions": transactions,
            "sales_count": n_sales,
            "expense_count": n_expenses,
            "required_profit_predictor": predictor,
            "by_line": by_line,
        }

    def required_profit_predictor(self, required_monthly_expenses=None, profit_buffer_pct: float = 0.0):
        """
        Estimate the monthly required profit to fully cover:
        - active staff monthly salaries
        - expenses already recorded this month
        Also projects revenue needed using historical contribution margin ratio.
        """
        today = date.today()
        month_key = today.strftime("%Y-%m")
        monthly_expenses = self._e.month_to_date_total()

        payroll_required = 0.0
        active_staff = 0
        if self._hr is not None:
            try:
                employees = self._hr.get_employees("active")
                active_staff = len(employees)
                payroll_required = sum(float(getattr(e, "salary", 0.0) or 0.0) for e in employees)
            except Exception:
                payroll_required = 0.0
                active_staff = 0

        baseline_required_profit = round(payroll_required + monthly_expenses, 2)
        if required_monthly_expenses is not None:
            try:
                monthly_expenses = max(0.0, float(required_monthly_expenses))
            except Exception:
                monthly_expenses = monthly_expenses
        required_profit = round(payroll_required + monthly_expenses, 2)
        try:
            buffer_pct = max(0.0, float(profit_buffer_pct or 0.0))
        except Exception:
            buffer_pct = 0.0
        required_profit_with_buffer = round(required_profit * (1.0 + (buffer_pct / 100.0)), 2)
        # Use unguarded aggregates so Accounts (accountant role) can read P&L
        # without requiring the sales module — same data as total_revenue/profit.
        sales_agg = self._s._sales_aggregates()
        revenue = float(sales_agg.get("revenue", 0) or 0.0)
        gross = float(sales_agg.get("profit", 0) or 0.0)
        gross_margin_ratio = (gross / revenue) if revenue > 0 else 0.0
        revenue_needed = None
        if gross_margin_ratio > 0:
            revenue_needed = round(required_profit_with_buffer / gross_margin_ratio, 2)

        return {
            "month": month_key,
            "active_staff": active_staff,
            "payroll_required": round(payroll_required, 2),
            "monthly_required_expenses": round(monthly_expenses, 2),
            "baseline_required_profit": baseline_required_profit,
            "required_profit": required_profit,
            "profit_buffer_pct": round(buffer_pct, 2),
            "required_profit_with_buffer": required_profit_with_buffer,
            "gross_margin_ratio": round(gross_margin_ratio, 4),
            "contribution_margin_ratio": round(gross_margin_ratio, 4),
            "predicted_required_revenue": revenue_needed,
        }

    def recent_activity(self, limit=6):
        return {"sales": self._s.get_recent(limit),
                "expenses": self._e.get_recent(limit)}

    def daily_series(self, days: int = 14) -> dict:
        """Per-day revenue and expenses for dashboard charts (SQL aggregates)."""
        today = date.today()
        start = today - timedelta(days=max(1, days) - 1)
        day_list = [start + timedelta(i) for i in range(max(1, days))]
        rev = {d: 0.0 for d in day_list}
        exp = {d: 0.0 for d in day_list}
        oid = _org_id(self._s._auth)
        start_dt = datetime.combine(start, datetime.min.time())

        with get_session() as db:
            if engine.dialect.name == "sqlite":
                sale_day = func.date(SaleRow.created_at)
                exp_day = func.date(ExpenseRow.created_at)
            else:
                sale_day = func.date(SaleRow.created_at)
                exp_day = func.date(ExpenseRow.created_at)

            for d, total in (
                db.query(sale_day, func.sum(SaleRow.quantity * SaleRow.unit_price))
                .filter(SaleRow.organization_id == oid, SaleRow.created_at >= start_dt)
                .group_by(sale_day)
                .all()
            ):
                if d:
                    key = d if isinstance(d, date) else date.fromisoformat(str(d)[:10])
                    if key in rev:
                        rev[key] = float(total or 0)

            for d, total in (
                db.query(exp_day, func.sum(ExpenseRow.amount))
                .filter(ExpenseRow.organization_id == oid, ExpenseRow.created_at >= start_dt)
                .group_by(exp_day)
                .all()
            ):
                if d:
                    key = d if isinstance(d, date) else date.fromisoformat(str(d)[:10])
                    if key in exp:
                        exp[key] = float(total or 0)

        labels = [d.strftime("%b %d") for d in day_list]
        return {
            "labels": labels,
            "revenue": [rev[d] for d in day_list],
            "expenses": [exp[d] for d in day_list],
        }

    def _resolve_financial_window(
        self,
        interval: str,
        start: date | None = None,
        end: date | None = None,
    ) -> tuple[date, date]:
        """Resolve inclusive start/end dates for financial report intervals."""
        key = (interval or "day").strip().lower()
        today = date.today()
        end_d = end or today
        if key == "custom":
            if not start or not end:
                raise ValueError("Custom interval requires start and end dates (YYYY-MM-DD).")
            if start > end:
                raise ValueError("Start date must be on or before end date.")
            return start, end
        if key == "day":
            # Daily view = one exact calendar date (default today).
            if start and end:
                return start, end
            if start:
                return start, start
            return today, today
        if key == "week":
            return end_d - timedelta(weeks=11), end_d
        if key == "month":
            y, m = end_d.year, end_d.month
            m -= 11
            while m <= 0:
                m += 12
                y -= 1
            return date(y, m, 1), end_d
        if key == "year":
            return date(end_d.year - 4, 1, 1), end_d
        raise ValueError(
            "Invalid interval. Use day, week, month, year, or custom."
        )

    def _daily_financial_map(
        self,
        start: date,
        end: date,
        business_line: str | None = None,
    ) -> dict[date, dict[str, float]]:
        """Per-day revenue, gross profit, and expenses within inclusive date range."""
        if start > end:
            raise ValueError("Start date must be on or before end date.")
        day_list = [start + timedelta(i) for i in range((end - start).days + 1)]
        out = {
            d: {"revenue": 0.0, "profit": 0.0, "expenses": 0.0}
            for d in day_list
        }
        oid = _org_id(self._s._auth)
        start_dt = datetime.combine(start, datetime.min.time())
        end_dt = datetime.combine(end + timedelta(days=1), datetime.min.time())
        line = str(business_line or "").strip().lower() or None
        if line in ("both", "all", "combined"):
            line = None
        if line and line not in ("inventory", "service"):
            raise ValueError("business_line must be inventory, service, or combined.")

        with get_session() as db:
            # Cast to date so Postgres/SQLite bucket by calendar day consistently.
            sale_day = func.date(SaleRow.created_at)
            exp_day = func.date(ExpenseRow.created_at)

            sale_q = (
                db.query(
                    sale_day,
                    func.coalesce(func.sum(SaleRow.quantity * SaleRow.unit_price), 0),
                    func.coalesce(
                        func.sum(
                            SaleRow.quantity * (SaleRow.unit_price - SaleRow.unit_cost)
                        ),
                        0,
                    ),
                )
                .filter(
                    SaleRow.organization_id == oid,
                    SaleRow.created_at >= start_dt,
                    SaleRow.created_at < end_dt,
                )
            )
            if line:
                ptype = func.lower(func.coalesce(ProductRow.product_type, "storable"))
                sale_q = sale_q.outerjoin(ProductRow, ProductRow.id == SaleRow.product_id)
                if line == "service":
                    sale_q = sale_q.filter(ptype == "service")
                else:
                    sale_q = sale_q.filter((ptype != "service") | (ptype.is_(None)))

            for d, rev, profit in sale_q.group_by(sale_day).all():
                if not d:
                    continue
                key = d if isinstance(d, date) else date.fromisoformat(str(d)[:10])
                if key not in out:
                    continue
                out[key]["revenue"] += round(float(rev or 0), 2)
                out[key]["profit"] += round(float(profit or 0), 2)

            exp_q = (
                db.query(exp_day, func.coalesce(func.sum(ExpenseRow.amount), 0))
                .filter(
                    ExpenseRow.organization_id == oid,
                    ExpenseRow.created_at >= start_dt,
                    ExpenseRow.created_at < end_dt,
                )
            )
            if line:
                # Line P&L uses only expenses tagged to that line (shared stays in Combined).
                exp_q = exp_q.filter(
                    func.lower(func.coalesce(ExpenseRow.business_line, "shared")) == line
                )

            for d, total in exp_q.group_by(exp_day).all():
                if not d:
                    continue
                key = d if isinstance(d, date) else date.fromisoformat(str(d)[:10])
                if key not in out:
                    continue
                out[key]["expenses"] += round(float(total or 0), 2)

        return out

    @staticmethod
    def _bucket_key(day: date, interval: str):
        key = interval.lower()
        if key in ("day", "custom"):
            return day, day.strftime("%b %d, %Y")
        if key == "week":
            week_start = day - timedelta(days=day.weekday())
            label = f"Week of {week_start.strftime('%b %d, %Y')}"
            return week_start, label
        if key == "month":
            month_start = date(day.year, day.month, 1)
            return month_start, month_start.strftime("%b %Y")
        if key == "year":
            year_start = date(day.year, 1, 1)
            return year_start, str(day.year)
        return day, day.isoformat()

    @staticmethod
    def _rollup_row(revenue: float, profit: float, expenses: float) -> dict:
        net = round(profit - expenses, 2)
        margin = round(net / revenue * 100, 2) if revenue else 0.0
        return {
            "revenue": round(revenue, 2),
            "profit": round(profit, 2),
            "expenses": round(expenses, 2),
            "net": net,
            "margin": margin,
        }

    def financial_report(
        self,
        interval: str = "day",
        start: date | None = None,
        end: date | None = None,
        business_line: str | None = None,
    ) -> dict:
        """
        Revenue, gross profit, expenses, and net by day/week/month/year/custom range.
        Optionally filter to inventory or service line (hybrid).
        """
        key = (interval or "day").strip().lower()
        if key not in ("day", "week", "month", "year", "custom"):
            raise ValueError(
                "Invalid interval. Use day, week, month, year, or custom."
            )
        start_d, end_d = self._resolve_financial_window(key, start, end)
        line = str(business_line or "combined").strip().lower() or "combined"
        daily = self._daily_financial_map(
            start_d,
            end_d,
            business_line=None if line in ("combined", "both", "all", "") else line,
        )

        buckets: dict = {}
        for day in sorted(daily.keys()):
            b_start, label = self._bucket_key(day, "day" if key == "custom" else key)
            slot = buckets.setdefault(
                b_start,
                {"period_start": b_start.isoformat(), "period": label, "revenue": 0.0, "profit": 0.0, "expenses": 0.0},
            )
            slot["revenue"] += daily[day]["revenue"]
            slot["profit"] += daily[day]["profit"]
            slot["expenses"] += daily[day]["expenses"]

        rows = []
        for b_start in sorted(buckets.keys(), reverse=(key == "day")):
            slot = buckets[b_start]
            rolled = self._rollup_row(slot["revenue"], slot["profit"], slot["expenses"])
            rows.append(
                {
                    "period_start": slot["period_start"],
                    "period": slot["period"],
                    **rolled,
                }
            )

        if key == "day" and not rows:
            rows.append(
                {
                    "period_start": start_d.isoformat(),
                    "period": start_d.strftime("%b %d, %Y"),
                    **self._rollup_row(0.0, 0.0, 0.0),
                }
            )

        totals = self._rollup_row(
            sum(r["revenue"] for r in rows),
            sum(r["profit"] for r in rows),
            sum(r["expenses"] for r in rows),
        )
        return {
            "interval": key,
            "start": start_d.isoformat(),
            "end": end_d.isoformat(),
            "business_line": line if line in ("inventory", "service") else "combined",
            "rows": rows,
            "totals": totals,
        }


# ── Invoice ───────────────────────────────────────────────────────────────────

@guarded_service(
    "invoices",
    unguarded_methods=frozenset({
        # Restaurant POS / settlement (HTTP still restaurant-gated)
        "get_by_id",
        "create_invoice",
        "add_line",
        "confirm",
        "mark_paid",
    }),
)
class InvoiceService:
    def __init__(self, auth: AuthService, accounts=None):
        self._auth = auth
        self._acc = accounts  # optional AccountsService — posts AR/GL on confirm/paid

    def _revert_invoice_status(self, iid: int, oid: int, status: str):
        with get_session() as db:
            r = db.get(InvoiceRow, iid)
            if r and r.organization_id == oid:
                r.status = status
                db.commit()

    def _require_invoice_confirm_journal(self, inv, created_by=None):
        """Fail closed: confirm status rolls back if AR journal cannot be posted."""
        if not self._acc or not inv or not inv.id:
            return
        oid = _org_id(self._auth)
        ok = False
        try:
            ok = bool(self._acc.post_invoice_confirm_journal(inv, created_by=created_by))
        except ValueError:
            ok = False
        if not ok:
            self._revert_invoice_status(inv.id, oid, "Draft")
            raise ValueError(
                "Invoice AR journal could not be posted; invoice remains Draft."
            )

    def _require_invoice_paid_journal(self, inv, created_by=None):
        """Fail closed: Paid status rolls back if cash journal cannot be posted."""
        if not self._acc or not inv or not inv.id:
            return
        oid = _org_id(self._auth)
        ok = False
        try:
            ok = bool(self._acc.post_invoice_paid_journal(inv, created_by=created_by))
        except ValueError:
            ok = False
        if not ok:
            self._revert_invoice_status(inv.id, oid, "Confirmed")
            raise ValueError(
                "Invoice cash journal could not be posted; invoice remains Confirmed."
            )

    def _require_invoice_cogs_journal(self, inv, total_cogs, created_by=None):
        """Post COGS journal entry: Dr COGS 5000, Cr Inventory Asset 1200."""
        if not self._acc or not inv or not inv.id or total_cogs <= 0:
            return
        oid = _org_id(self._auth)
        ok = False
        try:
            ok = bool(self._acc.post_invoice_cogs_journal(inv, total_cogs, created_by=created_by))
        except ValueError:
            ok = False
        if not ok:
            self._revert_invoice_status(inv.id, oid, "Draft")
            # Restore stock
            with get_session() as db:
                lines = db.query(InvoiceLineRow).filter_by(invoice_id=inv.id).all()
                for line in lines:
                    prod = db.get(ProductRow, line.product_id)
                    if prod and getattr(prod, "product_type", "storable") == "storable":
                        prod.stock = prod.stock + line.quantity
                db.commit()
            raise ValueError(
                "Invoice COGS journal could not be posted; stock restored and invoice remains Draft."
            )

    def _next_num(self, db, org_id: int):
        n = db.query(InvoiceRow).filter_by(organization_id=org_id).count() + 1
        return f"INV/{datetime.now().year}/{n:04d}"

    def create_invoice(self, customer_name, customer_email="",
                       customer_address="", vat_percent=16.0,
                       discount_percent=0.0,
                       notes="", due_date=None, created_by=None, customer_id=None,
                       affects_business=True):
        oid = _org_id(self._auth)
        with get_session() as db:
            if customer_id is not None:
                from database.db import CrmContactRow
                contact = db.query(CrmContactRow).filter_by(id=customer_id, organization_id=oid).first()
                if not contact:
                    raise ValueError("Customer not found in CRM.")
                if not customer_name or not customer_name.strip():
                    customer_name = contact.name
                if not customer_email or not customer_email.strip():
                    customer_email = contact.email or ""
                if not customer_address or not customer_address.strip():
                    customer_address = contact.company or ""
            
            customer_name = customer_name or ""
            if not customer_name.strip():
                raise ValueError("Customer name required.")

            if due_date is None:
                org = db.get(OrganizationRow, oid)
                due_days = int(getattr(org, "default_invoice_due_days", 30) or 0)
                due_date = date.today() + timedelta(days=max(0, due_days))
            row = InvoiceRow(
                organization_id=oid,
                invoice_number=self._next_num(db, oid),
                customer_name=customer_name.strip(),
                customer_email=customer_email.strip(),
                customer_address=customer_address.strip(),
                due_date=due_date,
                vat_percent=float(vat_percent or 0),
                discount_percent=max(0.0, float(discount_percent or 0)),
                notes=notes.strip(),
                customer_id=customer_id,
                affects_business=bool(affects_business),
                public_id=str(uuid.uuid4()),
                created_by=created_by,
            )
            db.add(row)
            db.commit()
            db.refresh(row)
            return _inv(row, [])

    def add_line(self, invoice_id, product_id, product_name,
                 quantity, unit_price, description=""):
        oid = _org_id(self._auth)
        with get_session() as db:
            inv = db.get(InvoiceRow, invoice_id)
            if not inv or inv.organization_id != oid:
                raise ValueError("Invoice not found.")
            if inv.status != "Draft":
                raise ValueError("Can only edit Draft invoices.")
            db.add(
                InvoiceLineRow(
                    invoice_id=invoice_id,
                    product_id=product_id,
                    product_name=product_name,
                    quantity=quantity,
                    unit_price=unit_price,
                    description=description,
                )
            )
            db.commit()
            return self.get_by_id(invoice_id)

    def remove_line(self, invoice_id, line_id):
        oid = _org_id(self._auth)
        with get_session() as db:
            inv = db.get(InvoiceRow, invoice_id)
            if not inv or inv.organization_id != oid:
                raise ValueError("Invoice not found.")
            l = db.get(InvoiceLineRow, line_id)
            if not l or l.invoice_id != invoice_id:
                raise ValueError("Line not found.")
            db.delete(l)
            db.commit()
            return self.get_by_id(invoice_id)

    def update_draft_settings(
        self,
        invoice_id: int,
        *,
        vat_percent: float | None = None,
        discount_percent: float | None = None,
        affects_business: bool | None = None,
    ):
        oid = _org_id(self._auth)
        with get_session() as db:
            inv = db.get(InvoiceRow, invoice_id)
            if not inv or inv.organization_id != oid:
                raise ValueError("Invoice not found.")
            if inv.status != "Draft":
                raise ValueError("Only Draft invoices can be edited.")
            if vat_percent is not None:
                inv.vat_percent = max(0.0, float(vat_percent))
            if discount_percent is not None:
                inv.discount_percent = max(0.0, min(100.0, float(discount_percent)))
            if affects_business is not None:
                inv.affects_business = bool(affects_business)
            db.commit()
            return self.get_by_id(invoice_id)

    def confirm(self, iid, *, post_journals: bool = True):
        """Confirm draft invoice. Set post_journals=False when sales already booked the same revenue (restaurant settlement)."""
        oid = _org_id(self._auth)
        uid = getattr(getattr(self._auth, "current_user", None), "id", None)
        
        with get_session() as db:
            r = db.get(InvoiceRow, iid)
            if not r or r.organization_id != oid:
                raise ValueError("Invoice not found.")
            if r.status != "Draft":
                raise ValueError("Only Draft invoices can be confirmed.")
            lines = db.query(InvoiceLineRow).filter_by(invoice_id=iid).all()
            if not lines:
                raise ValueError("Add at least one line first.")

            affects = bool(getattr(r, "affects_business", True))
            storable_updates = []
            total_cogs = 0.0

            if affects:
                # Step 1: Validate and reserve stock for storable products
                for line in lines:
                    prod = db.query(ProductRow).filter_by(id=line.product_id).with_for_update().first()
                    if not prod or prod.organization_id != oid:
                        raise ValueError(f"Product '{line.product_name}' not found.")

                    is_storable = getattr(prod, "product_type", "storable") == "storable"
                    if is_storable:
                        if prod.stock < line.quantity:
                            raise ValueError(f"Insufficient stock for '{prod.name}'. Available: {prod.stock}")
                        storable_updates.append((prod, line.quantity, prod.cost_price))
                        total_cogs += round(line.quantity * prod.cost_price, 2)

                # Step 2: Apply stock decrements, log inventory movements, and create SaleRow records
                for prod, qty, cost in storable_updates:
                    prod.stock = prod.stock - qty
                    from database.db import InventoryMovementRow
                    mv = InventoryMovementRow(
                        organization_id=oid,
                        product_id=prod.id,
                        quantity=-float(qty),
                        type="SALE",
                        reference=f"INV-{r.invoice_number or iid}",
                    )
                    db.add(mv)

                for line in lines:
                    p_db = db.get(ProductRow, line.product_id)
                    is_st = getattr(p_db, "product_type", "storable") == "storable"

                    sale_row = SaleRow(
                        organization_id=oid,
                        product_id=line.product_id,
                        product_name=line.product_name,
                        quantity=int(line.quantity),
                        unit_price=line.unit_price,
                        unit_cost=p_db.cost_price if is_st else 0.0,
                        customer_id=r.customer_id,
                        invoice_id=r.id,
                        created_by=uid,
                    )
                    db.add(sale_row)

            r.status = "Confirmed"
            db.commit()

            audit_action(
                self._auth,
                "invoice.confirm",
                resource_type="invoice",
                resource_id=str(iid),
            )

        inv = self.get_by_id(iid)
        if affects and post_journals:
            self._require_invoice_confirm_journal(inv, created_by=uid)
            if total_cogs > 0.0:
                self._require_invoice_cogs_journal(inv, total_cogs, created_by=uid)
        return inv

    def mark_paid(self, iid, *, post_journals: bool = True):
        uid = getattr(getattr(self._auth, "current_user", None), "id", None)
        return self.receive_payment(iid, amount=None, payment_method="cash", reference="Marked Paid", created_by=uid, post_journals=post_journals)

    def receive_payment(self, invoice_id, amount=None, payment_method="cash", reference="", created_by=None, post_journals: bool = True):
        oid = _org_id(self._auth)
        with get_session() as db:
            r = db.get(InvoiceRow, invoice_id)
            if not r or r.organization_id != oid:
                raise ValueError("Invoice not found.")
            if r.status not in ("Confirmed", "Partially Paid"):
                raise ValueError("Can only pay Confirmed or Partially Paid invoices.")
            
            lines = db.query(InvoiceLineRow).filter_by(invoice_id=invoice_id).all()
            inv_domain = _inv(r, lines)
            total = inv_domain.total
            current_paid = float(r.amount_paid or 0.0)
            remaining = round(max(0.0, total - current_paid), 2)
            
            if amount is None:
                amount = remaining
            else:
                amount = round(float(amount), 2)
            
            if amount <= 0:
                raise ValueError("Payment amount must be greater than zero.")
            if amount > remaining + 0.01:
                raise ValueError(f"Payment exceeds remaining invoice balance. Remaining: {remaining}")
            
            from database.db import InvoicePaymentRow
            pay_row = InvoicePaymentRow(
                invoice_id=invoice_id,
                amount=amount,
                payment_method=payment_method,
                reference=reference,
            )
            db.add(pay_row)
            
            new_paid = round(current_paid + amount, 2)
            r.amount_paid = new_paid
            
            if new_paid >= total - 0.01:
                r.status = "Paid"
            else:
                r.status = "Partially Paid"
                
            db.commit()
            db.refresh(r)
            
            inv_domain = _inv(r, lines)

            affects = bool(getattr(r, "affects_business", True))
            if affects and post_journals:
                ok = False
                try:
                    ok = bool(self._acc.post_payment_journal(inv_domain, amount, payment_method, reference, created_by=created_by))
                except ValueError:
                    ok = False
                if not ok:
                    r.amount_paid = current_paid
                    if current_paid == 0.0:
                        r.status = "Confirmed"
                    else:
                        r.status = "Partially Paid"
                    db.delete(pay_row)
                    db.commit()
                    raise ValueError("Payment journal entry could not be posted; payment rolled back.")
            
            return inv_domain

    def cancel(self, iid):
        """Cancel invoice and reverse confirm side-effects (sales, stock, GL)."""
        oid = _org_id(self._auth)
        uid = getattr(getattr(self._auth, "current_user", None), "id", None)
        prev_status = None
        total_cogs = 0.0
        had_confirm_effects = False

        with get_session() as db:
            r = db.get(InvoiceRow, iid)
            if not r or r.organization_id != oid:
                raise ValueError("Invoice not found.")
            if r.status == "Cancelled":
                raise ValueError("Invoice is already cancelled.")
            if r.status == "Paid":
                raise ValueError("Cannot cancel paid invoice.")
            if float(r.amount_paid or 0.0) > 0.01:
                raise ValueError(
                    "Cannot cancel an invoice with payments recorded. "
                    "Reverse payments first, then cancel."
                )
            if r.status not in ("Draft", "Confirmed", "Partially Paid"):
                raise ValueError(f"Cannot cancel invoice in status '{r.status}'.")

            prev_status = r.status
            had_confirm_effects = (
                prev_status in ("Confirmed", "Partially Paid")
                and bool(getattr(r, "affects_business", True))
            )

            if had_confirm_effects:
                from database.db import InventoryMovementRow, InvoicePaymentRow

                lines = db.query(InvoiceLineRow).filter_by(invoice_id=iid).all()
                sales = (
                    db.query(SaleRow)
                    .filter_by(organization_id=oid, invoice_id=iid)
                    .all()
                )
                total_cogs = round(
                    sum(float(s.quantity or 0) * float(s.unit_cost or 0) for s in sales),
                    2,
                )

                # Restore stock for storable products and log return movements
                for line in lines:
                    prod = (
                        db.query(ProductRow)
                        .filter_by(id=line.product_id)
                        .with_for_update()
                        .first()
                    )
                    if not prod or prod.organization_id != oid:
                        continue
                    if getattr(prod, "product_type", "storable") != "storable":
                        continue
                    qty = float(line.quantity or 0)
                    if qty <= 0:
                        continue
                    prod.stock = float(prod.stock or 0) + qty
                    db.add(
                        InventoryMovementRow(
                            organization_id=oid,
                            product_id=prod.id,
                            quantity=qty,
                            type="RETURN",
                            reference=f"INV-CANCEL-{r.invoice_number or iid}",
                        )
                    )

                # Remove linked sales so revenue reports no longer include them
                for sale in sales:
                    db.delete(sale)

                # Clear any payment rows (should be empty given amount_paid check)
                db.query(InvoicePaymentRow).filter_by(invoice_id=iid).delete()
                r.amount_paid = 0.0

            r.status = "Cancelled"
            db.commit()

            audit_action(
                self._auth,
                "invoice.cancel",
                resource_type="invoice",
                resource_id=str(iid),
            )

        inv = self.get_by_id(iid)
        if had_confirm_effects and self._acc:
            ok = False
            try:
                ok = bool(
                    self._acc.post_invoice_cancel_journals(
                        inv, total_cogs, created_by=uid
                    )
                )
            except ValueError:
                ok = False
            if not ok:
                # Operational reverse already committed; keep Cancelled but surface GL failure.
                raise ValueError(
                    "Invoice cancelled and stock/sales reversed, but reversing "
                    "journal entries could not be posted. Post INV-AR-REV / "
                    f"INV-COGS-REV for invoice #{iid} manually."
                )
        return inv

    def delete(self, iid):
        oid = _org_id(self._auth)
        with get_session() as db:
            r = db.get(InvoiceRow, iid)
            if not r or r.organization_id != oid:
                raise ValueError("Invoice not found.")
            if r.status in ("Confirmed", "Paid"):
                raise ValueError("Cannot delete Confirmed/Paid invoices.")
            pdf_path = (getattr(r, "pdf_path", "") or "").strip()
            db.query(InvoiceLineRow).filter_by(invoice_id=iid).delete()
            db.delete(r)
            db.commit()
            audit_action(
                self._auth,
                "invoice.delete",
                resource_type="invoice",
                resource_id=str(iid),
            )
        if pdf_path and os.path.isfile(pdf_path):
            try:
                os.remove(pdf_path)
            except OSError:
                pass

    def get_by_id(self, iid):
        oid = _org_id(self._auth)
        with get_session() as db:
            r = db.get(InvoiceRow, iid)
            if not r or r.organization_id != oid:
                raise ValueError("Invoice not found.")
            lines = db.query(InvoiceLineRow).filter_by(invoice_id=iid).all()
            return _inv(r, lines)

    def get_all(self):
        oid = _org_id(self._auth)
        with get_session() as db:
            rows = (
                db.query(InvoiceRow)
                .filter_by(organization_id=oid)
                .order_by(InvoiceRow.created_at.desc())
                .all()
            )
            result = []
            for row in rows:
                lines = db.query(InvoiceLineRow).filter_by(
                    invoice_id=row.id
                ).all()
                result.append(_inv(row, lines))
            return result

    def count_all(self) -> int:
        oid = _org_id(self._auth)
        with get_session() as db:
            return (
                db.query(func.count(InvoiceRow.id))
                .filter_by(organization_id=oid)
                .scalar()
                or 0
            )

    def get_page(
        self,
        page: int = 1,
        page_size: int = DEFAULT_PAGE_SIZE,
        q: str = "",
        status: str = "",
    ) -> Page:
        oid = _org_id(self._auth)
        page = clamp_page(page)
        page_size = clamp_page_size(page_size)
        offset = (page - 1) * page_size
        needle = (q or "").strip().lower()
        status_f = (status or "").strip().lower()
        with get_session() as db:
            query = (
                db.query(InvoiceRow)
                .filter_by(organization_id=oid)
            )
            if needle:
                query = query.filter(
                    or_(
                        func.lower(InvoiceRow.invoice_number).contains(needle),
                        func.lower(InvoiceRow.customer_name).contains(needle),
                        func.lower(InvoiceRow.customer_email).contains(needle),
                    )
                )
            if status_f and status_f != "all":
                query = query.filter(func.lower(InvoiceRow.status) == status_f)
            query = query.order_by(InvoiceRow.created_at.desc())
            total = query.count()
            rows = query.offset(offset).limit(page_size).all()
            ids = [r.id for r in rows]
            subtotals: dict[int, float] = {}
            if ids:
                for iid, sub in (
                    db.query(
                        InvoiceLineRow.invoice_id,
                        func.coalesce(func.sum(InvoiceLineRow.quantity * InvoiceLineRow.unit_price), 0),
                    )
                    .filter(InvoiceLineRow.invoice_id.in_(ids))
                    .group_by(InvoiceLineRow.invoice_id)
                    .all()
                ):
                    subtotals[int(iid)] = float(sub or 0)
            items = [
                _inv_list_item(r, subtotals.get(r.id, 0.0)) for r in rows
            ]
            return Page(items=items, total=total, page=page, page_size=page_size)

    def _register_invoice_document(self, db, row: InvoiceRow, stored_path: str):
        """Index invoice PDF in Documents (agenda: Invoices) for org-wide retrieval."""
        title = f"Invoice {row.invoice_number}"
        existing = (
            db.query(DocumentRow)
            .filter_by(organization_id=row.organization_id, title=title, file_ext="pdf")
            .first()
        )
        notes = f"Customer: {row.customer_name}  |  Status: {row.status}"
        if existing:
            existing.stored_path = stored_path
            existing.file_name = os.path.basename(stored_path)
            existing.notes = notes
            existing.created_at = datetime.now()
            return
        db.add(
            DocumentRow(
                organization_id=row.organization_id,
                title=title,
                agenda="Invoices",
                file_name=os.path.basename(stored_path),
                file_ext="pdf",
                stored_path=stored_path,
                notes=notes,
                created_by=row.created_by,
            )
        )

    def export_pdf(
        self,
        invoice_id: int,
        *,
        business_name: str = APP_NAME,
        currency_symbol: str = "$",
        accent_color: str | None = None,
        subtitle: str = "",
        footer_text: str = "",
        branding: dict | None = None,
    ):
        """Generate PDF on disk, persist path on invoice, register in Documents."""
        from utils.qr_signing import invoice_verify_url

        oid = _org_id(self._auth)
        with get_session() as db:
            row = db.get(InvoiceRow, invoice_id)
            if not row or row.organization_id != oid:
                raise ValueError("Invoice not found.")
            if not (getattr(row, "public_id", None) or "").strip():
                row.public_id = str(uuid.uuid4())
                db.commit()
                db.refresh(row)
            public_id = str(row.public_id)

        inv = self.get_by_id(invoice_id)
        verify_url = invoice_verify_url(oid, public_id)
        out_dir = os.path.join("invoices", f"org_{oid}")
        os.makedirs(out_dir, exist_ok=True)
        path = generate_pdf(
            inv,
            business_name=business_name,
            currency_symbol=currency_symbol,
            accent_color=accent_color,
            subtitle=subtitle,
            footer_text=footer_text,
            branding=branding,
            output_dir=out_dir,
            verify_url=verify_url,
        )
        key = storage_key("invoices", f"org_{oid}", os.path.basename(path))
        with open(path, "rb") as fh:
            stored = get_storage().put_bytes(
                key, fh.read(), content_type="application/pdf"
            )
        with get_session() as db:
            row = db.get(InvoiceRow, invoice_id)
            if not row or row.organization_id != oid:
                raise ValueError("Invoice not found.")
            row.pdf_path = stored
            row.pdf_generated_at = datetime.now()
            self._register_invoice_document(db, row, stored)
            db.commit()
        audit_action(
            self._auth,
            "invoice.export",
            resource_type="invoice",
            resource_id=str(invoice_id),
        )
        return self.get_by_id(invoice_id)

    def export_pdf_async(
        self,
        invoice_id: int,
        *,
        business_name: str = APP_NAME,
        currency_symbol: str = "$",
        accent_color: str | None = None,
        subtitle: str = "",
        footer_text: str = "",
        branding: dict | None = None,
    ) -> dict:
        """Queue PDF generation when background jobs are enabled."""
        oid = _org_id(self._auth)
        uid = getattr(getattr(self._auth, "current_user", None), "id", None)
        export_kwargs = {
            "business_name": business_name,
            "currency_symbol": currency_symbol,
            "accent_color": accent_color,
            "subtitle": subtitle,
            "footer_text": footer_text,
            "branding": branding,
        }
        if jobs_enabled():
            job_id = JobService().enqueue(
                JobService.JOB_INVOICE_PDF,
                {
                    "organization_id": oid,
                    "user_id": uid,
                    "invoice_id": invoice_id,
                    "export_kwargs": export_kwargs,
                },
                organization_id=oid,
                user_id=uid,
            )
            return {"async": True, "job_id": job_id}
        inv = self.export_pdf(invoice_id, **export_kwargs)
        return {"async": False, "job_id": None, "invoice": inv}

    def get_stored_pdf_path(self, invoice_id: int) -> str | None:
        inv = self.get_by_id(invoice_id)
        path = resolve_stored_path((getattr(inv, "pdf_path", "") or "").strip())
        if path and os.path.isfile(path):
            return path
        return None

@guarded_service(
    "accounts",
    unguarded_methods=frozenset({
        # Called from Sales / Invoice posting (roles without accounts module)
        "post_sale_journal",
        "post_invoice_confirm_journal",
        "post_invoice_paid_journal",
        "set_finance_service",
    }),
)
class AccountsService:
    DOC_EXTENSIONS = {"pdf", "xls", "xlsx", "doc", "docx", "png", "jpg", "jpeg"}
    DOC_STORAGE_DIR = "account_documents"

    def __init__(self, auth: AuthService):
        self._auth = auth
        self._finance = None

    def set_finance_service(self, finance_service):
        """
        Bind a finance service as the canonical P&L provider.
        When set, Accounts P&L mirrors Finance summary values.
        """
        self._finance = finance_service

    def get_accounts(self, atype=None):
        oid = _org_id(self._auth)
        with get_session() as db:
            q = db.query(AccountRow).filter_by(
                organization_id=oid, is_active=True
            )
            if atype:
                q = q.filter_by(type=atype)
            return [_acc(r) for r in q.order_by(AccountRow.code).all()]

    def add_account(self, code, name, atype, currency="USD", notes=""):
        oid = _org_id(self._auth)
        with get_session() as db:
            if (
                db.query(AccountRow)
                .filter_by(organization_id=oid, code=code)
                .first()
            ):
                raise ValueError(f"Code '{code}' already exists.")
            row = AccountRow(
                organization_id=oid,
                code=code,
                name=name,
                type=atype,
                currency=currency,
                notes=notes,
            )
            db.add(row)
            db.commit()
            db.refresh(row)
            return _acc(row)

    def get_account_balance(self, account_id):
        oid = _org_id(self._auth)
        with get_session() as db:
            acc = db.get(AccountRow, account_id)
            if not acc or acc.organization_id != oid:
                return 0.0
            res = (
                db.query(
                    func.sum(JournalLineRow.debit),
                    func.sum(JournalLineRow.credit),
                )
                .filter(JournalLineRow.account_id == account_id)
                .first()
            )
            debit_sum = res[0] or 0.0
            credit_sum = res[1] or 0.0
            return round(debit_sum - credit_sum, 2)

    def create_journal_entry(self, reference, date, description,
                              lines_data, created_by=None):
        oid = _org_id(self._auth)
        total_d = sum(l["debit"] for l in lines_data)
        total_c = sum(l["credit"] for l in lines_data)
        if abs(total_d - total_c) > 0.01:
            raise ValueError(
                f"Entry not balanced. Debit: {total_d}, Credit: {total_c}"
            )
        with get_session() as db:
            if (
                db.query(JournalEntryRow)
                .filter_by(organization_id=oid, reference=reference)
                .first()
            ):
                raise ValueError(f"Reference '{reference}' already exists.")
            for ld in lines_data:
                a = db.get(AccountRow, ld["account_id"])
                if not a or a.organization_id != oid:
                    raise ValueError("Invalid account in entry.")
            entry = JournalEntryRow(
                organization_id=oid,
                reference=reference,
                date=date,
                description=description,
                status="posted",
                created_by=created_by,
            )
            db.add(entry)
            db.flush()
            for ld in lines_data:
                db.add(
                    JournalLineRow(
                        entry_id=entry.id,
                        account_id=ld["account_id"],
                        label=ld.get("label", ""),
                        debit=ld.get("debit", 0),
                        credit=ld.get("credit", 0),
                    )
                )
            db.commit()
            lines = db.query(JournalLineRow).filter_by(entry_id=entry.id).all()
            return _je(entry, lines)

    def post_sale_journal(self, sale: Sale, created_by=None) -> bool:
        """
        Book a cash sale using seeded chart codes:
        1000 Cash, 1200 Inventory, 4000 Sales, 5000 COGS.
        When cost is zero (e.g. service products), skip inventory/COGS lines.
        """
        if not sale or not sale.id:
            return False
        oid = _org_id(self._auth)
        rev = round(float(sale.total_revenue), 2)
        cost = round(float(sale.total_cost), 2)
        if rev <= 0:
            return False
        needed = ("1000", "4000") + (("1200", "5000") if cost > 0 else ())
        code_map: dict[str, int] = {}
        with get_session() as db:
            for code in needed:
                row = (
                    db.query(AccountRow)
                    .filter_by(organization_id=oid, code=code, is_active=True)
                    .first()
                )
                if not row:
                    return False
                code_map[code] = row.id
        sc = sale.created_at
        if isinstance(sc, datetime):
            jd = sc.date()
        elif isinstance(sc, date):
            jd = sc
        else:
            jd = date.today()
        ref = f"SALE-{sale.id}"
        desc = (
            f"POS sale: {sale.product_name} × {sale.quantity} (sale #{sale.id})"
        )
        lines_data = [
            {
                "account_id": code_map["1000"],
                "label": "Cash received",
                "debit": rev,
                "credit": 0.0,
            },
            {
                "account_id": code_map["4000"],
                "label": sale.product_name,
                "debit": 0.0,
                "credit": rev,
            },
        ]
        if cost > 0:
            lines_data.extend(
                [
                    {
                        "account_id": code_map["5000"],
                        "label": "COGS",
                        "debit": cost,
                        "credit": 0.0,
                    },
                    {
                        "account_id": code_map["1200"],
                        "label": "Inventory out",
                        "debit": 0.0,
                        "credit": cost,
                    },
                ]
            )
        try:
            self.create_journal_entry(
                ref, jd, desc, lines_data, created_by=created_by
            )
        except ValueError:
            return False
        return True

    def _account_ids_by_code(self, codes: tuple[str, ...]) -> dict[str, int] | None:
        oid = _org_id(self._auth)
        code_map: dict[str, int] = {}
        with get_session() as db:
            for code in codes:
                row = (
                    db.query(AccountRow)
                    .filter_by(organization_id=oid, code=code, is_active=True)
                    .first()
                )
                if not row:
                    return None
                code_map[code] = row.id
        return code_map

    def post_invoice_confirm_journal(self, inv, created_by=None) -> bool:
        """On confirm: Dr AR 1100, Cr Sales 4000, Cr Tax Payable 2100 (VAT)."""
        if not inv or not getattr(inv, "id", None):
            return False
        code_map = self._account_ids_by_code(("1100", "4000", "2100"))
        if not code_map:
            return False
        total = round(float(getattr(inv, "total", 0) or 0), 2)
        vat = round(float(getattr(inv, "vat_amount", 0) or 0), 2)
        revenue = round(total - vat, 2)
        if total <= 0:
            return False
        due = getattr(inv, "issue_date", None) or getattr(inv, "created_at", None)
        if isinstance(due, datetime):
            jd = due.date()
        elif isinstance(due, date):
            jd = due
        else:
            jd = date.today()
        ref = f"INV-AR-{inv.id}"
        desc = f"Invoice confirmed {getattr(inv, 'invoice_number', inv.id)}"
        lines_data = [
            {
                "account_id": code_map["1100"],
                "label": "Accounts receivable",
                "debit": total,
                "credit": 0.0,
            },
            {
                "account_id": code_map["4000"],
                "label": "Sales revenue",
                "debit": 0.0,
                "credit": revenue if vat > 0 else total,
            },
        ]
        if vat > 0:
            lines_data.append(
                {
                    "account_id": code_map["2100"],
                    "label": "VAT payable",
                    "debit": 0.0,
                    "credit": vat,
                }
            )
        try:
            self.create_journal_entry(ref, jd, desc, lines_data, created_by=created_by)
        except ValueError:
            return False
        return True

    def post_invoice_paid_journal(self, inv, created_by=None) -> bool:
        """On paid: Dr Cash 1000, Cr Accounts Receivable 1100."""
        if not inv or not getattr(inv, "id", None):
            return False
        code_map = self._account_ids_by_code(("1000", "1100"))
        if not code_map:
            return False
        total = round(float(getattr(inv, "total", 0) or 0), 2)
        if total <= 0:
            return False
        ref = f"INV-CASH-{inv.id}"
        desc = f"Invoice paid {getattr(inv, 'invoice_number', inv.id)}"
        lines_data = [
            {
                "account_id": code_map["1000"],
                "label": "Cash received",
                "debit": total,
                "credit": 0.0,
            },
            {
                "account_id": code_map["1100"],
                "label": "Clear AR",
                "debit": 0.0,
                "credit": total,
            },
        ]
        try:
            self.create_journal_entry(ref, date.today(), desc, lines_data, created_by=created_by)
        except ValueError:
            return False
        return True

    def post_invoice_cogs_journal(self, inv, total_cogs, created_by=None) -> bool:
        """On confirm: Dr COGS 5000, Cr Inventory Asset 1200."""
        if not inv or not getattr(inv, "id", None) or total_cogs <= 0:
            return False
        code_map = self._account_ids_by_code(("5000", "1200"))
        if not code_map:
            return False
        due = getattr(inv, "issue_date", None) or getattr(inv, "created_at", None)
        if isinstance(due, datetime):
            jd = due.date()
        elif isinstance(due, date):
            jd = due
        else:
            jd = date.today()
        ref = f"INV-COGS-{inv.id}"
        desc = f"COGS for invoice {getattr(inv, 'invoice_number', inv.id)}"
        lines_data = [
            {
                "account_id": code_map["5000"],
                "label": "Cost of goods sold",
                "debit": round(float(total_cogs), 2),
                "credit": 0.0,
            },
            {
                "account_id": code_map["1200"],
                "label": "Inventory asset",
                "debit": 0.0,
                "credit": round(float(total_cogs), 2),
            },
        ]
        try:
            self.create_journal_entry(ref, jd, desc, lines_data, created_by=created_by)
        except ValueError:
            return False
        return True

    def post_invoice_cancel_journals(self, inv, total_cogs=0.0, created_by=None) -> bool:
        """Reverse AR/revenue/VAT and COGS journals posted on confirm."""
        if not inv or not getattr(inv, "id", None):
            return False
        oid = _org_id(self._auth)
        jd = date.today()
        inv_num = getattr(inv, "invoice_number", inv.id)

        ar_ref = f"INV-AR-{inv.id}"
        ar_rev_ref = f"INV-AR-REV-{inv.id}"
        with get_session() as db:
            ar_entry = (
                db.query(JournalEntryRow)
                .filter_by(organization_id=oid, reference=ar_ref)
                .first()
            )
            already_ar_rev = (
                db.query(JournalEntryRow)
                .filter_by(organization_id=oid, reference=ar_rev_ref)
                .first()
            )
            ar_lines = []
            if ar_entry and not already_ar_rev:
                ar_lines = (
                    db.query(JournalLineRow).filter_by(entry_id=ar_entry.id).all()
                )

        if ar_lines:
            lines_data = [
                {
                    "account_id": ln.account_id,
                    "label": f"Reversal: {ln.label or ''}".strip(),
                    "debit": float(ln.credit or 0),
                    "credit": float(ln.debit or 0),
                }
                for ln in ar_lines
            ]
            try:
                self.create_journal_entry(
                    ar_rev_ref,
                    jd,
                    f"Cancel invoice AR {inv_num}",
                    lines_data,
                    created_by=created_by,
                )
            except ValueError:
                return False

        cogs = round(float(total_cogs or 0), 2)
        if cogs > 0:
            cogs_ref_orig = f"INV-COGS-{inv.id}"
            cogs_rev = f"INV-COGS-REV-{inv.id}"
            with get_session() as db:
                already = (
                    db.query(JournalEntryRow)
                    .filter_by(organization_id=oid, reference=cogs_rev)
                    .first()
                )
                had_orig = (
                    db.query(JournalEntryRow)
                    .filter_by(organization_id=oid, reference=cogs_ref_orig)
                    .first()
                )
            if not already and had_orig:
                code_map = self._account_ids_by_code(("5000", "1200"))
                if not code_map:
                    return False
                lines_data = [
                    {
                        "account_id": code_map["1200"],
                        "label": "Inventory restored",
                        "debit": cogs,
                        "credit": 0.0,
                    },
                    {
                        "account_id": code_map["5000"],
                        "label": "COGS reversal",
                        "debit": 0.0,
                        "credit": cogs,
                    },
                ]
                try:
                    self.create_journal_entry(
                        cogs_rev,
                        jd,
                        f"Cancel invoice COGS {inv_num}",
                        lines_data,
                        created_by=created_by,
                    )
                except ValueError:
                    return False
        return True

    def post_payment_journal(self, inv, amount, payment_method="cash", reference="", created_by=None) -> bool:
        """On payment: Dr Cash 1000, Cr Accounts Receivable 1100."""
        if not inv or not getattr(inv, "id", None) or amount <= 0:
            return False
        code_map = self._account_ids_by_code(("1000", "1100"))
        if not code_map:
            return False
        ref = f"PAY-{inv.id}-{int(datetime.now().timestamp())}"
        if reference:
            ref = f"{ref}-{reference}"
        desc = f"Payment of {amount} received for invoice {getattr(inv, 'invoice_number', inv.id)} via {payment_method}"
        lines_data = [
            {
                "account_id": code_map["1000"],
                "label": f"Cash received ({payment_method})",
                "debit": round(float(amount), 2),
                "credit": 0.0,
            },
            {
                "account_id": code_map["1100"],
                "label": "Clear AR",
                "debit": 0.0,
                "credit": round(float(amount), 2),
            },
        ]
        try:
            self.create_journal_entry(ref, date.today(), desc, lines_data, created_by=created_by)
        except ValueError:
            return False
        return True

    def get_journal_entries(self, page: int | None = None, page_size: int | None = None):
        oid = _org_id(self._auth)
        with get_session() as db:
            q = (
                db.query(JournalEntryRow)
                .filter_by(organization_id=oid)
                .order_by(JournalEntryRow.date.desc())
            )
            if page is None and page_size is None:
                rows = q.all()
                result = []
                for row in rows:
                    lines = db.query(JournalLineRow).filter_by(entry_id=row.id).all()
                    result.append(_je(row, lines))
                return result
                
            p = clamp_page(page)
            ps = clamp_page_size(page_size)
            offset = (p - 1) * ps
            total = q.count()
            rows = q.offset(offset).limit(ps).all()
            result = []
            for row in rows:
                lines = db.query(JournalLineRow).filter_by(entry_id=row.id).all()
                result.append(_je(row, lines))
            return Page(items=result, total=total, page=p, page_size=ps)

    def get_trial_balance(self) -> list[dict]:
        oid = _org_id(self._auth)
        with get_session() as db:
            accounts = db.query(AccountRow).filter_by(organization_id=oid, is_active=True).all()
            from sqlalchemy import func
            sums = (
                db.query(
                    JournalLineRow.account_id,
                    func.sum(JournalLineRow.debit).label("debit"),
                    func.sum(JournalLineRow.credit).label("credit")
                )
                .join(JournalEntryRow, JournalEntryRow.id == JournalLineRow.entry_id)
                .filter(JournalEntryRow.organization_id == oid)
                .group_by(JournalLineRow.account_id)
                .all()
            )
            sums_map = {s.account_id: (s.debit or 0.0, s.credit or 0.0) for s in sums}
            records = []
            for acc in accounts:
                deb, cred = sums_map.get(acc.id, (0.0, 0.0))
                net_deb = 0.0
                net_cred = 0.0
                if acc.type in ("asset", "expense"):
                    diff = deb - cred
                    if diff >= 0:
                        net_deb = diff
                    else:
                        net_cred = -diff
                else:
                    diff = cred - deb
                    if diff >= 0:
                        net_cred = diff
                    else:
                        net_deb = -diff
                records.append({
                    "account_id": acc.id,
                    "code": acc.code,
                    "name": acc.name,
                    "type": acc.type,
                    "debit": round(net_deb, 2),
                    "credit": round(net_cred, 2)
                })
            return records

    def get_ar_aging(self) -> dict:
        oid = _org_id(self._auth)
        with get_session() as db:
            invoices = (
                db.query(InvoiceRow)
                .filter_by(organization_id=oid)
                .filter(InvoiceRow.status.in_(("Confirmed", "Partially Paid")))
                .filter(InvoiceRow.affects_business.is_(True))
                .all()
            )
            categories = {"current": 0.0, "31_60": 0.0, "61_90": 0.0, "over_90": 0.0}
            total_sum = 0.0
            details = []
            for inv in invoices:
                lines = db.query(InvoiceLineRow).filter_by(invoice_id=inv.id).all()
                subtotal = sum(float(l.quantity or 0) * float(l.unit_price or 0) for l in lines)
                discount = round(subtotal * (float(inv.discount_percent or 0) / 100.0), 2)
                net = subtotal - discount
                vat = round(net * (float(inv.vat_percent or 0) / 100.0), 2)
                total = round(net + vat, 2)
                outstanding = round(total - float(inv.amount_paid or 0), 2)
                if outstanding <= 0:
                    continue
                
                due_date = inv.due_date or inv.created_at.date()
                if isinstance(due_date, datetime):
                    due_date = due_date.date()
                days = (date.today() - due_date).days
                
                cat = "current"
                if days <= 30:
                    cat = "current"
                elif 31 <= days <= 60:
                    cat = "31_60"
                elif 61 <= days <= 90:
                    cat = "61_90"
                else:
                    cat = "over_90"
                
                categories[cat] += outstanding
                total_sum += outstanding
                details.append({
                    "invoice_id": inv.id,
                    "invoice_number": inv.invoice_number,
                    "customer_name": inv.customer_name,
                    "outstanding_amount": outstanding,
                    "days_past_due": days,
                    "category": cat
                })
            
            categories = {k: round(v, 2) for k, v in categories.items()}
            return {
                "categories": categories,
                "total": round(total_sum, 2),
                "details": details
            }

    def get_ap_aging(self) -> dict:
        oid = _org_id(self._auth)
        with get_session() as db:
            bills = (
                db.query(BillRow)
                .filter_by(organization_id=oid)
                .filter(BillRow.status.in_(("unpaid", "partially_paid")))
                .all()
            )
            categories = {"current": 0.0, "31_60": 0.0, "61_90": 0.0, "over_90": 0.0}
            total_sum = 0.0
            details = []
            for bill in bills:
                outstanding = round(float(bill.amount or 0), 2)
                if outstanding <= 0:
                    continue
                due_date = bill.due_date or bill.created_at.date()
                if isinstance(due_date, datetime):
                    due_date = due_date.date()
                days = (date.today() - due_date).days
                
                cat = "current"
                if days <= 30:
                    cat = "current"
                elif 31 <= days <= 60:
                    cat = "31_60"
                elif 61 <= days <= 90:
                    cat = "61_90"
                else:
                    cat = "over_90"
                
                categories[cat] += outstanding
                total_sum += outstanding
                details.append({
                    "bill_id": bill.id,
                    "bill_number": bill.bill_number,
                    "vendor_name": bill.vendor_name,
                    "outstanding_amount": outstanding,
                    "days_past_due": days,
                    "category": cat
                })
            
            categories = {k: round(v, 2) for k, v in categories.items()}
            return {
                "categories": categories,
                "total": round(total_sum, 2),
                "details": details
            }

    def get_cash_flow_statement(self) -> dict:
        oid = _org_id(self._auth)
        with get_session() as db:
            cash_accounts = (
                db.query(AccountRow)
                .filter_by(organization_id=oid, is_active=True)
                .filter(
                    (AccountRow.code.startswith("10")) |
                    (AccountRow.name.contains("Cash")) |
                    (AccountRow.name.contains("Bank"))
                )
                .all()
            )
            cash_account_ids = {a.id for a in cash_accounts}
            if not cash_account_ids:
                return {
                    "operating": 0.0,
                    "investing": 0.0,
                    "financing": 0.0,
                    "net_change": 0.0,
                    "ending_balance": 0.0
                }
            
            entry_ids = (
                db.query(JournalLineRow.entry_id)
                .join(JournalEntryRow, JournalEntryRow.id == JournalLineRow.entry_id)
                .filter(JournalEntryRow.organization_id == oid)
                .filter(JournalLineRow.account_id.in_(cash_account_ids))
                .distinct()
                .all()
            )
            entry_ids = [e.entry_id for e in entry_ids]
            
            operating = 0.0
            investing = 0.0
            financing = 0.0
            
            for eid in entry_ids:
                lines = db.query(JournalLineRow).filter_by(entry_id=eid).all()
                cash_change = 0.0
                other_accounts = []
                for l in lines:
                    if l.account_id in cash_account_ids:
                        cash_change += (l.debit or 0.0) - (l.credit or 0.0)
                    else:
                        other_accounts.append(l.account_id)
                
                if cash_change == 0.0:
                    continue
                
                category = "operating"
                if other_accounts:
                    others = db.query(AccountRow).filter(AccountRow.id.in_(other_accounts)).all()
                    for o in others:
                        if o.code.startswith("12") or o.type == "asset" and o.code != "1100":
                            category = "investing"
                            break
                        elif o.code.startswith("3") or o.code.startswith("2") and o.code != "2100":
                            category = "financing"
                            break
                
                if category == "operating":
                    operating += cash_change
                elif category == "investing":
                    investing += cash_change
                elif category == "financing":
                    financing += cash_change
            
            ending_balance = 0.0
            from sqlalchemy import func
            sums = (
                db.query(
                    func.sum(JournalLineRow.debit).label("debit"),
                    func.sum(JournalLineRow.credit).label("credit")
                )
                .join(JournalEntryRow, JournalEntryRow.id == JournalLineRow.entry_id)
                .filter(JournalEntryRow.organization_id == oid)
                .filter(JournalLineRow.account_id.in_(cash_account_ids))
                .first()
            )
            if sums:
                ending_balance = (sums.debit or 0.0) - (sums.credit or 0.0)
            
            return {
                "operating": round(operating, 2),
                "investing": round(investing, 2),
                "financing": round(financing, 2),
                "net_change": round(operating + investing + financing, 2),
                "ending_balance": round(ending_balance, 2)
            }

    def add_bill(self, bill_number, vendor_name, amount,
                 due_date=None, notes="", created_by=None):
        oid = _org_id(self._auth)
        with get_session() as db:
            row = BillRow(
                organization_id=oid,
                bill_number=bill_number,
                vendor_name=vendor_name,
                amount=amount,
                due_date=due_date,
                notes=notes,
                created_by=created_by,
            )
            db.add(row)
            db.commit()
            db.refresh(row)
            return _bill(row)

    def get_bills(self, status=None, page: int | None = None, page_size: int | None = None):
        oid = _org_id(self._auth)
        with get_session() as db:
            q = db.query(BillRow).filter_by(organization_id=oid)
            if status:
                q = q.filter_by(status=status)
            q = q.order_by(BillRow.created_at.desc())
            
            if page is None and page_size is None:
                return [_bill(r) for r in q.all()]
            
            p = clamp_page(page)
            ps = clamp_page_size(page_size)
            offset = (p - 1) * ps
            total = q.count()
            rows = q.offset(offset).limit(ps).all()
            return Page(items=[_bill(r) for r in rows], total=total, page=p, page_size=ps)

    def pay_bill(self, bill_id):
        oid = _org_id(self._auth)
        with get_session() as db:
            r = db.get(BillRow, bill_id)
            if not r or r.organization_id != oid:
                raise ValueError("Bill not found.")
            r.status = "paid"
            db.commit()

    def add_bank_account(self, name, bank_name, account_no,
                          currency="USD", balance=0.0):
        oid = _org_id(self._auth)
        with get_session() as db:
            row = BankAccountRow(
                organization_id=oid,
                name=name,
                bank_name=bank_name,
                account_no=account_no,
                currency=currency,
                balance=balance,
            )
            db.add(row)
            db.commit()
            db.refresh(row)
            return _bank(row)

    def get_bank_accounts(self):
        oid = _org_id(self._auth)
        with get_session() as db:
            return [
                _bank(r)
                for r in db.query(BankAccountRow)
                .filter_by(organization_id=oid, is_active=True)
                .all()
            ]

    def add_bank_transaction(self, bank_account_id, date, description,
                              amount, tx_type):
        oid = _org_id(self._auth)
        with get_session() as db:
            ba = db.get(BankAccountRow, bank_account_id)
            if not ba or ba.organization_id != oid:
                raise ValueError("Bank account not found.")
            if tx_type not in ("credit", "debit"):
                raise ValueError("Transaction type must be credit or debit.")
            row = BankTransactionRow(
                organization_id=oid,
                bank_account_id=bank_account_id,
                date=date,
                description=description,
                amount=amount,
                type=tx_type,
            )
            db.add(row)
            if tx_type == "credit":
                ba.balance += amount
            else:
                ba.balance -= amount
            db.commit()
            db.refresh(row)
            return _btx(row)

    def get_transactions(self, bank_account_id, page: int | None = None, page_size: int | None = None):
        oid = _org_id(self._auth)
        with get_session() as db:
            ba = db.get(BankAccountRow, bank_account_id)
            if not ba or ba.organization_id != oid:
                return []
            q = (
                db.query(BankTransactionRow)
                .filter_by(bank_account_id=bank_account_id)
                .order_by(BankTransactionRow.date.desc())
            )
            
            if page is None and page_size is None:
                return [_btx(r) for r in q.all()]
            
            p = clamp_page(page)
            ps = clamp_page_size(page_size)
            offset = (p - 1) * ps
            total = q.count()
            rows = q.offset(offset).limit(ps).all()
            return Page(items=[_btx(r) for r in rows], total=total, page=p, page_size=ps)

    def reconcile(self, tx_id):
        oid = _org_id(self._auth)
        with get_session() as db:
            r = db.get(BankTransactionRow, tx_id)
            if r and r.organization_id == oid:
                r.is_reconciled = True
                db.commit()

    def add_budget(self, name, amount, period, start_date,
                    end_date, category="", created_by=None):
        oid = _org_id(self._auth)
        with get_session() as db:
            row = BudgetRow(
                organization_id=oid,
                name=name,
                amount=amount,
                period=period,
                start_date=start_date,
                end_date=end_date,
                category=category,
                created_by=created_by,
            )
            db.add(row)
            db.commit()
            db.refresh(row)
            return _budget(row)

    def get_budgets(self):
        oid = _org_id(self._auth)
        with get_session() as db:
            return [
                _budget(r)
                for r in db.query(BudgetRow)
                .filter_by(organization_id=oid)
                .order_by(BudgetRow.start_date.desc())
                .all()
            ]

    def delete_budget(self, bid):
        oid = _org_id(self._auth)
        with get_session() as db:
            r = db.get(BudgetRow, bid)
            if r and r.organization_id == oid:
                db.delete(r)
                db.commit()

    def add_asset(self, name, asset_type, purchase_date,
                   purchase_price, salvage_value=0,
                   useful_life_years=5, method="straight_line"):
        oid = _org_id(self._auth)
        with get_session() as db:
            row = AssetRow(
                organization_id=oid,
                name=name,
                asset_type=asset_type,
                purchase_date=purchase_date,
                purchase_price=purchase_price,
                salvage_value=salvage_value,
                useful_life_years=useful_life_years,
                depreciation_method=method,
            )
            db.add(row)
            db.commit()
            db.refresh(row)
            return _asset(row)

    def get_assets(self):
        oid = _org_id(self._auth)
        with get_session() as db:
            return [
                _asset(r)
                for r in db.query(AssetRow)
                .filter_by(organization_id=oid)
                .order_by(AssetRow.name)
                .all()
            ]

    def save_document(self, source_path, title, agenda,
                      notes="", created_by=None):
        oid = _org_id(self._auth)
        if not source_path or not os.path.exists(source_path):
            raise ValueError("Select a valid file.")
        title = (title or "").strip()
        if not title:
            raise ValueError("Document title required.")
        agenda = agenda if agenda in DOCUMENT_AGENDAS else "Other"

        file_name = os.path.basename(source_path)
        _, ext = os.path.splitext(file_name)
        file_ext = ext.lower().lstrip(".")
        if file_ext not in self.DOC_EXTENSIONS:
            raise ValueError(
                "Unsupported file type. Use PDF, Excel, Word, PNG, JPG, or JPEG."
            )
        check_path_size(source_path, DOCUMENT_MAX_BYTES, "Document")
        ready = _pipeline_ingest(
            self._auth, source_path=source_path, category="document"
        )
        file_name = ready.get("file_name") or file_name
        _, ext = os.path.splitext(file_name)
        file_ext = ext.lower().lstrip(".")

        with get_session() as db:
            creator_id = (
                created_by if (created_by and db.get(UserRow, created_by)) else None
            )
            row = DocumentRow(
                organization_id=oid,
                title=title,
                agenda=agenda,
                file_name=file_name,
                file_ext=file_ext,
                stored_path=ready["stored_uri"],
                file_size_bytes=ready.get("size_bytes") or 0,
                thumbnail_path=ready.get("thumbnail_uri") or "",
                scan_status=ready.get("scan_status") or "pending",
                notes=(notes or "").strip(),
                created_by=creator_id,
            )
            db.add(row)
            db.commit()
            db.refresh(row)
            return _doc(row)

    def save_document_from_bytes(
        self,
        file_bytes: bytes,
        file_name: str,
        title,
        agenda,
        notes="",
        created_by=None,
    ):
        """Same as save_document but for web/mobile picks where path is unavailable."""
        oid = _org_id(self._auth)
        if not file_bytes or not (file_name or "").strip():
            raise ValueError("Select a valid file.")
        title = (title or "").strip()
        if not title:
            raise ValueError("Document title required.")
        agenda = agenda if agenda in DOCUMENT_AGENDAS else "Other"
        file_name = os.path.basename((file_name or "").strip())
        _, ext = os.path.splitext(file_name)
        file_ext = ext.lower().lstrip(".")
        if file_ext not in self.DOC_EXTENSIONS:
            raise ValueError(
                "Unsupported file type. Use PDF, Excel, Word, PNG, JPG, or JPEG."
            )
        check_size(file_bytes, DOCUMENT_MAX_BYTES, "Document")
        ready = _pipeline_ingest(
            self._auth,
            file_bytes=file_bytes,
            file_name=file_name,
            category="document",
        )
        file_name = ready.get("file_name") or file_name
        _, ext = os.path.splitext(file_name)
        file_ext = ext.lower().lstrip(".")
        with get_session() as db:
            creator_id = (
                created_by if (created_by and db.get(UserRow, created_by)) else None
            )
            row = DocumentRow(
                organization_id=oid,
                title=title,
                agenda=agenda,
                file_name=file_name,
                file_ext=file_ext,
                stored_path=ready["stored_uri"],
                file_size_bytes=ready.get("size_bytes") or 0,
                thumbnail_path=ready.get("thumbnail_uri") or "",
                scan_status=ready.get("scan_status") or "pending",
                notes=(notes or "").strip(),
                created_by=creator_id,
            )
            db.add(row)
            db.commit()
            db.refresh(row)
            return _doc(row)

    def save_document_from_session(
        self,
        session_id: int,
        *,
        token: str,
        title,
        agenda,
        notes="",
        created_by=None,
    ):
        title = (title or "").strip()
        if not title:
            raise ValueError("Document title required.")
        agenda = agenda if agenda in DOCUMENT_AGENDAS else "Other"
        ready = _pipeline_finalize_session(session_id, token=token)
        file_name = ready.get("file_name") or "document"
        _, ext = os.path.splitext(file_name)
        file_ext = ext.lower().lstrip(".")
        oid = _org_id(self._auth)
        with get_session() as db:
            creator_id = (
                created_by if (created_by and db.get(UserRow, created_by)) else None
            )
            row = DocumentRow(
                organization_id=oid,
                title=title,
                agenda=agenda,
                file_name=file_name,
                file_ext=file_ext,
                stored_path=ready["stored_uri"],
                file_size_bytes=ready.get("size_bytes") or 0,
                thumbnail_path=ready.get("thumbnail_uri") or "",
                scan_status=ready.get("scan_status") or "pending",
                notes=(notes or "").strip(),
                created_by=creator_id,
            )
            db.add(row)
            db.commit()
            db.refresh(row)
            return _doc(row)

    def get_documents(self, agenda=None):
        oid = _org_id(self._auth)
        with get_session() as db:
            q = db.query(DocumentRow).filter_by(organization_id=oid)
            if agenda and agenda != "All":
                q = q.filter_by(agenda=agenda)
            return [
                _doc(r)
                for r in q.order_by(DocumentRow.created_at.desc()).all()
            ]

    def export_document(self, doc_id, destination_path):
        oid = _org_id(self._auth)
        with get_session() as db:
            row = db.get(DocumentRow, doc_id)
            if not row or row.organization_id != oid:
                raise ValueError("Document not found.")
            source_path = row.stored_path
            file_name = row.file_name

        if not source_path or not os.path.exists(source_path):
            raise ValueError("Stored document file is missing.")
        if not destination_path:
            raise ValueError("Choose where to save the document.")

        dest_path = destination_path
        if os.path.isdir(dest_path):
            dest_path = os.path.join(dest_path, file_name)
        shutil.copy2(source_path, dest_path)
        return dest_path

    def delete_document(self, doc_id):
        oid = _org_id(self._auth)
        with get_session() as db:
            row = db.get(DocumentRow, doc_id)
            if not row or row.organization_id != oid:
                raise ValueError("Document not found.")
            stored_path = row.stored_path
            db.delete(row)
            db.commit()
        if stored_path and os.path.exists(stored_path):
            os.remove(stored_path)

    def profit_and_loss(self):
        if self._finance is not None:
            try:
                s = self._finance.summary()
                revenue = float(s.get("revenue", 0) or 0)
                expenses = float(s.get("expenses", 0) or 0)
                net = float(s.get("net", 0) or 0)
                return {
                    "revenue": round(revenue, 2),
                    "expenses": round(expenses, 2),
                    "net": round(net, 2),
                    "source": "finance",
                }
            except Exception:
                # Fail closed to GL-based computation if finance summary errors.
                pass
        oid = _org_id(self._auth)
        with get_session() as db:
            results = (
                db.query(
                    AccountRow.type,
                    func.sum(JournalLineRow.debit),
                    func.sum(JournalLineRow.credit),
                )
                .join(JournalLineRow, JournalLineRow.account_id == AccountRow.id)
                .filter(AccountRow.organization_id == oid)
                .group_by(AccountRow.type)
                .all()
            )
            balances = {t: 0.0 for t in ("revenue", "expense", "asset", "liability", "equity")}
            for r_type, db_deb, db_cred in results:
                balances[r_type] = (db_deb or 0.0) - (db_cred or 0.0)
                
        revenue = -balances["revenue"]
        expenses = balances["expense"]
        return {
            "revenue": round(revenue, 2),
            "expenses": round(expenses, 2),
            "net": round(revenue - expenses, 2),
            "source": "gl_fallback",
        }

    def balance_sheet(self):
        oid = _org_id(self._auth)
        with get_session() as db:
            results = (
                db.query(
                    AccountRow.type,
                    func.sum(JournalLineRow.debit),
                    func.sum(JournalLineRow.credit),
                )
                .join(JournalLineRow, JournalLineRow.account_id == AccountRow.id)
                .filter(AccountRow.organization_id == oid)
                .group_by(AccountRow.type)
                .all()
            )
            balances = {t: 0.0 for t in ("revenue", "expense", "asset", "liability", "equity")}
            for r_type, db_deb, db_cred in results:
                balances[r_type] = (db_deb or 0.0) - (db_cred or 0.0)
                
        assets = balances["asset"]
        liabilities = balances["liability"]
        equity = balances["equity"]
        return {
            "assets": round(assets, 2),
            "liabilities": round(liabilities, 2),
            "equity": round(equity, 2),
        }


# ── HR ────────────────────────────────────────────────────────────────────────

@guarded_service(
    "hr",
    unguarded_methods=frozenset({
        # Claims / leave used from Claims, Accounts, Manager (Flet cross-module)
        "get_employee_by_user",
        "add_employee",
        "get_employees",
        "get_departments",
        "get_claims",
        "submit_claim",
        "approve_claim",
        "reject_claim",
        "get_leave_requests",
        "approve_leave",
        "reject_leave",
    }),
)
class HRService:
    def __init__(self, auth: AuthService):
        self._auth = auth

    def add_department(self, name):
        oid = _org_id(self._auth)
        with get_session() as db:
            if (
                db.query(DepartmentRow)
                .filter_by(organization_id=oid, name=name)
                .first()
            ):
                raise ValueError(f"Department '{name}' exists.")
            row = DepartmentRow(organization_id=oid, name=name)
            db.add(row)
            db.commit()
            db.refresh(row)
            return _dept(row)

    def get_departments(self):
        oid = _org_id(self._auth)
        with get_session() as db:
            return [
                _dept(r)
                for r in db.query(DepartmentRow)
                .filter_by(organization_id=oid)
                .order_by(DepartmentRow.name)
                .all()
            ]

    def delete_department(self, did):
        oid = _org_id(self._auth)
        with get_session() as db:
            r = db.get(DepartmentRow, did)
            if r and r.organization_id == oid:
                db.delete(r)
                db.commit()

    def add_employee(self, first_name, last_name, email, phone="",
                     department_id=None, job_title="", hire_date=None,
                     salary=0.0, user_id=None):
        oid = _org_id(self._auth)
        email = (email or "").strip().lower()
        if email:
            email = _validate_email(email)
        with get_session() as db:
            linked_user = None
            if user_id is not None:
                linked_user = db.get(UserRow, user_id)
            if linked_user is None and email:
                linked_user = db.query(UserRow).filter_by(email=email).first()
            if linked_user:
                existing = (
                    db.query(EmployeeRow)
                    .filter_by(organization_id=oid, user_id=linked_user.id)
                    .first()
                )
                if existing:
                    raise ValueError(
                        "That staff account is already linked to another employee."
                    )
            row = EmployeeRow(
                organization_id=oid,
                first_name=first_name,
                last_name=last_name,
                email=email,
                phone=phone,
                department_id=department_id,
                job_title=job_title,
                hire_date=hire_date,
                salary=salary,
                user_id=linked_user.id if linked_user else None,
            )
            db.add(row)
            db.commit()
            db.refresh(row)
            return _emp(row)

    def get_employees(self, status="active"):
        oid = _org_id(self._auth)
        with get_session() as db:
            q = db.query(EmployeeRow).filter_by(organization_id=oid)
            if status:
                q = q.filter_by(status=status)
            return [_emp(r) for r in q.order_by(EmployeeRow.last_name).all()]

    def get_employee_by_id(self, eid):
        oid = _org_id(self._auth)
        with get_session() as db:
            r = db.get(EmployeeRow, eid)
            if not r or r.organization_id != oid:
                raise ValueError("Employee not found.")
            return _emp(r)

    def get_employee_by_user(self, user_id=None, email=None):
        oid = _org_id(self._auth)
        with get_session() as db:
            r = None
            if user_id is not None:
                r = (
                    db.query(EmployeeRow)
                    .filter_by(organization_id=oid, user_id=user_id)
                    .first()
                )
            if not r and email:
                r = (
                    db.query(EmployeeRow)
                    .filter_by(organization_id=oid, email=email.strip().lower())
                    .first()
                )
            return _emp(r) if r else None

    def update_employee(self, eid, **kwargs):
        oid = _org_id(self._auth)
        with get_session() as db:
            r = db.get(EmployeeRow, eid)
            if not r or r.organization_id != oid:
                raise ValueError("Employee not found.")
            for k, v in kwargs.items():
                if hasattr(r, k):
                    setattr(r, k, v)
            db.commit()
            db.refresh(r)
            return _emp(r)

    def terminate(self, eid):
        oid = _org_id(self._auth)
        with get_session() as db:
            r = db.get(EmployeeRow, eid)
            if r and r.organization_id == oid:
                r.status = "terminated"
                db.commit()

    def add_contract(self, employee_id, ctype, start_date,
                     salary, end_date=None, notes=""):
        oid = _org_id(self._auth)
        with get_session() as db:
            emp = db.get(EmployeeRow, employee_id)
            if not emp or emp.organization_id != oid:
                raise ValueError("Employee not found.")
            row = ContractRow(
                organization_id=oid,
                employee_id=employee_id,
                type=ctype,
                start_date=start_date,
                salary=salary,
                end_date=end_date,
                notes=notes,
            )
            db.add(row)
            db.commit()
            db.refresh(row)
            return _contract(row)

    def get_contracts(self, employee_id):
        oid = _org_id(self._auth)
        with get_session() as db:
            return [
                _contract(r)
                for r in db.query(ContractRow)
                .filter_by(organization_id=oid, employee_id=employee_id)
                .all()
            ]

    def log_attendance(self, employee_id, att_date, check_in=None,
                        check_out=None, status="present", notes=""):
        oid = _org_id(self._auth)
        hours = 0.0
        if check_in and check_out:
            diff = check_out - check_in
            hours = round(diff.total_seconds() / 3600, 2)
        with get_session() as db:
            emp = db.get(EmployeeRow, employee_id)
            if not emp or emp.organization_id != oid:
                raise ValueError("Employee not found.")
            row = AttendanceRow(
                organization_id=oid,
                employee_id=employee_id,
                date=att_date,
                check_in=check_in,
                check_out=check_out,
                hours=hours,
                status=status,
                notes=notes,
            )
            db.add(row)
            db.commit()
            db.refresh(row)
            return _att(row)

    def get_attendance(self, employee_id=None, month=None):
        oid = _org_id(self._auth)
        with get_session() as db:
            q = db.query(AttendanceRow).filter_by(organization_id=oid)
            if employee_id:
                q = q.filter_by(employee_id=employee_id)
            if month:
                if isinstance(month, str):
                    year, mon = [int(part) for part in month.split("-", 1)]
                    month_start = date(year, mon, 1)
                elif isinstance(month, date):
                    month_start = date(month.year, month.month, 1)
                else:
                    month_start = None
                if month_start:
                    if month_start.month == 12:
                        next_month = date(month_start.year + 1, 1, 1)
                    else:
                        next_month = date(
                            month_start.year, month_start.month + 1, 1
                        )
                    q = q.filter(
                        AttendanceRow.date >= month_start,
                        AttendanceRow.date < next_month,
                    )
            return [_att(r) for r in q.order_by(AttendanceRow.date.desc()).all()]

    def get_leave_types(self):
        oid = _org_id(self._auth)
        with get_session() as db:
            return [
                _lt(r)
                for r in db.query(LeaveTypeRow)
                .filter_by(organization_id=oid)
                .all()
            ]

    def request_leave(self, employee_id, leave_type_id,
                       start_date, end_date, reason=""):
        oid = _org_id(self._auth)
        days = (end_date - start_date).days + 1
        with get_session() as db:
            emp = db.get(EmployeeRow, employee_id)
            if not emp or emp.organization_id != oid:
                raise ValueError("Employee not found.")
            lt = db.get(LeaveTypeRow, leave_type_id)
            if not lt or lt.organization_id != oid:
                raise ValueError("Leave type not found.")
            row = LeaveRequestRow(
                organization_id=oid,
                employee_id=employee_id,
                leave_type_id=leave_type_id,
                start_date=start_date,
                end_date=end_date,
                days=days,
                reason=reason,
            )
            db.add(row)
            db.commit()
            db.refresh(row)
            return _lr(row)

    def get_leave_requests(self, employee_id=None, status=None):
        oid = _org_id(self._auth)
        with get_session() as db:
            q = db.query(LeaveRequestRow).filter_by(organization_id=oid)
            if employee_id:
                q = q.filter_by(employee_id=employee_id)
            if status:
                q = q.filter_by(status=status)
            return [
                _lr(r)
                for r in q.order_by(LeaveRequestRow.created_at.desc()).all()
            ]

    def approve_leave(self, req_id, approver_id):
        require_workspace_roles(self._auth, "admin", "manager", "hr")
        oid = _org_id(self._auth)
        with get_session() as db:
            r = db.get(LeaveRequestRow, req_id)
            if not r or r.organization_id != oid:
                raise ValueError("Leave request not found.")
            if r.status != "pending":
                raise ValueError("Leave request already processed.")
            r.status = "approved"
            r.approved_by = approver_id
            db.commit()
            audit_action(
                self._auth,
                "hr.leave.approve",
                resource_type="leave_request",
                resource_id=str(req_id),
            )

    def reject_leave(self, req_id):
        require_workspace_roles(self._auth, "admin", "manager", "hr")
        oid = _org_id(self._auth)
        with get_session() as db:
            r = db.get(LeaveRequestRow, req_id)
            if not r or r.organization_id != oid:
                raise ValueError("Leave request not found.")
            if r.status != "pending":
                raise ValueError("Leave request already processed.")
            r.status = "rejected"
            db.commit()
            audit_action(
                self._auth,
                "hr.leave.reject",
                resource_type="leave_request",
                resource_id=str(req_id),
            )

    def create_payroll(self, period, created_by=None):
        oid = _org_id(self._auth)
        with get_session() as db:
            if (
                db.query(PayrollRunRow)
                .filter_by(organization_id=oid, period=period)
                .first()
            ):
                raise ValueError(f"Payroll for {period} already exists.")
            row = PayrollRunRow(
                organization_id=oid, period=period, created_by=created_by
            )
            db.add(row)
            db.commit()
            db.refresh(row)
            return _pr(row)

    def generate_payslips(self, payroll_id):
        oid = _org_id(self._auth)
        with get_session() as db:
            pr = db.get(PayrollRunRow, payroll_id)
            if not pr or pr.organization_id != oid:
                raise ValueError("Payroll not found.")
            existing = db.query(PayslipRow).filter_by(payroll_id=payroll_id).all()
            if existing:
                return [_ps(r) for r in existing]
            employees = self.get_employees("active")
            for emp in employees:
                net = round(emp.salary, 2)
                db.add(
                    PayslipRow(
                        organization_id=oid,
                        payroll_id=payroll_id,
                        employee_id=emp.id,
                        basic_salary=emp.salary,
                        net_pay=net,
                    )
                )
            pr.total = round(sum(e.salary for e in employees), 2)
            pr.status = "confirmed"
            db.commit()
        return self.get_payslips(payroll_id)

    def get_payroll_runs(self):
        oid = _org_id(self._auth)
        with get_session() as db:
            return [
                _pr(r)
                for r in db.query(PayrollRunRow)
                .filter_by(organization_id=oid)
                .order_by(PayrollRunRow.created_at.desc())
                .all()
            ]

    def get_payslips(self, payroll_id):
        oid = _org_id(self._auth)
        with get_session() as db:
            pr = db.get(PayrollRunRow, payroll_id)
            if not pr or pr.organization_id != oid:
                return []
            return [
                _ps(r)
                for r in db.query(PayslipRow).filter_by(payroll_id=payroll_id).all()
            ]

    def add_job_posting(self, title, description="", requirements="",
                         department_id=None, created_by=None):
        oid = _org_id(self._auth)
        with get_session() as db:
            row = JobPostingRow(
                organization_id=oid,
                title=title,
                description=description,
                requirements=requirements,
                department_id=department_id,
                created_by=created_by,
            )
            db.add(row)
            db.commit()
            db.refresh(row)
            return _jp(row)

    def get_job_postings(self, status=None):
        oid = _org_id(self._auth)
        with get_session() as db:
            q = db.query(JobPostingRow).filter_by(organization_id=oid)
            if status:
                q = q.filter_by(status=status)
            return [
                _jp(r)
                for r in q.order_by(JobPostingRow.created_at.desc()).all()
            ]

    def add_applicant(self, job_id, name, email, phone="", notes=""):
        oid = _org_id(self._auth)
        email = _validate_email(email)
        with get_session() as db:
            job = db.get(JobPostingRow, job_id)
            if not job or job.organization_id != oid:
                raise ValueError("Job not found.")
            row = ApplicantRow(
                organization_id=oid,
                job_id=job_id,
                name=name,
                email=email,
                phone=phone,
                notes=notes,
            )
            db.add(row)
            db.commit()
            db.refresh(row)
            return _app(row)

    def get_applicants(self, job_id):
        oid = _org_id(self._auth)
        with get_session() as db:
            job = db.get(JobPostingRow, job_id)
            if not job or job.organization_id != oid:
                return []
            return [
                _app(r)
                for r in db.query(ApplicantRow).filter_by(job_id=job_id).all()
            ]

    def update_applicant_stage(self, app_id, stage):
        oid = _org_id(self._auth)
        with get_session() as db:
            r = db.get(ApplicantRow, app_id)
            if r and r.organization_id == oid:
                r.stage = stage
                db.commit()

    def add_appraisal(self, employee_id, period, score, feedback="",
                       reviewer_id=None):
        oid = _org_id(self._auth)
        with get_session() as db:
            emp = db.get(EmployeeRow, employee_id)
            if not emp or emp.organization_id != oid:
                raise ValueError("Employee not found.")
            row = AppraisalRow(
                organization_id=oid,
                employee_id=employee_id,
                period=period,
                score=score,
                feedback=feedback,
                status="completed",
                reviewer_id=reviewer_id,
            )
            db.add(row)
            db.commit()
            db.refresh(row)
            return _appr(row)

    def get_appraisals(self, employee_id=None):
        oid = _org_id(self._auth)
        with get_session() as db:
            q = db.query(AppraisalRow).filter_by(organization_id=oid)
            if employee_id:
                q = q.filter_by(employee_id=employee_id)
            return [
                _appr(r)
                for r in q.order_by(AppraisalRow.created_at.desc()).all()
            ]

    def submit_claim(self, employee_id, title, amount,
                      category, claim_date, receipt_note=""):
        oid = _org_id(self._auth)
        with get_session() as db:
            emp = db.get(EmployeeRow, employee_id)
            if not emp or emp.organization_id != oid:
                raise ValueError("Employee not found.")
            row = ExpenseClaimRow(
                organization_id=oid,
                employee_id=employee_id,
                title=title,
                amount=amount,
                category=category,
                date=claim_date,
                receipt_note=receipt_note,
            )
            db.add(row)
            db.commit()
            db.refresh(row)
            return _claim(row)

    def get_claims(self, employee_id=None, status=None):
        oid = _org_id(self._auth)
        with get_session() as db:
            q = db.query(ExpenseClaimRow).filter_by(organization_id=oid)
            if employee_id:
                q = q.filter_by(employee_id=employee_id)
            if status:
                q = q.filter_by(status=status)
            return [
                _claim(r)
                for r in q.order_by(ExpenseClaimRow.created_at.desc()).all()
            ]

    def approve_claim(self, claim_id, approver_id):
        require_workspace_roles(self._auth, "admin", "manager", "accountant", "hr")
        oid = _org_id(self._auth)
        with get_session() as db:
            r = db.get(ExpenseClaimRow, claim_id)
            if not r or r.organization_id != oid:
                raise ValueError("Claim not found.")
            if r.status != "draft":
                raise ValueError("Only draft claims can be approved.")
            r.status = "approved"
            r.approved_by = approver_id
            db.commit()
            audit_action(
                self._auth,
                "claims.approve",
                resource_type="expense_claim",
                resource_id=str(claim_id),
            )

    def reject_claim(self, claim_id):
        require_workspace_roles(self._auth, "admin", "manager", "accountant", "hr")
        oid = _org_id(self._auth)
        with get_session() as db:
            r = db.get(ExpenseClaimRow, claim_id)
            if not r or r.organization_id != oid:
                raise ValueError("Claim not found.")
            if r.status != "draft":
                raise ValueError("Only draft claims can be rejected.")
            r.status = "rejected"
            db.commit()
            audit_action(
                self._auth,
                "claims.reject",
                resource_type="expense_claim",
                resource_id=str(claim_id),
            )


# ── Company Logo Service ──────────────────────────────────────────────────────

UPLOADS_DIR = "uploads"


def _ensure_dir(path):
    os.makedirs(path, exist_ok=True)
    return path


def _current_user_id(auth: AuthService) -> int | None:
    return getattr(getattr(auth, "current_user", None), "id", None)


def _pipeline_ingest(
    auth: AuthService,
    *,
    source_path: str | None = None,
    file_bytes: bytes | None = None,
    file_name: str | None = None,
    category: str,
) -> dict:
    from utils.upload_service import get_upload_service

    svc = get_upload_service()
    oid = _org_id(auth)
    uid = _current_user_id(auth)
    if source_path and os.path.isfile(source_path):
        session = svc.ingest_local_file(
            organization_id=oid,
            user_id=uid,
            source_path=source_path,
            category=category,
        )
    elif file_bytes and file_name:
        session = svc.ingest_bytes(
            organization_id=oid,
            user_id=uid,
            file_bytes=file_bytes,
            file_name=file_name,
            category=category,
        )
    else:
        raise ValueError("Select a valid file.")
    ready = svc.wait_ready(session["id"], timeout_seconds=60.0)
    if ready.get("status") != "ready":
        raise ValueError(ready.get("error_message") or "Upload processing failed.")
    return ready


def _pipeline_finalize_session(session_id: int, *, token: str | None = None) -> dict:
    from utils.upload_service import get_upload_service

    svc = get_upload_service()
    if token:
        current = svc.get_session(session_id, token=token)
    else:
        current = svc.get_session(session_id)
    if not current:
        raise ValueError("Upload session not found.")
    if current.get("status") == "uploaded":
        svc._enqueue_processing(session_id)
    ready = svc.wait_ready(session_id, timeout_seconds=60.0)
    if ready.get("status") != "ready":
        raise ValueError(ready.get("error_message") or "Upload not ready.")
    return ready


@guarded_service("settings", unguarded_methods=frozenset({"stored_path_for_org"}))
class CompanyLogoService:
    def __init__(self, auth: AuthService):
        self._auth = auth

    @staticmethod
    def stored_path_for_org(org_id: int | None) -> str:
        if not org_id:
            return ""
        with get_session() as db:
            row = db.query(CompanyLogoRow).filter_by(organization_id=org_id).first()
            if not row:
                return ""
            path = (row.stored_path or "").strip()
            if not path:
                return ""
            local = resolve_stored_path(path)
            return local if local and os.path.isfile(local) else ""

    def save_logo(self, source_path: str) -> CompanyLogo:
        oid = _org_id(self._auth)
        uid = getattr(getattr(self._auth, "current_user", None), "id", None)
        if not uid:
            raise ValueError("You must be logged in to upload a logo.")
        check_path_size(source_path, LOGO_MAX_BYTES, "Logo")
        ready = _pipeline_ingest(self._auth, source_path=source_path, category="logo")
        fname = ready.get("file_name") or os.path.basename(source_path)
        stored = ready["stored_uri"]
        with get_session() as db:
            existing = (
                db.query(CompanyLogoRow).filter_by(organization_id=oid).first()
            )
            if existing:
                existing.file_name = fname
                existing.stored_path = stored
                existing.user_id = uid
                db.commit()
                db.refresh(existing)
                row = existing
            else:
                row = CompanyLogoRow(
                    organization_id=oid,
                    user_id=uid,
                    file_name=fname,
                    stored_path=stored,
                )
                db.add(row)
                db.commit()
                db.refresh(row)
        return CompanyLogo(
            row.organization_id, row.file_name, row.stored_path, row.id, row.created_at
        )

    def save_logo_from_bytes(self, file_bytes: bytes, original_name: str) -> CompanyLogo:
        oid = _org_id(self._auth)
        uid = getattr(getattr(self._auth, "current_user", None), "id", None)
        if not uid:
            raise ValueError("You must be logged in to upload a logo.")
        check_size(file_bytes, LOGO_MAX_BYTES, "Logo")
        ready = _pipeline_ingest(
            self._auth,
            file_bytes=file_bytes,
            file_name=original_name or "logo.png",
            category="logo",
        )
        fname = ready.get("file_name") or (original_name or "logo.png")
        stored = ready["stored_uri"]
        with get_session() as db:
            existing = (
                db.query(CompanyLogoRow).filter_by(organization_id=oid).first()
            )
            if existing:
                existing.file_name = fname
                existing.stored_path = stored
                existing.user_id = uid
                db.commit()
                db.refresh(existing)
                row = existing
            else:
                row = CompanyLogoRow(
                    organization_id=oid,
                    user_id=uid,
                    file_name=fname,
                    stored_path=stored,
                )
                db.add(row)
                db.commit()
                db.refresh(row)
        return CompanyLogo(
            row.organization_id, row.file_name, row.stored_path, row.id, row.created_at
        )

    def save_logo_from_session(self, session_id: int, *, token: str) -> CompanyLogo:
        oid = _org_id(self._auth)
        uid = getattr(getattr(self._auth, "current_user", None), "id", None)
        if not uid:
            raise ValueError("You must be logged in to upload a logo.")
        ready = _pipeline_finalize_session(session_id, token=token)
        fname = ready.get("file_name") or "logo.png"
        stored = ready["stored_uri"]
        with get_session() as db:
            existing = (
                db.query(CompanyLogoRow).filter_by(organization_id=oid).first()
            )
            if existing:
                existing.file_name = fname
                existing.stored_path = stored
                existing.user_id = uid
                db.commit()
                db.refresh(existing)
                row = existing
            else:
                row = CompanyLogoRow(
                    organization_id=oid,
                    user_id=uid,
                    file_name=fname,
                    stored_path=stored,
                )
                db.add(row)
                db.commit()
                db.refresh(row)
        return CompanyLogo(
            row.organization_id, row.file_name, row.stored_path, row.id, row.created_at
        )

    def get_logo(self):
        oid = _org_id(self._auth)
        with get_session() as db:
            row = db.query(CompanyLogoRow).filter_by(organization_id=oid).first()
            if not row:
                return None
            return CompanyLogo(
                row.organization_id,
                row.file_name,
                row.stored_path,
                row.id,
                row.created_at,
            )


# ── Staff Documents Service ───────────────────────────────────────────────────

@guarded_service("documents")
class StaffDocumentService:
    """Handles upload/download of letters, receipts, bank slips by all staff."""

    def __init__(self, auth: AuthService):
        self._auth = auth

    def upload(self, title: str, doc_type: str, source_path: str,
               notes: str = "", uploaded_by: int = None,
               recipient_role: str = None) -> StaffDocument:
        oid = _org_id(self._auth)
        rr = normalize_doc_recipient_role(recipient_role)
        if not rr or rr not in RECIPIENT_ROLES:
            raise ValueError(
                "Choose a valid recipient (Send To). "
                "If the list is empty, pick a role from the dropdown."
            )
        check_path_size(source_path, DOCUMENT_MAX_BYTES, "Document")
        fname = validate_upload_extension(source_path, label="Document")
        ready = _pipeline_ingest(
            self._auth, source_path=source_path, category="staff_doc"
        )
        fname = ready.get("file_name") or fname

        with get_session() as db:
            row = StaffDocumentRow(
                organization_id=oid,
                title=title.strip(),
                doc_type=doc_type,
                file_name=fname,
                stored_path=ready["stored_uri"],
                file_size_bytes=ready.get("size_bytes") or 0,
                thumbnail_path=ready.get("thumbnail_uri") or "",
                scan_status=ready.get("scan_status") or "pending",
                notes=notes,
                uploaded_by=uploaded_by,
                recipient_role=rr,
            )
            db.add(row)
            db.commit()
            db.refresh(row)
        return self._to_model(row)

    def upload_from_bytes(
        self,
        title: str,
        doc_type: str,
        file_bytes: bytes,
        original_file_name: str,
        notes: str = "",
        uploaded_by: int = None,
        recipient_role: str = None,
    ) -> StaffDocument:
        oid = _org_id(self._auth)
        rr = normalize_doc_recipient_role(recipient_role)
        if not rr or rr not in RECIPIENT_ROLES:
            raise ValueError(
                "Choose a valid recipient (Send To). "
                "If the list is empty, pick a role from the dropdown."
            )
        if not file_bytes:
            raise ValueError("Empty file.")
        check_size(file_bytes, DOCUMENT_MAX_BYTES, "Document")
        fname = validate_upload_extension(original_file_name, label="Document")
        ready = _pipeline_ingest(
            self._auth,
            file_bytes=file_bytes,
            file_name=original_file_name,
            category="staff_doc",
        )
        fname = ready.get("file_name") or fname

        with get_session() as db:
            row = StaffDocumentRow(
                organization_id=oid,
                title=title.strip(),
                doc_type=doc_type,
                file_name=fname,
                stored_path=ready["stored_uri"],
                file_size_bytes=ready.get("size_bytes") or 0,
                thumbnail_path=ready.get("thumbnail_uri") or "",
                scan_status=ready.get("scan_status") or "pending",
                notes=notes,
                uploaded_by=uploaded_by,
                recipient_role=rr,
            )
            db.add(row)
            db.commit()
            db.refresh(row)
        return self._to_model(row)

    def upload_from_session(
        self,
        session_id: int,
        *,
        token: str,
        title: str,
        doc_type: str,
        notes: str = "",
        uploaded_by: int = None,
        recipient_role: str = None,
    ) -> StaffDocument:
        oid = _org_id(self._auth)
        rr = normalize_doc_recipient_role(recipient_role)
        if not rr or rr not in RECIPIENT_ROLES:
            raise ValueError(
                "Choose a valid recipient (Send To). "
                "If the list is empty, pick a role from the dropdown."
            )
        ready = _pipeline_finalize_session(session_id, token=token)
        fname = ready.get("file_name") or "document"
        with get_session() as db:
            row = StaffDocumentRow(
                organization_id=oid,
                title=title.strip(),
                doc_type=doc_type,
                file_name=fname,
                stored_path=ready["stored_uri"],
                file_size_bytes=ready.get("size_bytes") or 0,
                thumbnail_path=ready.get("thumbnail_uri") or "",
                scan_status=ready.get("scan_status") or "pending",
                notes=notes,
                uploaded_by=uploaded_by,
                recipient_role=rr,
            )
            db.add(row)
            db.commit()
            db.refresh(row)
        return self._to_model(row)

    def get_all(self, uploaded_by=None,
                recipient_role=None, doc_type=None):
        oid = _org_id(self._auth)
        with get_session() as db:
            q = db.query(StaffDocumentRow).filter_by(organization_id=oid)
            if uploaded_by:
                q = q.filter_by(uploaded_by=uploaded_by)
            if recipient_role:
                rr = normalize_doc_recipient_role(recipient_role) or ""
                if rr == "accountant":
                    q = q.filter(
                        func.lower(StaffDocumentRow.recipient_role).in_(
                            ("accountant", "accounts")
                        )
                    )
                elif rr:
                    q = q.filter(
                        func.lower(StaffDocumentRow.recipient_role) == rr
                    )
            if doc_type:
                q = q.filter_by(doc_type=doc_type)
            return [
                self._to_model(r)
                for r in q.order_by(StaffDocumentRow.created_at.desc()).all()
            ]

    def acknowledge(self, doc_id: int):
        oid = _org_id(self._auth)
        with get_session() as db:
            r = db.get(StaffDocumentRow, doc_id)
            if r and r.organization_id == oid:
                r.status = "acknowledged"
                db.commit()

    def archive(self, doc_id: int):
        oid = _org_id(self._auth)
        with get_session() as db:
            r = db.get(StaffDocumentRow, doc_id)
            if r and r.organization_id == oid:
                r.status = "archived"
                db.commit()

    def delete(self, doc_id: int):
        oid = _org_id(self._auth)
        with get_session() as db:
            r = db.get(StaffDocumentRow, doc_id)
            if r and r.organization_id == oid:
                if os.path.exists(r.stored_path):
                    try:
                        os.remove(r.stored_path)
                    except OSError:
                        pass
                db.delete(r)
                db.commit()

    def download(self, doc_id: int, dest_path: str) -> str:
        oid = _org_id(self._auth)
        with get_session() as db:
            r = db.get(StaffDocumentRow, doc_id)
            if not r or r.organization_id != oid:
                raise ValueError("Document not found.")
            if not os.path.exists(r.stored_path):
                raise ValueError("File not found on disk.")
            shutil.copy2(r.stored_path, dest_path)
            return dest_path

    def _to_model(self, r) -> StaffDocument:
        d = StaffDocument(r.title, r.doc_type, r.file_name,
                          r.stored_path, r.notes or "",
                          r.uploaded_by, r.recipient_role,
                          r.status)
        d.id = r.id; d.created_at = r.created_at
        return d


# ── Letter Template Service ───────────────────────────────────────────────────

@guarded_service(
    "documents",
    "hr",
    unguarded_methods=frozenset({"get_all", "download"}),
)
class LetterTemplateService:
    """HR uploads templates; anyone with Documents can list/download (Flet parity)."""

    def __init__(self, auth: AuthService):
        self._auth = auth

    def upload(self, title: str, department: str,
               template_type: str, source_path: str,
               notes: str = "", uploaded_by: int = None) -> LetterTemplate:
        oid = _org_id(self._auth)
        check_path_size(source_path, DOCUMENT_MAX_BYTES, "Template")
        fname = validate_upload_extension(source_path, label="Template")
        ready = _pipeline_ingest(
            self._auth, source_path=source_path, category="template"
        )
        fname = ready.get("file_name") or fname
        with get_session() as db:
            row = LetterTemplateRow(
                organization_id=oid,
                title=title.strip(),
                department=department,
                template_type=template_type,
                file_name=fname,
                stored_path=ready["stored_uri"],
                file_size_bytes=ready.get("size_bytes") or 0,
                thumbnail_path=ready.get("thumbnail_uri") or "",
                scan_status=ready.get("scan_status") or "pending",
                notes=notes,
                uploaded_by=uploaded_by,
            )
            db.add(row)
            db.commit()
            db.refresh(row)
        return self._to_model(row)

    def upload_from_bytes(
        self,
        title: str,
        department: str,
        template_type: str,
        file_bytes: bytes,
        original_file_name: str,
        notes: str = "",
        uploaded_by: int = None,
    ) -> LetterTemplate:
        oid = _org_id(self._auth)
        if not file_bytes:
            raise ValueError("Empty file.")
        check_size(file_bytes, DOCUMENT_MAX_BYTES, "Template")
        fname = validate_upload_extension(original_file_name, label="Template")
        ready = _pipeline_ingest(
            self._auth,
            file_bytes=file_bytes,
            file_name=original_file_name,
            category="template",
        )
        fname = ready.get("file_name") or fname
        with get_session() as db:
            row = LetterTemplateRow(
                organization_id=oid,
                title=title.strip(),
                department=department,
                template_type=template_type,
                file_name=fname,
                stored_path=ready["stored_uri"],
                file_size_bytes=ready.get("size_bytes") or 0,
                thumbnail_path=ready.get("thumbnail_uri") or "",
                scan_status=ready.get("scan_status") or "pending",
                notes=notes,
                uploaded_by=uploaded_by,
            )
            db.add(row)
            db.commit()
            db.refresh(row)
        return self._to_model(row)

    def upload_from_session(
        self,
        session_id: int,
        *,
        token: str,
        title: str,
        department: str,
        template_type: str,
        notes: str = "",
        uploaded_by: int = None,
    ) -> LetterTemplate:
        ready = _pipeline_finalize_session(session_id, token=token)
        oid = _org_id(self._auth)
        fname = ready.get("file_name") or "template"
        with get_session() as db:
            row = LetterTemplateRow(
                organization_id=oid,
                title=title.strip(),
                department=department,
                template_type=template_type,
                file_name=fname,
                stored_path=ready["stored_uri"],
                file_size_bytes=ready.get("size_bytes") or 0,
                thumbnail_path=ready.get("thumbnail_uri") or "",
                scan_status=ready.get("scan_status") or "pending",
                notes=notes,
                uploaded_by=uploaded_by,
            )
            db.add(row)
            db.commit()
            db.refresh(row)
        return self._to_model(row)

    def get_all(self, department=None, template_type=None):
        oid = _org_id(self._auth)
        with get_session() as db:
            q = db.query(LetterTemplateRow).filter_by(
                organization_id=oid, is_active=True
            )
            if department and department != "all":
                q = q.filter(
                    (LetterTemplateRow.department == department)
                    | (LetterTemplateRow.department == "all")
                )
            if template_type:
                q = q.filter_by(template_type=template_type)
            return [
                self._to_model(r)
                for r in q.order_by(LetterTemplateRow.created_at.desc()).all()
            ]

    def delete(self, tid: int):
        oid = _org_id(self._auth)
        with get_session() as db:
            r = db.get(LetterTemplateRow, tid)
            if r and r.organization_id == oid:
                r.is_active = False
                db.commit()

    def download(self, tid: int, dest_path: str) -> str:
        oid = _org_id(self._auth)
        with get_session() as db:
            r = db.get(LetterTemplateRow, tid)
            if not r or r.organization_id != oid:
                raise ValueError("Template not found.")
            if not os.path.exists(r.stored_path):
                raise ValueError("File not found on disk.")
            shutil.copy2(r.stored_path, dest_path)
            return dest_path

    def _to_model(self, r) -> LetterTemplate:
        t = LetterTemplate(r.title, r.department,
                           r.template_type, r.file_name,
                           r.stored_path, r.notes or "",
                           r.uploaded_by, r.is_active)
        t.id = r.id; t.created_at = r.created_at
        return t


# ── Claim Routing Service ─────────────────────────────────────────────────────

@guarded_service("settings", "claims")
class ClaimRoutingService:
    """Admin configures which role receives claims from each role."""

    def __init__(self, auth: AuthService):
        self._auth = auth

    def set_routing(self, from_role: str, to_role: str) -> ClaimRouting:
        oid = _org_id(self._auth)
        with get_session() as db:
            existing = (
                db.query(ClaimRoutingRow)
                .filter_by(organization_id=oid, from_role=from_role)
                .first()
            )
            if existing:
                existing.to_role = to_role
                db.commit()
                db.refresh(existing)
                row = existing
            else:
                row = ClaimRoutingRow(
                    organization_id=oid, from_role=from_role, to_role=to_role
                )
                db.add(row)
                db.commit()
                db.refresh(row)
        return ClaimRouting(row.from_role, row.to_role, row.id, row.created_at)

    def get_routing(self, from_role: str) -> str:
        oid = _org_id(self._auth)
        with get_session() as db:
            r = (
                db.query(ClaimRoutingRow)
                .filter_by(organization_id=oid, from_role=from_role)
                .first()
            )
            raw = r.to_role if r else "manager"
        out = normalize_doc_recipient_role(raw) or "manager"
        return out if out in RECIPIENT_ROLES else "manager"

    def get_all(self) -> list:
        oid = _org_id(self._auth)
        with get_session() as db:
            return [
                ClaimRouting(r.from_role, r.to_role, r.id, r.created_at)
                for r in db.query(ClaimRoutingRow)
                .filter_by(organization_id=oid)
                .all()
            ]


# ── CRM Service ───────────────────────────────────────────────────────────────

@guarded_service("crm")
class CRMService:
    def __init__(self, auth: AuthService):
        self._auth = auth

    def get_customer_profile(self, contact_id: int) -> dict:
        oid = _org_id(self._auth)
        with get_session() as db:
            from database.db import CrmContactRow, InvoiceRow, SaleRow, InvoiceLineRow
            contact = db.query(CrmContactRow).filter_by(id=contact_id, organization_id=oid).first()
            if not contact:
                raise ValueError("Customer not found.")
            
            # Fetch invoice history
            inv_rows = db.query(InvoiceRow).filter_by(customer_id=contact_id, organization_id=oid).all()
            invoices = []
            for row in inv_rows:
                lines = db.query(InvoiceLineRow).filter_by(invoice_id=row.id).all()
                inv_domain = _inv(row, lines)
                invoices.append(inv_domain)
            
            # Fetch sales history
            sale_rows = db.query(SaleRow).filter_by(customer_id=contact_id, organization_id=oid).all()
            types = _sale_product_types(db, {int(r.product_id) for r in sale_rows if r.product_id})
            sales = [_sale(r, product_type=types.get(int(r.product_id))) for r in sale_rows]
            
            # Calculate metrics
            outstanding_balance = round(sum(
                max(0.0, inv.total - inv.amount_paid)
                for inv in invoices
                if inv.status in ("Confirmed", "Partially Paid")
            ), 2)
            
            ar_balance = outstanding_balance
            
            total_purchases = round(sum(s.total_revenue for s in sales), 2)
            last_purchase_date = max(s.created_at for s in sales).isoformat() if sales else None
            
            # Payments history
            from database.db import InvoicePaymentRow
            inv_ids = [inv.id for inv in invoices]
            payment_rows = []
            if inv_ids:
                payment_rows = db.query(InvoicePaymentRow).filter(InvoicePaymentRow.invoice_id.in_(inv_ids)).all()
            
            payments = [
                {
                    "id": p.id,
                    "invoice_id": p.invoice_id,
                    "amount": p.amount,
                    "payment_method": p.payment_method,
                    "reference": p.reference,
                    "created_at": p.created_at.isoformat() if p.created_at else None
                }
                for p in payment_rows
            ]

            return {
                "customer": {
                    "id": contact.id,
                    "name": contact.name,
                    "company": contact.company,
                    "email": contact.email,
                    "phone": contact.phone,
                    "created_at": contact.created_at.isoformat() if contact.created_at else None,
                    "created_by": contact.created_by,
                },
                "sales_history": [
                    {
                        "id": s.id,
                        "product_id": s.product_id,
                        "product_name": s.product_name,
                        "quantity": s.quantity,
                        "unit_price": s.unit_price,
                        "total_revenue": s.total_revenue,
                        "created_at": s.created_at.isoformat() if s.created_at else None,
                    }
                    for s in sales
                ],
                "invoice_history": [
                    {
                        "id": inv.id,
                        "invoice_number": inv.invoice_number,
                        "status": inv.status,
                        "total": inv.total,
                        "amount_paid": inv.amount_paid,
                        "due_date": inv.due_date.isoformat() if inv.due_date else None,
                        "created_at": inv.created_at.isoformat() if inv.created_at else None,
                    }
                    for inv in invoices
                ],
                "payment_history": payments,
                "outstanding_balance": outstanding_balance,
                "ar_balance": ar_balance,
                "total_purchases": total_purchases,
                "last_purchase_date": last_purchase_date
            }
