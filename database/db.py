from datetime import datetime
import os
from sqlalchemy import (
    create_engine,
    Column,
    Integer,
    String,
    Float,
    DateTime,
    Boolean,
    ForeignKey,
    Text,
    Date,
    event,
    text,
    UniqueConstraint,
    Index,
)
from sqlalchemy.orm import DeclarativeBase, sessionmaker

_APP_ENV = (os.getenv("BIZTRACK_ENV") or os.getenv("APP_ENV") or "").strip().lower()
_IS_PROD = _APP_ENV in {"prod", "production"}

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

_ENV_DB_URL = os.getenv("BIZTRACK_DATABASE_URL") or os.getenv("DATABASE_URL")

if _ENV_DB_URL:
    DATABASE_URL = _ENV_DB_URL
else:
    # Keep legacy DB automatically to avoid data split after rename.
    DATABASE_URL = "sqlite:///zenith.db" if os.path.exists("zenith.db") else "sqlite:///biztrack.db"

if _IS_PROD:
    if not _ENV_DB_URL:
        raise RuntimeError(
            "Production mode requires DATABASE_URL (or BIZTRACK_DATABASE_URL). "
            "Refusing SQLite fallback."
        )
    if not DATABASE_URL.startswith("postgresql"):
        raise RuntimeError(
            "Production mode requires a PostgreSQL DATABASE_URL "
            "(expected URL starting with 'postgresql')."
        )


class Base(DeclarativeBase):
    pass


# ── Multi-tenant core ─────────────────────────────────────────────────────────

class OrganizationRow(Base):
    __tablename__ = "organizations"
    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(200), nullable=False)
    slug = Column(String(80), nullable=False, unique=True)
    business_type = Column(String(100), nullable=False, default="Other")
    currency = Column(String(50), nullable=False, default="USD")
    timezone = Column(String(64), nullable=False, default="UTC")
    vat_percent = Column(Float, default=16.0)
    default_invoice_due_days = Column(Integer, nullable=False, default=30)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.now)
    settings_json = Column(Text, default="{}")


class OrganizationMemberRow(Base):
    __tablename__ = "organization_members"
    id = Column(Integer, primary_key=True, autoincrement=True)
    organization_id = Column(
        Integer, ForeignKey("organizations.id"), nullable=False, index=True
    )
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    role = Column(String(50), nullable=False)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.now)
    __table_args__ = (
        UniqueConstraint("organization_id", "user_id", name="uq_org_member"),
    )


# ── Auth (global identity) ────────────────────────────────────────────────────

class UserRow(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, autoincrement=True)
    full_name = Column(String(200), nullable=False)
    email = Column(String(200), nullable=False, unique=True)
    password_hash = Column(String(500), nullable=False)
    role = Column(String(50), nullable=False, default="sales")
    is_active = Column(Boolean, default=True)
    discount_percentage = Column(Float, default=0.0)
    discount_enabled = Column(Boolean, default=False)
    mfa_secret = Column(String(64), default="")
    mfa_enabled = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.now)


class BusinessProfileRow(Base):
    """Legacy one-to-one profile; superseded by organizations + members."""

    __tablename__ = "business_profiles"
    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    business_name = Column(String(200), nullable=False)
    business_type = Column(String(100), nullable=False)
    currency = Column(String(50), nullable=False)
    vat_percent = Column(Float, default=16.0)
    created_at = Column(DateTime, default=datetime.now)


class ExpenseLimitRow(Base):
    __tablename__ = "expense_limits"
    id = Column(Integer, primary_key=True, autoincrement=True)
    organization_id = Column(
        Integer, ForeignKey("organizations.id"), nullable=True, index=True
    )
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    role = Column(String(50), nullable=True)
    category = Column(String(100), nullable=False, default="all")
    daily = Column(Float, default=0)
    monthly = Column(Float, default=0)
    yearly = Column(Float, default=0)
    created_at = Column(DateTime, default=datetime.now)


# ── Inventory / Sales / Expenses ─────────────────────────────────────────────

class ProductRow(Base):
    __tablename__ = "products"
    __table_args__ = (
        UniqueConstraint("organization_id", "name", name="uq_org_product_name"),
        Index("ix_products_org", "organization_id"),
    )
    id = Column(Integer, primary_key=True, autoincrement=True)
    organization_id = Column(
        Integer, ForeignKey("organizations.id"), nullable=True, index=True
    )
    name = Column(String(200), nullable=False)
    price = Column(Float, nullable=False)
    cost_price = Column(Float, nullable=False)
    stock = Column(Integer, nullable=False, default=0)
    initial_stock = Column(Integer, nullable=False, default=0)
    min_stock = Column(Integer, nullable=False, default=0)
    product_type = Column(String(50), nullable=False, default="storable", server_default="storable")
    # Hybrid split: sales stock vs own-use materials. Default sales = retail-identical.
    stock_bucket = Column(String(20), nullable=False, default="sales", server_default="sales")
    # Additive JSON for service catalog: materials BOM, labour estimates (null/{} = legacy).
    service_definition_json = Column(Text, nullable=True, default="{}")
    created_at = Column(DateTime, default=datetime.now)


class InventoryTransferRow(Base):
    """Cross-workspace inventory: pending until destination workspace admin approves."""

    __tablename__ = "inventory_transfers"
    __table_args__ = (
        Index("ix_inv_xfer_from", "from_organization_id"),
        Index("ix_inv_xfer_to", "to_organization_id"),
        Index("ix_inv_xfer_status", "status"),
    )
    id = Column(Integer, primary_key=True, autoincrement=True)
    from_organization_id = Column(
        Integer, ForeignKey("organizations.id"), nullable=False, index=True
    )
    to_organization_id = Column(
        Integer, ForeignKey("organizations.id"), nullable=False, index=True
    )
    # pending → approved (stock moved) | rejected (dest admin) | cancelled (source admin)
    status = Column(String(30), nullable=False, default="pending")
    note = Column(Text, default="")
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.now)
    approved_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    approved_at = Column(DateTime, nullable=True)


class InventoryTransferLineRow(Base):
    __tablename__ = "inventory_transfer_lines"
    id = Column(Integer, primary_key=True, autoincrement=True)
    transfer_id = Column(
        Integer,
        ForeignKey("inventory_transfers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    from_product_id = Column(Integer, nullable=False)
    product_name = Column(String(200), nullable=False)
    quantity = Column(Integer, nullable=False)
    unit_price = Column(Float, nullable=False, default=0.0)
    unit_cost_price = Column(Float, nullable=False, default=0.0)


TRANSFER_TOKEN_STATUSES = (
    "draft",
    "requested",
    "partially_fulfilled",
    "dispatched",
    "partially_received",
    "received",
    "cancelled",
    "expired",
)


class InventoryTransferRequestRow(Base):
    """Token-based inter-business stock request (receiver initiates)."""

    __tablename__ = "inventory_transfer_requests"
    __table_args__ = (
        Index("ix_xfer_req_token", "token", unique=True),
        Index("ix_xfer_req_requesting", "requesting_org_id"),
        Index("ix_xfer_req_supplying", "supplying_org_id"),
        Index("ix_xfer_req_status", "status"),
    )
    id = Column(Integer, primary_key=True, autoincrement=True)
    token = Column(String(32), nullable=True, unique=True)
    requesting_org_id = Column(
        Integer, ForeignKey("organizations.id"), nullable=False, index=True
    )
    supplying_org_id = Column(
        Integer, ForeignKey("organizations.id"), nullable=True, index=True
    )
    branch = Column(String(120), default="")
    status = Column(String(32), nullable=False, default="draft")
    transfer_mode = Column(String(32), nullable=False, default="stock_transfer")
    notes = Column(Text, default="")
    expires_at = Column(DateTime, nullable=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    received_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    token_used_at = Column(DateTime, nullable=True)
    legacy_transfer_id = Column(Integer, ForeignKey("inventory_transfers.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)


class InventoryTransferRequestItemRow(Base):
    __tablename__ = "inventory_transfer_request_items"
    id = Column(Integer, primary_key=True, autoincrement=True)
    request_id = Column(
        Integer,
        ForeignKey("inventory_transfer_requests.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    product_name = Column(String(200), nullable=False)
    requested_product_id = Column(Integer, nullable=True)
    requested_quantity = Column(Integer, nullable=False, default=0)
    dispatched_quantity = Column(Integer, nullable=False, default=0)
    received_quantity = Column(Integer, nullable=False, default=0)
    from_product_id = Column(Integer, nullable=True)
    unit_price = Column(Float, nullable=False, default=0.0)
    unit_cost_price = Column(Float, nullable=False, default=0.0)


class InventoryTransferAuditRow(Base):
    __tablename__ = "inventory_transfer_audit"
    id = Column(Integer, primary_key=True, autoincrement=True)
    request_id = Column(
        Integer,
        ForeignKey("inventory_transfer_requests.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    action = Column(String(64), nullable=False)
    details = Column(Text, default="")
    created_at = Column(DateTime, default=datetime.now)




class SaleRow(Base):
    __tablename__ = "sales"
    id = Column(Integer, primary_key=True, autoincrement=True)
    organization_id = Column(
        Integer, ForeignKey("organizations.id"), nullable=True, index=True
    )
    product_id = Column(Integer, nullable=False)
    product_name = Column(String(200), nullable=False)
    quantity = Column(Integer, nullable=False)
    unit_price = Column(Float, nullable=False)
    unit_cost = Column(Float, nullable=False)
    customer_id = Column(Integer, ForeignKey("crm_contacts.id", ondelete="SET NULL"), nullable=True, index=True)
    invoice_id = Column(Integer, ForeignKey("invoices.id", ondelete="SET NULL"), nullable=True, index=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.now)


class DiscountRequestRow(Base):
    __tablename__ = "discount_requests"
    id = Column(Integer, primary_key=True, autoincrement=True)
    organization_id = Column(
        Integer, ForeignKey("organizations.id"), nullable=True, index=True
    )
    product_id = Column(Integer, nullable=False)
    product_name = Column(String(200), nullable=False)
    quantity = Column(Integer, nullable=False)
    requested_price = Column(Float, nullable=False)
    regular_price = Column(Float, nullable=False)
    discount_percentage = Column(Float, nullable=False)
    requested_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    status = Column(String(50), nullable=False, default="pending")
    approved_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    notes = Column(Text, default="")
    created_at = Column(DateTime, default=datetime.now)


class ExpenseRow(Base):
    __tablename__ = "expenses"
    id = Column(Integer, primary_key=True, autoincrement=True)
    organization_id = Column(
        Integer, ForeignKey("organizations.id"), nullable=True, index=True
    )
    title = Column(String(300), nullable=False)
    amount = Column(Float, nullable=False)
    category = Column(String(100), nullable=False)
    # Hybrid P&L: inventory | service | shared (default shared → Combined only)
    business_line = Column(String(20), nullable=False, default="shared", server_default="shared")
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.now)


class InvoiceRow(Base):
    __tablename__ = "invoices"
    __table_args__ = (
        UniqueConstraint(
            "organization_id", "invoice_number", name="uq_org_invoice_number"
        ),
    )
    id = Column(Integer, primary_key=True, autoincrement=True)
    organization_id = Column(
        Integer, ForeignKey("organizations.id"), nullable=True, index=True
    )
    invoice_number = Column(String(50), nullable=False)
    customer_name = Column(String(200), nullable=False)
    customer_email = Column(String(200), default="")
    customer_address = Column(String(500), default="")
    due_date = Column(Date, nullable=True)
    discount_percent = Column(Float, default=0.0)
    status = Column(String(50), default="Draft")
    vat_percent = Column(Float, default=16.0)
    notes = Column(String(1000), default="")
    pdf_path = Column(String(500), default="")
    pdf_generated_at = Column(DateTime, nullable=True)
    customer_id = Column(Integer, ForeignKey("crm_contacts.id", ondelete="SET NULL"), nullable=True, index=True)
    amount_paid = Column(Float, nullable=False, default=0.0, server_default="0.0")
    affects_business = Column(Boolean, nullable=False, default=True, server_default="true")
    public_id = Column(String(36), nullable=True, unique=True, index=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.now)


class InvoiceLineRow(Base):
    __tablename__ = "invoice_lines"
    id = Column(Integer, primary_key=True, autoincrement=True)
    invoice_id = Column(Integer, ForeignKey("invoices.id"), nullable=False)
    product_id = Column(Integer, nullable=False)
    product_name = Column(String(200), nullable=False)
    description = Column(String(500), default="")
    quantity = Column(Float, nullable=False)
    unit_price = Column(Float, nullable=False)


class InvoicePaymentRow(Base):
    __tablename__ = "invoice_payments"
    id = Column(Integer, primary_key=True, autoincrement=True)
    invoice_id = Column(Integer, ForeignKey("invoices.id", ondelete="CASCADE"), nullable=False, index=True)
    amount = Column(Float, nullable=False)
    payment_method = Column(String(50), nullable=False, default="cash")
    reference = Column(String(100), default="")
    created_at = Column(DateTime, default=datetime.now)


class InventoryMovementRow(Base):
    __tablename__ = "inventory_movements"
    id = Column(Integer, primary_key=True, autoincrement=True)
    organization_id = Column(
        Integer, ForeignKey("organizations.id"), nullable=True, index=True
    )
    product_id = Column(Integer, ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True)
    quantity = Column(Float, nullable=False)
    type = Column(String(50), nullable=False)
    reference = Column(String(100), default="")
    created_at = Column(DateTime, default=datetime.now)


# ── Accounts Module ───────────────────────────────────────────────────────────

class AccountRow(Base):
    __tablename__ = "accounts"
    __table_args__ = (
        UniqueConstraint("organization_id", "code", name="uq_org_account_code"),
    )
    id = Column(Integer, primary_key=True, autoincrement=True)
    organization_id = Column(
        Integer, ForeignKey("organizations.id"), nullable=True, index=True
    )
    code = Column(String(20), nullable=False)
    name = Column(String(200), nullable=False)
    type = Column(String(50), nullable=False)
    parent_id = Column(Integer, ForeignKey("accounts.id"), nullable=True)
    currency = Column(String(10), default="USD")
    is_active = Column(Boolean, default=True)
    notes = Column(Text, default="")
    created_at = Column(DateTime, default=datetime.now)


class JournalEntryRow(Base):
    __tablename__ = "journal_entries"
    __table_args__ = (
        UniqueConstraint("organization_id", "reference", name="uq_org_je_ref"),
    )
    id = Column(Integer, primary_key=True, autoincrement=True)
    organization_id = Column(
        Integer, ForeignKey("organizations.id"), nullable=True, index=True
    )
    reference = Column(String(50), nullable=False)
    date = Column(Date, nullable=False)
    description = Column(String(500), nullable=False)
    status = Column(String(20), default="draft")
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.now)


class JournalLineRow(Base):
    __tablename__ = "journal_lines"
    id = Column(Integer, primary_key=True, autoincrement=True)
    entry_id = Column(Integer, ForeignKey("journal_entries.id"), nullable=False)
    account_id = Column(Integer, ForeignKey("accounts.id"), nullable=False)
    label = Column(String(300), default="")
    debit = Column(Float, default=0.0)
    credit = Column(Float, default=0.0)
    currency = Column(String(10), default="USD")


class BillRow(Base):
    __tablename__ = "bills"
    __table_args__ = (
        UniqueConstraint("organization_id", "bill_number", name="uq_org_bill_num"),
    )
    id = Column(Integer, primary_key=True, autoincrement=True)
    organization_id = Column(
        Integer, ForeignKey("organizations.id"), nullable=True, index=True
    )
    bill_number = Column(String(50), nullable=False)
    vendor_name = Column(String(200), nullable=False)
    amount = Column(Float, nullable=False)
    due_date = Column(Date, nullable=True)
    status = Column(String(30), default="unpaid")
    account_id = Column(Integer, ForeignKey("accounts.id"), nullable=True)
    notes = Column(Text, default="")
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.now)


class BankAccountRow(Base):
    __tablename__ = "bank_accounts"
    id = Column(Integer, primary_key=True, autoincrement=True)
    organization_id = Column(
        Integer, ForeignKey("organizations.id"), nullable=True, index=True
    )
    name = Column(String(200), nullable=False)
    bank_name = Column(String(200), nullable=False)
    account_no = Column(String(100), nullable=False)
    currency = Column(String(10), default="USD")
    balance = Column(Float, default=0.0)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.now)


class BankTransactionRow(Base):
    __tablename__ = "bank_transactions"
    id = Column(Integer, primary_key=True, autoincrement=True)
    organization_id = Column(
        Integer, ForeignKey("organizations.id"), nullable=True, index=True
    )
    bank_account_id = Column(Integer, ForeignKey("bank_accounts.id"), nullable=False)
    date = Column(Date, nullable=False)
    description = Column(String(300), nullable=False)
    amount = Column(Float, nullable=False)
    type = Column(String(20), nullable=False)
    is_reconciled = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.now)


class BudgetRow(Base):
    __tablename__ = "budgets"
    id = Column(Integer, primary_key=True, autoincrement=True)
    organization_id = Column(
        Integer, ForeignKey("organizations.id"), nullable=True, index=True
    )
    name = Column(String(200), nullable=False)
    account_id = Column(Integer, ForeignKey("accounts.id"), nullable=True)
    category = Column(String(100), default="")
    period = Column(String(20), nullable=False)
    amount = Column(Float, nullable=False)
    start_date = Column(Date, nullable=False)
    end_date = Column(Date, nullable=False)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.now)


class AssetRow(Base):
    __tablename__ = "assets"
    id = Column(Integer, primary_key=True, autoincrement=True)
    organization_id = Column(
        Integer, ForeignKey("organizations.id"), nullable=True, index=True
    )
    name = Column(String(200), nullable=False)
    asset_type = Column(String(100), nullable=False)
    purchase_date = Column(Date, nullable=False)
    purchase_price = Column(Float, nullable=False)
    salvage_value = Column(Float, default=0.0)
    useful_life_years = Column(Integer, default=5)
    depreciation_method = Column(String(30), default="straight_line")
    account_id = Column(Integer, ForeignKey("accounts.id"), nullable=True)
    status = Column(String(20), default="active")
    created_at = Column(DateTime, default=datetime.now)


class DocumentRow(Base):
    __tablename__ = "documents"
    id = Column(Integer, primary_key=True, autoincrement=True)
    organization_id = Column(
        Integer, ForeignKey("organizations.id"), nullable=True, index=True
    )
    title = Column(String(200), nullable=False)
    agenda = Column(String(100), nullable=False, default="Other")
    file_name = Column(String(255), nullable=False)
    file_ext = Column(String(20), nullable=False)
    stored_path = Column(String(500), nullable=False)
    file_size_bytes = Column(Integer, default=0)
    thumbnail_path = Column(String(500), default="")
    scan_status = Column(String(20), default="pending")
    notes = Column(Text, default="")
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.now)


# ── HR Module ─────────────────────────────────────────────────────────────────

class DepartmentRow(Base):
    __tablename__ = "departments"
    __table_args__ = (
        UniqueConstraint("organization_id", "name", name="uq_org_dept_name"),
    )
    id = Column(Integer, primary_key=True, autoincrement=True)
    organization_id = Column(
        Integer, ForeignKey("organizations.id"), nullable=True, index=True
    )
    name = Column(String(200), nullable=False)
    manager_id = Column(
        Integer,
        ForeignKey("employees.id", use_alter=True, name="fk_departments_manager_id"),
        nullable=True,
    )
    created_at = Column(DateTime, default=datetime.now)


class EmployeeRow(Base):
    __tablename__ = "employees"
    __table_args__ = (
        UniqueConstraint("organization_id", "email", name="uq_org_employee_email"),
    )
    id = Column(Integer, primary_key=True, autoincrement=True)
    organization_id = Column(
        Integer, ForeignKey("organizations.id"), nullable=True, index=True
    )
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    first_name = Column(String(100), nullable=False)
    last_name = Column(String(100), nullable=False)
    email = Column(String(200), nullable=False)
    phone = Column(String(50), default="")
    department_id = Column(Integer, ForeignKey("departments.id"), nullable=True)
    job_title = Column(String(200), default="")
    hire_date = Column(Date, nullable=True)
    status = Column(String(30), default="active")
    salary = Column(Float, default=0.0)
    created_at = Column(DateTime, default=datetime.now)


class ContractRow(Base):
    __tablename__ = "contracts"
    id = Column(Integer, primary_key=True, autoincrement=True)
    organization_id = Column(
        Integer, ForeignKey("organizations.id"), nullable=True, index=True
    )
    employee_id = Column(Integer, ForeignKey("employees.id"), nullable=False)
    type = Column(String(50), nullable=False)
    start_date = Column(Date, nullable=False)
    end_date = Column(Date, nullable=True)
    salary = Column(Float, nullable=False)
    status = Column(String(20), default="active")
    notes = Column(Text, default="")
    created_at = Column(DateTime, default=datetime.now)


class AttendanceRow(Base):
    __tablename__ = "attendance"
    id = Column(Integer, primary_key=True, autoincrement=True)
    organization_id = Column(
        Integer, ForeignKey("organizations.id"), nullable=True, index=True
    )
    employee_id = Column(Integer, ForeignKey("employees.id"), nullable=False)
    date = Column(Date, nullable=False)
    check_in = Column(DateTime, nullable=True)
    check_out = Column(DateTime, nullable=True)
    hours = Column(Float, default=0.0)
    status = Column(String(20), default="present")
    notes = Column(String(300), default="")


class LeaveTypeRow(Base):
    __tablename__ = "leave_types"
    id = Column(Integer, primary_key=True, autoincrement=True)
    organization_id = Column(
        Integer, ForeignKey("organizations.id"), nullable=True, index=True
    )
    name = Column(String(100), nullable=False)
    days_per_year = Column(Integer, default=0)
    is_paid = Column(Boolean, default=True)


class LeaveRequestRow(Base):
    __tablename__ = "leave_requests"
    id = Column(Integer, primary_key=True, autoincrement=True)
    organization_id = Column(
        Integer, ForeignKey("organizations.id"), nullable=True, index=True
    )
    employee_id = Column(Integer, ForeignKey("employees.id"), nullable=False)
    leave_type_id = Column(Integer, ForeignKey("leave_types.id"), nullable=False)
    start_date = Column(Date, nullable=False)
    end_date = Column(Date, nullable=False)
    days = Column(Float, nullable=False)
    reason = Column(Text, default="")
    status = Column(String(20), default="pending")
    approved_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.now)


class PayrollRunRow(Base):
    __tablename__ = "payroll_runs"
    __table_args__ = (
        UniqueConstraint("organization_id", "period", name="uq_org_payroll_period"),
    )
    id = Column(Integer, primary_key=True, autoincrement=True)
    organization_id = Column(
        Integer, ForeignKey("organizations.id"), nullable=True, index=True
    )
    period = Column(String(20), nullable=False)
    status = Column(String(20), default="draft")
    total = Column(Float, default=0.0)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.now)


class PayslipRow(Base):
    __tablename__ = "payslips"
    id = Column(Integer, primary_key=True, autoincrement=True)
    organization_id = Column(
        Integer, ForeignKey("organizations.id"), nullable=True, index=True
    )
    payroll_id = Column(Integer, ForeignKey("payroll_runs.id"), nullable=False)
    employee_id = Column(Integer, ForeignKey("employees.id"), nullable=False)
    basic_salary = Column(Float, default=0.0)
    allowances = Column(Float, default=0.0)
    deductions = Column(Float, default=0.0)
    net_pay = Column(Float, default=0.0)
    status = Column(String(20), default="draft")
    created_at = Column(DateTime, default=datetime.now)


class JobPostingRow(Base):
    __tablename__ = "job_postings"
    id = Column(Integer, primary_key=True, autoincrement=True)
    organization_id = Column(
        Integer, ForeignKey("organizations.id"), nullable=True, index=True
    )
    title = Column(String(200), nullable=False)
    department_id = Column(Integer, ForeignKey("departments.id"), nullable=True)
    description = Column(Text, default="")
    requirements = Column(Text, default="")
    status = Column(String(20), default="open")
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.now)


class ApplicantRow(Base):
    __tablename__ = "applicants"
    id = Column(Integer, primary_key=True, autoincrement=True)
    organization_id = Column(
        Integer, ForeignKey("organizations.id"), nullable=True, index=True
    )
    job_id = Column(Integer, ForeignKey("job_postings.id"), nullable=False)
    name = Column(String(200), nullable=False)
    email = Column(String(200), nullable=False)
    phone = Column(String(50), default="")
    stage = Column(String(50), default="new")
    notes = Column(Text, default="")
    created_at = Column(DateTime, default=datetime.now)


class AppraisalRow(Base):
    __tablename__ = "appraisals"
    id = Column(Integer, primary_key=True, autoincrement=True)
    organization_id = Column(
        Integer, ForeignKey("organizations.id"), nullable=True, index=True
    )
    employee_id = Column(Integer, ForeignKey("employees.id"), nullable=False)
    reviewer_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    period = Column(String(30), nullable=False)
    score = Column(Float, default=0.0)
    feedback = Column(Text, default="")
    status = Column(String(20), default="draft")
    created_at = Column(DateTime, default=datetime.now)


class ExpenseClaimRow(Base):
    __tablename__ = "expense_claims"
    id = Column(Integer, primary_key=True, autoincrement=True)
    organization_id = Column(
        Integer, ForeignKey("organizations.id"), nullable=True, index=True
    )
    employee_id = Column(Integer, ForeignKey("employees.id"), nullable=False)
    title = Column(String(300), nullable=False)
    amount = Column(Float, nullable=False)
    category = Column(String(100), nullable=False)
    date = Column(Date, nullable=False)
    receipt_note = Column(String(500), default="")
    status = Column(String(20), default="draft")
    approved_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.now)


class CompanyLogoRow(Base):
    __tablename__ = "company_logos"
    id = Column(Integer, primary_key=True, autoincrement=True)
    organization_id = Column(
        Integer, ForeignKey("organizations.id"), nullable=True, unique=True, index=True
    )
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    file_name = Column(String(255), nullable=False)
    stored_path = Column(String(500), nullable=False)
    created_at = Column(DateTime, default=datetime.now)


class StaffDocumentRow(Base):
    __tablename__ = "staff_documents"
    id = Column(Integer, primary_key=True, autoincrement=True)
    organization_id = Column(
        Integer, ForeignKey("organizations.id"), nullable=True, index=True
    )
    title = Column(String(300), nullable=False)
    doc_type = Column(String(50), nullable=False)
    file_name = Column(String(255), nullable=False)
    stored_path = Column(String(500), nullable=False)
    file_size_bytes = Column(Integer, default=0)
    thumbnail_path = Column(String(500), default="")
    scan_status = Column(String(20), default="pending")
    notes = Column(Text, default="")
    uploaded_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    recipient_role = Column(String(50), nullable=True)
    status = Column(String(30), default="pending")
    created_at = Column(DateTime, default=datetime.now)


class LetterTemplateRow(Base):
    __tablename__ = "letter_templates"
    id = Column(Integer, primary_key=True, autoincrement=True)
    organization_id = Column(
        Integer, ForeignKey("organizations.id"), nullable=True, index=True
    )
    title = Column(String(300), nullable=False)
    department = Column(String(100), nullable=False, default="all")
    template_type = Column(String(100), nullable=False)
    file_name = Column(String(255), nullable=False)
    stored_path = Column(String(500), nullable=False)
    file_size_bytes = Column(Integer, default=0)
    thumbnail_path = Column(String(500), default="")
    scan_status = Column(String(20), default="pending")
    notes = Column(Text, default="")
    uploaded_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.now)


class ClaimRoutingRow(Base):
    __tablename__ = "claim_routing"
    id = Column(Integer, primary_key=True, autoincrement=True)
    organization_id = Column(
        Integer, ForeignKey("organizations.id"), nullable=True, index=True
    )
    from_role = Column(String(50), nullable=False)
    to_role = Column(String(50), nullable=False)
    created_at = Column(DateTime, default=datetime.now)
    __table_args__ = (
        UniqueConstraint(
            "organization_id", "from_role", name="uq_org_claim_route_from"
        ),
    )


class ReportRunRow(Base):
    __tablename__ = "report_runs"
    __table_args__ = (
        Index("ix_report_runs_org_generated", "organization_id", "generated_at"),
        Index("ix_report_runs_family_type", "report_family", "report_type"),
        Index("ix_report_runs_uuid", "run_uuid"),
    )
    id = Column(Integer, primary_key=True, autoincrement=True)
    run_uuid = Column(String(64), nullable=False, unique=True)
    organization_id = Column(
        Integer, ForeignKey("organizations.id"), nullable=True, index=True
    )
    generated_by = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    report_family = Column(String(80), nullable=False)
    report_type = Column(String(120), nullable=False)
    export_format = Column(String(30), nullable=False, default="excel")
    report_name = Column(String(200), nullable=False, default="Report")
    workspace_name = Column(String(200), nullable=False, default="")
    department_name = Column(String(200), nullable=False, default="")
    filters_json = Column(Text, default="{}")
    summary_json = Column(Text, default="{}")
    row_count = Column(Integer, nullable=False, default=0)
    file_name = Column(String(255), nullable=False, default="")
    created_at = Column(DateTime, default=datetime.now)
    generated_at = Column(DateTime, default=datetime.now)


class ReportRecordRow(Base):
    __tablename__ = "report_records"
    __table_args__ = (
        Index("ix_report_records_run_row", "report_run_id", "row_index"),
        Index("ix_report_records_type_time", "record_type", "event_timestamp"),
        Index("ix_report_records_status", "status"),
    )
    id = Column(Integer, primary_key=True, autoincrement=True)
    report_run_id = Column(
        Integer,
        ForeignKey("report_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    row_index = Column(Integer, nullable=False, default=0)
    report_family = Column(String(80), nullable=False, default="")
    report_type = Column(String(120), nullable=False, default="")
    source_module = Column(String(80), nullable=False, default="")
    record_type = Column(String(80), nullable=False, default="")
    record_id = Column(String(120), nullable=False, default="")
    reference = Column(String(200), nullable=False, default="")
    event_timestamp = Column(DateTime, nullable=True)
    event_date = Column(Date, nullable=True)
    due_date = Column(Date, nullable=True)
    period_label = Column(String(120), nullable=False, default="")
    actor_user_id = Column(Integer, nullable=True)
    actor_name = Column(String(200), nullable=False, default="")
    owner_name = Column(String(200), nullable=False, default="")
    status = Column(String(80), nullable=False, default="")
    category = Column(String(120), nullable=False, default="")
    currency = Column(String(40), nullable=False, default="")
    amount = Column(Float, nullable=True)
    quantity = Column(Float, nullable=True)
    qty_in_stock = Column(Float, nullable=True)
    initial_stock = Column(Float, nullable=True)
    min_stock = Column(Float, nullable=True)
    debit_total = Column(Float, nullable=True)
    credit_total = Column(Float, nullable=True)
    metric_value = Column(Float, nullable=True)
    item_name = Column(String(255), nullable=False, default="")
    customer_name = Column(String(255), nullable=False, default="")
    vendor_name = Column(String(255), nullable=False, default="")
    employee_name = Column(String(255), nullable=False, default="")
    document_title = Column(String(255), nullable=False, default="")
    opportunity_title = Column(String(255), nullable=False, default="")
    contact_name = Column(String(255), nullable=False, default="")
    notes = Column(Text, default="")
    payload_json = Column(Text, default="{}")
    created_at = Column(DateTime, default=datetime.now)


class UploadSessionRow(Base):
    """Direct-to-storage upload session (presigned URL / multipart)."""
    __tablename__ = "upload_sessions"
    __table_args__ = (
        Index("ix_upload_sessions_org_status", "organization_id", "status"),
        Index("ix_upload_sessions_token", "session_token"),
    )
    id = Column(Integer, primary_key=True, autoincrement=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    session_token = Column(String(64), nullable=False, unique=True)
    category = Column(String(40), nullable=False, default="document")
    file_name = Column(String(255), nullable=False)
    content_type = Column(String(120), default="")
    size_bytes = Column(Integer, nullable=False, default=0)
    storage_key = Column(String(500), nullable=False)
    stored_uri = Column(String(500), nullable=False, default="")
    thumbnail_key = Column(String(500), default="")
    thumbnail_uri = Column(String(500), default="")
    upload_mode = Column(String(20), default="single")  # single | multipart
    multipart_upload_id = Column(String(200), default="")
    status = Column(String(30), default="pending")  # pending|uploaded|processing|ready|failed|infected
    scan_status = Column(String(20), default="pending")  # pending|clean|infected|skipped|error
    scan_detail = Column(Text, default="")
    metadata_json = Column(Text, default="{}")
    error_message = Column(Text, default="")
    expires_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.now)


class JobRow(Base):
    """Background job queue (PDF / export / bulk operations)."""
    __tablename__ = "background_jobs"
    __table_args__ = (
        Index("ix_jobs_status_created", "status", "created_at"),
        Index("ix_jobs_org_created", "organization_id", "created_at"),
    )
    id = Column(Integer, primary_key=True, autoincrement=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    job_type = Column(String(80), nullable=False)
    status = Column(String(20), nullable=False, default="pending")
    payload_json = Column(Text, default="{}")
    result_json = Column(Text, default="")
    error_message = Column(Text, default="")
    created_at = Column(DateTime, default=datetime.now)
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)


# ── SaaS platform control plane (separate from tenant users) ─────────────────

PLATFORM_ROLES = ("platform_owner", "platform_support", "platform_billing")
TENANT_SAAS_STATUSES = ("trial", "active", "suspended", "expired", "cancelled")


class PlatformUserRow(Base):
    __tablename__ = "platform_users"
    id = Column(Integer, primary_key=True, autoincrement=True)
    email = Column(String(200), nullable=False, unique=True)
    full_name = Column(String(200), nullable=False)
    password_hash = Column(String(500), nullable=False)
    platform_role = Column(String(50), nullable=False, default="platform_support")
    is_active = Column(Boolean, default=True)
    mfa_secret = Column(String(64), default="")
    mfa_enabled = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.now)
    last_login_at = Column(DateTime, nullable=True)


class PlatformSessionRow(Base):
    __tablename__ = "platform_sessions"
    __table_args__ = (Index("ix_platform_sessions_user", "platform_user_id", "created_at"),)
    id = Column(Integer, primary_key=True, autoincrement=True)
    platform_user_id = Column(Integer, ForeignKey("platform_users.id"), nullable=False, index=True)
    access_jti = Column(String(64), nullable=False, default="")
    refresh_jti = Column(String(64), nullable=False, default="")
    expires_at = Column(DateTime, nullable=False)
    revoked_at = Column(DateTime, nullable=True)
    ip_address = Column(String(64), default="")
    user_agent = Column(String(300), default="")
    created_at = Column(DateTime, default=datetime.now)


class PlatformAuditLogRow(Base):
    __tablename__ = "platform_audit_logs"
    __table_args__ = (
        Index("ix_platform_audit_created", "created_at"),
        Index("ix_platform_audit_action", "action"),
    )
    id = Column(Integer, primary_key=True, autoincrement=True)
    platform_user_id = Column(Integer, ForeignKey("platform_users.id"), nullable=True)
    action = Column(String(80), nullable=False)
    resource_type = Column(String(80), default="")
    resource_id = Column(String(120), default="")
    details = Column(Text, default="")
    ip_address = Column(String(64), default="")
    created_at = Column(DateTime, default=datetime.now)


class PlanRow(Base):
    __tablename__ = "plans"
    id = Column(Integer, primary_key=True, autoincrement=True)
    code = Column(String(50), nullable=False, unique=True)
    name = Column(String(120), nullable=False)
    max_users = Column(Integer, nullable=False, default=5)
    max_storage_mb = Column(Integer, nullable=False, default=5120)
    max_branches = Column(Integer, nullable=False, default=1)
    max_reports = Column(Integer, nullable=False, default=10)
    price_monthly = Column(Float, nullable=False, default=0.0)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.now)


class SubscriptionRow(Base):
    __tablename__ = "subscriptions"
    id = Column(Integer, primary_key=True, autoincrement=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=False, unique=True, index=True)
    plan_id = Column(Integer, ForeignKey("plans.id"), nullable=False)
    status = Column(String(30), nullable=False, default="trial")
    started_at = Column(DateTime, default=datetime.now)
    renewal_at = Column(DateTime, nullable=True)
    expires_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.now)


class TenantStatusRow(Base):
    __tablename__ = "tenant_status"
    id = Column(Integer, primary_key=True, autoincrement=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=False, unique=True, index=True)
    status = Column(String(30), nullable=False, default="trial")
    updated_at = Column(DateTime, default=datetime.now)
    updated_by_platform_user_id = Column(Integer, ForeignKey("platform_users.id"), nullable=True)


class TenantUsageRow(Base):
    __tablename__ = "tenant_usage"
    id = Column(Integer, primary_key=True, autoincrement=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=False, unique=True, index=True)
    user_count = Column(Integer, nullable=False, default=0)
    storage_bytes = Column(Integer, nullable=False, default=0)
    last_activity_at = Column(DateTime, nullable=True)
    updated_at = Column(DateTime, default=datetime.now)


class TenantBillingProfileRow(Base):
    __tablename__ = "tenant_billing_profiles"
    id = Column(Integer, primary_key=True, autoincrement=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=False, unique=True, index=True)
    billing_email = Column(String(200), default="")
    billing_name = Column(String(200), default="")
    payment_method = Column(String(50), default="manual")
    notes = Column(Text, default="")
    updated_at = Column(DateTime, default=datetime.now)


class PaymentRow(Base):
    __tablename__ = "payments"
    __table_args__ = (Index("ix_payments_org_created", "organization_id", "created_at"),)
    id = Column(Integer, primary_key=True, autoincrement=True)
    subscription_id = Column(Integer, ForeignKey("subscriptions.id"), nullable=False, index=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=False, index=True)
    amount = Column(Float, nullable=False, default=0.0)
    currency = Column(String(10), nullable=False, default="USD")
    status = Column(String(30), nullable=False, default="pending")
    paid_at = Column(DateTime, nullable=True)
    approved_by_platform_user_id = Column(Integer, ForeignKey("platform_users.id"), nullable=True)
    notes = Column(Text, default="")
    created_at = Column(DateTime, default=datetime.now)


class PlatformImpersonationSessionRow(Base):
    __tablename__ = "platform_impersonation_sessions"
    id = Column(Integer, primary_key=True, autoincrement=True)
    platform_user_id = Column(Integer, ForeignKey("platform_users.id"), nullable=False, index=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=False, index=True)
    started_at = Column(DateTime, default=datetime.now)
    ended_at = Column(DateTime, nullable=True)
    read_only = Column(Boolean, default=True)
    ip_address = Column(String(64), default="")


# ── Service management (additive; gated by org settings_json.services.*) ──────

class ServiceJobCardRow(Base):
    """Work order / job card — only used when services.job_cards is enabled."""

    __tablename__ = "service_job_cards"
    __table_args__ = (
        Index("ix_service_job_cards_org", "organization_id"),
        Index("ix_service_job_cards_status", "status"),
    )
    id = Column(Integer, primary_key=True, autoincrement=True)
    organization_id = Column(
        Integer, ForeignKey("organizations.id"), nullable=False, index=True
    )
    public_id = Column(String(36), nullable=True, unique=True, index=True)
    title = Column(String(200), nullable=False, default="")
    status = Column(String(40), nullable=False, default="draft")
    customer_name = Column(String(200), default="")
    customer_id = Column(
        Integer, ForeignKey("crm_contacts.id", ondelete="SET NULL"), nullable=True, index=True
    )
    scheduled_at = Column(DateTime, nullable=True)
    assigned_user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    notes = Column(String(1000), default="")
    # Additive industry workflow state: {stage, checklist, history, automations, invoice_id}
    workflow_json = Column(Text, nullable=True, default="{}")
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)


class ServiceJobCardLineRow(Base):
    __tablename__ = "service_job_card_lines"
    id = Column(Integer, primary_key=True, autoincrement=True)
    job_card_id = Column(
        Integer, ForeignKey("service_job_cards.id", ondelete="CASCADE"), nullable=False, index=True
    )
    product_id = Column(Integer, ForeignKey("products.id", ondelete="SET NULL"), nullable=True)
    product_name = Column(String(200), nullable=False, default="")
    quantity = Column(Float, nullable=False, default=1.0)
    unit_price = Column(Float, nullable=False, default=0.0)
    line_type = Column(String(20), nullable=False, default="labour")  # part | labour


# ── Configuration-Driven Business Platform (additive entity rows) ─────────────

class PlatformResourceRow(Base):
    """Generic assignable resource (technician, room, machine, …)."""

    __tablename__ = "platform_resources"
    __table_args__ = (Index("ix_platform_resources_org", "organization_id"),)
    id = Column(Integer, primary_key=True, autoincrement=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=False, index=True)
    resource_type = Column(String(40), nullable=False, default="other")
    name = Column(String(200), nullable=False, default="")
    code = Column(String(80), default="")
    is_active = Column(Boolean, default=True)
    meta_json = Column(Text, default="{}")
    created_at = Column(DateTime, default=datetime.now)


class PlatformScheduledEventRow(Base):
    """Single scheduling engine for appointments, bookings, installations, milestones."""

    __tablename__ = "platform_scheduled_events"
    __table_args__ = (Index("ix_platform_events_org_start", "organization_id", "starts_at"),)
    id = Column(Integer, primary_key=True, autoincrement=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=False, index=True)
    title = Column(String(200), nullable=False, default="")
    event_type = Column(String(60), nullable=False, default="appointment")
    status = Column(String(40), nullable=False, default="scheduled")
    starts_at = Column(DateTime, nullable=True)
    ends_at = Column(DateTime, nullable=True)
    resource_id = Column(Integer, ForeignKey("platform_resources.id", ondelete="SET NULL"), nullable=True)
    customer_name = Column(String(200), default="")
    customer_id = Column(Integer, nullable=True)
    related_type = Column(String(40), default="")  # job_card | opportunity | invoice
    related_id = Column(Integer, nullable=True)
    notes = Column(Text, default="")
    meta_json = Column(Text, default="{}")
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.now)


class PlatformApprovalRequestRow(Base):
    """Configurable approval requests (discount / artwork / credit / …)."""

    __tablename__ = "platform_approval_requests"
    __table_args__ = (Index("ix_platform_approvals_org_status", "organization_id", "status"),)
    id = Column(Integer, primary_key=True, autoincrement=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=False, index=True)
    flow_id = Column(String(80), default="")
    title = Column(String(200), nullable=False, default="")
    status = Column(String(40), nullable=False, default="pending")  # pending|approved|rejected|expired
    mode = Column(String(20), default="sequential")
    related_type = Column(String(40), default="")
    related_id = Column(Integer, nullable=True)
    requested_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    current_step = Column(Integer, default=0)
    steps_json = Column(Text, default="[]")
    decisions_json = Column(Text, default="[]")
    expires_at = Column(DateTime, nullable=True)
    meta_json = Column(Text, default="{}")
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)


class PlatformCustomFieldValueRow(Base):
    """EAV values for custom field definitions (core tables untouched)."""

    __tablename__ = "platform_custom_field_values"
    __table_args__ = (
        Index("ix_platform_cfv_org_entity", "organization_id", "entity_type", "entity_id"),
    )
    id = Column(Integer, primary_key=True, autoincrement=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=False, index=True)
    entity_type = Column(String(40), nullable=False)
    entity_id = Column(Integer, nullable=False)
    field_key = Column(String(64), nullable=False)
    value_text = Column(Text, default="")
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)


class AuditLogRow(Base):
    """Security audit trail — who did what, when."""
    __tablename__ = "audit_logs"
    __table_args__ = (
        Index("ix_audit_org_created", "organization_id", "created_at"),
        Index("ix_audit_action", "action"),
    )
    id = Column(Integer, primary_key=True, autoincrement=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    action = Column(String(80), nullable=False)
    resource_type = Column(String(80), default="")
    resource_id = Column(String(120), default="")
    details = Column(Text, default="")
    ip_address = Column(String(64), default="")
    created_at = Column(DateTime, default=datetime.now)


def _block_audit_log_mutation(_mapper, _connection, _target) -> None:
    raise ValueError("Audit logs are immutable and cannot be modified or deleted.")


from sqlalchemy import event

event.listen(AuditLogRow, "before_update", _block_audit_log_mutation)
event.listen(AuditLogRow, "before_delete", _block_audit_log_mutation)


class CrmContactRow(Base):
    __tablename__ = "crm_contacts"
    id = Column(Integer, primary_key=True, autoincrement=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=False, index=True)
    name = Column(String(200), nullable=False)
    company = Column(String(200), default="")
    email = Column(String(200), default="")
    phone = Column(String(50), default="")
    created_at = Column(DateTime, default=datetime.now)
    created_by = Column(String(200), default="")

class CrmOpportunityRow(Base):
    __tablename__ = "crm_opportunities"
    id = Column(Integer, primary_key=True, autoincrement=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=False, index=True)
    title = Column(String(300), nullable=False)
    contact_id = Column(Integer, ForeignKey("crm_contacts.id", ondelete="SET NULL"), nullable=True, index=True)
    value = Column(Float, default=0.0)
    stage = Column(String(50), default="new")
    expected_close = Column(String(50), default="")
    created_at = Column(DateTime, default=datetime.now)
    created_by = Column(String(200), default="")

class CrmActivityRow(Base):
    __tablename__ = "crm_activities"
    id = Column(Integer, primary_key=True, autoincrement=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=False, index=True)
    opportunity_id = Column(Integer, ForeignKey("crm_opportunities.id", ondelete="CASCADE"), nullable=True, index=True)
    type = Column(String(50), default="todo")
    summary = Column(Text, nullable=False)
    due_date = Column(String(50), default="")
    status = Column(String(30), default="open")
    created_at = Column(DateTime, default=datetime.now)
    created_by = Column(String(200), default="")

class CrmPresetRow(Base):
    __tablename__ = "crm_presets"
    id = Column(Integer, primary_key=True, autoincrement=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=False, index=True)
    name = Column(String(200), nullable=False)
    category = Column(String(100), default="overview")
    range = Column(String(50), default="30d")
    format = Column(String(30), default="excel")
    created_at = Column(DateTime, default=datetime.now)
    created_by = Column(String(200), default="")

class CrmViewVariantRow(Base):
    __tablename__ = "crm_view_variants"
    id = Column(Integer, primary_key=True, autoincrement=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=False, index=True)
    name = Column(String(200), nullable=False)
    stage = Column(String(50), default="all")
    activity = Column(String(50), default="all")
    created_at = Column(DateTime, default=datetime.now)
    created_by = Column(String(200), default="")


_ENGINE_KWARGS: dict = {"echo": False}
if DATABASE_URL.startswith("sqlite"):
    _ENGINE_KWARGS["connect_args"] = {"check_same_thread": False}
else:
    # PostgreSQL pool tuning for multi-tenant production (~5k orgs / ~15k users).
    # Use PgBouncer in front when running multiple app instances.
    _ENGINE_KWARGS.update(
        pool_size=int(os.getenv("DB_POOL_SIZE", "15")),
        max_overflow=int(os.getenv("DB_MAX_OVERFLOW", "25")),
        pool_recycle=int(os.getenv("DB_POOL_RECYCLE", "1800")),
        pool_pre_ping=os.getenv("DB_POOL_PRE_PING", "true").lower() in ("1", "true", "yes"),
        pool_timeout=int(os.getenv("DB_POOL_TIMEOUT", "30")),
    )

engine = create_engine(DATABASE_URL, **_ENGINE_KWARGS)


if engine.dialect.name == "sqlite":
    @event.listens_for(engine, "connect")
    def set_wal(conn, _):
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")


SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)


def _install_rls_session_hook() -> None:
    """Set PostgreSQL tenant context (SET LOCAL) at the start of each transaction."""
    if engine.dialect.name != "postgresql":
        return
    from sqlalchemy import event
    from sqlalchemy.orm import Session
    from database.tenant_context import get_tenant_org_id

    @event.listens_for(Session, "after_begin")
    def _set_rls_context(session, transaction, connection):
        oid = get_tenant_org_id()
        if oid is not None:
            connection.execute(
                text("SELECT set_config('app.current_org_id', :oid, true)"),
                {"oid": str(int(oid))},
            )


_install_rls_session_hook()


def init_db():
    Base.metadata.create_all(bind=engine)
    from database.migrations import (
        migrate_legacy_multitenant,
        fix_sqlite_legacy_single_column_uniques,
        normalize_staff_document_recipient_roles,
        normalize_claim_routing_roles,
        enforce_postgres_email_constraints,
        ensure_inventory_transfer_workflow_columns,
        ensure_transfer_token_tables,
        ensure_product_initial_stock_column,
        ensure_invoice_discount_column,
        ensure_invoice_pdf_columns,
        ensure_invoice_affects_business_column,
        ensure_invoice_public_id_column,
        ensure_company_logo_user_id,
        ensure_organization_settings_json,
        ensure_upload_pipeline_columns,
        ensure_performance_indexes,
        ensure_mfa_columns,
        ensure_audit_log_immutability,
        ensure_postgres_rls,
        ensure_platform_saas_tables,
        ensure_service_job_card_tables,
        ensure_product_service_definition_column,
        ensure_product_stock_bucket_column,
        ensure_job_card_workflow_column,
        ensure_business_platform_tables,
        ensure_expense_business_line_column,
    )

    # Legacy schema upgrades are SQLite-specific. Skip them on PostgreSQL.
    if engine.dialect.name == "sqlite":
        migrate_legacy_multitenant()
        fix_sqlite_legacy_single_column_uniques()
    normalize_staff_document_recipient_roles()
    normalize_claim_routing_roles()
    enforce_postgres_email_constraints()
    ensure_inventory_transfer_workflow_columns()
    ensure_transfer_token_tables()
    ensure_product_initial_stock_column()
    ensure_invoice_discount_column()
    ensure_invoice_pdf_columns()
    ensure_invoice_affects_business_column()
    ensure_invoice_public_id_column()
    ensure_company_logo_user_id()
    ensure_organization_settings_json()
    ensure_upload_pipeline_columns()
    ensure_performance_indexes()
    ensure_mfa_columns()
    ensure_audit_log_immutability()
    ensure_service_job_card_tables()
    ensure_product_service_definition_column()
    ensure_product_stock_bucket_column()
    ensure_job_card_workflow_column()
    ensure_business_platform_tables()
    ensure_expense_business_line_column()
    ensure_postgres_rls()
    ensure_platform_saas_tables()


def get_session():
    return SessionLocal()
