"""Tests for token-based inventory transfer system."""

from __future__ import annotations

import os
import tempfile
import unittest
from datetime import datetime, timedelta

os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("BIZTRACK_ENV", "test")

from database.db import (  # noqa: E402
    OrganizationRow,
    OrganizationMemberRow,
    ProductRow,
    UserRow,
    init_db,
    get_session,
)
from models.models import ROLE_ACCESS  # noqa: E402
from services.services import AuthService, InventoryService
from services.transfer_token_service import TransferTokenService
from utils.transfer_token import generate_transfer_token, normalize_transfer_token


def _seed_orgs():
    init_db()
    with get_session() as db:
        from sqlalchemy import text
        db.execute(text("PRAGMA foreign_keys = OFF"))
        db.query(ProductRow).delete()
        db.query(OrganizationMemberRow).delete()
        db.query(UserRow).delete()
        db.query(OrganizationRow).delete()
        db.commit()
        db.execute(text("PRAGMA foreign_keys = ON"))
        r = OrganizationRow(name="Receiver Co", slug="receiver", is_active=True)
        s = OrganizationRow(name="Supplier Co", slug="supplier", is_active=True)
        db.add(r)
        db.add(s)
        db.flush()
        for org, email, role in [
            (r, "recv@test.com", "admin"),
            (s, "supp@test.com", "admin"),
        ]:
            u = UserRow(email=email, full_name=email, password_hash="x", is_active=True)
            db.add(u)
            db.flush()
            db.add(OrganizationMemberRow(organization_id=org.id, user_id=u.id, role=role, is_active=True))
            if org == r:
                db.add(ProductRow(organization_id=org.id, name="Widget", price=10, cost_price=5, stock=0))
            else:
                db.add(ProductRow(organization_id=org.id, name="Widget", price=10, cost_price=5, stock=50))
        db.commit()


class _MockAuth:
    def __init__(self, user, organization_id: int):
        self._user = user
        self.organization_id = organization_id

    @property
    def current_user(self):
        return self._user


def _auth(email: str) -> _MockAuth:
    with get_session() as db:
        u = db.query(UserRow).filter_by(email=email).first()
        mem = db.query(OrganizationMemberRow).filter_by(user_id=u.id, is_active=True).first()
        u.role = mem.role
        allowed = ROLE_ACCESS.get(mem.role, ["dashboard", "settings"])
        u.can_access = lambda module, _allowed=allowed: module in _allowed
        return _MockAuth(u, mem.organization_id)


class TransferTokenTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _seed_orgs()

    def test_token_format(self):
        token = generate_transfer_token()
        self.assertTrue(token.startswith("TRF-"))
        self.assertEqual(normalize_transfer_token(token), token)

    def test_full_transfer_lifecycle(self):
        recv_auth = _auth("recv@test.com")
        supp_auth = _auth("supp@test.com")
        recv_svc = TransferTokenService(recv_auth, InventoryService(recv_auth))
        supp_svc = TransferTokenService(supp_auth, InventoryService(supp_auth))

        with get_session() as db:
            prod = db.query(ProductRow).filter_by(organization_id=recv_auth.organization_id, name="Widget").first()

        req = recv_svc.create_stock_request(
            lines=[{"product_id": prod.id, "quantity": 10}],
            notes="Need stock",
            branch="Main",
        )
        self.assertEqual(req["status"], "draft")

        tok = recv_svc.generate_token(req["id"], ttl_hours=24)
        self.assertIsNotNone(tok["token"])
        self.assertIn("qr_url", tok)

        preview = supp_svc.validate_token(tok["token"])
        self.assertEqual(preview["receiving_business_name"], "Receiver Co")
        self.assertEqual(len(preview["items"]), 1)

        with get_session() as db:
            src = db.query(ProductRow).filter_by(organization_id=supp_auth.organization_id, name="Widget").first()

        dispatched = supp_svc.dispatch_transfer(
            req["id"],
            lines=[{"item_id": preview["items"][0]["id"], "quantity": 10, "from_product_id": src.id}],
        )
        self.assertEqual(dispatched["status"], "dispatched")

        with get_session() as db:
            src_after = db.get(ProductRow, src.id)
            self.assertEqual(src_after.stock, 40)

        received = recv_svc.receive_transfer(req["id"], action="accept")
        self.assertEqual(received["status"], "received")

        with get_session() as db:
            dest = db.query(ProductRow).filter_by(organization_id=recv_auth.organization_id, name="Widget").first()
            self.assertEqual(dest.stock, 10)

        audit = recv_svc.get_audit_trail(req["id"])
        actions = {a["action"] for a in audit}
        self.assertIn("request.created", actions)
        self.assertIn("token.generated", actions)
        self.assertIn("transfer.received", actions)

    def test_partial_dispatch_and_receive(self):
        recv_auth = _auth("recv@test.com")
        supp_auth = _auth("supp@test.com")
        recv_svc = TransferTokenService(recv_auth, InventoryService(recv_auth))
        supp_svc = TransferTokenService(supp_auth, InventoryService(supp_auth))

        with get_session() as db:
            prod = db.query(ProductRow).filter_by(organization_id=recv_auth.organization_id, name="Widget").first()
            src = db.query(ProductRow).filter_by(organization_id=supp_auth.organization_id, name="Widget").first()

        req = recv_svc.create_stock_request(lines=[{"product_id": prod.id, "quantity": 10}])
        tok = recv_svc.generate_token(req["id"])
        preview = supp_svc.validate_token(tok["token"])

        dispatched = supp_svc.dispatch_transfer(
            req["id"],
            lines=[{"item_id": preview["items"][0]["id"], "quantity": 6, "from_product_id": src.id}],
        )
        self.assertEqual(dispatched["status"], "partially_fulfilled")

        with get_session() as db:
            dest_before = db.query(ProductRow).filter_by(organization_id=recv_auth.organization_id, name="Widget").first()
            stock_before = int(dest_before.stock)
            src_before = db.get(ProductRow, src.id)
            src_stock_before = int(src_before.stock)

        received = recv_svc.receive_transfer(
            req["id"],
            lines=[{"item_id": preview["items"][0]["id"], "quantity": 4}],
        )
        self.assertEqual(received["status"], "partially_received")

        with get_session() as db:
            dest = db.query(ProductRow).filter_by(organization_id=recv_auth.organization_id, name="Widget").first()
            src_after = db.get(ProductRow, src.id)
            self.assertEqual(dest.stock, stock_before + 4)
            self.assertEqual(src_after.stock, src_stock_before)

    def test_expired_token_rejected(self):
        recv_auth = _auth("recv@test.com")
        supp_auth = _auth("supp@test.com")
        supp_svc = TransferTokenService(supp_auth)

        with get_session() as db:
            from database.db import InventoryTransferRequestRow
            token = generate_transfer_token()
            req = InventoryTransferRequestRow(
                token=token,
                requesting_org_id=recv_auth.organization_id,
                status="requested",
                expires_at=datetime.now() - timedelta(hours=1),
            )
            db.add(req)
            db.commit()

        with self.assertRaises(ValueError):
            supp_svc.validate_token(token)

    def test_destinations_empty(self):
        supp_auth = _auth("supp@test.com")
        inv = InventoryService(supp_auth)
        self.assertEqual(inv.list_transfer_destination_workspaces(), [])

    def test_tenant_isolation_no_org_ids_in_token_preview(self):
        recv_auth = _auth("recv@test.com")
        supp_auth = _auth("supp@test.com")
        recv_svc = TransferTokenService(recv_auth)
        supp_svc = TransferTokenService(supp_auth)

        with get_session() as db:
            prod = db.query(ProductRow).filter_by(organization_id=recv_auth.organization_id, name="Widget").first()

        req = recv_svc.create_stock_request(lines=[{"product_id": prod.id, "quantity": 5}])
        tok = recv_svc.generate_token(req["id"])
        preview = supp_svc.validate_token(tok["token"])

        self.assertNotIn("requesting_org_id", preview)
        self.assertNotIn("supplying_org_id", preview)
        self.assertEqual(preview["receiving_business_name"], "Receiver Co")


if __name__ == "__main__":
    unittest.main()
