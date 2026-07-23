"""CRM API — PostgreSQL relational storage with full tenant RLS policies."""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field

from backend.app.auth.dependencies import require_module
from database.db import (
    get_session,
    CrmContactRow,
    CrmOpportunityRow,
    CrmActivityRow,
    CrmPresetRow,
    CrmViewVariantRow,
)
from services.services import AuthService, CRMService
from backend.app.deps import get_crm_service
from utils.report_exports import export_docx_bytes, export_grid_excel_bytes, export_pptx_bytes

router = APIRouter(prefix="/crm", tags=["crm"])

STAGES = ["new", "qualified", "proposal", "negotiation", "won", "lost"]
STAGE_LABELS = {
    "new": "New",
    "qualified": "Qualified",
    "proposal": "Proposal",
    "negotiation": "Negotiation",
    "won": "Won",
    "lost": "Lost",
}


class ContactIn(BaseModel):
    name: str = Field(min_length=1)
    company: str = ""
    email: str = ""
    phone: str = ""


class OpportunityIn(BaseModel):
    title: str = Field(min_length=1)
    stage: str = "new"
    value: float = 0
    contact_id: int | None = None
    contact_name: str = ""  # legacy alias
    expected_close: str = ""


class ActivityIn(BaseModel):
    type: str = "todo"
    summary: str = ""
    note: str = ""  # legacy alias → summary
    opportunity_id: int | None = None
    due_date: str | None = None
    contact_name: str = ""  # ignored for Flet parity (opp-linked)


class CrmPresetIn(BaseModel):
    name: str = Field(min_length=1)
    category: str = "overview"
    range: str = "30d"
    format: str = "excel"


class CrmViewVariantIn(BaseModel):
    name: str = Field(min_length=1)
    stage: str = "all"
    activity: str = "all"


def _load(org_id: int) -> dict[str, Any]:
    with get_session() as db:
        contacts = db.query(CrmContactRow).filter_by(organization_id=org_id).all()
        opps = db.query(CrmOpportunityRow).filter_by(organization_id=org_id).all()
        acts = db.query(CrmActivityRow).filter_by(organization_id=org_id).all()
        presets = db.query(CrmPresetRow).filter_by(organization_id=org_id).all()
        variants = db.query(CrmViewVariantRow).filter_by(organization_id=org_id).all()

    return {
        "contacts": [
            {
                "id": c.id,
                "name": c.name,
                "company": c.company,
                "email": c.email,
                "phone": c.phone,
                "created_at": c.created_at.isoformat() if c.created_at else None,
                "created_by": c.created_by,
            }
            for c in contacts
        ],
        "opportunities": [
            {
                "id": o.id,
                "title": o.title,
                "contact_id": o.contact_id,
                "value": o.value,
                "stage": o.stage,
                "expected_close": o.expected_close,
                "created_at": o.created_at.isoformat() if o.created_at else None,
                "created_by": o.created_by,
            }
            for o in opps
        ],
        "activities": [
            {
                "id": a.id,
                "opportunity_id": a.opportunity_id,
                "type": a.type,
                "summary": a.summary,
                "due_date": a.due_date,
                "status": a.status,
                "created_at": a.created_at.isoformat() if a.created_at else None,
                "created_by": a.created_by,
            }
            for a in acts
        ],
        "report_presets": [
            {
                "id": p.id,
                "name": p.name,
                "category": p.category,
                "range": p.range,
                "format": p.format,
            }
            for p in presets
        ],
        "view_variants": [
            {
                "id": v.id,
                "name": v.name,
                "stage": v.stage,
                "activity": v.activity,
            }
            for v in variants
        ],
        "meta": {},
    }


def _uname(auth: AuthService) -> str:
    u = auth.current_user
    return str(getattr(u, "full_name", None) or getattr(u, "email", None) or "user")


def _normalize_stage(stage: str) -> str:
    s = (stage or "new").strip().lower()
    if s == "lead":
        return "new"
    return s if s in STAGES else "new"


def _kpis(data: dict[str, Any]) -> dict[str, Any]:
    contacts = data.get("contacts") or []
    opps = data.get("opportunities") or []
    acts = data.get("activities") or []
    open_v = sum(
        float(o.get("value") or 0)
        for o in opps
        if str(o.get("stage", "")).strip().lower() not in ("won", "lost")
    )
    won_v = sum(
        float(o.get("value") or 0)
        for o in opps
        if str(o.get("stage", "")).strip().lower() == "won"
    )
    today = date.today()
    due = 0
    for a in acts:
        if str(a.get("status", "open")).lower() == "done":
            continue
        raw = str(a.get("due_date") or "").strip()
        if not raw:
            continue
        try:
            if date.fromisoformat(raw[:10]) <= today:
                due += 1
        except Exception:
            continue
    return {
        "contacts": len(contacts),
        "pipeline_open": round(open_v, 2),
        "won": round(won_v, 2),
        "activities_due": due,
    }


@router.get("")
def get_crm(auth: Annotated[AuthService, Depends(require_module("crm"))]):
    oid = auth.organization_id
    if not oid:
        raise HTTPException(status_code=400, detail="No workspace")
    data = _load(int(oid))
    data["kpis"] = _kpis(data)
    data["stages"] = STAGES
    data["stage_labels"] = STAGE_LABELS
    return data


@router.put("")
def save_crm(
    payload: dict[str, Any],
    auth: Annotated[AuthService, Depends(require_module("crm"))],
):
    oid = auth.organization_id
    if not oid:
        raise HTTPException(status_code=400, detail="No workspace")

    with get_session() as db:
        # Clear existing entries
        db.query(CrmContactRow).filter_by(organization_id=oid).delete()
        db.query(CrmOpportunityRow).filter_by(organization_id=oid).delete()
        db.query(CrmActivityRow).filter_by(organization_id=oid).delete()
        db.query(CrmPresetRow).filter_by(organization_id=oid).delete()
        db.query(CrmViewVariantRow).filter_by(organization_id=oid).delete()
        db.flush()

        contact_id_map = {}
        opportunity_id_map = {}

        # 1. Insert contacts
        for c in payload.get("contacts") or []:
            old_id = c.get("id")
            row = CrmContactRow(
                organization_id=oid,
                name=str(c.get("name", "")).strip(),
                company=str(c.get("company", "")).strip(),
                email=str(c.get("email", "")).strip(),
                phone=str(c.get("phone", "")).strip(),
                created_by=str(c.get("created_by") or _uname(auth)),
            )
            db.add(row)
            db.flush()
            if old_id is not None:
                contact_id_map[int(old_id)] = row.id

        # 2. Insert opportunities
        for o in payload.get("opportunities") or []:
            old_id = o.get("id")
            old_contact_id = o.get("contact_id")
            new_contact_id = contact_id_map.get(int(old_contact_id)) if old_contact_id is not None else None
            row = CrmOpportunityRow(
                organization_id=oid,
                title=str(o.get("title", "")).strip(),
                contact_id=new_contact_id,
                value=float(o.get("value") or 0),
                stage=_normalize_stage(str(o.get("stage", "new"))),
                expected_close=str(o.get("expected_close") or "").strip() or str(date.today()),
                created_by=str(o.get("created_by") or _uname(auth)),
            )
            db.add(row)
            db.flush()
            if old_id is not None:
                opportunity_id_map[int(old_id)] = row.id

        # 3. Insert activities
        for a in payload.get("activities") or []:
            old_opp_id = a.get("opportunity_id")
            new_opp_id = opportunity_id_map.get(int(old_opp_id)) if old_opp_id is not None else None
            row = CrmActivityRow(
                organization_id=oid,
                opportunity_id=new_opp_id,
                type=str(a.get("type", "todo")).strip().lower(),
                summary=str(a.get("summary") or a.get("note") or "").strip(),
                due_date=str(a.get("due_date") or "").strip() or str(date.today()),
                status=str(a.get("status", "open")).strip().lower(),
                created_by=str(a.get("created_by") or _uname(auth)),
            )
            db.add(row)

        # 4. Insert presets
        for p in payload.get("report_presets") or []:
            row = CrmPresetRow(
                organization_id=oid,
                name=str(p.get("name", "")).strip(),
                category=str(p.get("category", "overview")).strip(),
                range=str(p.get("range", "30d")).strip(),
                format=str(p.get("format", "excel")).strip(),
                created_by=str(p.get("created_by") or _uname(auth)),
            )
            db.add(row)

        # 5. Insert view variants
        for v in payload.get("view_variants") or []:
            row = CrmViewVariantRow(
                organization_id=oid,
                name=str(v.get("name", "")).strip(),
                stage=str(v.get("stage", "all")).strip().lower(),
                activity=str(v.get("activity", "all")).strip().lower(),
                created_by=str(v.get("created_by") or _uname(auth)),
            )
            db.add(row)

        db.commit()
    return payload


@router.post("/contacts")
def add_contact(body: ContactIn, auth: Annotated[AuthService, Depends(require_module("crm"))]):
    oid = auth.organization_id
    if not oid:
        raise HTTPException(status_code=400, detail="No workspace")
    with get_session() as db:
        row = CrmContactRow(
            organization_id=oid,
            name=body.name.strip(),
            company=body.company.strip(),
            email=body.email.strip(),
            phone=body.phone.strip(),
            created_by=_uname(auth),
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        return {
            "id": row.id,
            "name": row.name,
            "company": row.company,
            "email": row.email,
            "phone": row.phone,
            "created_at": row.created_at.isoformat() if row.created_at else None,
            "created_by": row.created_by,
        }


@router.post("/opportunities")
def add_opportunity(body: OpportunityIn, auth: Annotated[AuthService, Depends(require_module("crm"))]):
    oid = auth.organization_id
    if not oid:
        raise HTTPException(status_code=400, detail="No workspace")
    with get_session() as db:
        contact_id = body.contact_id
        if contact_id is None and body.contact_name:
            c = db.query(CrmContactRow).filter_by(organization_id=oid, name=body.contact_name.strip()).first()
            if c:
                contact_id = c.id
        row = CrmOpportunityRow(
            organization_id=oid,
            title=body.title.strip(),
            contact_id=contact_id,
            value=float(body.value or 0),
            stage=_normalize_stage(body.stage),
            expected_close=(body.expected_close or "").strip() or str(date.today()),
            created_by=_uname(auth),
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        return {
            "id": row.id,
            "title": row.title,
            "contact_id": row.contact_id,
            "value": row.value,
            "stage": row.stage,
            "expected_close": row.expected_close,
            "created_at": row.created_at.isoformat() if row.created_at else None,
            "created_by": row.created_by,
        }


@router.post("/activities")
def add_activity(body: ActivityIn, auth: Annotated[AuthService, Depends(require_module("crm"))]):
    oid = auth.organization_id
    if not oid:
        raise HTTPException(status_code=400, detail="No workspace")
    summary = (body.summary or body.note or "").strip()
    if not summary:
        raise HTTPException(status_code=400, detail="Activity summary is required.")
    with get_session() as db:
        row = CrmActivityRow(
            organization_id=oid,
            opportunity_id=body.opportunity_id,
            type=(body.type or "todo").strip().lower(),
            summary=summary,
            due_date=(body.due_date or str(date.today())).strip(),
            status="open",
            created_by=_uname(auth),
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        return {
            "id": row.id,
            "opportunity_id": row.opportunity_id,
            "type": row.type,
            "summary": row.summary,
            "due_date": row.due_date,
            "status": row.status,
            "created_at": row.created_at.isoformat() if row.created_at else None,
            "created_by": row.created_by,
        }


@router.patch("/activities/{activity_id}/done")
def mark_activity_done(
    activity_id: int,
    auth: Annotated[AuthService, Depends(require_module("crm"))],
):
    oid = auth.organization_id
    if not oid:
        raise HTTPException(status_code=400, detail="No workspace")
    with get_session() as db:
        row = db.query(CrmActivityRow).filter_by(id=activity_id, organization_id=oid).first()
        if not row:
            raise HTTPException(status_code=404, detail="Activity not found")
        row.status = "done"
        db.commit()
        db.refresh(row)
        return {
            "id": row.id,
            "opportunity_id": row.opportunity_id,
            "type": row.type,
            "summary": row.summary,
            "due_date": row.due_date,
            "status": row.status,
            "created_at": row.created_at.isoformat() if row.created_at else None,
            "created_by": row.created_by,
        }


def _item_created(item: dict) -> date | None:
    raw = str(item.get("created_at") or "").strip()
    if not raw:
        return None
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00")).date()
    except Exception:
        return None


def _in_range(item: dict, range_key: str) -> bool:
    mode = (range_key or "30d").strip().lower()
    if mode == "all":
        return True
    cd = _item_created(item)
    if cd is None:
        return True
    today_d = date.today()
    if mode == "today":
        return cd == today_d
    if mode == "7d":
        return cd >= today_d - timedelta(days=7)
    return cd >= today_d - timedelta(days=30)


def _crm_rows(data: dict[str, Any], cat: str, range_key: str, currency: str = "") -> list[list[str]]:
    contacts = data.get("contacts", [])
    opps = data.get("opportunities", [])
    acts = data.get("activities", [])
    cat_n = (cat or "overview").strip().lower()
    fc = [c for c in contacts if _in_range(c, range_key)]
    fo = [o for o in opps if _in_range(o, range_key)]
    fa = [a for a in acts if _in_range(a, range_key)]
    if cat_n == "contacts":
        return [["ID", "Name", "Company", "Email", "Phone", "Created"]] + [
            [str(c.get("id", "")), str(c.get("name", "")), str(c.get("company", "")),
             str(c.get("email", "")), str(c.get("phone", "")), str(c.get("created_at", ""))]
            for c in fc
        ]
    if cat_n == "opportunities":
        return [["ID", "Title", "Contact ID", "Value", "Stage", "Expected close", "Created"]] + [
            [str(o.get("id", "")), str(o.get("title", "")), str(o.get("contact_id", "") or ""),
             str(o.get("value", "")), str(o.get("stage", "")), str(o.get("expected_close", "")),
             str(o.get("created_at", ""))]
            for o in fo
        ]
    if cat_n == "activities":
        opp_map = {int(o.get("id")): o for o in opps if o.get("id") is not None}
        return [["ID", "Type", "Summary", "Due", "Status", "Owner", "Opportunity", "Created"]] + [
            [
                str(a.get("id", "")),
                str(a.get("type", "")),
                str(a.get("summary", "") or a.get("note", "")),
                str(a.get("due_date", "") or a.get("date", "")),
                str(a.get("status", "")),
                str(a.get("owner", "")),
                str((opp_map.get(int(a.get("opportunity_id") or 0)) or {}).get("title", "")),
                str(a.get("created_at", "")),
            ]
            for a in fa
        ]
    if cat_n == "pipeline":
        rows = [["Stage", "Label", "Count", "Total value"]]
        for st in STAGES:
            items = [o for o in fo if _normalize_stage(str(o.get("stage", "new"))) == st]
            total = sum(float(x.get("value", 0) or 0) for x in items)
            rows.append([st, STAGE_LABELS.get(st, st), str(len(items)), f"{currency}{total:,.2f}"])
        return rows
    open_v = sum(float(o.get("value", 0) or 0) for o in fo if _normalize_stage(str(o.get("stage", ""))) not in ("won", "lost"))
    won_v = sum(float(o.get("value", 0) or 0) for o in fo if _normalize_stage(str(o.get("stage", ""))) == "won")
    return [
        ["Metric", "Value"],
        ["Contacts (in range)", str(len(fc))],
        ["Opportunities (in range)", str(len(fo))],
        ["Activities (in range)", str(len(fa))],
        ["Pipeline value (open stages)", f"{currency}{open_v:,.2f}"],
        ["Won value (in range)", f"{currency}{won_v:,.2f}"],
    ]


@router.get("/reports/export")
def export_crm_report(
    auth: Annotated[AuthService, Depends(require_module("crm"))],
    category: str = Query("overview"),
    range: str = Query("30d"),
    format: str = Query("excel"),
):
    oid = auth.organization_id
    if not oid:
        raise HTTPException(status_code=400, detail="No workspace")
    data = _load(int(oid))
    profile = getattr(auth, "current_profile", None)
    currency = str(getattr(profile, "currency", "") or "")
    rows = _crm_rows(data, category, range, currency=currency)
    fmt = (format or "excel").strip().lower()
    title = f"CRM {category} report"
    if fmt in ("word", "docx"):
        content = export_docx_bytes(rows, title=title)
        return Response(
            content=content,
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            headers={"Content-Disposition": 'attachment; filename="crm_report.docx"'},
        )
    if fmt in ("powerpoint", "pptx", "ppt"):
        content = export_pptx_bytes(rows, title=title)
        return Response(
            content=content,
            media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
            headers={"Content-Disposition": 'attachment; filename="crm_report.pptx"'},
        )
    if fmt == "json":
        return {"category": category, "range": range, "rows": rows}
    if fmt == "csv":
        import csv
        import io

        buf = io.StringIO()
        w = csv.writer(buf)
        for r in rows:
            w.writerow(r)
        return Response(
            content=buf.getvalue().encode("utf-8-sig"),
            media_type="text/csv",
            headers={"Content-Disposition": 'attachment; filename="crm_report.csv"'},
        )
    content = export_grid_excel_bytes(rows, title=title)
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="crm_report.xlsx"'},
    )


@router.get("/presets")
def list_presets(auth: Annotated[AuthService, Depends(require_module("crm"))]):
    oid = auth.organization_id
    if not oid:
        raise HTTPException(status_code=400, detail="No workspace")
    with get_session() as db:
        rows = db.query(CrmPresetRow).filter_by(organization_id=oid).all()
        return [
            {
                "id": r.id,
                "name": r.name,
                "category": r.category,
                "range": r.range,
                "format": r.format,
            }
            for r in rows
        ]


@router.post("/presets")
def save_preset(body: CrmPresetIn, auth: Annotated[AuthService, Depends(require_module("crm"))]):
    oid = auth.organization_id
    if not oid:
        raise HTTPException(status_code=400, detail="No workspace")
    with get_session() as db:
        row = CrmPresetRow(
            organization_id=oid,
            name=body.name.strip(),
            category=body.category,
            range=body.range,
            format=body.format,
            created_by=_uname(auth),
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        return {
            "id": row.id,
            "name": row.name,
            "category": row.category,
            "range": row.range,
            "format": row.format,
        }


@router.delete("/presets/{preset_id}")
def delete_preset(preset_id: int, auth: Annotated[AuthService, Depends(require_module("crm"))]):
    oid = auth.organization_id
    if not oid:
        raise HTTPException(status_code=400, detail="No workspace")
    with get_session() as db:
        row = db.query(CrmPresetRow).filter_by(id=preset_id, organization_id=oid).first()
        if not row:
            raise HTTPException(status_code=404, detail="Preset not found")
        db.delete(row)
        db.commit()
    return {"message": "Deleted"}


@router.get("/view-variants")
def list_view_variants(auth: Annotated[AuthService, Depends(require_module("crm"))]):
    oid = auth.organization_id
    if not oid:
        raise HTTPException(status_code=400, detail="No workspace")
    with get_session() as db:
        rows = db.query(CrmViewVariantRow).filter_by(organization_id=oid).all()
        return [
            {
                "id": r.id,
                "name": r.name,
                "stage": r.stage,
                "activity": r.activity,
            }
            for r in rows
        ]


@router.post("/view-variants")
def save_view_variant(body: CrmViewVariantIn, auth: Annotated[AuthService, Depends(require_module("crm"))]):
    oid = auth.organization_id
    if not oid:
        raise HTTPException(status_code=400, detail="No workspace")
    name = body.name.strip()
    with get_session() as db:
        row = db.query(CrmViewVariantRow).filter_by(organization_id=oid, name=name).first()
        if row:
            row.stage = (body.stage or "all").strip().lower()
            row.activity = (body.activity or "all").strip().lower()
        else:
            row = CrmViewVariantRow(
                organization_id=oid,
                name=name,
                stage=(body.stage or "all").strip().lower(),
                activity=(body.activity or "all").strip().lower(),
                created_by=_uname(auth),
            )
            db.add(row)
        db.commit()
        db.refresh(row)
        return {
            "id": row.id,
            "name": row.name,
            "stage": row.stage,
            "activity": row.activity,
        }


@router.delete("/view-variants/{variant_id}")
def delete_view_variant(variant_id: int, auth: Annotated[AuthService, Depends(require_module("crm"))]):
    oid = auth.organization_id
    if not oid:
        raise HTTPException(status_code=400, detail="No workspace")
    with get_session() as db:
        row = db.query(CrmViewVariantRow).filter_by(id=variant_id, organization_id=oid).first()
        if not row:
            raise HTTPException(status_code=404, detail="View variant not found")
        db.delete(row)
        db.commit()
    return {"message": "Deleted"}


@router.get("/contacts/{contact_id}/profile")
def get_customer_profile(
    contact_id: int,
    svc: Annotated[CRMService, Depends(get_crm_service)],
):
    return api_call(svc.get_customer_profile, contact_id)
