"""CRM API — Flet `crm_view.py` JSON store parity."""

from __future__ import annotations

import json
import os
from datetime import date, datetime, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field

from backend.app.auth.dependencies import require_module
from services.services import AuthService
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


def _crm_path(org_id: int) -> str:
    os.makedirs("uploads", exist_ok=True)
    return os.path.join("uploads", f"crm_org_{org_id}.json")


def _empty() -> dict[str, Any]:
    return {
        "contacts": [],
        "opportunities": [],
        "activities": [],
        "report_presets": [],
        "view_variants": [],
        "meta": {},
    }


def _load(org_id: int) -> dict[str, Any]:
    path = _crm_path(org_id)
    if not os.path.isfile(path):
        return _empty()
    with open(path, encoding="utf-8") as f:
        data = json.load(f) or {}
    for key in ("contacts", "opportunities", "activities", "report_presets", "view_variants"):
        data.setdefault(key, [])
    data.setdefault("meta", {})
    return data


def _save(org_id: int, data: dict[str, Any]) -> None:
    with open(_crm_path(org_id), "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def _next_id(items: list[dict[str, Any]]) -> int:
    return max([int(i.get("id") or 0) for i in items] + [0]) + 1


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
    _save(int(oid), payload)
    return payload


@router.post("/contacts")
def add_contact(body: ContactIn, auth: Annotated[AuthService, Depends(require_module("crm"))]):
    oid = auth.organization_id
    if not oid:
        raise HTTPException(status_code=400, detail="No workspace")
    data = _load(int(oid))
    contacts = data.setdefault("contacts", [])
    contact = {
        "id": _next_id(contacts),
        **body.model_dump(),
        "created_at": datetime.now().isoformat(),
        "created_by": _uname(auth),
    }
    contacts.append(contact)
    _save(int(oid), data)
    return contact


@router.post("/opportunities")
def add_opportunity(body: OpportunityIn, auth: Annotated[AuthService, Depends(require_module("crm"))]):
    oid = auth.organization_id
    if not oid:
        raise HTTPException(status_code=400, detail="No workspace")
    data = _load(int(oid))
    opps = data.setdefault("opportunities", [])
    contact_id = body.contact_id
    if contact_id is None and body.contact_name:
        # Resolve legacy free-text name to contact id when possible
        for c in data.get("contacts") or []:
            if str(c.get("name", "")).strip().lower() == body.contact_name.strip().lower():
                contact_id = int(c.get("id"))
                break
    opp = {
        "id": _next_id(opps),
        "title": body.title.strip(),
        "contact_id": contact_id,
        "value": float(body.value or 0),
        "stage": _normalize_stage(body.stage),
        "expected_close": (body.expected_close or "").strip() or str(date.today()),
        "created_at": datetime.now().isoformat(),
        "created_by": _uname(auth),
    }
    opps.append(opp)
    _save(int(oid), data)
    return opp


@router.post("/activities")
def add_activity(body: ActivityIn, auth: Annotated[AuthService, Depends(require_module("crm"))]):
    oid = auth.organization_id
    if not oid:
        raise HTTPException(status_code=400, detail="No workspace")
    summary = (body.summary or body.note or "").strip()
    if not summary:
        raise HTTPException(status_code=400, detail="Activity summary is required.")
    data = _load(int(oid))
    acts = data.setdefault("activities", [])
    act = {
        "id": _next_id(acts),
        "opportunity_id": body.opportunity_id,
        "type": (body.type or "todo").strip().lower(),
        "summary": summary,
        "due_date": (body.due_date or str(date.today())).strip(),
        "status": "open",
        "owner": _uname(auth),
        "created_at": datetime.now().isoformat(),
    }
    acts.append(act)
    _save(int(oid), data)
    return act


@router.patch("/activities/{activity_id}/done")
def mark_activity_done(
    activity_id: int,
    auth: Annotated[AuthService, Depends(require_module("crm"))],
):
    oid = auth.organization_id
    if not oid:
        raise HTTPException(status_code=400, detail="No workspace")
    data = _load(int(oid))
    found = None
    for a in data.get("activities") or []:
        if int(a.get("id") or 0) == int(activity_id):
            a["status"] = "done"
            a["done_at"] = datetime.now().isoformat()
            found = a
            break
    if not found:
        raise HTTPException(status_code=404, detail="Activity not found")
    _save(int(oid), data)
    return found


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
    return _load(int(oid)).get("report_presets") or []


@router.post("/presets")
def save_preset(body: CrmPresetIn, auth: Annotated[AuthService, Depends(require_module("crm"))]):
    oid = auth.organization_id
    if not oid:
        raise HTTPException(status_code=400, detail="No workspace")
    data = _load(int(oid))
    presets = data.setdefault("report_presets", [])
    preset = {
        "id": _next_id(presets),
        "name": body.name.strip(),
        "category": body.category,
        "range": body.range,
        "format": body.format,
        "updated_at": datetime.now().isoformat(),
    }
    presets.append(preset)
    _save(int(oid), data)
    return preset


@router.delete("/presets/{preset_id}")
def delete_preset(preset_id: int, auth: Annotated[AuthService, Depends(require_module("crm"))]):
    oid = auth.organization_id
    if not oid:
        raise HTTPException(status_code=400, detail="No workspace")
    data = _load(int(oid))
    data["report_presets"] = [p for p in (data.get("report_presets") or []) if int(p.get("id") or 0) != int(preset_id)]
    _save(int(oid), data)
    return {"message": "Deleted"}


@router.get("/view-variants")
def list_view_variants(auth: Annotated[AuthService, Depends(require_module("crm"))]):
    oid = auth.organization_id
    if not oid:
        raise HTTPException(status_code=400, detail="No workspace")
    return _load(int(oid)).get("view_variants") or []


@router.post("/view-variants")
def save_view_variant(body: CrmViewVariantIn, auth: Annotated[AuthService, Depends(require_module("crm"))]):
    oid = auth.organization_id
    if not oid:
        raise HTTPException(status_code=400, detail="No workspace")
    data = _load(int(oid))
    variants = data.setdefault("view_variants", [])
    name = body.name.strip()
    existing = next((v for v in variants if str(v.get("name", "")).strip().lower() == name.lower()), None)
    payload = {
        "name": name,
        "stage": (body.stage or "all").strip().lower(),
        "activity": (body.activity or "all").strip().lower(),
        "updated_at": datetime.now().isoformat(),
    }
    if existing:
        existing.update(payload)
        _save(int(oid), data)
        return existing
    payload["id"] = _next_id(variants)
    variants.append(payload)
    _save(int(oid), data)
    return payload


@router.delete("/view-variants/{variant_id}")
def delete_view_variant(variant_id: int, auth: Annotated[AuthService, Depends(require_module("crm"))]):
    oid = auth.organization_id
    if not oid:
        raise HTTPException(status_code=400, detail="No workspace")
    data = _load(int(oid))
    data["view_variants"] = [
        v for v in (data.get("view_variants") or []) if int(v.get("id") or 0) != int(variant_id)
    ]
    _save(int(oid), data)
    return {"message": "Deleted"}
