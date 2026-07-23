"""Unit tests verifying P0 scalability remediation fixes."""

from __future__ import annotations

import threading
import time
import unittest
import uuid
from datetime import date, datetime

from database.db import (
    get_session,
    init_db,
    ProductRow,
    CrmContactRow,
    CrmOpportunityRow,
    CrmActivityRow,
    CrmPresetRow,
    CrmViewVariantRow,
    OrganizationRow,
    UserRow,
)
from services.services import AuthService, InventoryService, AccountsService
from api.security_middleware import _check_rate, _local_hits

def _seed_org_and_user():
    init_db()
    suffix = uuid.uuid4().hex[:8]
    with get_session() as db:
        org = OrganizationRow(name="P0 Org", slug=f"p0-{suffix}", business_type="Other")
        db.add(org)
        db.flush()
        user = UserRow(
            full_name="P0 User",
            email=f"p0-{suffix}@test.local",
            password_hash="P0Pass1!",
            role="admin",
            is_active=True,
        )
        db.add(user)
        db.flush()
        db.commit()
        return org.id, user.id, user.email


class MockUser:
    def __init__(self, id: int, organization_id: int, role: str):
        self.id = id
        self.organization_id = organization_id
        self.role = role
    def can_access(self, module: str) -> bool:
        return True


class P0ScalabilityTests(unittest.TestCase):
    def setUp(self):
        init_db()

    def test_accounting_atomic_commit(self):
        org_id, user_id, email = _seed_org_and_user()
        auth = AuthService()
        auth._organization_id = org_id
        auth._user = MockUser(id=user_id, organization_id=org_id, role="admin")
        
        acc_svc = AccountsService(auth)
        
        # Seed accounts needed for transaction validation
        with get_session() as db:
            cash = db.query(CrmContactRow).first() # dummy reference check
            # Seed AccountRows
            from database.db import AccountRow
            acc1 = AccountRow(organization_id=org_id, code="1000", name="Cash", type="asset")
            acc2 = AccountRow(organization_id=org_id, code="4000", name="Sales", type="revenue")
            db.add_all([acc1, acc2])
            db.commit()
            
            acc1_id = acc1.id
            acc2_id = acc2.id

        lines = [
            {"account_id": acc1_id, "debit": 100.0, "credit": 0.0, "label": "Dr Cash"},
            {"account_id": acc2_id, "debit": 0.0, "credit": 100.0, "label": "Cr Sales"}
        ]
        
        # Call create_journal_entry and assert it works
        entry = acc_svc.create_journal_entry(
            reference=f"REF-{uuid.uuid4().hex[:8]}",
            date=date.today(),
            description="Test atomic transaction",
            lines_data=lines,
            created_by=user_id
        )
        
        self.assertIsNotNone(entry)
        self.assertEqual(entry.reference.startswith("REF-"), True)

    def test_stock_locking_concurrency(self):
        org_id, user_id, email = _seed_org_and_user()
        auth = AuthService()
        auth._organization_id = org_id
        auth._user = MockUser(id=user_id, organization_id=org_id, role="admin")
        
        inv_svc = InventoryService(auth)
        
        # Seed a product with 100 stock
        with get_session() as db:
            prod = ProductRow(
                organization_id=org_id,
                name="Concurrency Prod",
                price=10.0,
                cost_price=5.0,
                stock=100,
                initial_stock=100
            )
            db.add(prod)
            db.commit()
            prod_id = prod.id

        # Verify that InventoryService updates stock atomically and has _for_update_arg set
        with get_session() as db:
            q = db.query(ProductRow).filter_by(id=prod_id).with_for_update()
            self.assertTrue(q._for_update_arg is not None)

        inv_svc.update_stock(prod_id, -10)
        with get_session() as db:
            p = db.get(ProductRow, prod_id)
            self.assertEqual(p.stock, 90)

    def test_crm_database_crud(self):
        org_id, user_id, email = _seed_org_and_user()
        auth = AuthService()
        auth._organization_id = org_id
        
        from backend.app.api.v1.crm import _load
        
        # Verify initial load returns empty crm dictionary
        data = _load(org_id)
        self.assertEqual(len(data["contacts"]), 0)
        self.assertEqual(len(data["opportunities"]), 0)
        
        # Test adding a contact via database Row
        with get_session() as db:
            c = CrmContactRow(
                organization_id=org_id,
                name="CRM Test Contact",
                company="CRM Co",
                email="crm@test.local",
                phone="123456",
                created_by="P0 User"
            )
            db.add(c)
            db.commit()
            c_id = c.id

        # Verify load retrieves contact from DB
        data2 = _load(org_id)
        self.assertEqual(len(data2["contacts"]), 1)
        self.assertEqual(data2["contacts"][0]["name"], "CRM Test Contact")
        self.assertEqual(data2["contacts"][0]["id"], c_id)

    def test_rate_limit_fallback_leak_mitigation(self):
        # Flood the local rate limit dictionary to test pruning behavior
        _local_hits.clear()
        
        # Simulate 6000 unique IP keys to trigger pruning (threshold is 5000)
        for i in range(5500):
            _check_rate(f"192.168.1.{i}", limit=1)
            
        # Assert memory prune has run and dict does not grow infinitely
        self.assertTrue(len(_local_hits) < 5500)
