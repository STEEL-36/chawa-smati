"""
Documents & Letters module.
- All staff: upload letters, receipts, bank slips → routed to HR/Accounts/Manager
- HR: upload letter templates for all departments
- Recipients: view & download documents sent to their role
- All staff: download HR letter templates
"""
import flet as ft
import os
from ui.theme import (
    PRIMARY, GREEN, RED, AMBER, BLUE, P,
    field, btn_primary, btn_ghost, divider,
    section_title, tab_btn, status_badge, page_header, panel,
    themed_dropdown,
)
from services.services import (
    StaffDocumentService, LetterTemplateService,
    ClaimRoutingService,
)
from models.models import (
    DOC_TYPES, RECIPIENT_ROLES, ROLE_LABELS,
    TEMPLATE_TYPES,
    normalize_doc_recipient_role,
)
from ui.flet_files import pick_needs_file_bytes, save_file_to_user
from ui.direct_upload import (
    direct_upload_enabled,
    open_direct_upload_bridge,
    create_upload_session,
)
from utils.file_limits import DOCUMENT_MAX_BYTES

DOC_TYPE_ICONS = {
    "Letter":    ft.Icons.DESCRIPTION_OUTLINED,
    "Receipt":   ft.Icons.RECEIPT_OUTLINED,
    "Bank Slip": ft.Icons.ACCOUNT_BALANCE_OUTLINED,
    "Report":    ft.Icons.ASSESSMENT_OUTLINED,
    "Contract":  ft.Icons.GAVEL_OUTLINED,
    "Other":     ft.Icons.ATTACH_FILE_OUTLINED,
}
DOC_TYPE_COLORS = {
    "Letter":    BLUE,
    "Receipt":   GREEN,
    "Bank Slip": AMBER,
    "Report":    PRIMARY,
    "Contract":  RED,
    "Other":     P("muted"),
}


def _staff_doc_status_badge_text(status: str, *, sender_listing: bool) -> str:
    """Human-readable badge; DB still uses pending/acknowledged/archived."""
    s = (status or "").strip().lower()
    if sender_listing:
        if s == "pending":
            return "Awaiting reply"
        if s == "acknowledged":
            return "Acknowledged"
        if s == "archived":
            return "Archived"
    else:
        if s == "pending":
            return "Needs review"
        if s == "acknowledged":
            return "Acknowledged"
        if s == "archived":
            return "Archived"
    return status or "—"


def _doc_row(doc, user_map, on_download, on_ack=None,
             on_delete=None, show_sender=False):
    icon  = DOC_TYPE_ICONS.get(doc.doc_type, ft.Icons.ATTACH_FILE_OUTLINED)
    color = DOC_TYPE_COLORS.get(doc.doc_type, PRIMARY)
    sc    = {"pending":   AMBER,
             "acknowledged": GREEN,
             "archived":  P("muted")}.get(doc.status, AMBER)

    sender = user_map.get(doc.uploaded_by, f"User #{doc.uploaded_by}")
    recip  = ROLE_LABELS.get(doc.recipient_role, doc.recipient_role or "—")

    controls = [
        ft.Container(
            content=ft.Icon(icon, color=color, size=18),
            bgcolor=P("accent"), border_radius=8,
            padding=ft.Padding.all(8),
            width=34, height=34,
        ),
        ft.Column([
            ft.Text(doc.title, color=P("text"), size=13,
                    weight=ft.FontWeight.W_500),
            ft.Row([
                ft.Text(doc.doc_type, color=color, size=11),
                ft.Text("•", color=P("muted"), size=11),
                ft.Text(
                    f"From: {sender}" if show_sender
                    else f"To: {recip}",
                    color=P("muted"), size=11),
                ft.Text("•", color=P("muted"), size=11),
                ft.Text(doc.created_at.strftime("%b %d, %Y %H:%M"),
                        color=P("muted"), size=11),
            ], spacing=4),
        ], spacing=2, expand=True),
        status_badge(doc.status, color=sc),
        ft.Row([
            ft.IconButton(
                ft.Icons.DOWNLOAD_OUTLINED,
                icon_color=BLUE, icon_size=18,
                on_click=on_download,
                tooltip="Download",
            ),
            *([ft.IconButton(
                ft.Icons.CHECK_CIRCLE_OUTLINE,
                icon_color=GREEN, icon_size=18,
                on_click=on_ack,
                tooltip="Acknowledge",
            )]
              if on_ack and doc.status == "pending" else []),
            *([ft.IconButton(
                ft.Icons.DELETE_OUTLINE,
                icon_color=RED, icon_size=18,
                on_click=on_delete,
                tooltip="Delete",
            )]
              if on_delete else []),
        ], spacing=0),
    ]

    return ft.Container(
        content=ft.Row(controls, spacing=10),
        bgcolor=P("card"),
        border=ft.Border.all(1, P("border")),
        border_radius=10,
        padding=ft.Padding.symmetric(horizontal=14, vertical=10),
    )


def build_documents(doc_svc: StaffDocumentService,
                    tmpl_svc: LetterTemplateService,
                    routing_svc: ClaimRoutingService,
                    page: ft.Page,
                    current_user,
                    user_map: dict) -> ft.Column:
    """
    user_map: {user_id: full_name}
    current_user: User model
    """
    role = current_user.role
    active_tab = ["my_docs"]
    content    = ft.Column(spacing=10, tight=True)
    tabs_row   = ft.Row(spacing=0, wrap=True)
    err_t      = ft.Text("", color=RED,   size=12)
    ok_t       = ft.Text("", color=GREEN, size=12)

    # Build tabs based on role
    TABS = [("my_docs", "My Documents")]
    # Anyone who can be chosen as "Send To" must see Inbox (e.g. sales, accountant).
    if role in RECIPIENT_ROLES:
        TABS.append(("inbox", "Inbox"))
    TABS.append(("templates", "Letter Templates"))
    if role in ("hr", "admin"):
        TABS.append(("upload_template", "Upload Template"))

    def build_tabs():
        tabs_row.controls.clear()
        for key, label in TABS:
            tabs_row.controls.append(
                tab_btn(label, active_tab[0] == key,
                        lambda e, k=key: switch(k)))

    def switch(k):
        active_tab[0] = k
        build_tabs(); load(); page.update()

    # ── My Documents (upload + view my uploads) ───────────────────────────────
    def show_my_docs():
        content.controls.clear()

        # Get routing for this role
        default_recipient = normalize_doc_recipient_role(
            routing_svc.get_routing(role)
        ) or "manager"
        if default_recipient not in RECIPIENT_ROLES:
            default_recipient = "manager"

        f_title  = field("Document Title",
                          "e.g. Monthly Expense Receipt")
        type_dd  = themed_dropdown(
            label="Document Type",
            options=[ft.DropdownOption(d) for d in DOC_TYPES],
            color=P("input_text"),
            label_style=ft.TextStyle(color=P("label")),
            bgcolor=P("accent"), border_color=P("border"),
            focused_border_color=PRIMARY, border_radius=10,
            expand=False, width=180,
        )
        recip_dd = themed_dropdown(
            label="Send To",
            value=default_recipient,
            options=[ft.DropdownOption(key=r, text=ROLE_LABELS.get(r, r))
                     for r in RECIPIENT_ROLES],
            color=P("input_text"),
            label_style=ft.TextStyle(color=P("label")),
            bgcolor=P("accent"), border_color=P("border"),
            focused_border_color=PRIMARY, border_radius=10,
            expand=False, width=200,
        )
        f_notes  = ft.TextField(
            label="Notes (optional)",
            hint_text="Any additional details...",
            color=P("input_text"),
            label_style=ft.TextStyle(color=P("label")),
            bgcolor=P("accent"), border_color=P("border"),
            focused_border_color=PRIMARY, border_radius=10,
            multiline=True, min_lines=2, max_lines=3,
            expand=True,
        )
        file_t   = ft.Text("No file selected.",
                            color=P("muted"), size=12)
        picked = {"path": None, "data": None, "name": None, "session_id": None, "token": None}

        async def _open_direct():
            err_t.value = ok_t.value = ""
            try:
                session = create_upload_session(
                    organization_id=getattr(getattr(doc_svc, "_auth", None), "organization_id", None),
                    user_id=current_user.id,
                    file_name="document-upload",
                    size_bytes=DOCUMENT_MAX_BYTES,
                    category="staff_doc",
                )
                picked["session_id"] = session["id"]
                picked["token"] = session["token"]
                picked["path"] = picked["data"] = picked["name"] = None
                file_t.value = (
                    "Direct upload opened — choose your file in the popup, "
                    "then click Upload & Send."
                )
                file_t.color = AMBER
                await open_direct_upload_bridge(page, session)
            except Exception as exc:
                err_t.value = str(exc)
            page.update()

        async def _do_pick():
            use_data = pick_needs_file_bytes(page)
            files = await ft.FilePicker().pick_files(
                allow_multiple=False,
                file_type=ft.FilePickerFileType.CUSTOM,
                allowed_extensions=[
                    "pdf","doc","docx","xls","xlsx",
                    "png","jpg","jpeg","txt","csv"],
                with_data=use_data,
            )
            if files:
                sel = files[0]
                picked["name"] = sel.name
                if use_data:
                    picked["path"] = None
                    picked["data"] = sel.bytes
                    if not picked["data"]:
                        picked["data"] = picked["name"] = None
                        file_t.value = "Could not read file."
                        file_t.color = RED
                        page.update()
                        return
                else:
                    picked["path"] = sel.path
                    picked["data"] = None
                    if not picked["path"] or not os.path.isfile(picked["path"]):
                        picked["path"] = picked["data"] = picked["name"] = None
                        file_t.value = "Could not access that file."
                        file_t.color = RED
                        page.update()
                        return
                file_t.value = f"Selected: {sel.name}"
                file_t.color = GREEN
                if not (f_title.value or "").strip():
                    f_title.value = os.path.splitext(sel.name)[0]
                page.update()
            else:
                picked["path"] = picked["data"] = picked["name"] = None
                file_t.value = "No file selected."
                file_t.color = P("muted")
                page.update()

        def upload(_):
            err_t.value = ok_t.value = ""
            title = (f_title.value or "").strip()
            dtype = type_dd.value
            recip = normalize_doc_recipient_role(recip_dd.value)
            if not title:
                err_t.value = "Title required."; page.update(); return
            if not dtype:
                err_t.value = "Select document type."; page.update(); return
            if not recip or recip not in RECIPIENT_ROLES:
                err_t.value = (
                    "Select who should receive this document (Send To)."
                )
                page.update()
                return
            path, data, name = picked["path"], picked["data"], picked["name"]
            session_id, token = picked.get("session_id"), picked.get("token")
            has_path = path and os.path.isfile(path)
            has_bytes = data and name
            has_session = session_id and token
            if not has_path and not has_bytes and not has_session:
                err_t.value = "Select a file first."; page.update(); return
            try:
                if has_session:
                    doc_svc.upload_from_session(
                        session_id,
                        token=token,
                        title=title,
                        doc_type=dtype,
                        notes=f_notes.value or "",
                        uploaded_by=current_user.id,
                        recipient_role=recip,
                    )
                elif has_bytes:
                    doc_svc.upload_from_bytes(
                        title=title,
                        doc_type=dtype,
                        file_bytes=data,
                        original_file_name=name,
                        notes=f_notes.value or "",
                        uploaded_by=current_user.id,
                        recipient_role=recip,
                    )
                else:
                    doc_svc.upload(
                        title=title, doc_type=dtype,
                        source_path=path,
                        notes=f_notes.value or "",
                        uploaded_by=current_user.id,
                        recipient_role=recip,
                    )
                ok_t.value = (
                    f"✓ '{title}' submitted to {ROLE_LABELS.get(recip, recip)}. "
                    "Awaiting reply until they acknowledge in their inbox."
                )
                f_title.value = f_notes.value = ""
                type_dd.value = None
                picked["path"] = picked["data"] = picked["name"] = None
                file_t.value = "No file selected."
                file_t.color = P("muted")
                show_my_docs(); page.update()
            except Exception as e:
                err_t.value = str(e); page.update()

        # My uploaded docs
        my_docs  = doc_svc.get_all(uploaded_by=current_user.id)
        list_col = ft.Column(spacing=6)

        pending_dl  = {"doc": None}

        async def _do_save():
            doc = pending_dl["doc"]
            pending_dl["doc"] = None
            if not doc:
                return
            try:
                ok_dl = await save_file_to_user(
                    page,
                    dialog_title="Save file",
                    file_name=doc.file_name,
                    disk_source_path=doc.stored_path,
                )
                if ok_dl:
                    ok_t.value = f"✓ Downloaded: {doc.file_name}"
                    ok_t.color = GREEN
                    page.update()
            except Exception as e:
                err_t.value = str(e)
                page.update()

        if not my_docs:
            list_col.controls.append(
                ft.Text("No documents uploaded yet.",
                        color=P("muted"), size=13))
        else:
            for doc in my_docs:
                def dl_fn(d):
                    def fn(_):
                        pending_dl["doc"] = d
                        page.run_task(_do_save)
                    return fn

                def del_fn(did):
                    def fn(_):
                        doc_svc.delete(did)
                        show_my_docs(); page.update()
                    return fn

                list_col.controls.append(
                    _doc_row(doc, user_map,
                              on_download=dl_fn(doc),
                              on_delete=del_fn(doc.id),
                              show_sender=False))

        content.controls += [
            panel(
                ft.Column([
                    ft.Text("Upload Document", color=P("text"),
                            size=14, weight=ft.FontWeight.W_600),
                    ft.Text(
                        "Upload receipts, bank slips, letters or "
                        "reports to HR, Accounts or your Manager.",
                        color=P("muted"), size=12),
                    divider(),
                    ft.Row([f_title, type_dd, recip_dd], spacing=10),
                    f_notes,
                    ft.Row([
                        ft.Button(
                            "Choose File",
                            icon=ft.Icons.ATTACH_FILE_OUTLINED,
                            on_click=lambda _: page.run_task(_do_pick),
                            style=ft.ButtonStyle(
                                bgcolor=P("accent"),
                                color=P("text"),
                                shape=ft.RoundedRectangleBorder(radius=10)),
                        ),
                        ft.Button(
                            "Direct to Storage",
                            icon=ft.Icons.CLOUD_UPLOAD_OUTLINED,
                            visible=direct_upload_enabled(page),
                            on_click=lambda _: page.run_task(_open_direct),
                            style=ft.ButtonStyle(
                                bgcolor=P("accent"),
                                color=PRIMARY,
                                shape=ft.RoundedRectangleBorder(radius=10)),
                        ),
                        file_t,
                    ], spacing=12),
                    ft.Row([
                        btn_primary("Upload & Send",
                                     icon=ft.Icons.SEND_OUTLINED,
                                     on_click=upload, color=PRIMARY),
                        err_t, ok_t,
                    ], spacing=10),
                    ft.Text(
                        f"📋 Your claims are routed to: "
                        f"{ROLE_LABELS.get(default_recipient, default_recipient)}",
                        color=AMBER, size=11),
                ], spacing=10),
                padding=16, radius=14),
            divider(),
            ft.Text(f"My Uploads ({len(my_docs)})",
                    color=P("text"), size=14,
                    weight=ft.FontWeight.W_600),
            ft.Text(
                "Awaiting reply means the recipient has not acknowledged yet "
                "(not an error).",
                color=P("muted"), size=11),
            list_col,
        ]

    # ── Inbox (for HR, Manager, Accounts, Admin) ──────────────────────────────
    def show_inbox():
        content.controls.clear()

        # Filter bar
        filter_dd = themed_dropdown(
            label="Filter by type",
            options=[ft.DropdownOption("All")] +
                    [ft.DropdownOption(d) for d in DOC_TYPES],
            color=P("input_text"),
            label_style=ft.TextStyle(color=P("label")),
            bgcolor=P("accent"), border_color=P("border"),
            focused_border_color=PRIMARY, border_radius=10,
            expand=False, width=180, value="All",
        )
        status_filter = themed_dropdown(
            label="Status",
            options=[ft.DropdownOption("all"),
                     ft.DropdownOption("pending"),
                     ft.DropdownOption("acknowledged"),
                     ft.DropdownOption("archived")],
            color=P("input_text"),
            label_style=ft.TextStyle(color=P("label")),
            bgcolor=P("accent"), border_color=P("border"),
            focused_border_color=PRIMARY, border_radius=10,
            expand=False, width=160, value="all",
        )

        list_col = ft.Column(spacing=6)
        pending_dl  = {"doc": None}
        inbox_count_t = ft.Text("", color=P("muted"), size=12)

        async def _do_save():
            doc = pending_dl["doc"]
            pending_dl["doc"] = None
            if not doc:
                return
            try:
                ok_dl = await save_file_to_user(
                    page,
                    dialog_title="Save file",
                    file_name=doc.file_name,
                    disk_source_path=doc.stored_path,
                )
                if ok_dl:
                    ok_t.value = f"✓ Downloaded: {doc.file_name}"
                    ok_t.color = GREEN
                    page.update()
            except Exception as e:
                err_t.value = str(e)
                page.update()

        def refresh_inbox():
            list_col.controls.clear()
            docs_src = doc_svc.get_all(recipient_role=role)
            inbox_count_t.value = f"{len(docs_src)} documents received"
            dtype  = filter_dd.value or "All"
            status = status_filter.value or "all"
            docs   = list(docs_src)
            if dtype != "All":
                docs = [d for d in docs if d.doc_type == dtype]
            if status != "all":
                docs = [d for d in docs if d.status == status]

            pending_count = len(
                [d for d in docs_src if d.status == "pending"]
            )
            if pending_count:
                list_col.controls.append(ft.Container(
                    content=ft.Row([
                        ft.Icon(ft.Icons.MARK_EMAIL_UNREAD_OUTLINED,
                                color=AMBER, size=16),
                        ft.Text(f"{pending_count} document(s) need review",
                                color=AMBER, size=12,
                                weight=ft.FontWeight.W_500),
                    ], spacing=8),
                    bgcolor=P("accent"),
                    border_radius=8,
                    padding=ft.Padding.symmetric(
                        horizontal=12, vertical=8)))

            if not docs:
                list_col.controls.append(
                    ft.Text("No documents in inbox.",
                            color=P("muted"), size=13))
                return

            for doc in docs:
                def dl_fn(d):
                    def fn(_):
                        pending_dl["doc"] = d
                        page.run_task(_do_save)
                    return fn

                def ack_fn(did):
                    def fn(_):
                        doc_svc.acknowledge(did)
                        refresh_inbox(); page.update()
                    return fn

                list_col.controls.append(
                    _doc_row(doc, user_map,
                              on_download=dl_fn(doc),
                              on_ack=ack_fn(doc.id),
                              show_sender=True))

        def on_filter_change(_):
            refresh_inbox(); page.update()

        filter_dd.on_select     = on_filter_change
        status_filter.on_select = on_filter_change
        refresh_inbox()

        content.controls += [
            panel(
                ft.Column([
                    ft.Row([
                        ft.Text("Document Inbox", color=P("text"),
                                size=14, weight=ft.FontWeight.W_600,
                                expand=True),
                        inbox_count_t,
                    ]),
                    ft.Row([filter_dd, status_filter, ok_t, err_t],
                           spacing=10),
                ], spacing=10),
                padding=16, radius=14),
            divider(),
            list_col,
        ]

    # ── Letter Templates (view & download) ────────────────────────────────────
    def show_templates():
        content.controls.clear()
        dept_dd = themed_dropdown(
            label="Filter by Department",
            options=[ft.DropdownOption("all")] + [
                ft.DropdownOption(d) for d in [
                    "all","HR","Finance","Sales",
                    "IT","Operations","Management"]],
            color=P("input_text"),
            label_style=ft.TextStyle(color=P("label")),
            bgcolor=P("accent"), border_color=P("border"),
            focused_border_color=PRIMARY, border_radius=10,
            expand=False, width=200, value="all",
        )

        list_col    = ft.Column(spacing=6)
        pending_dl  = {"tmpl": None}

        async def _do_save():
            tmpl = pending_dl["tmpl"]
            pending_dl["tmpl"] = None
            if not tmpl:
                return
            try:
                ok_dl = await save_file_to_user(
                    page,
                    dialog_title="Save template",
                    file_name=tmpl.file_name,
                    disk_source_path=tmpl.stored_path,
                )
                if ok_dl:
                    ok_t.value = f"✓ Downloaded: {tmpl.file_name}"
                    ok_t.color = GREEN
                    page.update()
            except Exception as e:
                err_t.value = str(e)
                page.update()

        def refresh():
            list_col.controls.clear()
            dept    = dept_dd.value or "all"
            tmpls   = tmpl_svc.get_all(department=dept)
            if not tmpls:
                list_col.controls.append(
                    ft.Text("No templates available.",
                            color=P("muted"), size=13))
                return

            # Group by type
            by_type = {}
            for t in tmpls:
                by_type.setdefault(t.template_type, []).append(t)

            for ttype, items in by_type.items():
                list_col.controls.append(ft.Container(
                    content=ft.Text(
                        ttype.upper(), color=PRIMARY,
                        size=11, weight=ft.FontWeight.BOLD),
                    padding=ft.Padding.only(top=8, bottom=4)))

                for tmpl in items:
                    def dl_fn(t):
                        def fn(_):
                            pending_dl["tmpl"] = t
                            page.run_task(_do_save)
                        return fn

                    def del_fn(tid):
                        def fn(_):
                            tmpl_svc.delete(tid)
                            refresh(); page.update()
                        return fn

                    list_col.controls.append(ft.Container(
                        content=ft.Row([
                            ft.Container(
                                content=ft.Icon(
                                    ft.Icons.DESCRIPTION_OUTLINED,
                                    color=BLUE, size=18),
                                bgcolor=P("accent"),
                                border_radius=8,
                                padding=ft.Padding.all(8),
                                width=34, height=34),
                            ft.Column([
                                ft.Text(tmpl.title, color=P("text"),
                                        size=13,
                                        weight=ft.FontWeight.W_500),
                                ft.Row([
                                    ft.Text(tmpl.department,
                                            color=BLUE, size=11),
                                    ft.Text("•", color=P("muted"),
                                            size=11),
                                    ft.Text(
                                        tmpl.created_at.strftime(
                                            "%b %d, %Y"),
                                        color=P("muted"), size=11),
                                    *([ft.Text(f"• {tmpl.notes}",
                                               color=P("muted"),
                                               size=11)]
                                      if tmpl.notes else []),
                                ], spacing=4),
                            ], spacing=2, expand=True),
                            ft.IconButton(
                                ft.Icons.DOWNLOAD_OUTLINED,
                                icon_color=BLUE, icon_size=18,
                                on_click=dl_fn(tmpl),
                                tooltip="Download template",
                            ),
                            *([ft.IconButton(
                                ft.Icons.DELETE_OUTLINE,
                                icon_color=RED, icon_size=18,
                                on_click=del_fn(tmpl.id),
                                tooltip="Delete template",
                            )]
                              if role in ("hr", "admin") else []),
                        ], spacing=10),
                        bgcolor=P("card"),
                        border=ft.Border.all(1, P("border")),
                        border_radius=10,
                        padding=ft.Padding.symmetric(
                            horizontal=14, vertical=11)))

        dept_dd.on_select = lambda _: (refresh(), page.update())
        refresh()

        content.controls += [
            panel(
                ft.Column([
                    ft.Row([
                        ft.Text("Letter Templates", color=P("text"),
                                size=14, weight=ft.FontWeight.W_600,
                                expand=True),
                        dept_dd,
                    ]),
                    ft.Text(
                        "Official letter templates uploaded by HR. "
                        "Download and use them for official correspondence.",
                        color=P("muted"), size=12),
                    ft.Row([ok_t, err_t], spacing=10),
                ], spacing=10),
                padding=16, radius=14),
            divider(),
            list_col,
        ]

    # ── Upload Template (HR/Admin only) ───────────────────────────────────────
    def show_upload_template():
        content.controls.clear()
        f_title = field("Template Title",
                         "e.g. Annual Leave Approval Letter")
        dept_dd = themed_dropdown(
            label="Target Department",
            options=[ft.DropdownOption(d) for d in [
                "all","HR","Finance","Sales",
                "IT","Operations","Management"]],
            color=P("input_text"),
            label_style=ft.TextStyle(color=P("label")),
            bgcolor=P("accent"), border_color=P("border"),
            focused_border_color=PRIMARY, border_radius=10,
            expand=False, width=200,
        )
        type_dd = themed_dropdown(
            label="Template Type",
            options=[ft.DropdownOption(t) for t in TEMPLATE_TYPES],
            color=P("input_text"),
            label_style=ft.TextStyle(color=P("label")),
            bgcolor=P("accent"), border_color=P("border"),
            focused_border_color=PRIMARY, border_radius=10,
            expand=False, width=200,
        )
        f_notes = ft.TextField(
            label="Notes (optional)",
            hint_text="Instructions for use...",
            color=P("input_text"),
            label_style=ft.TextStyle(color=P("label")),
            bgcolor=P("accent"), border_color=P("border"),
            focused_border_color=PRIMARY,
            border_radius=10, multiline=True,
            min_lines=2, max_lines=3, expand=True,
        )
        file_t   = ft.Text("No file selected.",
                            color=P("muted"), size=12)
        picked = {"path": None, "data": None, "name": None, "session_id": None, "token": None}

        async def _open_direct():
            err_t.value = ok_t.value = ""
            try:
                session = create_upload_session(
                    organization_id=getattr(getattr(doc_svc, "_auth", None), "organization_id", None),
                    user_id=current_user.id,
                    file_name="template-upload",
                    size_bytes=DOCUMENT_MAX_BYTES,
                    category="template",
                )
                picked["session_id"] = session["id"]
                picked["token"] = session["token"]
                picked["path"] = picked["data"] = picked["name"] = None
                file_t.value = (
                    "Direct upload opened — choose your file in the popup, "
                    "then click Upload Template."
                )
                file_t.color = AMBER
                await open_direct_upload_bridge(page, session)
            except Exception as exc:
                err_t.value = str(exc)
            page.update()

        async def _do_pick():
            use_data = pick_needs_file_bytes(page)
            files = await ft.FilePicker().pick_files(
                allow_multiple=False,
                file_type=ft.FilePickerFileType.CUSTOM,
                allowed_extensions=[
                    "pdf","doc","docx","odt","txt"],
                with_data=use_data,
            )
            if files:
                sel = files[0]
                picked["name"] = sel.name
                if use_data:
                    picked["path"] = None
                    picked["data"] = sel.bytes
                    if not picked["data"]:
                        picked["data"] = picked["name"] = None
                        file_t.value = "Could not read file."
                        file_t.color = RED
                        page.update()
                        return
                else:
                    picked["path"] = sel.path
                    picked["data"] = None
                    if not picked["path"] or not os.path.isfile(picked["path"]):
                        picked["path"] = picked["data"] = picked["name"] = None
                        file_t.value = "Could not access that file."
                        file_t.color = RED
                        page.update()
                        return
                file_t.value = f"Selected: {sel.name}"
                file_t.color = GREEN
                if not (f_title.value or "").strip():
                    f_title.value = os.path.splitext(sel.name)[0]
                page.update()
            else:
                picked["path"] = picked["data"] = picked["name"] = None
                file_t.value = "No file selected."
                file_t.color = P("muted")
                page.update()

        def upload(_):
            err_t.value = ok_t.value = ""
            title = (f_title.value or "").strip()
            dept  = dept_dd.value
            ttype = type_dd.value
            if not title or not dept or not ttype:
                err_t.value = "Title, department and type required."
                page.update(); return
            path, data, name = picked["path"], picked["data"], picked["name"]
            session_id, token = picked.get("session_id"), picked.get("token")
            has_path = path and os.path.isfile(path)
            has_bytes = data and name
            has_session = session_id and token
            if not has_path and not has_bytes and not has_session:
                err_t.value = "Select a file first."
                page.update(); return
            try:
                if has_session:
                    tmpl_svc.upload_from_session(
                        session_id,
                        token=token,
                        title=title,
                        department=dept,
                        template_type=ttype,
                        notes=f_notes.value or "",
                        uploaded_by=current_user.id,
                    )
                elif has_bytes:
                    tmpl_svc.upload_from_bytes(
                        title=title,
                        department=dept,
                        template_type=ttype,
                        file_bytes=data,
                        original_file_name=name,
                        notes=f_notes.value or "",
                        uploaded_by=current_user.id,
                    )
                else:
                    tmpl_svc.upload(
                        title=title, department=dept,
                        template_type=ttype,
                        source_path=path,
                        notes=f_notes.value or "",
                        uploaded_by=current_user.id,
                    )
                ok_t.value = f"✓ Template '{title}' uploaded."
                f_title.value = f_notes.value = ""
                dept_dd.value = type_dd.value = None
                picked["path"] = picked["data"] = picked["name"] = None
                file_t.value  = "No file selected."
                file_t.color  = P("muted")
                show_upload_template(); page.update()
            except Exception as e:
                err_t.value = str(e); page.update()

        # Existing templates (HR can manage)
        all_tmpls = tmpl_svc.get_all()
        list_col  = ft.Column(spacing=5)
        for tmpl in all_tmpls[:10]:
            list_col.controls.append(ft.Container(
                content=ft.Row([
                    ft.Icon(ft.Icons.DESCRIPTION_OUTLINED,
                            color=BLUE, size=16),
                    ft.Text(tmpl.title, color=P("text"),
                            size=12, expand=True),
                    ft.Text(tmpl.department, color=P("muted"),
                            size=11, width=80),
                    ft.Text(tmpl.template_type, color=AMBER,
                            size=11, width=120),
                    ft.IconButton(
                        ft.Icons.DELETE_OUTLINE,
                        icon_color=RED, icon_size=15,
                        on_click=lambda e, tid=tmpl.id: (
                            tmpl_svc.delete(tid),
                            show_upload_template(),
                            page.update())),
                ], spacing=8),
                bgcolor=P("card"),
                border=ft.Border.all(1, P("border")),
                border_radius=8,
                padding=ft.Padding.symmetric(
                    horizontal=12, vertical=8)))

        content.controls += [
            panel(
                ft.Column([
                    ft.Text("Upload Letter Template", color=P("text"),
                            size=14, weight=ft.FontWeight.W_600),
                    ft.Text(
                        "Upload official letter templates for all "
                        "staff to download and use.",
                        color=P("muted"), size=12),
                    divider(),
                    ft.Row([f_title, dept_dd, type_dd], spacing=10),
                    f_notes,
                    ft.Row([
                        ft.Button(
                            "Choose File",
                            icon=ft.Icons.ATTACH_FILE_OUTLINED,
                            on_click=lambda _: page.run_task(_do_pick),
                            style=ft.ButtonStyle(
                                bgcolor=P("accent"),
                                color=P("text"),
                                shape=ft.RoundedRectangleBorder(
                                    radius=10)),
                        ),
                        ft.Button(
                            "Direct to Storage",
                            icon=ft.Icons.CLOUD_UPLOAD_OUTLINED,
                            visible=direct_upload_enabled(page),
                            on_click=lambda _: page.run_task(_open_direct),
                            style=ft.ButtonStyle(
                                bgcolor=P("accent"),
                                color=BLUE,
                                shape=ft.RoundedRectangleBorder(radius=10)),
                        ),
                        file_t,
                    ], spacing=12),
                    ft.Row([
                        btn_primary("Upload Template",
                                     icon=ft.Icons.UPLOAD_OUTLINED,
                                     on_click=upload, color=BLUE),
                        err_t, ok_t,
                    ], spacing=10),
                ], spacing=10),
                padding=16, radius=14),
            divider(),
            ft.Text(f"All Templates ({len(all_tmpls)})",
                    color=P("text"), size=13,
                    weight=ft.FontWeight.W_600),
            list_col,
        ]

    # ── Router ────────────────────────────────────────────────────────────────
    def load():
        t = active_tab[0]
        if t == "my_docs":         show_my_docs()
        elif t == "inbox":          show_inbox()
        elif t == "templates":      show_templates()
        elif t == "upload_template":show_upload_template()

    build_tabs(); load()

    return ft.Column([
        page_header("Documents & Letters",
                    "Upload, send and download documents"),
        divider(),
        panel(tabs_row, padding=0, radius=10),
        content,
    ], spacing=14, tight=True, expand=False)
