"""Service job cards / work orders — gated by org settings_json.services.job_cards.

Additive industry workflow: optional workflow_json stage/checklist/automations.
Retail / disabled process → legacy free status transitions only.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime
from typing import Any

from database.db import (
    InventoryMovementRow,
    ProductRow,
    ServiceJobCardLineRow,
    ServiceJobCardRow,
    get_session,
)
from services.services import _org_id
from utils.industry_workflows import (
    allowed_next_stages,
    automations_on_enter,
    can_transition,
    checklist_for_stage,
    job_status_for_stage,
    merge_checklist_state,
    required_checklist_complete,
)
from utils.org_settings import get_workspace_pack, is_services_flag_enabled

JOB_CARD_STATUSES = ("draft", "scheduled", "in_progress", "completed", "cancelled")
LINE_TYPES = ("part", "labour")


class ServicesFeatureDisabled(Exception):
    """Raised when services.job_cards (or related) flag is off."""


def _parse_workflow(raw: str | dict | None) -> dict[str, Any]:
    if isinstance(raw, dict):
        return dict(raw)
    if isinstance(raw, str) and raw.strip():
        try:
            data = json.loads(raw)
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}
    return {}


def _dump_workflow(data: dict[str, Any]) -> str:
    return json.dumps(data or {})


class ServicesJobCardService:
    def __init__(self, auth):
        self._auth = auth

    def _require_job_cards(self) -> int:
        oid = _org_id(self._auth)
        if not is_services_flag_enabled(oid, "job_cards"):
            raise ServicesFeatureDisabled("Service job cards are not enabled for this workspace.")
        return oid

    def _process(self, oid: int) -> dict[str, Any]:
        pack = get_workspace_pack(oid)
        return pack.get("process") or {}

    def _serialize(
        self,
        card: ServiceJobCardRow,
        lines: list[ServiceJobCardLineRow] | None = None,
        process: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        wf = _parse_workflow(getattr(card, "workflow_json", None))
        stage = wf.get("stage")
        proc = process if process is not None else {}
        checklist_tpl = checklist_for_stage(proc, stage) if proc.get("enabled") else []
        return {
            "id": card.id,
            "public_id": card.public_id,
            "title": card.title,
            "status": card.status,
            "customer_name": card.customer_name or "",
            "customer_id": card.customer_id,
            "scheduled_at": card.scheduled_at.isoformat() if card.scheduled_at else None,
            "assigned_user_id": card.assigned_user_id,
            "notes": card.notes or "",
            "created_by": card.created_by,
            "created_at": card.created_at.isoformat() if card.created_at else None,
            "updated_at": card.updated_at.isoformat() if card.updated_at else None,
            "workflow": {
                "stage": stage,
                "checklist": wf.get("checklist") or {},
                "checklist_template": checklist_tpl,
                "history": wf.get("history") or [],
                "automations": wf.get("automations") or [],
                "invoice_id": wf.get("invoice_id"),
                "notifications": wf.get("notifications") or [],
                "allowed_next": allowed_next_stages(proc, stage) if proc.get("enabled") else [],
                "process_key": proc.get("key") if proc.get("enabled") else None,
                "process_label": proc.get("label") if proc.get("enabled") else None,
            },
            "lines": [
                {
                    "id": ln.id,
                    "product_id": ln.product_id,
                    "product_name": ln.product_name,
                    "quantity": float(ln.quantity or 0),
                    "unit_price": float(ln.unit_price or 0),
                    "line_type": ln.line_type,
                }
                for ln in (lines or [])
            ],
        }

    def list_job_cards(self, status: str | None = None) -> list[dict[str, Any]]:
        oid = self._require_job_cards()
        process = self._process(oid)
        with get_session() as db:
            q = db.query(ServiceJobCardRow).filter_by(organization_id=oid)
            if status and status.strip():
                q = q.filter(ServiceJobCardRow.status == status.strip().lower())
            cards = q.order_by(ServiceJobCardRow.id.desc()).limit(200).all()
            if not cards:
                return []
            card_ids = [c.id for c in cards]
            all_lines = (
                db.query(ServiceJobCardLineRow)
                .filter(ServiceJobCardLineRow.job_card_id.in_(card_ids))
                .all()
            )
            lines_by_card: dict[int, list[ServiceJobCardLineRow]] = {}
            for ln in all_lines:
                lines_by_card.setdefault(ln.job_card_id, []).append(ln)
            return [
                self._serialize(card, lines_by_card.get(card.id, []), process)
                for card in cards
            ]

    def get_job_card(self, job_card_id: int) -> dict[str, Any]:
        oid = self._require_job_cards()
        process = self._process(oid)
        with get_session() as db:
            card = db.get(ServiceJobCardRow, int(job_card_id))
            if not card or card.organization_id != oid:
                raise ValueError("Job card not found.")
            lines = db.query(ServiceJobCardLineRow).filter_by(job_card_id=card.id).all()
            return self._serialize(card, lines, process)

    def create_job_card(
        self,
        title: str,
        customer_name: str = "",
        customer_id: int | None = None,
        scheduled_at: datetime | None = None,
        assigned_user_id: int | None = None,
        notes: str = "",
        status: str = "draft",
        lines: list[dict[str, Any]] | None = None,
        workflow_stage: str | None = None,
    ) -> dict[str, Any]:
        oid = self._require_job_cards()
        process = self._process(oid)
        title = (title or "").strip()
        if not title:
            raise ValueError("Title is required.")
        st = (status or "draft").strip().lower()
        if st not in JOB_CARD_STATUSES:
            raise ValueError(f"status must be one of: {', '.join(JOB_CARD_STATUSES)}")
        uid = getattr(getattr(self._auth, "_user", None), "id", None)

        wf: dict[str, Any] = {}
        if process.get("enabled") and process.get("entity") == "job_card":
            stage = (workflow_stage or process.get("initial_stage") or "").strip()
            if stage:
                if not can_transition(process, None, stage):
                    stage = process.get("initial_stage")
                tpl = checklist_for_stage(process, stage)
                wf = {
                    "stage": stage,
                    "checklist": merge_checklist_state(tpl, {}),
                    "history": [
                        {
                            "at": datetime.now().isoformat(),
                            "to": stage,
                            "by": uid,
                            "event": "created",
                        }
                    ],
                    "automations": [],
                    "notifications": [],
                }
                mapped = job_status_for_stage(process, stage)
                if mapped and mapped in JOB_CARD_STATUSES:
                    st = mapped

        with get_session() as db:
            card = ServiceJobCardRow(
                organization_id=oid,
                public_id=str(uuid.uuid4()),
                title=title,
                status=st,
                customer_name=(customer_name or "").strip(),
                customer_id=int(customer_id) if customer_id else None,
                scheduled_at=scheduled_at,
                assigned_user_id=int(assigned_user_id) if assigned_user_id else None,
                notes=(notes or "").strip()[:1000],
                workflow_json=_dump_workflow(wf),
                created_by=uid,
            )
            db.add(card)
            db.flush()
            self._replace_lines(db, oid, card.id, lines or [])
            db.commit()
            db.refresh(card)
            ln_rows = db.query(ServiceJobCardLineRow).filter_by(job_card_id=card.id).all()
            return self._serialize(card, ln_rows, process)

    def update_job_card(
        self,
        job_card_id: int,
        title: str | None = None,
        customer_name: str | None = None,
        customer_id: int | None = None,
        scheduled_at: datetime | None = None,
        assigned_user_id: int | None = None,
        notes: str | None = None,
        status: str | None = None,
        lines: list[dict[str, Any]] | None = None,
        clear_scheduled_at: bool = False,
        workflow_stage: str | None = None,
        checklist: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        oid = self._require_job_cards()
        process = self._process(oid)
        uid = getattr(getattr(self._auth, "_user", None), "id", None)
        pending_invoice: dict[str, Any] | None = None

        with get_session() as db:
            card = db.get(ServiceJobCardRow, int(job_card_id))
            if not card or card.organization_id != oid:
                raise ValueError("Job card not found.")
            if title is not None:
                t = title.strip()
                if not t:
                    raise ValueError("Title is required.")
                card.title = t
            if customer_name is not None:
                card.customer_name = customer_name.strip()
            if customer_id is not None:
                card.customer_id = int(customer_id) if customer_id else None
            if clear_scheduled_at:
                card.scheduled_at = None
            elif scheduled_at is not None:
                card.scheduled_at = scheduled_at
            if assigned_user_id is not None:
                card.assigned_user_id = int(assigned_user_id) if assigned_user_id else None
            if notes is not None:
                card.notes = notes.strip()[:1000]

            wf = _parse_workflow(getattr(card, "workflow_json", None))

            # Checklist updates (any time)
            if checklist is not None and isinstance(checklist, dict):
                cur = dict(wf.get("checklist") or {})
                for k, v in checklist.items():
                    cur[str(k)] = bool(v)
                wf["checklist"] = cur

            # Industry stage transition (config-driven)
            if workflow_stage is not None and process.get("enabled") and process.get("entity") == "job_card":
                to_stage = workflow_stage.strip()
                from_stage = wf.get("stage")
                if not can_transition(process, from_stage, to_stage):
                    allowed = allowed_next_stages(process, from_stage)
                    raise ValueError(
                        f"Invalid workflow transition {from_stage!r} → {to_stage!r}. "
                        f"Allowed: {', '.join(allowed) or '(none)'}."
                    )
                # Leaving stage: required checklist items must be done
                if from_stage and from_stage != to_stage:
                    tpl = checklist_for_stage(process, from_stage)
                    if not required_checklist_complete(tpl, wf.get("checklist")):
                        raise ValueError(
                            f"Complete required checklist items for stage '{from_stage}' before advancing."
                        )
                tpl_next = checklist_for_stage(process, to_stage)
                wf["checklist"] = merge_checklist_state(tpl_next, wf.get("checklist"))
                hist = list(wf.get("history") or [])
                hist.append(
                    {
                        "at": datetime.now().isoformat(),
                        "from": from_stage,
                        "to": to_stage,
                        "by": uid,
                        "event": "transition",
                    }
                )
                wf["history"] = hist[-50:]
                wf["stage"] = to_stage
                mapped = job_status_for_stage(process, to_stage)
                if mapped and mapped in JOB_CARD_STATUSES:
                    card.status = mapped

                # Run automations for newly entered stage
                auto_log = list(wf.get("automations") or [])
                notif_log = list(wf.get("notifications") or [])
                for auto in automations_on_enter(process, to_stage):
                    action = str(auto.get("action") or "")
                    result: dict[str, Any] = {
                        "at": datetime.now().isoformat(),
                        "stage": to_stage,
                        "action": action,
                    }
                    try:
                        if action == "consume_line_materials":
                            self._consume_part_lines(db, oid, card.id)
                            result["ok"] = True
                        elif action == "create_invoice_draft":
                            # Defer InvoiceService to after commit (own session)
                            pending_invoice = {
                                "card_id": card.id,
                                "customer_name": card.customer_name or "Customer",
                                "customer_id": card.customer_id,
                            }
                            result["ok"] = True
                            result["deferred"] = "create_invoice_draft"
                        elif action == "notify":
                            msg = (auto.get("params") or {}).get("message_key") or "notify"
                            notif_log.append(
                                {
                                    "at": datetime.now().isoformat(),
                                    "message_key": msg,
                                    "stage": to_stage,
                                }
                            )
                            result["ok"] = True
                            result["message_key"] = msg
                        else:
                            result["ok"] = False
                            result["error"] = f"unknown action {action}"
                    except Exception as exc:
                        result["ok"] = False
                        result["error"] = str(exc)
                        # Fail closed on material consumption / hard errors
                        if action == "consume_line_materials":
                            raise
                    auto_log.append(result)
                # Phase 2: tenant automation engine (no-op when no rules)
                try:
                    from services.business_platform import BusinessPlatformService

                    plat = BusinessPlatformService(self._auth)
                    trigger = "job_completed" if to_stage in (process.get("terminal_stages") or []) else "job_stage_entered"
                    plat_results = plat.run_automations(
                        trigger,
                        {
                            "stage": to_stage,
                            "related_type": "job_card",
                            "related_id": card.id,
                            "status": card.status,
                        },
                    )
                    for pr in plat_results:
                        auto_log.append({**pr, "engine": "platform"})
                except Exception:
                    pass
                wf["automations"] = auto_log[-40:]
                wf["notifications"] = notif_log[-40:]

            # Legacy status update (still allowed; process may also map stages)
            if status is not None:
                st = status.strip().lower()
                if st not in JOB_CARD_STATUSES:
                    raise ValueError(f"status must be one of: {', '.join(JOB_CARD_STATUSES)}")
                card.status = st

            card.workflow_json = _dump_workflow(wf)
            card.updated_at = datetime.now()
            if lines is not None:
                self._replace_lines(db, oid, card.id, lines)
            db.commit()
            db.refresh(card)
            ln_rows = db.query(ServiceJobCardLineRow).filter_by(job_card_id=card.id).all()
            serialized = self._serialize(card, ln_rows, process)

        if pending_invoice:
            inv_id = self._create_invoice_from_job(pending_invoice, oid)
            if inv_id:
                with get_session() as db:
                    card = db.get(ServiceJobCardRow, int(pending_invoice["card_id"]))
                    if card and card.organization_id == oid:
                        wf = _parse_workflow(getattr(card, "workflow_json", None))
                        wf["invoice_id"] = inv_id
                        autos = list(wf.get("automations") or [])
                        autos.append(
                            {
                                "at": datetime.now().isoformat(),
                                "action": "create_invoice_draft",
                                "ok": True,
                                "invoice_id": inv_id,
                            }
                        )
                        wf["automations"] = autos[-40:]
                        card.workflow_json = _dump_workflow(wf)
                        db.commit()
                        db.refresh(card)
                        ln_rows = (
                            db.query(ServiceJobCardLineRow)
                            .filter_by(job_card_id=card.id)
                            .all()
                        )
                        serialized = self._serialize(card, ln_rows, process)
        return serialized

    def _create_invoice_from_job(self, pending: dict[str, Any], oid: int) -> int | None:
        """Create draft invoice from job lines; never breaks retail paths (job-card only)."""
        try:
            from services.services import InvoiceService

            inv_svc = InvoiceService(self._auth)
            uid = getattr(getattr(self._auth, "_user", None), "id", None)
            with get_session() as db:
                lines = (
                    db.query(ServiceJobCardLineRow)
                    .filter_by(job_card_id=int(pending["card_id"]))
                    .all()
                )
            inv = inv_svc.create_invoice(
                customer_name=pending.get("customer_name") or "Customer",
                customer_id=pending.get("customer_id"),
                notes=f"Auto-draft from job card #{pending['card_id']}",
                created_by=uid,
            )
            for ln in lines:
                inv_svc.add_line(
                    inv.id,
                    ln.product_id,
                    ln.product_name,
                    float(ln.quantity or 1),
                    float(ln.unit_price or 0),
                    description=ln.line_type or "",
                )
            return int(inv.id)
        except Exception:
            return None

    def _consume_part_lines(self, db, oid: int, job_card_id: int) -> None:
        """Deduct stock for part lines (internal consumption behaviour)."""
        lines = (
            db.query(ServiceJobCardLineRow)
            .filter_by(job_card_id=job_card_id)
            .all()
        )
        for ln in lines:
            if (ln.line_type or "") != "part" or not ln.product_id:
                continue
            need = int(round(float(ln.quantity or 0)))
            if need <= 0:
                continue
            prod = (
                db.query(ProductRow)
                .filter_by(id=int(ln.product_id), organization_id=oid)
                .with_for_update()
                .first()
            )
            if not prod:
                raise ValueError(f"Part product {ln.product_id} not found.")
            if (getattr(prod, "product_type", "storable") or "storable") != "storable":
                continue
            if int(prod.stock or 0) < need:
                raise ValueError(
                    f"Insufficient stock for '{prod.name}'. Need {need}, available {prod.stock}."
                )
            prod.stock = int(prod.stock or 0) - need
            db.add(
                InventoryMovementRow(
                    organization_id=oid,
                    product_id=prod.id,
                    quantity=-float(need),
                    type="INTERNAL_CONSUMPTION",
                    reference=f"JOB-{job_card_id}",
                )
            )

    def delete_job_card(self, job_card_id: int) -> bool:
        oid = self._require_job_cards()
        with get_session() as db:
            card = db.get(ServiceJobCardRow, int(job_card_id))
            if not card or card.organization_id != oid:
                raise ValueError("Job card not found.")
            db.query(ServiceJobCardLineRow).filter_by(job_card_id=card.id).delete()
            db.delete(card)
            db.commit()
            return True

    def workflow_board(self) -> dict[str, Any]:
        """Stage counts for industry dashboard (empty when process disabled)."""
        oid = self._require_job_cards()
        process = self._process(oid)
        if not process.get("enabled") or process.get("entity") != "job_card":
            return {"enabled": False, "stages": [], "counts": {}}
        with get_session() as db:
            cards = (
                db.query(ServiceJobCardRow)
                .filter_by(organization_id=oid)
                .order_by(ServiceJobCardRow.id.desc())
                .limit(500)
                .all()
            )
        counts: dict[str, int] = {s["id"]: 0 for s in process.get("stages") or []}
        open_count = 0
        for card in cards:
            wf = _parse_workflow(getattr(card, "workflow_json", None))
            stage = wf.get("stage")
            if stage in counts:
                counts[stage] += 1
            if card.status not in ("completed", "cancelled"):
                open_count += 1
        return {
            "enabled": True,
            "process_key": process.get("key"),
            "process_label": process.get("label"),
            "stages": process.get("stages") or [],
            "counts": counts,
            "open_jobs": open_count,
            "terminal_stages": process.get("terminal_stages") or [],
        }

    def _replace_lines(self, db, oid: int, job_card_id: int, lines: list[dict[str, Any]]) -> None:
        db.query(ServiceJobCardLineRow).filter_by(job_card_id=job_card_id).delete()
        for raw in lines:
            product_id = raw.get("product_id")
            product_name = (raw.get("product_name") or "").strip()
            qty = float(raw.get("quantity") or 1)
            unit_price = float(raw.get("unit_price") or 0)
            line_type = str(raw.get("line_type") or "labour").strip().lower()
            if line_type not in LINE_TYPES:
                raise ValueError("line_type must be 'part' or 'labour'.")
            if qty <= 0:
                raise ValueError("Line quantity must be positive.")
            if product_id:
                prod = db.get(ProductRow, int(product_id))
                if not prod or prod.organization_id != oid:
                    raise ValueError("Product not found for job card line.")
                if not product_name:
                    product_name = prod.name
                if unit_price <= 0:
                    unit_price = float(prod.price or 0)
                ptype = getattr(prod, "product_type", "storable") or "storable"
                if line_type == "labour" and ptype == "storable":
                    line_type = "part"
                elif line_type == "part" and ptype == "service":
                    line_type = "labour"
            if not product_name:
                raise ValueError("Line product_name is required.")
            db.add(
                ServiceJobCardLineRow(
                    job_card_id=job_card_id,
                    product_id=int(product_id) if product_id else None,
                    product_name=product_name,
                    quantity=qty,
                    unit_price=unit_price,
                    line_type=line_type,
                )
            )
