"""Configuration-Driven Business Platform — additive; retail zero-change tests."""

from __future__ import annotations

import unittest
import uuid

from database.db import OrganizationRow, UserRow, get_session, init_db
from services.business_platform import BusinessPlatformService
from services.services import AuthService
from utils.business_platform import (
    apply_workflow_override,
    matching_automations,
    normalize_automation_rules,
    normalize_workflow_definition,
)
from utils.industry_workflows import resolve_industry_process
from utils.org_settings import (
    apply_workspace_template,
    get_org_setting,
    get_workspace_pack,
    set_org_setting,
)


def _seed():
    init_db()
    suffix = uuid.uuid4().hex[:8]
    with get_session() as db:
        org = OrganizationRow(name="Plat Org", slug=f"plat-{suffix}", business_type="Retail")
        db.add(org)
        db.flush()
        user = UserRow(
            full_name="Plat Admin",
            email=f"plat-{suffix}@test.local",
            password_hash="PlatPass1!",
            role="admin",
            is_active=True,
        )
        db.add(user)
        db.flush()
        db.commit()
        return org.id, user.id


class MockUser:
    def __init__(self, id: int, organization_id: int, role: str = "admin"):
        self.id = id
        self.organization_id = organization_id
        self.role = role

    def can_access(self, module: str) -> bool:
        return True


class BusinessPlatformTests(unittest.TestCase):
    def setUp(self):
        init_db()

    def test_retail_platform_namespaces_empty(self):
        org_id, _ = _seed()
        for ns in (
            "workflow_definition",
            "automation_rules",
            "custom_field_defs",
            "document_templates",
            "approval_flows",
            "dashboard_layout",
            "business_rules",
        ):
            data = get_org_setting(org_id, ns)
            self.assertIsInstance(data, dict)
        wd = get_org_setting(org_id, "workflow_definition")
        self.assertFalse(wd.get("enabled"))
        pack = get_workspace_pack(org_id)
        self.assertFalse(pack["process"]["enabled"])
        self.assertEqual(pack["process"]["stages"], [])

    def test_workflow_designer_override_merges(self):
        industry = resolve_industry_process("garage", "service")
        self.assertTrue(industry["enabled"])
        defn = normalize_workflow_definition(
            {
                "enabled": True,
                "source": "custom",
                "override": {
                    "label": "Custom Garage",
                    "stages": industry["stages"]
                    + [{"id": "warranty", "label": "Warranty", "optional": True}],
                    "transitions": {
                        **industry["transitions"],
                        "delivery": ["warranty"],
                        "warranty": [],
                    },
                },
            }
        )
        merged = apply_workflow_override(industry, defn)
        self.assertEqual(merged["label"], "Custom Garage")
        ids = [s["id"] for s in merged["stages"]]
        self.assertIn("warranty", ids)
        self.assertTrue(merged.get("designer"))

        # Disabled designer → unchanged
        unchanged = apply_workflow_override(industry, {"enabled": False, "source": "none"})
        self.assertEqual(unchanged["label"], industry["label"])
        self.assertNotIn("designer", unchanged)

    def test_tenant_designer_applied_via_pack(self):
        org_id, user_id = _seed()
        apply_workspace_template(org_id, "service", "garage", source="admin")
        set_org_setting(
            org_id,
            "workflow_definition",
            {
                "enabled": True,
                "source": "custom",
                "override": {"label": "My Garage Flow"},
            },
        )
        pack = get_workspace_pack(org_id)
        self.assertEqual(pack["process"]["label"], "My Garage Flow")
        self.assertTrue(pack["process"]["enabled"])

        auth = AuthService()
        auth._organization_id = org_id
        auth._user = MockUser(user_id, org_id)
        plat = BusinessPlatformService(auth)
        # Reset designer
        plat.save_workflow_definition({"enabled": False, "source": "none", "override": None})
        pack2 = get_workspace_pack(org_id)
        self.assertEqual(pack2["process"]["label"], "Garage Repair")

    def test_automation_engine_matching(self):
        cfg = normalize_automation_rules(
            {
                "rules": [
                    {
                        "id": "r1",
                        "when": "job_completed",
                        "enabled": True,
                        "conditions": [{"field": "status", "op": "eq", "value": "completed"}],
                        "then": [{"action": "send_notification", "params": {"message_key": "done"}}],
                    },
                    {
                        "id": "r2",
                        "when": "job_completed",
                        "enabled": False,
                        "then": [{"action": "generate_invoice"}],
                    },
                ]
            }
        )
        matched = matching_automations(cfg, "job_completed", {"status": "completed"})
        self.assertEqual(len(matched), 1)
        self.assertEqual(matched[0]["id"], "r1")
        none = matching_automations(cfg, "invoice_paid", {})
        self.assertEqual(none, [])

    def test_resources_schedule_approvals_fields(self):
        org_id, user_id = _seed()
        auth = AuthService()
        auth._organization_id = org_id
        auth._user = MockUser(user_id, org_id)
        plat = BusinessPlatformService(auth)

        res = plat.create_resource({"name": "Bay 1", "resource_type": "machine"})
        self.assertEqual(res["name"], "Bay 1")
        self.assertEqual(len(plat.list_resources()), 1)

        ev = plat.create_event(
            {"title": "Oil change booking", "event_type": "appointment", "resource_id": res["id"]}
        )
        self.assertEqual(ev["title"], "Oil change booking")
        self.assertEqual(len(plat.list_events()), 1)

        plat.set_namespace(
            "custom_field_defs",
            {
                "fields": [
                    {"key": "vin", "label": "VIN", "entity_type": "job_card", "field_type": "text"},
                ]
            },
        )
        vals = plat.set_field_values("job_card", 1, {"vin": "ABC123"})
        self.assertEqual(vals.get("vin"), "ABC123")

        plat.set_namespace(
            "approval_flows",
            {"flows": [{"id": "disc", "name": "Discount", "mode": "sequential", "steps": [{"role": "manager"}]}]},
        )
        appr = plat.create_approval({"title": "10% off", "flow_id": "disc", "related_type": "sale"})
        self.assertEqual(appr["status"], "pending")
        decided = plat.decide_approval(appr["id"], "approved")
        self.assertEqual(decided["status"], "approved")

    def test_marketplace_export_import_roundtrip(self):
        org_id, user_id = _seed()
        apply_workspace_template(org_id, "service", "salon", source="admin")
        auth = AuthService()
        auth._organization_id = org_id
        auth._user = MockUser(user_id, org_id)
        plat = BusinessPlatformService(auth)
        plat.set_namespace(
            "automation_rules",
            {
                "rules": [
                    {
                        "id": "a1",
                        "when": "job_completed",
                        "then": [{"action": "send_notification", "params": {"message_key": "done"}}],
                    }
                ]
            },
        )
        bundle = plat.export_bundle()
        self.assertEqual(bundle["format"], "tiba_process_bundle_v1")
        self.assertEqual(bundle["workspace"]["industry"], "salon")

        # Import into a fresh org
        org2, user2 = _seed()
        auth2 = AuthService()
        auth2._organization_id = org2
        auth2._user = MockUser(user2, org2)
        plat2 = BusinessPlatformService(auth2)
        result = plat2.import_bundle(bundle, apply_workspace=True)
        self.assertIn("workspace", result["applied"])
        pack = get_workspace_pack(org2)
        self.assertEqual(pack["process"].get("key"), "salon")
        rules = plat2.get_namespace("automation_rules")
        self.assertEqual(len(rules["rules"]), 1)

    def test_dashboard_layout_noop_when_disabled(self):
        org_id, _ = _seed()
        pack = get_workspace_pack(org_id)
        before = pack["dashboard"]
        set_org_setting(org_id, "dashboard_layout", {"enabled": False, "widgets": ["margin"]})
        pack2 = get_workspace_pack(org_id)
        self.assertEqual(pack2["dashboard"].get("priority"), before.get("priority"))

    def test_delivery_and_document_pdf(self):
        from utils.platform_delivery import deliver_notification, deliver_webhook, list_recent_outbox
        from utils.platform_documents import render_document_pdf

        org_id, user_id = _seed()
        n = deliver_notification(org_id=org_id, user_id=user_id, message_key="test_ping", context={})
        self.assertTrue(n["ok"])
        w = deliver_webhook(org_id=org_id, user_id=user_id, url="", payload={"x": 1})
        self.assertTrue(w["ok"])
        self.assertTrue(list_recent_outbox(5))

        path = render_document_pdf(
            org_id=org_id,
            kind="work_order",
            title="WO-1",
            template={"header": "Shop", "body_html": "Hello {{customer}}", "footer": "End"},
            context={"customer": "Ada"},
            branding={"brand_name": "Test Co"},
        )
        self.assertTrue(path.endswith(".pdf"))
        import os
        self.assertTrue(os.path.isfile(path))

        auth = AuthService()
        auth._organization_id = org_id
        auth._user = MockUser(user_id, org_id)
        plat = BusinessPlatformService(auth)
        plat.set_namespace(
            "document_templates",
            {
                "templates": [
                    {
                        "id": "work_order",
                        "kind": "work_order",
                        "name": "Work Order",
                        "enabled": True,
                        "body_html": "Job for {{customer}}",
                        "use_invoice_pdf_engine": True,
                    }
                ]
            },
        )
        rendered = plat.render_document("work_order", title="WO", context={"customer": "Bob"})
        self.assertTrue(rendered["ok"])
        self.assertTrue(rendered["template_used"])

        results = plat.run_automations(
            "job_completed",
            {"status": "completed"},
        )
        # no rules → empty
        self.assertEqual(results, [])
        plat.set_namespace(
            "automation_rules",
            {
                "rules": [
                    {
                        "id": "n1",
                        "when": "job_completed",
                        "then": [{"action": "send_notification", "params": {"message_key": "done"}}],
                    }
                ]
            },
        )
        results2 = plat.run_automations("job_completed", {})
        self.assertEqual(len(results2), 1)
        self.assertTrue(results2[0].get("ok"))

    def test_non_admin_denied_config_mutations(self):
        from utils.platform_hardening import PlatformPermissionError

        org_id, user_id = _seed()
        auth = AuthService()
        auth._organization_id = org_id
        auth._user = MockUser(user_id, org_id, role="sales")
        plat = BusinessPlatformService(auth)
        with self.assertRaises(PlatformPermissionError):
            plat.set_namespace("automation_rules", {"rules": []})
        with self.assertRaises(PlatformPermissionError):
            plat.export_bundle()
        with self.assertRaises(PlatformPermissionError):
            plat.create_resource({"name": "Bay X"})
        with self.assertRaises(PlatformPermissionError):
            plat.list_outbox()

    def test_manager_can_decide_approval_not_config(self):
        from utils.platform_hardening import PlatformPermissionError

        org_id, user_id = _seed()
        admin = AuthService()
        admin._organization_id = org_id
        admin._user = MockUser(user_id, org_id, role="admin")
        admin_plat = BusinessPlatformService(admin)
        admin_plat.set_namespace(
            "approval_flows",
            {"flows": [{"id": "disc", "name": "Discount", "mode": "sequential", "steps": [{"role": "manager"}]}]},
        )
        appr = admin_plat.create_approval({"title": "5% off", "flow_id": "disc"})

        mgr = AuthService()
        mgr._organization_id = org_id
        mgr._user = MockUser(user_id, org_id, role="manager")
        mgr_plat = BusinessPlatformService(mgr)
        with self.assertRaises(PlatformPermissionError):
            mgr_plat.set_namespace("business_rules", {"rules": []})
        decided = mgr_plat.decide_approval(appr["id"], "approved")
        self.assertEqual(decided["status"], "approved")

    def test_payload_limits_and_oversized_rejected(self):
        from utils.platform_hardening import MAX_RULES, assert_payload_size

        with self.assertRaises(ValueError):
            assert_payload_size({"x": "y" * 300_000}, limit=1000, label="test")

        huge_rules = {
            "rules": [
                {
                    "id": f"r{i}",
                    "when": "job_completed",
                    "then": [{"action": "send_notification", "params": {"message_key": "x"}}],
                }
                for i in range(MAX_RULES + 40)
            ]
        }
        cleaned = normalize_automation_rules(huge_rules)
        self.assertEqual(len(cleaned["rules"]), MAX_RULES)

        org_id, user_id = _seed()
        auth = AuthService()
        auth._organization_id = org_id
        auth._user = MockUser(user_id, org_id)
        plat = BusinessPlatformService(auth)
        with self.assertRaises(ValueError):
            plat.set_namespace("automation_rules", {"rules": [{"pad": "z" * 300_000}]})

    def test_platform_mutations_are_audited(self):
        from database.db import AuditLogRow

        org_id, user_id = _seed()
        auth = AuthService()
        auth._organization_id = org_id
        auth._user = MockUser(user_id, org_id)
        plat = BusinessPlatformService(auth)
        plat.set_namespace(
            "automation_rules",
            {
                "rules": [
                    {
                        "id": "a1",
                        "when": "job_completed",
                        "then": [{"action": "send_notification", "params": {"message_key": "done"}}],
                    }
                ]
            },
        )
        plat.create_resource({"name": "Desk A", "resource_type": "other"})
        with get_session() as db:
            actions = [
                r.action
                for r in db.query(AuditLogRow)
                .filter(AuditLogRow.organization_id == org_id)
                .all()
            ]
        self.assertIn("platform.namespace.set", actions)
        self.assertIn("platform.resource.create", actions)


if __name__ == "__main__":
    unittest.main()
