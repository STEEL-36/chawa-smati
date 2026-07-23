"""Unit tests verifying P1 scalability remediation optimizations."""

from __future__ import annotations

import unittest
import uuid
from datetime import date, datetime

from database.db import (
    get_session,
    init_db,
    engine,
    AccountRow,
    JournalEntryRow,
    JournalLineRow,
    BillRow,
    BankAccountRow,
    BankTransactionRow,
    ProductRow,
)
from database.migrations import ensure_performance_indexes
from utils.pagination import Page
from services.services import AuthService, AccountsService, InventoryService

def _seed_org_user():
    init_db()
    suffix = uuid.uuid4().hex[:8]
    with get_session() as db:
        from database.db import OrganizationRow, UserRow
        org = OrganizationRow(name="P1 Org", slug=f"p1-{suffix}", business_type="Other")
        db.add(org)
        db.flush()
        user = UserRow(
            full_name="P1 User",
            email=f"p1-{suffix}@test.local",
            password_hash="x",
            role="admin",
            is_active=True,
        )
        db.add(user)
        db.flush()
        db.commit()
        return org.id, user.id


class MockUser:
    def __init__(self, id: int, organization_id: int, role: str):
        self.id = id
        self.organization_id = organization_id
        self.role = role
    def can_access(self, module: str) -> bool:
        return True


class P1ScalabilityTests(unittest.TestCase):
    def setUp(self):
        init_db()
        ensure_performance_indexes()

    def test_database_indexes_migration(self):
        # Verify that all performance indexes defined in P1 are successfully registered
        # Retrieve indexes from SQLite/PostgreSQL connection inspect
        from sqlalchemy import inspect
        inspector = inspect(engine)
        
        # Verify journal_lines indexes
        jl_indexes = [idx["name"] for idx in inspector.get_indexes("journal_lines")]
        self.assertTrue("ix_journal_lines_entry" in jl_indexes)
        self.assertTrue("ix_journal_lines_account" in jl_indexes)
        
        # Verify invoice_lines indexes
        il_indexes = [idx["name"] for idx in inspector.get_indexes("invoice_lines")]
        self.assertTrue("ix_invoice_lines_invoice" in il_indexes)
        self.assertTrue("ix_invoice_lines_product" in il_indexes)

    def test_pl_sheet_single_query_aggregation(self):
        org_id, user_id = _seed_org_user()
        auth = AuthService()
        auth._organization_id = org_id
        auth._user = MockUser(user_id, org_id, "admin")
        
        acc_svc = AccountsService(auth)
        
        with get_session() as db:
            rev_acc = AccountRow(organization_id=org_id, code="4001", name="Revenue Account", type="revenue")
            exp_acc = AccountRow(organization_id=org_id, code="5001", name="Expense Account", type="expense")
            asset_acc = AccountRow(organization_id=org_id, code="1001", name="Asset Account", type="asset")
            db.add_all([rev_acc, exp_acc, asset_acc])
            db.commit()
            
            # Create a journal entry
            entry1 = JournalEntryRow(organization_id=org_id, reference="JE-001", date=date.today(), description="Seed lines")
            db.add(entry1)
            db.flush()
            
            # Debit asset 150, Credit revenue 150
            l1 = JournalLineRow(entry_id=entry1.id, account_id=asset_acc.id, debit=150.0, credit=0.0)
            l2 = JournalLineRow(entry_id=entry1.id, account_id=rev_acc.id, debit=0.0, credit=150.0)
            
            # Create another entry for expense
            entry2 = JournalEntryRow(organization_id=org_id, reference="JE-002", date=date.today(), description="Seed exp")
            db.add(entry2)
            db.flush()
            
            # Debit expense 50, Credit asset 50
            l3 = JournalLineRow(entry_id=entry2.id, account_id=exp_acc.id, debit=50.0, credit=0.0)
            l4 = JournalLineRow(entry_id=entry2.id, account_id=asset_acc.id, debit=0.0, credit=50.0)
            
            db.add_all([l1, l2, l3, l4])
            db.commit()

        # Call P&L and Balance Sheet
        pl = acc_svc.profit_and_loss()
        self.assertEqual(pl["revenue"], 150.0)
        self.assertEqual(pl["expenses"], 50.0)
        self.assertEqual(pl["net"], 100.0)
        
        bs = acc_svc.balance_sheet()
        self.assertEqual(bs["assets"], 100.0) # 150 Debit - 50 Credit
        self.assertEqual(bs["equity"], 0.0)

    def test_api_list_pagination(self):
        org_id, user_id = _seed_org_user()
        auth = AuthService()
        auth._organization_id = org_id
        auth._user = MockUser(user_id, org_id, "admin")
        
        acc_svc = AccountsService(auth)
        inv_svc = InventoryService(auth)
        
        # 1. Seed journal entries
        with get_session() as db:
            e1 = JournalEntryRow(organization_id=org_id, reference="JE-1", date=date.today(), description="E1")
            e2 = JournalEntryRow(organization_id=org_id, reference="JE-2", date=date.today(), description="E2")
            e3 = JournalEntryRow(organization_id=org_id, reference="JE-3", date=date.today(), description="E3")
            db.add_all([e1, e2, e3])
            
            # Seed bills
            b1 = BillRow(organization_id=org_id, bill_number="B-1", vendor_name="V1", amount=10.0, status="unpaid")
            b2 = BillRow(organization_id=org_id, bill_number="B-2", vendor_name="V2", amount=20.0, status="unpaid")
            b3 = BillRow(organization_id=org_id, bill_number="B-3", vendor_name="V3", amount=30.0, status="unpaid")
            db.add_all([b1, b2, b3])
            
            # Seed bank account & transactions
            ba = BankAccountRow(organization_id=org_id, name="Bank A", bank_name="Bank", account_no="123", balance=100.0)
            db.add(ba)
            db.flush()
            
            tx1 = BankTransactionRow(organization_id=org_id, bank_account_id=ba.id, date=date.today(), description="Tx 1", amount=10.0, type="credit")
            tx2 = BankTransactionRow(organization_id=org_id, bank_account_id=ba.id, date=date.today(), description="Tx 2", amount=20.0, type="debit")
            tx3 = BankTransactionRow(organization_id=org_id, bank_account_id=ba.id, date=date.today(), description="Tx 3", amount=30.0, type="credit")
            db.add_all([tx1, tx2, tx3])
            
            # Seed products
            p1 = ProductRow(organization_id=org_id, name="Product Apple", price=10.0, cost_price=5.0, stock=100)
            p2 = ProductRow(organization_id=org_id, name="Product Banana", price=20.0, cost_price=10.0, stock=200)
            p3 = ProductRow(organization_id=org_id, name="Product Cherry", price=30.0, cost_price=15.0, stock=300)
            db.add_all([p1, p2, p3])
            
            db.commit()
            bank_id = ba.id

        # Test Journals Pagination
        raw_je = acc_svc.get_journal_entries()
        self.assertEqual(isinstance(raw_je, list), True)
        self.assertEqual(len(raw_je), 3)
        
        pag_je = acc_svc.get_journal_entries(page=1, page_size=2)
        self.assertEqual(isinstance(pag_je, Page), True)
        self.assertEqual(pag_je.total, 3)
        self.assertEqual(len(pag_je.items), 2)

        # Test Bills Pagination
        raw_b = acc_svc.get_bills()
        self.assertEqual(isinstance(raw_b, list), True)
        
        pag_b = acc_svc.get_bills(page=1, page_size=2)
        self.assertEqual(isinstance(pag_b, Page), True)
        self.assertEqual(pag_b.total, 3)
        self.assertEqual(len(pag_b.items), 2)

        # Test Bank Transactions Pagination
        raw_tx = acc_svc.get_transactions(bank_id)
        self.assertEqual(isinstance(raw_tx, list), True)
        
        pag_tx = acc_svc.get_transactions(bank_id, page=1, page_size=2)
        self.assertEqual(isinstance(pag_tx, Page), True)
        self.assertEqual(pag_tx.total, 3)
        self.assertEqual(len(pag_tx.items), 2)

        # Test Search Product Pagination
        raw_sp = inv_svc.search_products(query="Product")
        self.assertEqual(isinstance(raw_sp, list), True)
        
        pag_sp = inv_svc.search_products(query="Product", page=1, page_size=2)
        self.assertEqual(isinstance(pag_sp, Page), True)
        self.assertEqual(pag_sp.total, 3)
        self.assertEqual(len(pag_sp.items), 2)
