"""Configuration-Driven Business Platform API — additive; retail no-op when empty."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from backend.app.auth.dependencies import require_module
from services.business_platform import BusinessPlatformService
from services.services import AuthService
from utils.business_platform import PLATFORM_NAMESPACES
from utils.platform_hardening import (
    MAX_NOTES,
    MAX_OUTBOX_LIMIT,
    MAX_TITLE,
    PlatformPermissionError,
    require_admin,
    sanitize_context,
)

router = APIRouter(prefix="/platform", tags=["platform"])


def get_platform_service(
    auth: Annotated[AuthService, Depends(require_module("settings"))],
) -> BusinessPlatformService:
    """Config + mutations — settings module required."""
    return BusinessPlatformService(auth)


def get_platform_read(
    auth: Annotated[AuthService, Depends(require_module("settings"))],
) -> BusinessPlatformService:
    """Config reads require settings (tenant config is sensitive)."""
    return BusinessPlatformService(auth)


def get_platform_ops(
    auth: Annotated[AuthService, Depends(require_module("settings"))],
) -> BusinessPlatformService:
    """Operational writes (schedule/resources/approvals) — settings module; role checked in service."""
    return BusinessPlatformService(auth)


def _handle(exc: Exception) -> None:
    if isinstance(exc, PlatformPermissionError):
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    if isinstance(exc, PermissionError):
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    if isinstance(exc, ValueError):
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    raise exc


@router.get("/snapshot")
def platform_snapshot(svc: Annotated[BusinessPlatformService, Depends(get_platform_read)]):
    """All platform config namespaces (empty defaults = production-identical)."""
    return svc.snapshot()


@router.get("/catalog")
def platform_catalog(svc: Annotated[BusinessPlatformService, Depends(get_platform_read)]):
    return {
        "namespaces": list(PLATFORM_NAMESPACES),
        "automation": svc.list_automation_catalog(),
        "custom_fields": svc.list_field_catalog(),
        "documents": svc.list_document_kinds(),
        "resources": svc.list_resource_types(),
    }


@router.get("/namespaces/{namespace}")
def get_namespace(
    namespace: str,
    svc: Annotated[BusinessPlatformService, Depends(get_platform_read)],
):
    try:
        return svc.get_namespace(namespace)
    except Exception as e:
        _handle(e)


@router.put("/namespaces/{namespace}")
def put_namespace(
    namespace: str,
    body: dict[str, Any],
    svc: Annotated[BusinessPlatformService, Depends(get_platform_service)],
):
    try:
        return svc.set_namespace(namespace, body)
    except Exception as e:
        _handle(e)


# ── Workflow designer ────────────────────────────────────────────────────────

@router.get("/workflow/effective")
def effective_process(svc: Annotated[BusinessPlatformService, Depends(get_platform_read)]):
    return svc.get_effective_process()


@router.post("/workflow/clone-industry")
def clone_industry_workflow(svc: Annotated[BusinessPlatformService, Depends(get_platform_service)]):
    try:
        return svc.clone_industry_into_designer()
    except Exception as e:
        _handle(e)


class WorkflowDefinitionIn(BaseModel):
    enabled: bool = False
    source: str = Field(default="none", max_length=32)
    override: dict[str, Any] | None = None


@router.put("/workflow/definition")
def save_workflow_definition(
    body: WorkflowDefinitionIn,
    svc: Annotated[BusinessPlatformService, Depends(get_platform_service)],
):
    try:
        return svc.save_workflow_definition(body.model_dump())
    except Exception as e:
        _handle(e)


# ── Automations ──────────────────────────────────────────────────────────────

class RunAutomationIn(BaseModel):
    trigger: str = Field(..., min_length=1, max_length=64)
    context: dict[str, Any] = Field(default_factory=dict)


@router.post("/automations/run")
def run_automations(
    body: RunAutomationIn,
    auth: Annotated[AuthService, Depends(require_module("settings"))],
):
    """Manual trigger — admin only. Job-card stage enters call the service directly."""
    try:
        require_admin(auth)
        svc = BusinessPlatformService(auth)
        results = svc.run_automations(body.trigger, sanitize_context(body.context))
        return {"results": results}
    except Exception as e:
        _handle(e)


# ── Custom fields ────────────────────────────────────────────────────────────

class FieldValuesIn(BaseModel):
    values: dict[str, Any] = Field(default_factory=dict)


@router.get("/custom-fields/{entity_type}/{entity_id}")
def get_field_values(
    entity_type: str,
    entity_id: int,
    svc: Annotated[BusinessPlatformService, Depends(get_platform_read)],
):
    return svc.get_field_values(entity_type, entity_id)


@router.put("/custom-fields/{entity_type}/{entity_id}")
def put_field_values(
    entity_type: str,
    entity_id: int,
    body: FieldValuesIn,
    svc: Annotated[BusinessPlatformService, Depends(get_platform_ops)],
):
    try:
        return svc.set_field_values(entity_type, entity_id, body.values)
    except Exception as e:
        _handle(e)


# ── Documents ────────────────────────────────────────────────────────────────

@router.get("/documents/templates/{kind}")
def get_document_template(
    kind: str,
    svc: Annotated[BusinessPlatformService, Depends(get_platform_read)],
):
    tpl = svc.resolve_document_template(kind)
    return tpl or {"kind": kind, "enabled": False, "use_invoice_pdf_engine": True}


class DocumentRenderIn(BaseModel):
    title: str = Field(default="", max_length=MAX_TITLE)
    context: dict[str, Any] = Field(default_factory=dict)


@router.post("/documents/render/{kind}")
def render_document(
    kind: str,
    body: DocumentRenderIn,
    svc: Annotated[BusinessPlatformService, Depends(get_platform_ops)],
):
    try:
        return svc.render_document(kind, title=body.title, context=body.context)
    except Exception as e:
        _handle(e)


@router.get("/outbox")
def list_outbox(
    svc: Annotated[BusinessPlatformService, Depends(get_platform_service)],
    limit: int = 40,
):
    try:
        return svc.list_outbox(limit=min(max(1, limit), MAX_OUTBOX_LIMIT))
    except Exception as e:
        _handle(e)


# ── Approvals ────────────────────────────────────────────────────────────────

class ApprovalCreateIn(BaseModel):
    title: str = Field(default="Approval", max_length=MAX_TITLE)
    flow_id: str = Field(default="", max_length=80)
    mode: str | None = Field(default=None, max_length=20)
    related_type: str = Field(default="", max_length=40)
    related_id: int | None = None
    steps: list[Any] | None = None
    meta: dict[str, Any] | None = None


class ApprovalDecideIn(BaseModel):
    decision: str = Field(..., min_length=1, max_length=20)
    note: str = Field(default="", max_length=500)


@router.get("/approvals")
def list_approvals(
    svc: Annotated[BusinessPlatformService, Depends(get_platform_read)],
    status: str | None = None,
):
    return svc.list_approvals(status=status)


@router.post("/approvals")
def create_approval(
    body: ApprovalCreateIn,
    svc: Annotated[BusinessPlatformService, Depends(get_platform_ops)],
):
    try:
        return svc.create_approval(body.model_dump())
    except Exception as e:
        _handle(e)


@router.post("/approvals/{approval_id}/decide")
def decide_approval(
    approval_id: int,
    body: ApprovalDecideIn,
    svc: Annotated[BusinessPlatformService, Depends(get_platform_ops)],
):
    try:
        return svc.decide_approval(approval_id, body.decision, body.note)
    except Exception as e:
        _handle(e)


# ── Schedule ─────────────────────────────────────────────────────────────────

class EventIn(BaseModel):
    title: str = Field(..., min_length=1, max_length=MAX_TITLE)
    event_type: str = Field(default="appointment", max_length=60)
    status: str = Field(default="scheduled", max_length=40)
    starts_at: str | None = None
    ends_at: str | None = None
    resource_id: int | None = None
    customer_name: str = Field(default="", max_length=200)
    customer_id: int | None = None
    related_type: str = Field(default="", max_length=40)
    related_id: int | None = None
    notes: str = Field(default="", max_length=MAX_NOTES)
    meta: dict[str, Any] | None = None


@router.get("/schedule")
def list_events(
    svc: Annotated[BusinessPlatformService, Depends(get_platform_read)],
    event_type: str | None = None,
):
    return svc.list_events(event_type=event_type)


@router.post("/schedule")
def create_event(
    body: EventIn,
    svc: Annotated[BusinessPlatformService, Depends(get_platform_ops)],
):
    try:
        return svc.create_event(body.model_dump())
    except Exception as e:
        _handle(e)


# ── Resources ────────────────────────────────────────────────────────────────

class ResourceIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=MAX_TITLE)
    resource_type: str = Field(default="other", max_length=40)
    code: str = Field(default="", max_length=80)
    is_active: bool = True
    meta: dict[str, Any] | None = None


@router.get("/resources")
def list_resources(
    svc: Annotated[BusinessPlatformService, Depends(get_platform_read)],
    resource_type: str | None = None,
):
    return svc.list_resources(resource_type=resource_type)


@router.post("/resources")
def create_resource(
    body: ResourceIn,
    svc: Annotated[BusinessPlatformService, Depends(get_platform_ops)],
):
    try:
        return svc.create_resource(body.model_dump())
    except Exception as e:
        _handle(e)


# ── Business rules ───────────────────────────────────────────────────────────

class EvalRulesIn(BaseModel):
    context: dict[str, Any] = Field(default_factory=dict)


@router.post("/business-rules/evaluate")
def eval_rules(
    body: EvalRulesIn,
    svc: Annotated[BusinessPlatformService, Depends(get_platform_read)],
):
    return {"matched": svc.evaluate_business_rules(sanitize_context(body.context))}


# ── Marketplace ──────────────────────────────────────────────────────────────

class ImportBundleIn(BaseModel):
    bundle: dict[str, Any]
    apply_workspace: bool = True


@router.get("/marketplace/export")
def export_bundle(svc: Annotated[BusinessPlatformService, Depends(get_platform_service)]):
    try:
        return svc.export_bundle()
    except Exception as e:
        _handle(e)


@router.post("/marketplace/import")
def import_bundle(
    body: ImportBundleIn,
    svc: Annotated[BusinessPlatformService, Depends(get_platform_service)],
):
    try:
        return svc.import_bundle(body.bundle, apply_workspace=body.apply_workspace)
    except Exception as e:
        _handle(e)
