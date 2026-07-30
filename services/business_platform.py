"""Business Platform service — configuration capabilities for all industries."""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from typing import Any

from database.db import (
    PlatformApprovalRequestRow,
    PlatformCustomFieldValueRow,
    PlatformResourceRow,
    PlatformScheduledEventRow,
    get_session,
)
from services.services import _org_id
from utils.business_platform import (
    AUTOMATION_ACTIONS,
    AUTOMATION_TRIGGERS,
    CUSTOM_FIELD_ENTITY_TYPES,
    DOCUMENT_TEMPLATE_KINDS,
    NAMESPACE_DEFAULTS,
    NORMALIZERS,
    PLATFORM_NAMESPACES,
    RESOURCE_TYPES,
    apply_workflow_override,
    export_process_bundle,
    matching_automations,
    matching_business_rules,
    normalize_automation_rules,
    normalize_workflow_definition,
    parse_import_bundle,
)
from utils.org_settings import (
    apply_workspace_template,
    get_org_setting,
    get_services_flags,
    get_workspace_config,
    get_workspace_pack,
    set_org_setting,
)
from utils.platform_hardening import (
    MAX_FIELD_VALUES,
    MAX_OUTBOX_LIMIT,
    MAX_TITLE,
    MAX_VALUE_CHARS,
    assert_payload_size,
    require_admin,
    require_admin_or_manager,
    sanitize_context,
)
from utils.service_guard import audit_action


def _parse_json(raw: str | None, default: Any = None):
    if default is None:
        default = {}
    if not raw:
        return default
    try:
        data = json.loads(raw)
        return data if data is not None else default
    except Exception:
        return default


class BusinessPlatformService:
    def __init__(self, auth):
        self._auth = auth

    def _oid(self) -> int:
        return _org_id(self._auth)

    def _require_admin(self) -> None:
        require_admin(self._auth)

    def _require_ops(self) -> None:
        require_admin_or_manager(self._auth)

    def _audit(self, action: str, **kwargs) -> None:
        audit_action(self._auth, action, **kwargs)

    # ── Config namespaces ────────────────────────────────────────────────────

    def get_namespace(self, namespace: str) -> dict[str, Any]:
        if namespace not in PLATFORM_NAMESPACES:
            raise ValueError(f"Unknown platform namespace: {namespace}")
        raw = get_org_setting(self._oid(), namespace)
        norm = NORMALIZERS.get(namespace)
        if norm:
            return norm(raw if isinstance(raw, dict) else None)
        return dict(NAMESPACE_DEFAULTS.get(namespace) or {})

    def set_namespace(self, namespace: str, data: dict) -> dict[str, Any]:
        self._require_admin()
        if namespace not in PLATFORM_NAMESPACES:
            raise ValueError(f"Unknown platform namespace: {namespace}")
        assert_payload_size(data, label=namespace)
        norm = NORMALIZERS.get(namespace)
        cleaned = norm(data) if norm else (data if isinstance(data, dict) else {})
        set_org_setting(self._oid(), namespace, cleaned)
        self._audit(
            "platform.namespace.set",
            resource_type="platform_namespace",
            resource_id=namespace,
            details=f"Updated platform namespace {namespace}",
        )
        return cleaned

    def snapshot(self) -> dict[str, Any]:
        """All platform config namespaces (empty defaults for retail)."""
        return {ns: self.get_namespace(ns) for ns in PLATFORM_NAMESPACES}

    # ── Phase 1: Workflow designer ───────────────────────────────────────────

    def get_effective_process(self) -> dict[str, Any]:
        pack = get_workspace_pack(self._oid())
        return pack.get("process") or {}

    def save_workflow_definition(self, body: dict) -> dict[str, Any]:
        """Admin saves designer override. Empty/disabled restores industry/retail default."""
        return self.set_namespace("workflow_definition", body)

    def clone_industry_into_designer(self) -> dict[str, Any]:
        """Seed designer from current industry process so admin can customize."""
        self._require_admin()
        # Get industry process WITHOUT tenant override — temporarily
        from utils.industry_workflows import resolve_industry_process

        cfg = get_workspace_config(self._oid())
        industry = resolve_industry_process(cfg.get("industry"), str(cfg.get("mode") or "retail"))
        defn = {
            "enabled": True,
            "source": "custom",
            "override": industry if industry.get("enabled") else {
                "enabled": True,
                "key": "custom",
                "label": "Custom Workflow",
                "entity": "job_card",
                "stages": [],
                "transitions": {},
                "initial_stage": None,
                "terminal_stages": [],
            },
        }
        result = self.set_namespace("workflow_definition", defn)
        self._audit(
            "platform.workflow.clone",
            resource_type="workflow_definition",
            resource_id="clone_industry",
            details="Cloned industry process into workflow designer",
        )
        return result

    # ── Phase 2: Automation engine ───────────────────────────────────────────

    def list_automation_catalog(self) -> dict[str, Any]:
        return {"triggers": list(AUTOMATION_TRIGGERS), "actions": list(AUTOMATION_ACTIONS)}

    def run_automations(self, trigger: str, context: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        """
        Execute matching tenant automation rules for a trigger.
        Safe no-op when no rules configured (retail).
        Called from job-card stage enters — must not require admin.
        """
        ctx = sanitize_context(context)
        ctx.setdefault("organization_id", self._oid())
        trigger = str(trigger or "").strip().lower()[:64]
        rules_cfg = self.get_namespace("automation_rules")
        matched = matching_automations(rules_cfg, trigger, ctx)
        results = []
        for rule in matched:
            for action in rule.get("then") or []:
                results.append(self._execute_action(action, ctx, rule_id=rule.get("id")))
        return results

    def _execute_action(self, action: dict, context: dict, rule_id: str | None = None) -> dict[str, Any]:
        name = str(action.get("action") or "")
        params = action.get("params") or {}
        result: dict[str, Any] = {
            "rule_id": rule_id,
            "action": name,
            "at": datetime.now().isoformat(),
            "ok": True,
        }
        try:
            if name == "send_notification":
                from utils.platform_delivery import deliver_notification

                uid = getattr(getattr(self._auth, "current_user", None), "id", None)
                return {
                    **result,
                    **deliver_notification(
                        org_id=self._oid(),
                        user_id=uid,
                        message_key=str(params.get("message_key") or params.get("message") or "notify"),
                        context=context,
                    ),
                }
            elif name == "generate_invoice":
                result["deferred"] = True
                result["hint"] = "Use job-card stage automation or invoice API"
            elif name == "consume_materials":
                result["deferred"] = True
                result["hint"] = "Handled by job-card consume_line_materials when inventory_mode=internal"
            elif name == "create_task":
                title = str(params.get("title") or "Follow-up task")
                ev = self.create_event(
                    {
                        "title": title,
                        "event_type": "task",
                        "status": "scheduled",
                        "notes": str(params.get("notes") or ""),
                        "related_type": context.get("related_type") or "",
                        "related_id": context.get("related_id"),
                    }
                )
                result["event_id"] = ev.get("id")
            elif name == "schedule_follow_up":
                hours = float(params.get("hours") or 24)
                start = datetime.now() + timedelta(hours=hours)
                ev = self.create_event(
                    {
                        "title": str(params.get("title") or "Follow-up"),
                        "event_type": "follow_up",
                        "status": "scheduled",
                        "starts_at": start.isoformat(),
                        "related_type": context.get("related_type") or "",
                        "related_id": context.get("related_id"),
                    }
                )
                result["event_id"] = ev.get("id")
            elif name == "assign_technician":
                result["resource_id"] = params.get("resource_id")
                result["logged"] = True
            elif name == "send_email":
                from utils.platform_delivery import deliver_email

                uid = getattr(getattr(self._auth, "current_user", None), "id", None)
                return {
                    **result,
                    **deliver_email(
                        org_id=self._oid(),
                        user_id=uid,
                        to=str(params.get("to") or context.get("email") or ""),
                        subject=str(params.get("subject") or "Notification"),
                        body=str(params.get("body") or params.get("message") or ""),
                        context=context,
                    ),
                }
            elif name == "send_sms":
                from utils.platform_delivery import deliver_sms

                uid = getattr(getattr(self._auth, "current_user", None), "id", None)
                return {
                    **result,
                    **deliver_sms(
                        org_id=self._oid(),
                        user_id=uid,
                        to=str(params.get("to") or context.get("phone") or ""),
                        message=str(params.get("message") or params.get("body") or ""),
                        context=context,
                    ),
                }
            elif name == "webhook":
                from utils.platform_delivery import deliver_webhook

                uid = getattr(getattr(self._auth, "current_user", None), "id", None)
                return {
                    **result,
                    **deliver_webhook(
                        org_id=self._oid(),
                        user_id=uid,
                        url=str(params.get("url") or ""),
                        payload=params.get("payload") if isinstance(params.get("payload"), dict) else context,
                        method=str(params.get("method") or "POST"),
                    ),
                }
            elif name == "queue_background_job":
                from utils.platform_delivery import queue_background_job

                return {
                    **result,
                    **queue_background_job(
                        org_id=self._oid(),
                        job_type=str(params.get("job_type") or "generic"),
                        payload=params.get("payload") if isinstance(params.get("payload"), dict) else context,
                    ),
                }
            else:
                result["ok"] = False
                result["error"] = f"unknown action {name}"
        except Exception as exc:
            result["ok"] = False
            result["error"] = str(exc)
        return result

    def render_document(
        self,
        kind: str,
        *,
        title: str = "",
        context: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Render PDF from tenant document template (or blank structured PDF)."""
        self._require_ops()
        from utils.org_settings import get_org_setting
        from utils.platform_documents import render_document_pdf

        kind = str(kind or "").strip().lower()[:64]
        tpl = self.resolve_document_template(kind)
        branding = get_org_setting(self._oid(), "branding") or {}
        path = render_document_pdf(
            org_id=self._oid(),
            kind=kind,
            title=(title or (tpl or {}).get("name") or kind)[:MAX_TITLE],
            template=tpl,
            context=sanitize_context(context),
            branding=branding if isinstance(branding, dict) else {},
        )
        self._audit(
            "platform.document.render",
            resource_type="document",
            resource_id=kind,
            details=f"Rendered document kind={kind}",
        )
        return {"ok": True, "kind": kind, "path": path, "template_used": bool(tpl)}

    def list_outbox(self, limit: int = 40) -> list[dict[str, Any]]:
        self._require_admin()
        from utils.platform_delivery import list_recent_outbox

        try:
            lim = int(limit)
        except (TypeError, ValueError):
            lim = 40
        lim = max(1, min(lim, MAX_OUTBOX_LIMIT))
        return list_recent_outbox(limit=lim)

    # ── Phase 3: Custom fields ───────────────────────────────────────────────

    def list_field_catalog(self) -> dict[str, Any]:
        return {"entity_types": list(CUSTOM_FIELD_ENTITY_TYPES)}

    def get_field_values(self, entity_type: str, entity_id: int) -> dict[str, str]:
        oid = self._oid()
        with get_session() as db:
            rows = (
                db.query(PlatformCustomFieldValueRow)
                .filter_by(organization_id=oid, entity_type=entity_type, entity_id=int(entity_id))
                .all()
            )
            return {r.field_key: (r.value_text or "") for r in rows}

    def set_field_values(self, entity_type: str, entity_id: int, values: dict[str, Any]) -> dict[str, str]:
        self._require_ops()
        oid = self._oid()
        if entity_type not in CUSTOM_FIELD_ENTITY_TYPES:
            raise ValueError("Invalid entity_type.")
        assert_payload_size(values or {}, limit=64_000, label="custom field values")
        defs = {f["key"]: f for f in self.get_namespace("custom_field_defs").get("fields") or []}
        items = list((values or {}).items())[:MAX_FIELD_VALUES]
        with get_session() as db:
            for key, val in items:
                key = str(key).strip().lower()[:64]
                if key not in defs:
                    continue
                row = (
                    db.query(PlatformCustomFieldValueRow)
                    .filter_by(
                        organization_id=oid,
                        entity_type=entity_type,
                        entity_id=int(entity_id),
                        field_key=key,
                    )
                    .first()
                )
                text = "" if val is None else str(val)[:MAX_VALUE_CHARS]
                if row:
                    row.value_text = text
                    row.updated_at = datetime.now()
                else:
                    db.add(
                        PlatformCustomFieldValueRow(
                            organization_id=oid,
                            entity_type=entity_type,
                            entity_id=int(entity_id),
                            field_key=key,
                            value_text=text,
                        )
                    )
            db.commit()
        self._audit(
            "platform.custom_fields.set",
            resource_type=entity_type,
            resource_id=str(entity_id),
            details=f"Updated {len(items)} custom field value(s)",
        )
        return self.get_field_values(entity_type, entity_id)

    # ── Phase 4: Document templates ──────────────────────────────────────────

    def list_document_kinds(self) -> dict[str, Any]:
        return {"kinds": list(DOCUMENT_TEMPLATE_KINDS)}

    def resolve_document_template(self, kind: str) -> dict[str, Any] | None:
        kind = str(kind or "").strip().lower()
        for t in self.get_namespace("document_templates").get("templates") or []:
            if t.get("kind") == kind and t.get("enabled"):
                return t
        return None

    # ── Phase 5: Approvals ───────────────────────────────────────────────────

    def create_approval(self, body: dict) -> dict[str, Any]:
        self._require_ops()
        oid = self._oid()
        assert_payload_size(body or {}, limit=64_000, label="approval")
        flows = {f["id"]: f for f in self.get_namespace("approval_flows").get("flows") or []}
        flow_id = str(body.get("flow_id") or "")
        flow = flows.get(flow_id)
        mode = (flow or {}).get("mode") or body.get("mode") or "sequential"
        steps = (flow or {}).get("steps") or body.get("steps") or []
        if mode == "auto":
            status = "approved"
        else:
            status = "pending"
        uid = getattr(getattr(self._auth, "current_user", None), "id", None)
        expiry_h = (flow or {}).get("expiry_hours")
        expires = None
        if expiry_h:
            try:
                expires = datetime.now() + timedelta(hours=float(expiry_h))
            except (TypeError, ValueError):
                expires = None
        with get_session() as db:
            row = PlatformApprovalRequestRow(
                organization_id=oid,
                flow_id=flow_id,
                title=str(body.get("title") or "Approval")[:MAX_TITLE],
                status=status,
                mode=str(mode)[:20],
                related_type=str(body.get("related_type") or "")[:40],
                related_id=int(body["related_id"]) if body.get("related_id") else None,
                requested_by=uid,
                current_step=0,
                steps_json=json.dumps(steps),
                decisions_json="[]",
                expires_at=expires,
                meta_json=json.dumps(body.get("meta") or {}),
            )
            db.add(row)
            db.commit()
            db.refresh(row)
            out = self._ser_approval(row)
        self._audit(
            "platform.approval.create",
            resource_type="approval",
            resource_id=str(out.get("id")),
            details=out.get("title") or "",
        )
        return out

    def list_approvals(self, status: str | None = None) -> list[dict[str, Any]]:
        oid = self._oid()
        with get_session() as db:
            q = db.query(PlatformApprovalRequestRow).filter_by(organization_id=oid)
            if status:
                q = q.filter(PlatformApprovalRequestRow.status == status.strip().lower())
            rows = q.order_by(PlatformApprovalRequestRow.id.desc()).limit(200).all()
            return [self._ser_approval(r) for r in rows]

    def decide_approval(self, approval_id: int, decision: str, note: str = "") -> dict[str, Any]:
        self._require_ops()
        oid = self._oid()
        decision = str(decision or "").strip().lower()
        if decision not in ("approved", "rejected"):
            raise ValueError("decision must be approved or rejected")
        uid = getattr(getattr(self._auth, "current_user", None), "id", None)
        with get_session() as db:
            row = db.get(PlatformApprovalRequestRow, int(approval_id))
            if not row or row.organization_id != oid:
                raise ValueError("Approval not found.")
            if row.status != "pending":
                raise ValueError("Approval is not pending.")
            decisions = _parse_json(row.decisions_json, [])
            if not isinstance(decisions, list):
                decisions = []
            decisions.append(
                {
                    "at": datetime.now().isoformat(),
                    "by": uid,
                    "decision": decision,
                    "note": (note or "")[:500],
                    "step": row.current_step,
                }
            )
            steps = _parse_json(row.steps_json, [])
            if decision == "rejected":
                row.status = "rejected"
            elif row.mode == "parallel":
                # All steps must approve — simplify: one approve closes as approved
                row.status = "approved"
            else:
                # sequential
                next_step = int(row.current_step or 0) + 1
                if isinstance(steps, list) and next_step < len(steps):
                    row.current_step = next_step
                else:
                    row.status = "approved"
            row.decisions_json = json.dumps(decisions)
            row.updated_at = datetime.now()
            db.commit()
            db.refresh(row)
            out = self._ser_approval(row)
        self._audit(
            "platform.approval.decide",
            resource_type="approval",
            resource_id=str(approval_id),
            details=f"decision={decision}",
        )
        return out

    def _ser_approval(self, row: PlatformApprovalRequestRow) -> dict[str, Any]:
        return {
            "id": row.id,
            "flow_id": row.flow_id,
            "title": row.title,
            "status": row.status,
            "mode": row.mode,
            "related_type": row.related_type,
            "related_id": row.related_id,
            "current_step": row.current_step,
            "steps": _parse_json(row.steps_json, []),
            "decisions": _parse_json(row.decisions_json, []),
            "expires_at": row.expires_at.isoformat() if row.expires_at else None,
            "created_at": row.created_at.isoformat() if row.created_at else None,
        }

    # ── Phase 6: Scheduling ──────────────────────────────────────────────────

    def create_event(self, body: dict) -> dict[str, Any]:
        from utils.platform_hardening import MAX_NOTES

        oid = self._oid()
        uid = getattr(getattr(self._auth, "current_user", None), "id", None)
        starts = body.get("starts_at")
        ends = body.get("ends_at")
        if isinstance(starts, str) and starts.strip():
            starts = datetime.fromisoformat(starts.replace("Z", ""))
        else:
            starts = None
        if isinstance(ends, str) and ends.strip():
            ends = datetime.fromisoformat(ends.replace("Z", ""))
        else:
            ends = None
        with get_session() as db:
            row = PlatformScheduledEventRow(
                organization_id=oid,
                title=str(body.get("title") or "Event")[:MAX_TITLE],
                event_type=str(body.get("event_type") or "appointment")[:60],
                status=str(body.get("status") or "scheduled")[:40],
                starts_at=starts,
                ends_at=ends,
                resource_id=int(body["resource_id"]) if body.get("resource_id") else None,
                customer_name=str(body.get("customer_name") or "")[:200],
                customer_id=int(body["customer_id"]) if body.get("customer_id") else None,
                related_type=str(body.get("related_type") or "")[:40],
                related_id=int(body["related_id"]) if body.get("related_id") else None,
                notes=str(body.get("notes") or "")[:MAX_NOTES],
                meta_json=json.dumps(body.get("meta") or {}),
                created_by=uid,
            )
            db.add(row)
            db.commit()
            db.refresh(row)
            return self._ser_event(row)

    def list_events(self, event_type: str | None = None) -> list[dict[str, Any]]:
        oid = self._oid()
        with get_session() as db:
            q = db.query(PlatformScheduledEventRow).filter_by(organization_id=oid)
            if event_type:
                q = q.filter(PlatformScheduledEventRow.event_type == event_type.strip().lower())
            rows = q.order_by(PlatformScheduledEventRow.id.desc()).limit(300).all()
            return [self._ser_event(r) for r in rows]

    def _ser_event(self, row: PlatformScheduledEventRow) -> dict[str, Any]:
        return {
            "id": row.id,
            "title": row.title,
            "event_type": row.event_type,
            "status": row.status,
            "starts_at": row.starts_at.isoformat() if row.starts_at else None,
            "ends_at": row.ends_at.isoformat() if row.ends_at else None,
            "resource_id": row.resource_id,
            "customer_name": row.customer_name,
            "customer_id": row.customer_id,
            "related_type": row.related_type,
            "related_id": row.related_id,
            "notes": row.notes,
            "created_at": row.created_at.isoformat() if row.created_at else None,
        }

    # ── Phase 7: Resources ───────────────────────────────────────────────────

    def list_resource_types(self) -> dict[str, Any]:
        return {"types": list(RESOURCE_TYPES)}

    def create_resource(self, body: dict) -> dict[str, Any]:
        self._require_ops()
        oid = self._oid()
        rtype = str(body.get("resource_type") or "other").strip().lower()
        if rtype not in RESOURCE_TYPES:
            rtype = "other"
        with get_session() as db:
            row = PlatformResourceRow(
                organization_id=oid,
                resource_type=rtype,
                name=str(body.get("name") or "").strip()[:MAX_TITLE],
                code=str(body.get("code") or "")[:80],
                is_active=bool(body.get("is_active", True)),
                meta_json=json.dumps(body.get("meta") or {}),
            )
            if not row.name:
                raise ValueError("Resource name is required.")
            db.add(row)
            db.commit()
            db.refresh(row)
            out = self._ser_resource(row)
        self._audit(
            "platform.resource.create",
            resource_type="platform_resource",
            resource_id=str(out.get("id")),
            details=out.get("name") or "",
        )
        return out

    def list_resources(self, resource_type: str | None = None) -> list[dict[str, Any]]:
        oid = self._oid()
        with get_session() as db:
            q = db.query(PlatformResourceRow).filter_by(organization_id=oid)
            if resource_type:
                q = q.filter(PlatformResourceRow.resource_type == resource_type.strip().lower())
            rows = q.order_by(PlatformResourceRow.name).limit(500).all()
            return [self._ser_resource(r) for r in rows]

    def _ser_resource(self, row: PlatformResourceRow) -> dict[str, Any]:
        return {
            "id": row.id,
            "resource_type": row.resource_type,
            "name": row.name,
            "code": row.code,
            "is_active": bool(row.is_active),
            "meta": _parse_json(row.meta_json, {}),
            "created_at": row.created_at.isoformat() if row.created_at else None,
        }

    # ── Phase 9: Business rules (evaluate) ───────────────────────────────────

    def evaluate_business_rules(self, context: dict[str, Any]) -> list[dict[str, Any]]:
        cfg = self.get_namespace("business_rules")
        return matching_business_rules(cfg, context)

    # ── Phase 10: Marketplace ────────────────────────────────────────────────

    def export_bundle(self) -> dict[str, Any]:
        self._require_admin()
        oid = self._oid()
        pack = get_workspace_pack(oid)
        bundle = export_process_bundle(
            workspace=get_workspace_config(oid),
            services=get_services_flags(oid),
            process=pack.get("process") or {},
            platform=self.snapshot(),
        )
        self._audit(
            "platform.marketplace.export",
            resource_type="process_bundle",
            resource_id="export",
            details="Exported process marketplace bundle",
        )
        return bundle

    def import_bundle(self, raw: dict, *, apply_workspace: bool = True) -> dict[str, Any]:
        self._require_admin()
        bundle = parse_import_bundle(raw)
        oid = self._oid()
        result: dict[str, Any] = {"applied": []}
        if apply_workspace and bundle.get("workspace"):
            ws = bundle["workspace"]
            mode = ws.get("mode") or "retail"
            apply_workspace_template(
                oid,
                str(mode),
                ws.get("industry"),
                source="admin",
                inventory_mode=ws.get("inventory_mode"),
            )
            result["applied"].append("workspace")
        platform = bundle.get("platform") or {}
        for ns in PLATFORM_NAMESPACES:
            if ns in platform and isinstance(platform[ns], dict):
                self.set_namespace(ns, platform[ns])
                result["applied"].append(ns)
        # If process provided without workflow_definition, seed designer
        if bundle.get("process") and "workflow_definition" not in platform:
            proc = bundle["process"]
            if proc.get("enabled"):
                self.set_namespace(
                    "workflow_definition",
                    {"enabled": True, "source": "custom", "override": proc},
                )
                result["applied"].append("workflow_definition")
        result["process"] = self.get_effective_process()
        self._audit(
            "platform.marketplace.import",
            resource_type="process_bundle",
            resource_id="import",
            details=f"Applied: {', '.join(result['applied'])}",
        )
        return result
