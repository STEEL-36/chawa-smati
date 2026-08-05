"""
SQLite upgrades: single-tenant → multi-tenant (organization_id on all tenant data).
"""
import re
import uuid
from sqlalchemy import text, inspect
from sqlalchemy.exc import OperationalError

from database.db import engine, AccountRow, LeaveTypeRow


def _table_columns(conn, table: str) -> set:
    insp = inspect(conn)
    try:
        cols = insp.get_columns(table)
    except Exception:
        return set()
    return {c.get("name") for c in cols if c.get("name")}


def _table_exists(conn, table: str) -> bool:
    insp = inspect(conn)
    try:
        return table in set(insp.get_table_names())
    except Exception:
        return False


def _slugify(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", (name or "workspace").lower()).strip("-")
    if not s:
        s = "workspace"
    return s[:72]


TENANT_TABLES = [
    "expense_limits",
    "products",
    "sales",
    "discount_requests",
    "expenses",
    "invoices",
    "accounts",
    "journal_entries",
    "bills",
    "bank_accounts",
    "bank_transactions",
    "budgets",
    "assets",
    "documents",
    "departments",
    "employees",
    "contracts",
    "attendance",
    "leave_types",
    "leave_requests",
    "payroll_runs",
    "payslips",
    "job_postings",
    "applicants",
    "appraisals",
    "expense_claims",
    "company_logos",
    "staff_documents",
    "letter_templates",
    "claim_routing",
    "crm_contacts",
    "crm_opportunities",
    "crm_activities",
    "crm_presets",
    "crm_view_variants",
    "invoice_payments",
    "inventory_movements",
    "service_job_cards",
]


def migrate_legacy_multitenant():
    """Add organization_id to legacy tables; bootstrap org + members."""
    with engine.begin() as conn:
        if _table_exists(conn, "organizations"):
            org_cols = _table_columns(conn, "organizations")
            if "timezone" not in org_cols:
                conn.execute(
                    text(
                        'ALTER TABLE "organizations" '
                        "ADD COLUMN timezone VARCHAR(64) DEFAULT 'UTC'"
                    )
                )
                conn.execute(
                    text(
                        "UPDATE organizations "
                        "SET timezone = 'UTC' "
                        "WHERE timezone IS NULL OR TRIM(timezone) = ''"
                    )
                )
            if "default_invoice_due_days" not in org_cols:
                conn.execute(
                    text(
                        'ALTER TABLE "organizations" '
                        "ADD COLUMN default_invoice_due_days INTEGER DEFAULT 30"
                    )
                )
                conn.execute(
                    text(
                        "UPDATE organizations "
                        "SET default_invoice_due_days = 30 "
                        "WHERE default_invoice_due_days IS NULL"
                    )
                )
        if not _table_exists(conn, "users"):
            return
        if not _table_exists(conn, "products"):
            return

        cols = _table_columns(conn, "products")
        if "organization_id" in cols:
            # Keep evolving legacy schema safely.
            if _table_exists(conn, "invoices"):
                inv_cols = _table_columns(conn, "invoices")
                if "due_date" not in inv_cols:
                    conn.execute(text('ALTER TABLE "invoices" ADD COLUMN due_date DATE'))
                if "discount_percent" not in inv_cols:
                    conn.execute(text('ALTER TABLE "invoices" ADD COLUMN discount_percent FLOAT NOT NULL DEFAULT 0'))
            _ensure_members_from_legacy_profiles(conn)
            return

        org_id = conn.execute(
            text("SELECT id FROM organizations ORDER BY id LIMIT 1")
        ).scalar()

        if org_id is None:
            bp = conn.execute(
                text(
                    "SELECT user_id, business_name, business_type, currency, vat_percent "
                    "FROM business_profiles ORDER BY id LIMIT 1"
                )
            ).fetchone()
            if bp:
                _uid, bname, btype, curr, vat = bp
                slug = _slugify(bname) + "-" + uuid.uuid4().hex[:8]
                conn.execute(
                    text(
                        "INSERT INTO organizations "
                        "(name, slug, business_type, currency, vat_percent) "
                        "VALUES (:n, :s, :t, :c, :v)"
                    ),
                    {
                        "n": bname or "Workspace",
                        "s": slug,
                        "t": btype or "Other",
                        "c": curr or "USD",
                        "v": float(vat or 16),
                    },
                )
            else:
                slug = "primary-workspace-" + uuid.uuid4().hex[:8]
                conn.execute(
                    text(
                        "INSERT INTO organizations "
                        "(name, slug, business_type, currency, vat_percent) "
                        "VALUES ('Primary Workspace', :s, 'Other', 'USD', 16.0)"
                    ),
                    {"s": slug},
                )
            org_id = conn.execute(
                text("SELECT id FROM organizations ORDER BY id DESC LIMIT 1")
            ).scalar()

        for tbl in TENANT_TABLES:
            if not _table_exists(conn, tbl):
                continue
            if "organization_id" in _table_columns(conn, tbl):
                continue
            conn.execute(text(f'ALTER TABLE "{tbl}" ADD COLUMN organization_id INTEGER'))
            conn.execute(
                text(
                    f'UPDATE "{tbl}" SET organization_id = :oid '
                    "WHERE organization_id IS NULL"
                ),
                {"oid": org_id},
            )

        if _table_exists(conn, "company_logos"):
            ccols = _table_columns(conn, "company_logos")
            if "user_id" in ccols and "organization_id" in ccols:
                conn.execute(
                    text(
                        """
                        UPDATE company_logos
                        SET organization_id = (
                            SELECT om.organization_id FROM organization_members om
                            WHERE om.user_id = company_logos.user_id LIMIT 1
                        )
                        WHERE organization_id IS NULL
                        """
                    )
                )
                conn.execute(
                    text(
                        "UPDATE company_logos SET organization_id = :oid "
                        "WHERE organization_id IS NULL"
                    ),
                    {"oid": org_id},
                )

        _seed_members_for_legacy(conn, org_id)
        if _table_exists(conn, "invoices"):
            inv_cols = _table_columns(conn, "invoices")
            if "due_date" not in inv_cols:
                conn.execute(text('ALTER TABLE "invoices" ADD COLUMN due_date DATE'))
            if "discount_percent" not in inv_cols:
                conn.execute(text('ALTER TABLE "invoices" ADD COLUMN discount_percent FLOAT NOT NULL DEFAULT 0'))


def _seed_members_for_legacy(conn, default_org_id: int):
    users = conn.execute(text("SELECT id, role FROM users ORDER BY id")).fetchall()
    for uid, role in users:
        ex = conn.execute(
            text(
                "SELECT 1 FROM organization_members WHERE organization_id = :o "
                "AND user_id = :u"
            ),
            {"o": default_org_id, "u": uid},
        ).fetchone()
        if ex:
            continue
        r = (role or "sales").strip() if role else "sales"
        if r not in (
            "admin",
            "manager",
            "accountant",
            "sales",
            "inventory",
            "hr",
        ):
            r = "sales"
        conn.execute(
            text(
                "INSERT INTO organization_members "
                "(organization_id, user_id, role, is_active) "
                "VALUES (:o, :u, :r, 1)"
            ),
            {"o": default_org_id, "u": uid, "r": r},
        )


def _ensure_members_from_legacy_profiles(conn):
    if not _table_exists(conn, "business_profiles"):
        return
    rows = conn.execute(
        text(
            "SELECT bp.user_id, bp.business_name, u.role FROM business_profiles bp "
            "JOIN users u ON u.id = bp.user_id"
        )
    ).fetchall()
    for uid, bname, role in rows:
        om = conn.execute(
            text("SELECT organization_id FROM organization_members WHERE user_id=:u"),
            {"u": uid},
        ).fetchone()
        if om:
            continue
        slug = _slugify(bname or "workspace") + "-" + uuid.uuid4().hex[:8]
        conn.execute(
            text(
                "INSERT INTO organizations (name, slug, business_type, currency, vat_percent) "
                "SELECT business_name, :slug, business_type, currency, vat_percent "
                "FROM business_profiles WHERE user_id = :u LIMIT 1"
            ),
            {"slug": slug, "u": uid},
        )
        oid = conn.execute(
            text("SELECT id FROM organizations WHERE slug = :s"), {"s": slug}
        ).scalar()
        if not oid:
            continue
        r = (role or "admin").strip() if role else "admin"
        conn.execute(
            text(
                "INSERT INTO organization_members "
                "(organization_id, user_id, role, is_active) VALUES (:o,:u,:r,1)"
            ),
            {"o": oid, "u": uid, "r": r},
        )


def _sqlite_rebuild_table_copy(conn, table: str) -> None:
    """
    Recreate a SQLite table from PRAGMA metadata so inline UNIQUE(...) constraints are removed.

    SQLite forbids DROP INDEX on indexes backing UNIQUE / PRIMARY KEY table constraints (origin 'u'
    / 'pk'). Rebuilding from table_info omits those constraints while preserving columns, PK, and FKs.
    """
    tmp = f"{table}__mt_rebuild"
    if _table_exists(conn, tmp):
        conn.execute(text(f'DROP TABLE IF EXISTS "{tmp}"'))

    cols = conn.execute(text(f'PRAGMA table_info("{table}")')).fetchall()
    if not cols:
        return
    fks = conn.execute(text(f'PRAGMA foreign_key_list("{table}")')).fetchall()

    sorted_cols = sorted(cols, key=lambda r: int(r[0]))
    col_lines: list[str] = []
    pk_order: list[tuple[int, str]] = []
    for cid, name, ctype, notnull, dflt, pk in sorted_cols:
        col_type = (ctype or "TEXT").strip() or "TEXT"
        parts = [f'"{name}"', col_type]
        if dflt is not None:
            parts.append(f"DEFAULT {dflt}")
        if int(notnull or 0):
            parts.append("NOT NULL")
        col_lines.append(" ".join(parts))
        if int(pk or 0):
            pk_order.append((int(pk), str(name)))
    pk_order.sort(key=lambda x: x[0])
    pk_names = [n for _, n in pk_order]

    table_constraints: list[str] = []
    if pk_names:
        table_constraints.append(
            "PRIMARY KEY (" + ", ".join(f'"{n}"' for n in pk_names) + ")"
        )
    for fk in fks:
        if len(fk) < 7:
            continue
        # id, seq, table, "from", "to", on_update, on_delete, match
        parent = str(fk[2])
        frm = str(fk[3])
        to_col = fk[4]
        to = str(to_col) if to_col is not None else "id"
        on_upd = str(fk[5] or "NO ACTION")
        on_del = str(fk[6] or "NO ACTION")
        table_constraints.append(
            f'FOREIGN KEY("{frm}") REFERENCES "{parent}"("{to}") '
            f"ON UPDATE {on_upd} ON DELETE {on_del}"
        )

    inner = ",\n  ".join(col_lines + table_constraints)
    conn.execute(text(f'CREATE TABLE "{tmp}" (\n  {inner}\n)'))
    conn.execute(text(f'INSERT INTO "{tmp}" SELECT * FROM "{table}"'))
    conn.execute(text(f'DROP TABLE "{table}"'))
    conn.execute(text(f'ALTER TABLE "{tmp}" RENAME TO "{table}"'))


def _remove_sqlite_legacy_single_column_unique(conn, table: str, column: str) -> None:
    """Remove legacy UNIQUE(column) so a composite UNIQUE(organization_id, column) can be used."""
    rows = conn.execute(text(f'PRAGMA index_list("{table}")')).fetchall()
    need_rebuild = False
    drop_names: list[str] = []
    for row in rows:
        if len(row) < 3:
            continue
        idx_name = str(row[1])
        unique = int(row[2] or 0)
        if not unique:
            continue
        # SQLite < 3.31.0: only seq, name, unique — no "origin". Never guess DROP is safe.
        origin = (str(row[3]).strip() if len(row) > 3 else "") or ""
        if origin == "pk":
            continue
        info = conn.execute(text(f'PRAGMA index_info("{idx_name}")')).fetchall()
        colnames = [str(i[2]) for i in info if i[2] is not None]
        if len(colnames) != 1 or colnames[0] != column:
            continue
        # 'c' = CREATE UNIQUE INDEX (DROP INDEX allowed). 'u' = UNIQUE in CREATE TABLE (not droppable).
        # sqlite_autoindex_* is always constraint-backed — never DROP.
        if origin == "c" and not idx_name.startswith("sqlite_autoindex"):
            drop_names.append(idx_name)
        else:
            need_rebuild = True

    if need_rebuild:
        _sqlite_rebuild_table_copy(conn, table)
        return
    for idx_name in drop_names:
        try:
            conn.execute(text(f'DROP INDEX IF EXISTS "{idx_name}"'))
        except OperationalError:
            _sqlite_rebuild_table_copy(conn, table)
            return


def fix_sqlite_legacy_single_column_uniques():
    """
    Upgraded DBs still enforce old SQLite UNIQUE(account.code), UNIQUE(product.name),
    etc. Those must become UNIQUE(organization_id, …) for multi-tenant seeding.
    """
    if engine.dialect.name != "sqlite":
        return
    # (table, legacy_unique_column, composite_index_name)
    specs = [
        ("accounts", "code", "uq_org_account_code"),
        ("products", "name", "uq_org_product_name"),
        ("invoices", "invoice_number", "uq_org_invoice_number"),
        ("journal_entries", "reference", "uq_org_je_ref"),
        ("bills", "bill_number", "uq_org_bill_num"),
        ("departments", "name", "uq_org_dept_name"),
        ("payroll_runs", "period", "uq_org_payroll_period"),
        ("employees", "email", "uq_org_employee_email"),
        ("claim_routing", "from_role", "uq_org_claim_route_from"),
    ]
    with engine.begin() as conn:
        conn.execute(text("PRAGMA foreign_keys=OFF"))
        try:
            for table, col, idx_name in specs:
                if not _table_exists(conn, table):
                    continue
                cols = _table_columns(conn, table)
                if "organization_id" not in cols:
                    continue
                _remove_sqlite_legacy_single_column_unique(conn, table, col)
                conn.execute(
                    text(
                        f'CREATE UNIQUE INDEX IF NOT EXISTS "{idx_name}" '
                        f'ON "{table}" (organization_id, "{col}")'
                    )
                )
        finally:
            conn.execute(text("PRAGMA foreign_keys=ON"))


def normalize_staff_document_recipient_roles():
    """Align legacy recipient_role 'accounts' with real user role key 'accountant'."""
    with engine.begin() as conn:
        if not _table_exists(conn, "staff_documents"):
            return
        if "recipient_role" not in _table_columns(conn, "staff_documents"):
            return
        conn.execute(
            text(
                "UPDATE staff_documents SET recipient_role = 'accountant' "
                "WHERE recipient_role IN ('accounts', 'Accounts')"
            )
        )


def normalize_claim_routing_roles():
    """Use role keys that match User.role (accountant, not accounts)."""
    with engine.begin() as conn:
        if not _table_exists(conn, "claim_routing"):
            return
        cols = _table_columns(conn, "claim_routing")
        if "from_role" not in cols or "to_role" not in cols:
            return
        conn.execute(
            text(
                "UPDATE claim_routing SET from_role = 'accountant' "
                "WHERE from_role IN ('accounts', 'Accounts')"
            )
        )
        conn.execute(
            text(
                "UPDATE claim_routing SET to_role = 'accountant' "
                "WHERE to_role IN ('accounts', 'Accounts')"
            )
        )


def enforce_postgres_email_constraints():
    """DB-level email format checks for PostgreSQL users table."""
    if engine.dialect.name != "postgresql":
        return
    with engine.begin() as conn:
        if not _table_exists(conn, "users"):
            return
        cols = _table_columns(conn, "users")
        if "email" not in cols:
            return
        # Normalize before validating.
        conn.execute(text("UPDATE users SET email = lower(trim(email)) WHERE email IS NOT NULL"))
        bad = conn.execute(
            text(
                """
                SELECT COUNT(1)
                FROM users
                WHERE email IS NULL
                   OR char_length(email) > 254
                   OR split_part(email, '@', 1) = ''
                   OR char_length(split_part(email, '@', 1)) > 64
                   OR email !~* '^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\\.[A-Za-z]{2,}$'
                """
            )
        ).scalar() or 0
        if int(bad) > 0:
            raise RuntimeError(
                f"Cannot apply DB email constraint: found {int(bad)} invalid users.email values."
            )
        exists = conn.execute(
            text(
                """
                SELECT 1
                FROM pg_constraint
                WHERE conname = 'ck_users_email_format'
                  AND conrelid = 'users'::regclass
                """
            )
        ).fetchone()
        if not exists:
            conn.execute(
                text(
                    """
                    ALTER TABLE users
                    ADD CONSTRAINT ck_users_email_format CHECK (
                        email IS NOT NULL
                        AND char_length(email) <= 254
                        AND split_part(email, '@', 1) <> ''
                        AND char_length(split_part(email, '@', 1)) <= 64
                        AND email ~* '^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\\.[A-Za-z]{2,}$'
                    )
                    """
                )
            )


def seed_org_defaults_session(db, organization_id: int):
    """Per-organization chart of accounts and leave types."""
    if (
        db.query(AccountRow)
        .filter(AccountRow.organization_id == organization_id)
        .count()
        == 0
    ):
        defaults = [
            ("1000", "Cash", "asset"),
            ("1100", "Accounts Receivable", "asset"),
            ("1200", "Inventory", "asset"),
            ("1500", "Fixed Assets", "asset"),
            ("2000", "Accounts Payable", "liability"),
            ("2100", "Tax Payable", "liability"),
            ("2500", "Long-term Debt", "liability"),
            ("3000", "Owner Equity", "equity"),
            ("3100", "Retained Earnings", "equity"),
            ("4000", "Sales Revenue", "revenue"),
            ("4100", "Service Revenue", "revenue"),
            ("5000", "Cost of Goods Sold", "expense"),
            ("5100", "Salaries Expense", "expense"),
            ("5200", "Rent Expense", "expense"),
            ("5300", "Utilities Expense", "expense"),
            ("5400", "Marketing Expense", "expense"),
            ("5500", "Depreciation Expense", "expense"),
        ]
        for code, name, atype in defaults:
            db.add(
                AccountRow(
                    organization_id=organization_id,
                    code=code,
                    name=name,
                    type=atype,
                )
            )

    if (
        db.query(LeaveTypeRow)
        .filter(LeaveTypeRow.organization_id == organization_id)
        .count()
        == 0
    ):
        for name, days, paid in [
            ("Annual Leave", 21, True),
            ("Sick Leave", 10, True),
            ("Maternity Leave", 84, True),
            ("Paternity Leave", 14, True),
            ("Unpaid Leave", 0, False),
        ]:
            db.add(
                LeaveTypeRow(
                    organization_id=organization_id,
                    name=name,
                    days_per_year=days,
                    is_paid=paid,
                )
            )


def ensure_inventory_transfer_workflow_columns():
    """Add approval workflow columns to inventory_transfers (existing deployments)."""
    dialect = engine.dialect.name
    with engine.begin() as conn:
        if not _table_exists(conn, "inventory_transfers"):
            return
        cols = _table_columns(conn, "inventory_transfers")
        tbl = "inventory_transfers"
        if dialect == "sqlite":
            if "status" not in cols:
                conn.execute(
                    text(
                        f'ALTER TABLE "{tbl}" ADD COLUMN status VARCHAR(30) NOT NULL DEFAULT \'approved\''
                    )
                )
            if "approved_by" not in cols:
                conn.execute(
                    text(f'ALTER TABLE "{tbl}" ADD COLUMN approved_by INTEGER')
                )
            if "approved_at" not in cols:
                conn.execute(
                    text(f'ALTER TABLE "{tbl}" ADD COLUMN approved_at DATETIME')
                )
        else:
            if "status" not in cols:
                conn.execute(
                    text(
                        f'ALTER TABLE "{tbl}" ADD COLUMN status VARCHAR(30) NOT NULL DEFAULT \'approved\''
                    )
                )
            if "approved_by" not in cols:
                conn.execute(
                    text(f'ALTER TABLE "{tbl}" ADD COLUMN approved_by INTEGER')
                )
            if "approved_at" not in cols:
                conn.execute(
                    text(f'ALTER TABLE "{tbl}" ADD COLUMN approved_at TIMESTAMP')
                )


def ensure_transfer_token_tables():
    """Create token-based transfer request tables (idempotent)."""
    from database.db import Base, engine

    Base.metadata.create_all(
        bind=engine,
        tables=[
            Base.metadata.tables["inventory_transfer_requests"],
            Base.metadata.tables["inventory_transfer_request_items"],
            Base.metadata.tables["inventory_transfer_audit"],
        ],
    )
    dialect = engine.dialect.name
    if dialect != "postgresql":
        return
    with engine.begin() as conn:
        for tbl in (
            "inventory_transfer_requests",
            "inventory_transfer_request_items",
            "inventory_transfer_audit",
        ):
            conn.execute(text(f'ALTER TABLE "{tbl}" ENABLE ROW LEVEL SECURITY'))
            conn.execute(text(f'ALTER TABLE "{tbl}" FORCE ROW LEVEL SECURITY'))
        conn.execute(
            text(
                """
                DO $$ BEGIN
                  IF NOT EXISTS (
                    SELECT 1 FROM pg_policies
                    WHERE tablename = 'inventory_transfer_requests'
                      AND policyname = 'xfer_req_tenant'
                  ) THEN
                    CREATE POLICY xfer_req_tenant ON inventory_transfer_requests
                    FOR ALL
                    USING (
                      requesting_org_id = app_current_org_id()
                      OR supplying_org_id = app_current_org_id()
                    )
                    WITH CHECK (
                      requesting_org_id = app_current_org_id()
                      OR supplying_org_id = app_current_org_id()
                    );
                  END IF;

                  IF NOT EXISTS (
                    SELECT 1 FROM pg_policies
                    WHERE tablename = 'inventory_transfer_request_items'
                      AND policyname = 'xfer_item_tenant'
                  ) THEN
                    CREATE POLICY xfer_item_tenant ON inventory_transfer_request_items
                    FOR ALL
                    USING (
                      EXISTS (
                        SELECT 1 FROM inventory_transfer_requests r
                        WHERE r.id = inventory_transfer_request_items.request_id
                        AND (r.requesting_org_id = app_current_org_id() OR r.supplying_org_id = app_current_org_id())
                      )
                    )
                    WITH CHECK (
                      EXISTS (
                        SELECT 1 FROM inventory_transfer_requests r
                        WHERE r.id = inventory_transfer_request_items.request_id
                        AND (r.requesting_org_id = app_current_org_id() OR r.supplying_org_id = app_current_org_id())
                      )
                    );
                  END IF;

                  IF NOT EXISTS (
                    SELECT 1 FROM pg_policies
                    WHERE tablename = 'inventory_transfer_audit'
                      AND policyname = 'xfer_audit_tenant'
                  ) THEN
                    CREATE POLICY xfer_audit_tenant ON inventory_transfer_audit
                    FOR ALL
                    USING (
                      organization_id = app_current_org_id()
                      OR EXISTS (
                        SELECT 1 FROM inventory_transfer_requests r
                        WHERE r.id = inventory_transfer_audit.request_id
                        AND (r.requesting_org_id = app_current_org_id() OR r.supplying_org_id = app_current_org_id())
                      )
                    )
                    WITH CHECK (
                      organization_id = app_current_org_id()
                      OR EXISTS (
                        SELECT 1 FROM inventory_transfer_requests r
                        WHERE r.id = inventory_transfer_audit.request_id
                        AND (r.requesting_org_id = app_current_org_id() OR r.supplying_org_id = app_current_org_id())
                      )
                    );
                  END IF;
                END $$;
                """
            )
        )


def ensure_product_initial_stock_column():
    """Add initial_stock to products and backfill existing rows."""
    dialect = engine.dialect.name
    with engine.begin() as conn:
        if not _table_exists(conn, "products"):
            return
        cols = _table_columns(conn, "products")
        if "initial_stock" not in cols:
            if dialect == "sqlite":
                conn.execute(
                    text('ALTER TABLE "products" ADD COLUMN initial_stock INTEGER NOT NULL DEFAULT 0')
                )
            else:
                conn.execute(
                    text('ALTER TABLE "products" ADD COLUMN initial_stock INTEGER NOT NULL DEFAULT 0')
                )
        # Preserve immutable meaning for old records: first known stock equals current stock.
        conn.execute(
            text(
                'UPDATE "products" SET initial_stock = stock '
                'WHERE initial_stock IS NULL OR initial_stock = 0'
            )
        )


def ensure_invoice_discount_column():
    """Add invoice-level discount_percent for draft invoice adjustments."""
    with engine.begin() as conn:
        if not _table_exists(conn, "invoices"):
            return
        cols = _table_columns(conn, "invoices")
        if "discount_percent" not in cols:
            conn.execute(
                text('ALTER TABLE "invoices" ADD COLUMN discount_percent FLOAT NOT NULL DEFAULT 0')
            )


def ensure_invoice_pdf_columns():
    """Persist generated invoice PDF path and timestamp."""
    with engine.begin() as conn:
        if not _table_exists(conn, "invoices"):
            return
        cols = _table_columns(conn, "invoices")
        if "pdf_path" not in cols:
            conn.execute(
                text('ALTER TABLE "invoices" ADD COLUMN pdf_path VARCHAR(500) DEFAULT ""')
            )
        if "pdf_generated_at" not in cols:
            conn.execute(
                text('ALTER TABLE "invoices" ADD COLUMN pdf_generated_at DATETIME')
            )


def ensure_invoice_affects_business_column():
    """Whether confirming an invoice updates sales, stock, and GL."""
    with engine.begin() as conn:
        if not _table_exists(conn, "invoices"):
            return
        cols = _table_columns(conn, "invoices")
        if "affects_business" in cols:
            return
        if engine.dialect.name == "sqlite":
            conn.execute(
                text(
                    'ALTER TABLE "invoices" ADD COLUMN affects_business BOOLEAN NOT NULL DEFAULT 1'
                )
            )
        else:
            conn.execute(
                text(
                    'ALTER TABLE "invoices" ADD COLUMN IF NOT EXISTS affects_business BOOLEAN NOT NULL DEFAULT TRUE'
                )
            )


def ensure_invoice_public_id_column():
    """Stable public UUID for signed invoice verification QR codes."""
    with engine.begin() as conn:
        if not _table_exists(conn, "invoices"):
            return
        cols = _table_columns(conn, "invoices")
        if "public_id" not in cols:
            conn.execute(
                text('ALTER TABLE "invoices" ADD COLUMN public_id VARCHAR(36)')
            )
        # Unique index — ignore if already present
        try:
            if engine.dialect.name == "sqlite":
                conn.execute(
                    text(
                        "CREATE UNIQUE INDEX IF NOT EXISTS uq_invoices_public_id "
                        "ON invoices (public_id)"
                    )
                )
            else:
                conn.execute(
                    text(
                        "CREATE UNIQUE INDEX IF NOT EXISTS uq_invoices_public_id "
                        "ON invoices (public_id)"
                    )
                )
        except Exception:
            pass


def ensure_company_logo_user_id():
    """Backfill legacy company_logos.user_id for org-scoped logo uploads."""
    with engine.begin() as conn:
        if not _table_exists(conn, "company_logos"):
            return
        cols = _table_columns(conn, "company_logos")
        if "user_id" not in cols:
            return
        conn.execute(
            text(
                """
                UPDATE company_logos
                SET user_id = (
                    SELECT om.user_id FROM organization_members om
                    WHERE om.organization_id = company_logos.organization_id
                    ORDER BY om.id ASC LIMIT 1
                )
                WHERE user_id IS NULL AND organization_id IS NOT NULL
                """
            )
        )


def ensure_organization_settings_json():
    """Store branding/CRM/restaurant JSON in organizations.settings_json."""
    with engine.begin() as conn:
        if not _table_exists(conn, "organizations"):
            return
        cols = _table_columns(conn, "organizations")
        if "settings_json" not in cols:
            conn.execute(
                text('ALTER TABLE "organizations" ADD COLUMN settings_json TEXT DEFAULT \'{}\'')
            )


def ensure_upload_pipeline_columns():
    """Upload sessions table + file metadata columns for direct-to-storage pipeline."""
    file_meta_cols = [
        ("file_size_bytes", "INTEGER DEFAULT 0"),
        ("thumbnail_path", 'VARCHAR(500) DEFAULT ""'),
        ("scan_status", 'VARCHAR(20) DEFAULT "pending"'),
    ]
    with engine.begin() as conn:
        if not _table_exists(conn, "upload_sessions"):
            if engine.dialect.name == "sqlite":
                conn.execute(
                    text(
                        """
                        CREATE TABLE upload_sessions (
                            id INTEGER PRIMARY KEY AUTOINCREMENT,
                            organization_id INTEGER,
                            user_id INTEGER,
                            session_token VARCHAR(64) NOT NULL UNIQUE,
                            category VARCHAR(40) NOT NULL DEFAULT 'document',
                            file_name VARCHAR(255) NOT NULL,
                            content_type VARCHAR(120) DEFAULT '',
                            size_bytes INTEGER NOT NULL DEFAULT 0,
                            storage_key VARCHAR(500) NOT NULL,
                            stored_uri VARCHAR(500) NOT NULL DEFAULT '',
                            thumbnail_key VARCHAR(500) DEFAULT '',
                            thumbnail_uri VARCHAR(500) DEFAULT '',
                            upload_mode VARCHAR(20) DEFAULT 'single',
                            multipart_upload_id VARCHAR(200) DEFAULT '',
                            status VARCHAR(30) DEFAULT 'pending',
                            scan_status VARCHAR(20) DEFAULT 'pending',
                            scan_detail TEXT DEFAULT '',
                            metadata_json TEXT DEFAULT '{}',
                            error_message TEXT DEFAULT '',
                            expires_at DATETIME,
                            completed_at DATETIME,
                            created_at DATETIME
                        )
                        """
                    )
                )
            else:
                conn.execute(
                    text(
                        """
                        CREATE TABLE IF NOT EXISTS upload_sessions (
                            id SERIAL PRIMARY KEY,
                            organization_id INTEGER REFERENCES organizations(id),
                            user_id INTEGER REFERENCES users(id),
                            session_token VARCHAR(64) NOT NULL UNIQUE,
                            category VARCHAR(40) NOT NULL DEFAULT 'document',
                            file_name VARCHAR(255) NOT NULL,
                            content_type VARCHAR(120) DEFAULT '',
                            size_bytes INTEGER NOT NULL DEFAULT 0,
                            storage_key VARCHAR(500) NOT NULL,
                            stored_uri VARCHAR(500) NOT NULL DEFAULT '',
                            thumbnail_key VARCHAR(500) DEFAULT '',
                            thumbnail_uri VARCHAR(500) DEFAULT '',
                            upload_mode VARCHAR(20) DEFAULT 'single',
                            multipart_upload_id VARCHAR(200) DEFAULT '',
                            status VARCHAR(30) DEFAULT 'pending',
                            scan_status VARCHAR(20) DEFAULT 'pending',
                            scan_detail TEXT DEFAULT '',
                            metadata_json TEXT DEFAULT '{}',
                            error_message TEXT DEFAULT '',
                            expires_at TIMESTAMP,
                            completed_at TIMESTAMP,
                            created_at TIMESTAMP DEFAULT NOW()
                        )
                        """
                    )
                )
        for table in ("documents", "staff_documents", "letter_templates", "company_logos"):
            if not _table_exists(conn, table):
                continue
            cols = _table_columns(conn, table)
            for col_name, col_def in file_meta_cols:
                if col_name in cols:
                    continue
                if engine.dialect.name == "sqlite":
                    conn.execute(
                        text(f"ALTER TABLE {table} ADD COLUMN {col_name} {col_def}")
                    )
                else:
                    pg_def = col_def.replace('DEFAULT ""', "DEFAULT ''")
                    pg_def = pg_def.replace('DEFAULT "pending"', "DEFAULT 'pending'")
                    conn.execute(
                        text(
                            f'ALTER TABLE "{table}" ADD COLUMN IF NOT EXISTS '
                            f'"{col_name}" {pg_def}'
                        )
                    )


def ensure_performance_indexes():
    """Composite indexes for tenant-scoped list queries at scale."""
    specs = [
        ("sales", "ix_sales_org_created", "organization_id, created_at"),
        ("expenses", "ix_expenses_org_created", "organization_id, created_at"),
        ("invoices", "ix_invoices_org_created", "organization_id, created_at"),
        ("products", "ix_products_org_name", "organization_id, name"),
        ("products", "ix_products_org_type", "organization_id, product_type"),
        ("background_jobs", "ix_jobs_status_created", "status, created_at"),
        ("journal_lines", "ix_journal_lines_entry", "entry_id"),
        ("journal_lines", "ix_journal_lines_account", "account_id"),
        ("invoice_lines", "ix_invoice_lines_invoice", "invoice_id"),
        ("invoice_lines", "ix_invoice_lines_product", "product_id"),
        ("sales", "ix_sales_product", "product_id"),
        ("service_job_cards", "ix_service_job_cards_org_status", "organization_id, status"),
    ]
    with engine.begin() as conn:
        for table, idx_name, cols in specs:
            if not _table_exists(conn, table):
                continue
            try:
                if engine.dialect.name == "sqlite":
                    conn.execute(text(f"CREATE INDEX IF NOT EXISTS {idx_name} ON {table} ({cols})"))
                else:
                    conn.execute(
                        text(f'CREATE INDEX IF NOT EXISTS "{idx_name}" ON "{table}" ({cols})')
                    )
            except Exception:
                pass


def ensure_mfa_columns():
    """Optional TOTP MFA columns on users."""
    with engine.begin() as conn:
        if not _table_exists(conn, "users"):
            return
        cols = _table_columns(conn, "users")
        if "mfa_secret" not in cols:
            if engine.dialect.name == "sqlite":
                conn.execute(text('ALTER TABLE users ADD COLUMN mfa_secret VARCHAR(64) DEFAULT ""'))
            else:
                conn.execute(
                    text('ALTER TABLE "users" ADD COLUMN IF NOT EXISTS mfa_secret VARCHAR(64) DEFAULT \'\'')
                )
        if "mfa_enabled" not in cols:
            if engine.dialect.name == "sqlite":
                conn.execute(text("ALTER TABLE users ADD COLUMN mfa_enabled BOOLEAN DEFAULT 0"))
            else:
                conn.execute(
                    text('ALTER TABLE "users" ADD COLUMN IF NOT EXISTS mfa_enabled BOOLEAN DEFAULT FALSE')
                )


def ensure_audit_log_immutability():
    """DB triggers — audit_logs append-only (PostgreSQL + SQLite)."""
    with engine.begin() as conn:
        if not _table_exists(conn, "audit_logs"):
            return
        if engine.dialect.name == "postgresql":
            conn.execute(
                text(
                    """
                    CREATE OR REPLACE FUNCTION audit_logs_immutable() RETURNS trigger AS $$
                    BEGIN
                        RAISE EXCEPTION 'audit_logs are immutable';
                    END;
                    $$ LANGUAGE plpgsql;
                    """
                )
            )
            conn.execute(text('DROP TRIGGER IF EXISTS audit_logs_no_mutate ON "audit_logs"'))
            conn.execute(
                text(
                    """
                    CREATE TRIGGER audit_logs_no_mutate
                    BEFORE UPDATE OR DELETE ON "audit_logs"
                    FOR EACH ROW EXECUTE FUNCTION audit_logs_immutable();
                    """
                )
            )
        elif engine.dialect.name == "sqlite":
            conn.execute(text("DROP TRIGGER IF EXISTS audit_logs_no_update"))
            conn.execute(text("DROP TRIGGER IF EXISTS audit_logs_no_delete"))
            conn.execute(
                text(
                    """
                    CREATE TRIGGER audit_logs_no_update
                    BEFORE UPDATE ON audit_logs
                    BEGIN
                        SELECT RAISE(ABORT, 'audit_logs are immutable');
                    END;
                    """
                )
            )
            conn.execute(
                text(
                    """
                    CREATE TRIGGER audit_logs_no_delete
                    BEFORE DELETE ON audit_logs
                    BEGIN
                        SELECT RAISE(ABORT, 'audit_logs are immutable');
                    END;
                    """
                )
            )


def ensure_postgres_rls():
    """
    PostgreSQL Row Level Security — defense-in-depth tenant isolation.
    Requires SET LOCAL app.current_org_id per transaction (see tenant_context.py).
    """
    if engine.dialect.name != "postgresql":
        return

    tenant_tables = list(TENANT_TABLES) + ["background_jobs", "audit_logs"]

    with engine.begin() as conn:
        conn.execute(
            text(
                """
                CREATE OR REPLACE FUNCTION app_current_org_id() RETURNS integer AS $$
                BEGIN
                    RETURN NULLIF(current_setting('app.current_org_id', true), '')::integer;
                EXCEPTION WHEN OTHERS THEN
                    RETURN NULL;
                END;
                $$ LANGUAGE plpgsql STABLE;
                """
            )
        )

        for table in tenant_tables:
            if not _table_exists(conn, table):
                continue
            cols = _table_columns(conn, table)
            if "organization_id" not in cols:
                continue
            quoted = f'"{table}"'
            conn.execute(text(f"ALTER TABLE {quoted} ENABLE ROW LEVEL SECURITY"))
            conn.execute(text(f"ALTER TABLE {quoted} FORCE ROW LEVEL SECURITY"))
            conn.execute(text(f'DROP POLICY IF EXISTS tenant_isolation ON {quoted}'))
            conn.execute(
                text(
                    f"""
                    CREATE POLICY tenant_isolation ON {quoted}
                    FOR ALL
                    USING (
                        organization_id IS NOT NULL
                        AND organization_id = app_current_org_id()
                    )
                    WITH CHECK (
                        organization_id IS NOT NULL
                        AND organization_id = app_current_org_id()
                    )
                    """
                )
            )

        if _table_exists(conn, "invoice_lines"):
            quoted = '"invoice_lines"'
            conn.execute(text(f"ALTER TABLE {quoted} ENABLE ROW LEVEL SECURITY"))
            conn.execute(text(f"ALTER TABLE {quoted} FORCE ROW LEVEL SECURITY"))
            conn.execute(text(f'DROP POLICY IF EXISTS tenant_isolation ON {quoted}'))
            conn.execute(
                text(
                    f"""
                    CREATE POLICY tenant_isolation ON {quoted}
                    FOR ALL
                    USING (
                        EXISTS (
                            SELECT 1 FROM invoices i
                            WHERE i.id = invoice_lines.invoice_id
                            AND i.organization_id = app_current_org_id()
                        )
                    )
                    WITH CHECK (
                        EXISTS (
                            SELECT 1 FROM invoices i
                            WHERE i.id = invoice_lines.invoice_id
                            AND i.organization_id = app_current_org_id()
                        )
                    )
                    """
                )
            )

        if _table_exists(conn, "service_job_card_lines"):
            quoted = '"service_job_card_lines"'
            conn.execute(text(f"ALTER TABLE {quoted} ENABLE ROW LEVEL SECURITY"))
            conn.execute(text(f"ALTER TABLE {quoted} FORCE ROW LEVEL SECURITY"))
            conn.execute(text(f'DROP POLICY IF EXISTS tenant_isolation ON {quoted}'))
            conn.execute(
                text(
                    f"""
                    CREATE POLICY tenant_isolation ON {quoted}
                    FOR ALL
                    USING (
                        EXISTS (
                            SELECT 1 FROM service_job_cards c
                            WHERE c.id = service_job_card_lines.job_card_id
                            AND c.organization_id = app_current_org_id()
                        )
                    )
                    WITH CHECK (
                        EXISTS (
                            SELECT 1 FROM service_job_cards c
                            WHERE c.id = service_job_card_lines.job_card_id
                            AND c.organization_id = app_current_org_id()
                        )
                    )
                    """
                )
            )

        if _table_exists(conn, "audit_logs"):
            quoted = '"audit_logs"'
            conn.execute(text(f"ALTER TABLE {quoted} ENABLE ROW LEVEL SECURITY"))
            conn.execute(text(f"ALTER TABLE {quoted} FORCE ROW LEVEL SECURITY"))
            conn.execute(text(f'DROP POLICY IF EXISTS tenant_isolation ON {quoted}'))
            conn.execute(
                text(
                    f"""
                    CREATE POLICY tenant_isolation ON {quoted}
                    FOR ALL
                    USING (
                        (organization_id IS NULL AND app_current_org_id() IS NULL)
                        OR organization_id = app_current_org_id()
                    )
                    WITH CHECK (
                        (organization_id IS NULL AND app_current_org_id() IS NULL)
                        OR organization_id = app_current_org_id()
                    )
                    """
                )
            )

        # Background worker bypass (SET LOCAL app.worker_mode = 'true' in JobService.claim_next)
        if _table_exists(conn, "background_jobs"):
            quoted = '"background_jobs"'
            conn.execute(text(f'DROP POLICY IF EXISTS worker_claim ON {quoted}'))
            conn.execute(
                text(
                    f"""
                    CREATE POLICY worker_claim ON {quoted}
                    FOR ALL
                    USING (
                        current_setting('app.worker_mode', true) = 'true'
                        OR (
                            organization_id IS NOT NULL
                            AND organization_id = app_current_org_id()
                        )
                    )
                    WITH CHECK (
                        current_setting('app.worker_mode', true) = 'true'
                        OR (
                            organization_id IS NOT NULL
                            AND organization_id = app_current_org_id()
                        )
                    )
                    """
                )
            )

        if _table_exists(conn, "upload_sessions"):
            quoted = '"upload_sessions"'
            conn.execute(text(f"ALTER TABLE {quoted} ENABLE ROW LEVEL SECURITY"))
            conn.execute(text(f"ALTER TABLE {quoted} FORCE ROW LEVEL SECURITY"))
            conn.execute(text(f'DROP POLICY IF EXISTS tenant_isolation ON {quoted}'))
            conn.execute(
                text(
                    f"""
                    CREATE POLICY tenant_isolation ON {quoted}
                    FOR ALL
                    USING (
                        organization_id IS NOT NULL
                        AND organization_id = app_current_org_id()
                    )
                    WITH CHECK (
                        organization_id IS NOT NULL
                        AND organization_id = app_current_org_id()
                    )
                    """
                )
            )

        if _table_exists(conn, "inventory_transfers"):
            quoted = '"inventory_transfers"'
            conn.execute(text(f"ALTER TABLE {quoted} ENABLE ROW LEVEL SECURITY"))
            conn.execute(text(f"ALTER TABLE {quoted} FORCE ROW LEVEL SECURITY"))
            conn.execute(text(f'DROP POLICY IF EXISTS tenant_isolation ON {quoted}'))
            conn.execute(
                text(
                    f"""
                    CREATE POLICY tenant_isolation ON {quoted}
                    FOR ALL
                    USING (
                        from_organization_id = app_current_org_id()
                        OR to_organization_id = app_current_org_id()
                    )
                    WITH CHECK (
                        from_organization_id = app_current_org_id()
                        OR to_organization_id = app_current_org_id()
                    )
                    """
                )
            )

        if _table_exists(conn, "report_runs"):
            quoted = '"report_runs"'
            conn.execute(text(f"ALTER TABLE {quoted} ENABLE ROW LEVEL SECURITY"))
            conn.execute(text(f"ALTER TABLE {quoted} FORCE ROW LEVEL SECURITY"))
            conn.execute(text(f'DROP POLICY IF EXISTS tenant_isolation ON {quoted}'))
            conn.execute(
                text(
                    f"""
                    CREATE POLICY tenant_isolation ON {quoted}
                    FOR ALL
                    USING (
                        organization_id IS NOT NULL
                        AND organization_id = app_current_org_id()
                    )
                    WITH CHECK (
                        organization_id IS NOT NULL
                        AND organization_id = app_current_org_id()
                    )
                    """
                )
            )

        if _table_exists(conn, "report_records"):
            quoted = '"report_records"'
            conn.execute(text(f"ALTER TABLE {quoted} ENABLE ROW LEVEL SECURITY"))
            conn.execute(text(f"ALTER TABLE {quoted} FORCE ROW LEVEL SECURITY"))
            conn.execute(text(f'DROP POLICY IF EXISTS tenant_isolation ON {quoted}'))
            conn.execute(
                text(
                    f"""
                    CREATE POLICY tenant_isolation ON {quoted}
                    FOR ALL
                    USING (
                        EXISTS (
                            SELECT 1 FROM report_runs rr
                            WHERE rr.id = report_records.report_run_id
                            AND rr.organization_id = app_current_org_id()
                        )
                    )
                    WITH CHECK (
                        EXISTS (
                            SELECT 1 FROM report_runs rr
                            WHERE rr.id = report_records.report_run_id
                            AND rr.organization_id = app_current_org_id()
                        )
                    )
                    """
                )
            )


def ensure_platform_saas_tables():
    """Create SaaS control-plane tables and seed defaults (idempotent)."""
    import json
    import os
    from datetime import datetime, timedelta

    from database.db import (
        OrganizationRow,
        OrganizationMemberRow,
        PlanRow,
        PlatformUserRow,
        SubscriptionRow,
        TenantBillingProfileRow,
        TenantStatusRow,
        TenantUsageRow,
        get_session,
    )
    from services.services import _pw_hash

    default_plans = [
        ("starter", "Starter", 5, 5120, 1, 10, 49.0),
        ("professional", "Professional", 25, 20480, 5, 50, 149.0),
        ("enterprise", "Enterprise", 9999, 102400, 99, 999, 0.0),
    ]

    with get_session() as db:
        for code, name, max_u, max_st, max_br, max_rep, price in default_plans:
            if not db.query(PlanRow).filter_by(code=code).first():
                db.add(
                    PlanRow(
                        code=code,
                        name=name,
                        max_users=max_u,
                        max_storage_mb=max_st,
                        max_branches=max_br,
                        max_reports=max_rep,
                        price_monthly=price,
                        is_active=True,
                    )
                )
        db.commit()

        starter = db.query(PlanRow).filter_by(code="starter").first()
        if not starter:
            return

        orgs = db.query(OrganizationRow).all()
        for org in orgs:
            if not db.query(TenantStatusRow).filter_by(organization_id=org.id).first():
                status = "active" if org.is_active else "suspended"
                db.add(
                    TenantStatusRow(
                        organization_id=org.id,
                        status=status,
                        updated_at=datetime.now(),
                    )
                )
            if not db.query(TenantUsageRow).filter_by(organization_id=org.id).first():
                user_count = (
                    db.query(OrganizationMemberRow)
                    .filter_by(organization_id=org.id, is_active=True)
                    .count()
                )
                storage = 0
                try:
                    settings = json.loads(org.settings_json or "{}")
                    storage = int(settings.get("storage_bytes_used") or 0)
                except (json.JSONDecodeError, TypeError, ValueError):
                    storage = 0
                db.add(
                    TenantUsageRow(
                        organization_id=org.id,
                        user_count=user_count,
                        storage_bytes=storage,
                        updated_at=datetime.now(),
                    )
                )
            if not db.query(SubscriptionRow).filter_by(organization_id=org.id).first():
                db.add(
                    SubscriptionRow(
                        organization_id=org.id,
                        plan_id=starter.id,
                        status="active" if org.is_active else "suspended",
                        started_at=org.created_at or datetime.now(),
                        renewal_at=(datetime.now() + timedelta(days=30)),
                    )
                )
            if not db.query(TenantBillingProfileRow).filter_by(organization_id=org.id).first():
                db.add(
                    TenantBillingProfileRow(
                        organization_id=org.id,
                        billing_name=org.name,
                        payment_method="manual",
                    )
                )
        db.commit()

        owner_email = (
            os.getenv("PLATFORM_OWNER_EMAIL", "platform_owner@chawasmart.local").strip().lower()
        )
        owner_password = os.getenv("PLATFORM_OWNER_PASSWORD", "PlatformOwner1!")
        if not db.query(PlatformUserRow).filter_by(email=owner_email).first():
            db.add(
                PlatformUserRow(
                    email=owner_email,
                    full_name="Platform Owner",
                    password_hash=_pw_hash(owner_password),
                    platform_role="platform_owner",
                    is_active=True,
                    mfa_enabled=False,
                )
            )
            db.commit()


def migrate_erp_foundation():
    """Ensure erp foundation columns are present on existing tables."""
    with engine.begin() as conn:
        # 1. products column check
        if _table_exists(conn, "products"):
            cols = _table_columns(conn, "products")
            if "product_type" not in cols:
                conn.execute(text('ALTER TABLE "products" ADD COLUMN product_type VARCHAR(50) DEFAULT \'storable\''))
                conn.execute(text("UPDATE products SET product_type = 'storable' WHERE product_type IS NULL"))
            if "service_definition_json" not in cols:
                conn.execute(text('ALTER TABLE "products" ADD COLUMN service_definition_json TEXT DEFAULT \'{}\''))
            if "stock_bucket" not in cols:
                conn.execute(text("ALTER TABLE \"products\" ADD COLUMN stock_bucket VARCHAR(20) DEFAULT 'sales'"))
                conn.execute(text("UPDATE products SET stock_bucket = 'sales' WHERE stock_bucket IS NULL"))

        # 2. invoices column check
        if _table_exists(conn, "invoices"):
            cols = _table_columns(conn, "invoices")
            if "customer_id" not in cols:
                conn.execute(text('ALTER TABLE "invoices" ADD COLUMN customer_id INTEGER DEFAULT NULL'))
            if "amount_paid" not in cols:
                conn.execute(text('ALTER TABLE "invoices" ADD COLUMN amount_paid FLOAT DEFAULT 0.0'))

        # 3. sales column check
        if _table_exists(conn, "sales"):
            cols = _table_columns(conn, "sales")
            if "customer_id" not in cols:
                conn.execute(text('ALTER TABLE "sales" ADD COLUMN customer_id INTEGER DEFAULT NULL'))
            if "invoice_id" not in cols:
                conn.execute(text('ALTER TABLE "sales" ADD COLUMN invoice_id INTEGER DEFAULT NULL'))


def ensure_product_service_definition_column():
    """Additive products.service_definition_json for service BOM / labour estimates."""
    with engine.begin() as conn:
        if not _table_exists(conn, "products"):
            return
        cols = _table_columns(conn, "products")
        if "service_definition_json" not in cols:
            conn.execute(text('ALTER TABLE "products" ADD COLUMN service_definition_json TEXT DEFAULT \'{}\''))


def ensure_product_stock_bucket_column():
    """Additive products.stock_bucket: sales | materials (default sales)."""
    with engine.begin() as conn:
        if not _table_exists(conn, "products"):
            return
        cols = _table_columns(conn, "products")
        if "stock_bucket" not in cols:
            conn.execute(
                text("ALTER TABLE \"products\" ADD COLUMN stock_bucket VARCHAR(20) DEFAULT 'sales'")
            )
            conn.execute(text("UPDATE products SET stock_bucket = 'sales' WHERE stock_bucket IS NULL"))


def ensure_expense_business_line_column():
    """Additive expenses.business_line: inventory | service | shared (default shared)."""
    with engine.begin() as conn:
        if not _table_exists(conn, "expenses"):
            return
        cols = _table_columns(conn, "expenses")
        if "business_line" not in cols:
            conn.execute(
                text(
                    "ALTER TABLE \"expenses\" ADD COLUMN business_line VARCHAR(20) "
                    "DEFAULT 'shared' NOT NULL"
                )
            )
            conn.execute(
                text("UPDATE expenses SET business_line = 'shared' WHERE business_line IS NULL")
            )


def ensure_job_card_workflow_column():
    """Additive service_job_cards.workflow_json for industry process stage/checklist."""
    with engine.begin() as conn:
        if not _table_exists(conn, "service_job_cards"):
            return
        cols = _table_columns(conn, "service_job_cards")
        if "workflow_json" not in cols:
            conn.execute(text('ALTER TABLE "service_job_cards" ADD COLUMN workflow_json TEXT DEFAULT \'{}\''))


def ensure_business_platform_tables():
    """Additive platform capability tables (resources, schedule, approvals, custom fields)."""
    from database.db import (
        Base,
        PlatformApprovalRequestRow,
        PlatformCustomFieldValueRow,
        PlatformResourceRow,
        PlatformScheduledEventRow,
    )

    _ = (
        PlatformResourceRow,
        PlatformScheduledEventRow,
        PlatformApprovalRequestRow,
        PlatformCustomFieldValueRow,
    )
    Base.metadata.create_all(
        bind=engine,
        tables=[
            PlatformResourceRow.__table__,
            PlatformScheduledEventRow.__table__,
            PlatformApprovalRequestRow.__table__,
            PlatformCustomFieldValueRow.__table__,
        ],
    )


def ensure_service_job_card_tables():
    """Additive create for service job card tables (no drops/renames)."""
    from database.db import Base, ServiceJobCardLineRow, ServiceJobCardRow

    # Touch model refs so metadata includes them even if import order changes.
    _ = (ServiceJobCardRow, ServiceJobCardLineRow)
    Base.metadata.create_all(
        bind=engine,
        tables=[
            ServiceJobCardRow.__table__,
            ServiceJobCardLineRow.__table__,
        ],
    )
