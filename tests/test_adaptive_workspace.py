"""Adaptive Workspace — production-safe regression tests."""

from __future__ import annotations

import unittest
import uuid

from database.db import OrganizationRow, UserRow, get_session, init_db
from services.services import AuthService, InventoryService, SalesService
from utils.org_settings import (
    WORKSPACE_DEFAULTS,
    apply_workspace_template,
    get_services_flags,
    get_workspace_config,
    get_workspace_pack,
    resolve_workspace_config,
    template_for_workspace,
    workspace_api_payload,
)
from utils.workspace_templates import DEFAULT_TERMINOLOGY, resolve_industry_pack


def _seed_org_and_user():
    init_db()
    suffix = uuid.uuid4().hex[:8]
    with get_session() as db:
        org = OrganizationRow(name="WS Org", slug=f"ws-{suffix}", business_type="Retail")
        db.add(org)
        db.flush()
        user = UserRow(
            full_name="WS User",
            email=f"ws-{suffix}@test.local",
            password_hash="WsPass1!",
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


class AdaptiveWorkspaceTests(unittest.TestCase):
    def setUp(self):
        init_db()

    def test_missing_workspace_resolves_retail(self):
        org_id, _, _ = _seed_org_and_user()
        cfg = get_workspace_config(org_id)
        self.assertEqual(cfg["mode"], "retail")
        self.assertEqual(cfg["inventory_mode"], "sales")
        self.assertIsNone(cfg["industry"])
        self.assertEqual(cfg["source"], "legacy_default")
        flags = get_services_flags(org_id)
        self.assertFalse(flags["catalog"])
        self.assertFalse(flags["job_cards"])

    def test_retail_pack_identical_labels(self):
        """Existing tenants must get default English terminology (no industry remaps)."""
        org_id, _, _ = _seed_org_and_user()
        pack = get_workspace_pack(org_id)
        self.assertEqual(pack["terminology"], DEFAULT_TERMINOLOGY)
        self.assertEqual(pack["nav"]["hide"], [])
        self.assertEqual(pack["nav"]["labels"], {})
        self.assertEqual(pack["inventory_mode"], "sales")
        payload = workspace_api_payload(org_id)
        self.assertEqual(payload["mode"], "retail")
        self.assertEqual(payload["terminology"]["customer"], "Customer")
        self.assertEqual(payload["terminology"]["inventory"], "Inventory")

    def test_garage_pack_terminology_and_inventory(self):
        org_id, _, _ = _seed_org_and_user()
        apply_workspace_template(org_id, "service", "garage", source="admin")
        pack = get_workspace_pack(org_id)
        self.assertEqual(pack["terminology"]["customer"], "Vehicle Owner")
        self.assertEqual(pack["terminology"]["job_card"], "Repair Order")
        self.assertEqual(pack["inventory_mode"], "internal")
        self.assertIn("crm", pack["nav"]["labels"])
        self.assertFalse(pack["workflow"].get("show_purchasing_widgets"))

    def test_salon_and_consultancy_packs(self):
        salon = resolve_industry_pack("salon", "service")
        self.assertEqual(salon["terminology"]["customer"], "Client")
        self.assertEqual(salon["inventory_mode"], "internal")
        self.assertTrue(salon["workflow"].get("commission_hint"))

        cons = resolve_industry_pack("consultancy", "service")
        self.assertEqual(cons["inventory_mode"], "none")
        self.assertIn("inventory", cons["nav"]["hide"])

        hospital = resolve_industry_pack("hospital", "service")
        self.assertEqual(hospital["terminology"]["customer"], "Patient")
        isp = resolve_industry_pack("telecommunications_isp", "service")
        self.assertEqual(isp["terminology"]["job_card"], "Installation")

    def test_resolve_workspace_invalid_falls_back(self):
        cfg = resolve_workspace_config({"mode": "nope", "inventory_mode": "weird"})
        self.assertEqual(cfg["mode"], "retail")
        self.assertEqual(cfg["inventory_mode"], "sales")
        self.assertEqual(cfg, {**WORKSPACE_DEFAULTS, **cfg})

    def test_template_retail(self):
        t = template_for_workspace("retail")
        self.assertFalse(t["catalog"])
        self.assertFalse(t["job_cards"])
        self.assertEqual(t["inventory_mode"], "sales")

    def test_template_consultancy(self):
        t = template_for_workspace("service", "consultancy")
        self.assertTrue(t["catalog"])
        self.assertFalse(t["job_cards"])
        self.assertEqual(t["inventory_mode"], "none")

    def test_template_garage(self):
        t = template_for_workspace("service", "garage")
        self.assertTrue(t["catalog"])
        self.assertTrue(t["job_cards"])
        self.assertEqual(t["inventory_mode"], "internal")

    def test_template_hybrid_garage(self):
        t = template_for_workspace("hybrid", "garage")
        self.assertTrue(t["catalog"])
        self.assertTrue(t["job_cards"])
        self.assertEqual(t["inventory_mode"], "sales")

    def test_hybrid_printing_keeps_inventory_label(self):
        """Hybrid merchants sell products — nav/terminology must say Inventory, not Materials."""
        service = resolve_industry_pack("printing_branding", "service")
        self.assertEqual(service["terminology"]["inventory"], "Materials Store")
        self.assertEqual(service["nav"]["labels"].get("inventory"), "Materials")

        hybrid = resolve_industry_pack("printing_branding", "hybrid")
        self.assertEqual(hybrid["inventory_mode"], "sales")
        self.assertEqual(hybrid["terminology"]["inventory"], "Inventory")
        self.assertEqual(hybrid["terminology"]["product"], "Product")
        self.assertEqual(hybrid["terminology"]["product_plural"], "Products")
        self.assertEqual(hybrid["terminology"].get("materials"), "Materials")
        self.assertEqual(hybrid["nav"]["labels"].get("inventory"), "Inventory")
        self.assertEqual(hybrid["nav"]["labels"].get("materials"), "Materials")
        self.assertTrue(hybrid["workflow"].get("split_stock_nav"))
        self.assertNotIn("inventory", hybrid["nav"].get("hide") or [])
        # Service-side labels still industry-adapted
        self.assertEqual(hybrid["nav"]["labels"].get("services"), "Production Jobs")

    def test_retail_pack_no_split_stock_nav(self):
        retail = resolve_industry_pack(None, "retail")
        self.assertFalse(retail.get("workflow", {}).get("split_stock_nav"))
        self.assertNotIn("materials", retail.get("nav", {}).get("labels") or {})

    def test_stock_bucket_defaults_sales_and_filters(self):
        org_id, user_id, _ = _seed_org_and_user()
        auth = AuthService()
        auth._organization_id = org_id
        auth._user = MockUser(id=user_id, organization_id=org_id, role="admin")
        inv = InventoryService(auth)
        sale = inv.add_product("Sellable", 10.0, 4.0, 5, 1)
        mat = inv.add_product("Ink Roll", 5.0, 2.0, 20, 2, stock_bucket="materials")
        self.assertEqual(getattr(sale, "stock_bucket", None) or "sales", "sales")
        self.assertEqual(mat.stock_bucket, "materials")
        sales_page = inv.get_page(page=1, page_size=50, stock_bucket="sales")
        mat_page = inv.get_page(page=1, page_size=50, stock_bucket="materials")
        sales_names = {p.name for p in sales_page.items}
        mat_names = {p.name for p in mat_page.items}
        self.assertIn("Sellable", sales_names)
        self.assertNotIn("Ink Roll", sales_names)
        self.assertIn("Ink Roll", mat_names)
        self.assertNotIn("Sellable", mat_names)
        excluded = inv.get_page(page=1, page_size=50, exclude_materials=True)
        excluded_names = {p.name for p in excluded.items}
        self.assertIn("Sellable", excluded_names)
        self.assertNotIn("Ink Roll", excluded_names)
        svc = inv.add_product("Install", 50.0, 0.0, 0, 0, product_type="service", stock_bucket="materials")
        self.assertEqual(svc.stock_bucket, "sales")

    def test_apply_workspace_template_persists(self):
        org_id, _, _ = _seed_org_and_user()
        apply_workspace_template(org_id, "service", "consultancy", source="onboarding")
        cfg = get_workspace_config(org_id)
        self.assertEqual(cfg["mode"], "service")
        self.assertEqual(cfg["industry"], "consultancy")
        self.assertEqual(cfg["inventory_mode"], "none")
        self.assertEqual(cfg["source"], "onboarding")
        flags = get_services_flags(org_id)
        self.assertTrue(flags["catalog"])
        self.assertFalse(flags["job_cards"])

    def test_create_workspace_without_mode_keeps_retail_equivalent(self):
        """Old clients omit workspace_mode → no services flags, resolver still retail."""
        init_db()
        suffix = uuid.uuid4().hex[:8]
        from services.services import _pw_hash

        with get_session() as db:
            user = UserRow(
                full_name="Legacy Onboard",
                email=f"leg-{suffix}@test.local",
                password_hash=_pw_hash("LegacyPass1!"),
                role="admin",
                is_active=True,
            )
            db.add(user)
            db.commit()

        auth2 = AuthService()
        auth2.login(f"leg-{suffix}@test.local", "LegacyPass1!")
        profile = auth2.create_workspace("Legacy Shop", "Retail", "USD", 16.0)
        self.assertIsNotNone(profile)
        oid = auth2.organization_id
        self.assertTrue(oid)
        cfg = get_workspace_config(oid)
        self.assertEqual(cfg["mode"], "retail")
        flags = get_services_flags(oid)
        self.assertFalse(flags["catalog"])

    def test_create_workspace_with_service_mode(self):
        init_db()
        suffix = uuid.uuid4().hex[:8]
        from services.services import _pw_hash

        with get_session() as db:
            user = UserRow(
                full_name="Svc Onboard",
                email=f"svc-{suffix}@test.local",
                password_hash=_pw_hash("SvcPass1!"),
                role="admin",
                is_active=True,
            )
            db.add(user)
            db.commit()

        auth = AuthService()
        auth.login(f"svc-{suffix}@test.local", "SvcPass1!")
        auth.create_workspace(
            "Consult Co",
            "Services",
            "USD",
            16.0,
            workspace_mode="service",
            industry="consultancy",
        )
        oid = auth.organization_id
        cfg = get_workspace_config(oid)
        self.assertEqual(cfg["mode"], "service")
        self.assertEqual(cfg["inventory_mode"], "none")
        flags = get_services_flags(oid)
        self.assertTrue(flags["catalog"])

    def test_legacy_retail_sale_unchanged_after_resolver(self):
        """Storable POS still works when workspace is default retail."""
        org_id, user_id, _ = _seed_org_and_user()
        auth = AuthService()
        auth._organization_id = org_id
        auth._user = MockUser(id=user_id, organization_id=org_id, role="admin")
        self.assertEqual(get_workspace_config(org_id)["mode"], "retail")

        inv = InventoryService(auth)
        sales = SalesService(inv, auth)
        with get_session() as db:
            from database.db import AccountRow
            for code, name, atype in [("1000", "Cash", "asset"), ("4000", "Sales", "revenue"),
                                        ("1200", "Inv", "asset"), ("5000", "COGS", "expense")]:
                db.add(AccountRow(organization_id=org_id, code=code, name=name, type=atype))
            db.commit()
        p = inv.add_product("Widget", 10.0, 4.0, 5, 1)
        sale = sales.create_sale(p.id, 1)
        self.assertEqual(sale.total_revenue, 10.0)
        self.assertEqual(inv.get_by_id(p.id).stock, 4)

    def test_service_bom_internal_consumption(self):
        """Service sale in internal mode deducts required materials; retail ignores BOM."""
        org_id, user_id, _ = _seed_org_and_user()
        auth = AuthService()
        auth._organization_id = org_id
        auth._user = MockUser(id=user_id, organization_id=org_id, role="admin")
        inv = InventoryService(auth)
        sales = SalesService(inv, auth)
        with get_session() as db:
            from database.db import AccountRow
            for code, name, atype in [
                ("1000", "Cash", "asset"),
                ("4000", "Sales", "revenue"),
                ("1200", "Inv", "asset"),
                ("5000", "COGS", "expense"),
            ]:
                db.add(AccountRow(organization_id=org_id, code=code, name=name, type=atype))
            db.commit()

        oil = inv.add_product("Engine Oil", 20.0, 8.0, 10, 1, product_type="storable")
        svc = inv.add_product("Oil Change", 50.0, 0.0, 0, 0, product_type="service")
        inv.set_service_definition(
            svc.id,
            {"required_materials": [{"product_id": oil.id, "qty": 2}]},
        )

        # Retail / sales inventory: selling service must NOT consume materials
        sales.create_sale(svc.id, 1)
        self.assertEqual(inv.get_by_id(oil.id).stock, 10)

        apply_workspace_template(org_id, "service", "garage", source="admin")
        self.assertEqual(get_workspace_config(org_id)["inventory_mode"], "internal")
        sales.create_sale(svc.id, 1)
        self.assertEqual(inv.get_by_id(oil.id).stock, 8)

    def test_retail_process_disabled(self):
        """Existing retail tenants get disabled empty process — no stage gates."""
        from utils.industry_workflows import can_transition, resolve_industry_process

        org_id, _, _ = _seed_org_and_user()
        pack = get_workspace_pack(org_id)
        proc = pack["process"]
        self.assertFalse(proc["enabled"])
        self.assertEqual(proc["stages"], [])
        self.assertTrue(can_transition(proc, "anything", "whatever"))
        payload = workspace_api_payload(org_id)
        self.assertFalse(payload["process"]["enabled"])

        retail = resolve_industry_process(None, "retail")
        self.assertFalse(retail["enabled"])

    def test_garage_process_transitions_and_job_card(self):
        """Garage workflow validates transitions and maps stages onto job cards."""
        from services.service_job_cards import ServicesJobCardService
        from utils.industry_workflows import can_transition, resolve_industry_process
        from utils.org_settings import set_org_setting

        garage = resolve_industry_process("garage", "service")
        self.assertTrue(garage["enabled"])
        self.assertEqual(garage["initial_stage"], "customer")
        self.assertTrue(can_transition(garage, "customer", "vehicle"))
        self.assertFalse(can_transition(garage, "customer", "invoice"))
        self.assertIn("oil_changed", [c["id"] for c in garage["checklists"]["repair"]])

        org_id, user_id, _ = _seed_org_and_user()
        apply_workspace_template(org_id, "service", "garage", source="admin")
        # Ensure job_cards flag (template should set it)
        flags = get_services_flags(org_id)
        self.assertTrue(flags["job_cards"])

        auth = AuthService()
        auth._organization_id = org_id
        auth._user = MockUser(id=user_id, organization_id=org_id, role="admin")
        jobs = ServicesJobCardService(auth)
        card = jobs.create_job_card(title="Brake job", customer_name="Owner")
        self.assertEqual(card["workflow"]["stage"], "customer")
        self.assertEqual(card["status"], "draft")

        card = jobs.update_job_card(card["id"], workflow_stage="vehicle")
        self.assertEqual(card["workflow"]["stage"], "vehicle")

        with self.assertRaises(ValueError):
            jobs.update_job_card(card["id"], workflow_stage="invoice")

        # Advance along legal path to inspection
        card = jobs.update_job_card(card["id"], workflow_stage="inspection")
        self.assertEqual(card["status"], "scheduled")

        board = jobs.workflow_board()
        self.assertTrue(board["enabled"])
        self.assertGreaterEqual(board["counts"].get("inspection", 0), 1)

    def test_service_definition_workflow_fields(self):
        from utils.service_definitions import parse_service_definition

        d = parse_service_definition(
            {
                "checklist": [{"id": "a", "label": "Step A", "required": True}],
                "required_documents": ["estimate"],
                "approval_required": True,
                "workflow_key": "garage",
                "default_duration_minutes": 45,
            }
        )
        self.assertEqual(d["workflow_key"], "garage")
        self.assertTrue(d["approval_required"])
        self.assertEqual(d["estimated_duration_minutes"], 45.0)
        self.assertEqual(d["checklist"][0]["id"], "a")


if __name__ == "__main__":
    unittest.main()
