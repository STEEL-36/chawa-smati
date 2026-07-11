import flet as ft
from datetime import date, datetime
from ui.theme import (P,
    PRIMARY, GREEN, RED, AMBER, BLUE, WHITE,
    field, date_field, btn_primary, btn_ghost, divider, section_title, table_header,
    status_badge, tab_btn, panel,
    themed_dropdown,
)
from services.services import HRService


def build_hr(svc: HRService, page: ft.Page,
             currency="$", current_user_id=None,
             current_user_role=None) -> ft.Column:
    active_tab = ["employees"]
    content    = ft.Column(spacing=10, tight=True)
    tabs_row   = ft.Row(spacing=0, wrap=True)
    err_t      = ft.Text("", color=RED,   size=12)
    ok_t       = ft.Text("", color=GREEN, size=12)
    can_approve_claims = current_user_role in ("admin", "manager", "accountant")

    TABS = [
        ("employees",   "Employees"),
        ("contracts",   "Contracts"),
        ("departments", "Departments"),
        ("attendance",  "Attendance"),
        ("leave",       "Leave"),
        ("payroll",     "Payroll"),
        ("recruitment", "Recruitment"),
        ("appraisals",  "Appraisals"),
        ("claims",      "Expense Claims"),
    ]

    def switch(tab):
        active_tab[0] = tab
        build_tabs(); load_content(); page.update()

    def build_tabs():
        tabs_row.controls.clear()
        for key, label in TABS:
            tabs_row.controls.append(
                tab_btn(label, active_tab[0] == key,
                        lambda e, k=key: switch(k)))

    # ── Employees ─────────────────────────────────────────────────────────────
    def show_employees():
        content.controls.clear()
        depts = svc.get_departments()
        dept_opts = [ft.DropdownOption(key=str(d.id), text=d.name)
                     for d in depts]

        f_fn   = field("First Name", "John")
        f_ln   = field("Last Name",  "Doe")
        f_em   = field("Email", "john@company.com",
                        keyboard=ft.KeyboardType.EMAIL)
        f_ph   = field("Phone", "+255 700 000000",
                        expand=False, width=160)
        f_job  = field("Job Title", "Sales Executive")
        f_sal  = field("Salary", "0.00",
                        keyboard=ft.KeyboardType.NUMBER,
                        expand=False, width=140)
        f_hire = date_field(page, "Hire Date", str(date.today()),
                            expand=False, width=150)
        dept_dd = themed_dropdown(
            label="Department",
            options=dept_opts,
            color=P("text"), bgcolor=P("accent"),
            border_color=P("border"), focused_border_color=PRIMARY,
            border_radius=10, expand=False, width=200,
        )

        def add_emp(_):
            err_t.value = ok_t.value = ""
            fn = f_fn.value or ""; ln = f_ln.value or ""
            em = f_em.value or ""; ph = f_ph.value or ""
            job = f_job.value or ""
            did = int(dept_dd.value) if dept_dd.value else None
            try:
                sal  = float(f_sal.value or 0)
                hire = date.fromisoformat(f_hire.value)
            except ValueError:
                err_t.value = "Invalid salary or date."; page.update(); return
            if not fn or not ln or not em:
                err_t.value = "Name and email required."; page.update(); return
            svc.add_employee(fn, ln, em, ph, did, job, hire, sal)
            ok_t.value = f"✓ {fn} {ln} added."
            show_employees(); page.update()

        emps = svc.get_employees()
        list_col = ft.Column(spacing=5)

        # Header
        list_col.controls.append(table_header([
                ft.Text("Name",       color=P("muted"), size=11,
                        weight=ft.FontWeight.W_600, expand=3),
                ft.Text("Title",      color=P("muted"), size=11,
                        weight=ft.FontWeight.W_600, expand=2),
                ft.Text("Department", color=P("muted"), size=11,
                        weight=ft.FontWeight.W_600, expand=2),
                ft.Text("Salary",     color=P("muted"), size=11,
                        weight=ft.FontWeight.W_600, expand=2),
                ft.Text("Status",     color=P("muted"), size=11,
                        weight=ft.FontWeight.W_600, expand=1),
                ft.Text("",           color=P("muted"), size=11, expand=1),
            ]))

        dept_map = {d.id: d.name for d in depts}
        for e in emps:
            def term_fn(eid):
                def fn(_):
                    svc.terminate(eid); show_employees(); page.update()
                return fn

            list_col.controls.append(ft.Container(
                content=ft.Row([
                    ft.Column([
                        ft.Text(e.full_name, color=P("text"), size=13,
                                weight=ft.FontWeight.W_500),
                        ft.Text(e.email, color=P("muted"), size=11),
                        ft.Text(
                            "Linked to staff account"
                            if e.user_id else "No linked staff account",
                            color=BLUE if e.user_id else AMBER,
                            size=10),
                    ], expand=3, spacing=1),
                    ft.Text(e.job_title or "—", color=P("text"),
                            size=12, expand=2),
                    ft.Text(dept_map.get(e.department_id, "—"),
                            color=P("muted"), size=12, expand=2),
                    ft.Text(f"{currency}{e.salary:,.2f}",
                            color=GREEN, size=13, expand=2),
                    ft.Container(content=status_badge(e.status), expand=1),
                    ft.IconButton(ft.Icons.PERSON_OFF_OUTLINED,
                                   icon_color=RED, icon_size=16,
                                   tooltip="Terminate",
                                   on_click=term_fn(e.id),
                                   visible=e.status=="active",
                                   expand=1),
                ], spacing=8),
                bgcolor=P("card"), border=ft.Border.all(1, P("border")),
                border_radius=10,
                padding=ft.Padding.symmetric(horizontal=14, vertical=10)))

        content.controls.append(panel(
            ft.Column([
                ft.Text("Add Employee", color=P("text"), size=13,
                        weight=ft.FontWeight.W_600),
                ft.Text(
                    "If a staff account already exists with the same email address, "
                    "it will be linked automatically.",
                    color=P("muted"), size=12),
                ft.Row([f_fn, f_ln, f_em, f_ph], spacing=10),
                ft.Row([f_job, dept_dd, f_sal, f_hire], spacing=10),
                ft.Row([btn_primary("Add Employee", icon=ft.Icons.PERSON_ADD_OUTLINED,
                                     on_click=add_emp, color=PRIMARY),
                        err_t, ok_t], spacing=10),
            ], spacing=10),
            padding=14, radius=12))
        content.controls.append(divider())
        content.controls.append(
            ft.Text(f"{len(emps)} Active Employees",
                    color=P("muted"), size=12))
        content.controls.append(list_col)

    # ── Contracts ────────────────────────────────────────────────────────────
    def show_contracts():
        content.controls.clear()
        emps = svc.get_employees(status=None)
        emp_opts = [ft.DropdownOption(key=str(e.id), text=e.full_name)
                    for e in emps]

        emp_dd = themed_dropdown(
            label="Employee", options=emp_opts,
            color=P("text"), bgcolor=P("accent"),
            border_color=P("border"), focused_border_color=PRIMARY,
            border_radius=10, expand=True,
        )
        ctype_dd = themed_dropdown(
            label="Contract Type",
            options=[ft.DropdownOption(t) for t in
                     ["permanent", "contract", "parttime"]],
            color=P("text"), bgcolor=P("accent"),
            border_color=P("border"), focused_border_color=PRIMARY,
            border_radius=10, expand=False, width=170,
        )
        f_start = date_field(page, "Start Date", str(date.today()),
                             expand=False, width=150)
        f_end = date_field(page, "End Date", "",
                           expand=False, width=150, optional=True)
        f_sal = field("Salary", "0.00",
                       keyboard=ft.KeyboardType.NUMBER,
                       expand=False, width=140)
        f_notes = field("Notes", "Optional terms or remarks")

        def add_contract(_):
            err_t.value = ok_t.value = ""
            if not emp_dd.value or not ctype_dd.value:
                err_t.value = "Employee and contract type required."
                page.update(); return
            try:
                start = date.fromisoformat(f_start.value)
                end = (date.fromisoformat(f_end.value)
                       if (f_end.value or "").strip() else None)
                salary = float(f_sal.value or 0)
            except ValueError:
                err_t.value = "Invalid dates or salary."
                page.update(); return
            try:
                svc.add_contract(
                    int(emp_dd.value), ctype_dd.value, start, salary,
                    end_date=end, notes=f_notes.value or "")
                ok_t.value = "✓ Contract added."
                show_contracts(); page.update()
            except ValueError as e:
                err_t.value = str(e); page.update()

        contracts = []
        emp_map = {e.id: e.full_name for e in emps}
        for emp in emps:
            for contract in svc.get_contracts(emp.id):
                contracts.append((emp, contract))
        contracts.sort(
            key=lambda item: item[1].start_date or date.min,
            reverse=True,
        )

        list_col = ft.Column(spacing=6)
        if not contracts:
            list_col.controls.append(
                ft.Text("No contracts created yet.",
                        color=P("muted"), size=13))
        else:
            for emp, contract in contracts:
                period = (
                    f"{contract.start_date} → {contract.end_date}"
                    if contract.end_date else f"{contract.start_date} → Open"
                )
                list_col.controls.append(ft.Container(
                    content=ft.Row([
                        ft.Column([
                            ft.Text(emp_map.get(emp.id, emp.full_name),
                                    color=P("text"), size=13,
                                    weight=ft.FontWeight.W_500),
                            ft.Text(contract.notes or "No notes",
                                    color=P("muted"), size=10,
                                    overflow=ft.TextOverflow.ELLIPSIS),
                        ], expand=3, spacing=1),
                        ft.Text(contract.type, color=AMBER,
                                size=12, expand=2),
                        ft.Text(period, color=P("muted"),
                                size=11, expand=3),
                        ft.Text(f"{currency}{contract.salary:,.2f}",
                                color=GREEN, size=13, expand=2),
                        status_badge(contract.status.title()),
                    ], spacing=8),
                    bgcolor=P("card"), border=ft.Border.all(1, P("border")),
                    border_radius=10,
                    padding=ft.Padding.symmetric(horizontal=14, vertical=10)))

        content.controls += [
            panel(
                ft.Column([
                    ft.Text("Add Contract", color=P("text"), size=13,
                            weight=ft.FontWeight.W_600),
                    ft.Row([emp_dd, ctype_dd, f_start, f_end, f_sal],
                           spacing=10),
                    f_notes,
                    ft.Row([btn_primary("Save Contract",
                                         icon=ft.Icons.DESCRIPTION_OUTLINED,
                                         on_click=add_contract, color=BLUE),
                            err_t, ok_t], spacing=10),
                ], spacing=10),
                padding=14, radius=12),
            divider(),
            list_col,
        ]

    # ── Departments ───────────────────────────────────────────────────────────
    def show_departments():
        content.controls.clear()
        f_dname = field("Department Name", "e.g. Finance")

        def add_dept(_):
            err_t.value = ok_t.value = ""
            name = f_dname.value or ""
            if not name:
                err_t.value = "Name required."; page.update(); return
            try:
                svc.add_department(name)
                ok_t.value = f"✓ '{name}' created."
                f_dname.value = ""
                show_departments(); page.update()
            except ValueError as e:
                err_t.value = str(e); page.update()

        depts = svc.get_departments()
        emps  = svc.get_employees()
        dept_count = {}
        for e in emps:
            if e.department_id:
                dept_count[e.department_id] = dept_count.get(
                    e.department_id, 0) + 1

        list_col = ft.Column(spacing=6)
        for d in depts:
            count = dept_count.get(d.id, 0)
            list_col.controls.append(ft.Container(
                content=ft.Row([
                    ft.Icon(ft.Icons.BUSINESS_OUTLINED,
                            color=PRIMARY, size=20),
                    ft.Text(d.name, color=P("text"), size=14,
                            weight=ft.FontWeight.W_500, expand=True),
                    ft.Container(
                        content=ft.Text(f"{count} employees",
                                        color=PRIMARY, size=11),
                        bgcolor=P("accent"), border_radius=20,
                        padding=ft.Padding.symmetric(horizontal=10, vertical=4)),
                    ft.IconButton(ft.Icons.DELETE_OUTLINE,
                                   icon_color=RED, icon_size=16,
                                   on_click=lambda e, did=d.id: (
                                       svc.delete_department(did),
                                       show_departments(),
                                       page.update())),
                ], spacing=12),
                bgcolor=P("card"), border=ft.Border.all(1, P("border")),
                border_radius=10,
                padding=ft.Padding.symmetric(horizontal=16, vertical=12)))

        content.controls += [
            panel(
                ft.Column([
                    ft.Text("Add Department", color=P("text"), size=13,
                            weight=ft.FontWeight.W_600),
                    ft.Row([f_dname,
                            btn_primary("Add", icon=ft.Icons.ADD,
                                         on_click=add_dept, color=PRIMARY),
                            err_t, ok_t], spacing=10),
                ], spacing=10),
                padding=14, radius=12),
            divider(), list_col,
        ]

    # ── Attendance ────────────────────────────────────────────────────────────
    def show_attendance():
        content.controls.clear()
        emps = svc.get_employees()
        emp_opts = [ft.DropdownOption(key=str(e.id), text=e.full_name)
                    for e in emps]
        emp_dd = themed_dropdown(
            label="Employee", options=emp_opts,
            color=P("text"), bgcolor=P("accent"),
            border_color=P("border"), focused_border_color=PRIMARY,
            border_radius=10, expand=True,
        )
        f_date = date_field(page, "Date", str(date.today()),
                            expand=False, width=150)
        f_cin  = field("Check In",  "09:00",
                        expand=False, width=120)
        f_cout = field("Check Out", "17:00",
                        expand=False, width=120)
        status_dd = themed_dropdown(
            label="Status",
            options=[ft.DropdownOption(s) for s in
                     ["present","absent","late","half-day"]],
            color=P("text"), bgcolor=P("accent"),
            border_color=P("border"), focused_border_color=PRIMARY,
            border_radius=10, expand=False, width=150,
        )

        def log_att(_):
            err_t.value = ok_t.value = ""
            if not emp_dd.value:
                err_t.value = "Select employee."; page.update(); return
            try:
                att_date = date.fromisoformat(f_date.value)
                cin  = datetime.strptime(
                    f"{f_date.value} {f_cin.value}", "%Y-%m-%d %H:%M")
                cout = datetime.strptime(
                    f"{f_date.value} {f_cout.value}", "%Y-%m-%d %H:%M")
            except ValueError:
                err_t.value = "Invalid date/time."; page.update(); return
            svc.log_attendance(int(emp_dd.value), att_date,
                                cin, cout, status_dd.value or "present")
            ok_t.value = "✓ Attendance logged."
            show_attendance(); page.update()

        atts = svc.get_attendance()
        emp_map = {e.id: e.full_name for e in emps}
        list_col = ft.Column(spacing=5)
        for a in atts[:30]:
            sc = (GREEN if a.status=="present" else
                  RED if a.status=="absent" else AMBER)
            list_col.controls.append(ft.Container(
                content=ft.Row([
                    ft.Text(emp_map.get(a.employee_id, "—"),
                            color=P("text"), size=13, expand=3),
                    ft.Text(str(a.date), color=P("muted"),
                            size=12, expand=2),
                    ft.Container(
                        content=status_badge(a.status, color=sc), expand=1),
                    ft.Text(f"{a.hours}h", color=P("text"),
                            size=12, expand=1),
                ], spacing=8),
                bgcolor=P("card"), border=ft.Border.all(1, P("border")),
                border_radius=8,
                padding=ft.Padding.symmetric(horizontal=14, vertical=8)))

        content.controls += [
            panel(
                ft.Column([
                    ft.Text("Log Attendance", color=P("text"), size=13,
                            weight=ft.FontWeight.W_600),
                    ft.Row([emp_dd, f_date, f_cin, f_cout, status_dd],
                           spacing=10),
                    ft.Row([btn_primary("Log", icon=ft.Icons.ACCESS_TIME_OUTLINED,
                                         on_click=log_att, color=BLUE),
                            err_t, ok_t], spacing=10),
                ], spacing=10),
                padding=14, radius=12),
            divider(), list_col,
        ]

    # ── Leave ─────────────────────────────────────────────────────────────────
    def show_leave():
        content.controls.clear()
        emps   = svc.get_employees()
        ltypes = svc.get_leave_types()
        reqs   = svc.get_leave_requests()

        emp_opts = [ft.DropdownOption(key=str(e.id), text=e.full_name)
                    for e in emps]
        lt_opts  = [ft.DropdownOption(key=str(lt.id), text=lt.name)
                    for lt in ltypes]

        emp_dd = themed_dropdown(label="Employee", options=emp_opts,
                              color=P("text"), bgcolor=P("accent"),
                              border_color=P("border"),
                              focused_border_color=PRIMARY,
                              border_radius=10, expand=True)
        lt_dd  = themed_dropdown(label="Leave Type", options=lt_opts,
                              color=P("text"), bgcolor=P("accent"),
                              border_color=P("border"),
                              focused_border_color=PRIMARY,
                              border_radius=10, expand=False, width=180)
        f_start = date_field(page, "Start Date", str(date.today()),
                             expand=False, width=150)
        f_end   = date_field(page, "End Date", str(date.today()),
                             expand=False, width=150)
        f_reason = field("Reason", "e.g. Annual vacation")

        def req_leave(_):
            err_t.value = ok_t.value = ""
            if not emp_dd.value or not lt_dd.value:
                err_t.value = "Employee and type required."; page.update(); return
            try:
                s = date.fromisoformat(f_start.value)
                e = date.fromisoformat(f_end.value)
            except ValueError:
                err_t.value = "Invalid dates."; page.update(); return
            svc.request_leave(int(emp_dd.value), int(lt_dd.value),
                               s, e, f_reason.value or "")
            ok_t.value = "✓ Leave request submitted."
            show_leave(); page.update()

        emp_map = {e.id: e.full_name for e in emps}
        lt_map  = {lt.id: lt.name    for lt in ltypes}
        list_col = ft.Column(spacing=5)

        for r in reqs:
            def appr_fn(rid):
                def fn(_):
                    svc.approve_leave(rid, current_user_id)
                    show_leave(); page.update()
                return fn

            def rej_fn(rid):
                def fn(_):
                    svc.reject_leave(rid)
                    show_leave(); page.update()
                return fn

            list_col.controls.append(ft.Container(
                content=ft.Row([
                    ft.Text(emp_map.get(r.employee_id, "—"),
                            color=P("text"), size=13, expand=2),
                    ft.Text(lt_map.get(r.leave_type_id, "—"),
                            color=P("muted"), size=12, expand=2),
                    ft.Text(f"{r.start_date} → {r.end_date}",
                            color=P("muted"), size=12, expand=2),
                    ft.Text(f"{r.days} days",
                            color=P("text"), size=12, expand=1),
                    ft.Container(content=status_badge(r.status), expand=1),
                    ft.Row([
                        ft.IconButton(ft.Icons.CHECK_CIRCLE_OUTLINE,
                                       icon_color=GREEN, icon_size=16,
                                       on_click=appr_fn(r.id),
                                       visible=r.status=="pending"),
                        ft.IconButton(ft.Icons.CANCEL_OUTLINED,
                                       icon_color=RED, icon_size=16,
                                       on_click=rej_fn(r.id),
                                       visible=r.status=="pending"),
                    ], spacing=0, expand=1),
                ], spacing=8),
                bgcolor=P("card"), border=ft.Border.all(1, P("border")),
                border_radius=8,
                padding=ft.Padding.symmetric(horizontal=14, vertical=8)))

        content.controls += [
            panel(
                ft.Column([
                    ft.Text("Request Leave", color=P("text"), size=13,
                            weight=ft.FontWeight.W_600),
                    ft.Row([emp_dd, lt_dd, f_start, f_end], spacing=10),
                    ft.Row([f_reason], spacing=10),
                    ft.Row([btn_primary("Submit", icon=ft.Icons.SEND_OUTLINED,
                                         on_click=req_leave, color=BLUE),
                            err_t, ok_t], spacing=10),
                ], spacing=10),
                padding=14, radius=12),
            divider(),
            ft.Text(f"{len(reqs)} Leave Requests",
                    color=P("muted"), size=12),
            list_col,
        ]

    # ── Payroll ───────────────────────────────────────────────────────────────
    def show_payroll():
        content.controls.clear()
        f_period = field("Period (YYYY-MM)", "2026-04",
                          expand=False, width=180)

        def create_payroll(_):
            err_t.value = ok_t.value = ""
            period = f_period.value or ""
            if not period:
                err_t.value = "Period required."; page.update(); return
            try:
                run = svc.create_payroll(period, current_user_id)
                slips = svc.generate_payslips(run.id)
                ok_t.value = (f"✓ Payroll {period} created — "
                               f"{len(slips)} payslips generated.")
                show_payroll(); page.update()
            except ValueError as e:
                err_t.value = str(e); page.update()

        runs  = svc.get_payroll_runs()
        emps  = svc.get_employees()
        emp_map = {e.id: e.full_name for e in emps}

        list_col = ft.Column(spacing=8)
        for r in runs:
            slips = svc.get_payslips(r.id)
            list_col.controls.append(ft.Container(
                content=ft.Column([
                    ft.Row([
                        ft.Text(f"Payroll: {r.period}", color=P("text"),
                                size=14, weight=ft.FontWeight.W_600,
                                expand=True),
                        status_badge(r.status.title()),
                        ft.Text(f"Total: {currency}{r.total:,.2f}",
                                color=GREEN, size=14,
                                weight=ft.FontWeight.W_600),
                    ]),
                    ft.Divider(color=P("border")),
                    *[ft.Row([
                        ft.Text(emp_map.get(s.employee_id, "—"),
                                color=P("text"), size=12, expand=True),
                        ft.Text(f"Basic: {currency}{s.basic_salary:,.2f}",
                                color=P("muted"), size=11),
                        ft.Text(f"Net: {currency}{s.net_pay:,.2f}",
                                color=GREEN, size=12,
                                weight=ft.FontWeight.W_500),
                    ], spacing=12) for s in slips],
                ], spacing=8),
                bgcolor=P("card"), border=ft.Border.all(1, P("border")),
                border_radius=12, padding=ft.Padding.all(14)))

        content.controls += [
            panel(
                ft.Column([
                    ft.Text("Run Payroll", color=P("text"), size=13,
                            weight=ft.FontWeight.W_600),
                    ft.Row([f_period,
                            btn_primary("Generate Payroll",
                                         icon=ft.Icons.PAYMENTS_OUTLINED,
                                         on_click=create_payroll,
                                         color=GREEN),
                            err_t, ok_t], spacing=10),
                ], spacing=10),
                padding=14, radius=12),
            divider(), list_col,
        ]

    # ── Recruitment ───────────────────────────────────────────────────────────
    def show_recruitment():
        content.controls.clear()
        f_title = field("Job Title", "e.g. Sales Executive")
        f_desc  = ft.TextField(
            label="Description", hint_text="Job description...",
            color=P("text"), bgcolor=P("accent"),
            border_color=P("border"), focused_border_color=PRIMARY,
            border_radius=10, multiline=True,
            min_lines=2, max_lines=3, expand=True)
        f_req = ft.TextField(
            label="Requirements", hint_text="Required skills...",
            color=P("text"), bgcolor=P("accent"),
            border_color=P("border"), focused_border_color=PRIMARY,
            border_radius=10, multiline=True,
            min_lines=2, max_lines=3, expand=True)

        def post_job(_):
            err_t.value = ok_t.value = ""
            title = f_title.value or ""
            if not title:
                err_t.value = "Title required."; page.update(); return
            svc.add_job_posting(title, f_desc.value or "",
                                  f_req.value or "",
                                  created_by=current_user_id)
            ok_t.value = f"✓ '{title}' posted."
            f_title.value = f_desc.value = f_req.value = ""
            show_recruitment(); page.update()

        jobs = svc.get_job_postings()
        list_col = ft.Column(spacing=8)

        STAGES = ["new","screening","interview","offer","hired","rejected"]

        for j in jobs:
            applicants = svc.get_applicants(j.id)
            by_stage = {}
            for a in applicants:
                by_stage.setdefault(a.stage, []).append(a)

            # Kanban-style pipeline
            pipeline = ft.Row([
                ft.Container(
                    content=ft.Column([
                        ft.Container(
                            content=ft.Text(stage.upper(),
                                            color=WHITE, size=10,
                                            weight=ft.FontWeight.BOLD),
                            bgcolor=PRIMARY, border_radius=6,
                            padding=ft.Padding.symmetric(
                                horizontal=8, vertical=4)),
                        *[ft.Container(
                            content=ft.Column([
                                ft.Text(a.name, color=P("text"),
                                        size=12,
                                        weight=ft.FontWeight.W_500),
                                ft.Text(a.email, color=P("muted"), size=10),
                            ], spacing=2),
                            bgcolor=P("surface"),
                            border=ft.Border.all(1, P("border")),
                            border_radius=8,
                            padding=ft.Padding.all(8))
                          for a in by_stage.get(stage, [])],
                    ], spacing=6),
                    bgcolor=P("accent"), border_radius=10,
                    padding=ft.Padding.all(10), width=130)
                for stage in STAGES
            ], spacing=8, scroll=ft.ScrollMode.AUTO)

            # Add applicant form
            f_aname  = field("Name", "John Doe", expand=False, width=160)
            f_aemail = field("Email", "john@email.com", expand=False, width=200)

            def add_app(_, jid=j.id):
                svc.add_applicant(jid, f_aname.value or "",
                                   f_aemail.value or "")
                show_recruitment(); page.update()

            stage_controls = ft.Column(spacing=6)
            if applicants:
                for applicant in applicants:
                    stage_dd = themed_dropdown(
                        options=[ft.DropdownOption(stage) for stage in STAGES],
                        value=applicant.stage,
                        color=P("text"), bgcolor=P("accent"),
                        border_color=P("border"),
                        focused_border_color=PRIMARY,
                        border_radius=8, expand=False, width=170,
                    )

                    def save_stage(app_id, dropdown):
                        def fn(_):
                            if not dropdown.value:
                                err_t.value = "Select a stage first."
                                page.update(); return
                            svc.update_applicant_stage(app_id, dropdown.value)
                            ok_t.value = "✓ Applicant stage updated."
                            err_t.value = ""
                            show_recruitment(); page.update()
                        return fn

                    stage_controls.controls.append(ft.Row([
                        ft.Column([
                            ft.Text(applicant.name, color=P("text"), size=12,
                                    weight=ft.FontWeight.W_500),
                            ft.Text(applicant.email, color=P("muted"), size=10),
                        ], expand=True, spacing=1),
                        stage_dd,
                        btn_ghost("Save Stage",
                                  on_click=save_stage(applicant.id, stage_dd),
                                  color=PRIMARY),
                    ], spacing=8))
            else:
                stage_controls.controls.append(
                    ft.Text("No applicants yet.", color=P("muted"), size=12))

            list_col.controls.append(ft.Container(
                content=ft.Column([
                    ft.Row([
                        ft.Text(j.title, color=P("text"), size=14,
                                weight=ft.FontWeight.W_600, expand=True),
                        ft.Text(f"{len(applicants)} applicants",
                                color=P("muted"), size=12),
                        status_badge(
                            j.status,
                            color=GREEN if j.status == "open" else RED),
                    ]),
                    pipeline,
                    ft.Text("Update Applicant Stages", color=P("muted"),
                            size=11, weight=ft.FontWeight.W_500),
                    stage_controls,
                    ft.Row([f_aname, f_aemail,
                            btn_ghost("+ Add Applicant",
                                       on_click=add_app, color=PRIMARY)],
                           spacing=8),
                ], spacing=10),
                bgcolor=P("card"), border=ft.Border.all(1, P("border")),
                border_radius=12, padding=ft.Padding.all(14)))

        content.controls += [
            panel(
                ft.Column([
                    ft.Text("Post Job Opening", color=P("text"), size=13,
                            weight=ft.FontWeight.W_600),
                    f_title, f_desc, f_req,
                    ft.Row([btn_primary("Post Job",
                                         icon=ft.Icons.WORK_OUTLINED,
                                         on_click=post_job, color=PRIMARY),
                            err_t, ok_t], spacing=10),
                ], spacing=10),
                padding=14, radius=12),
            divider(), list_col,
        ]

    # ── Appraisals ────────────────────────────────────────────────────────────
    def show_appraisals():
        content.controls.clear()
        emps = svc.get_employees()
        emp_opts = [ft.DropdownOption(key=str(e.id), text=e.full_name)
                    for e in emps]
        emp_dd   = themed_dropdown(label="Employee", options=emp_opts,
                                color=P("text"), bgcolor=P("accent"),
                                border_color=P("border"),
                                focused_border_color=PRIMARY,
                                border_radius=10, expand=True)
        f_period = field("Period", "2026-Q1", expand=False, width=140)
        f_score  = field("Score (0-10)", "8.0",
                          keyboard=ft.KeyboardType.NUMBER,
                          expand=False, width=130)
        f_fb     = ft.TextField(
            label="Feedback", hint_text="Performance feedback...",
            color=P("text"), bgcolor=P("accent"),
            border_color=P("border"), focused_border_color=PRIMARY,
            border_radius=10, multiline=True,
            min_lines=2, max_lines=3, expand=True)

        def add_appraisal(_):
            err_t.value = ok_t.value = ""
            if not emp_dd.value:
                err_t.value = "Select employee."; page.update(); return
            try: score = float(f_score.value or 0)
            except ValueError:
                err_t.value = "Invalid score."; page.update(); return
            svc.add_appraisal(int(emp_dd.value),
                               f_period.value or "2026-Q1",
                               score, f_fb.value or "",
                               current_user_id)
            ok_t.value = "✓ Appraisal submitted."
            show_appraisals(); page.update()

        appraisals = svc.get_appraisals()
        emp_map    = {e.id: e.full_name for e in emps}
        list_col   = ft.Column(spacing=6)

        for a in appraisals:
            score_color = (GREEN if a.score >= 7 else
                           AMBER if a.score >= 4 else RED)
            list_col.controls.append(ft.Container(
                content=ft.Row([
                    ft.Text(emp_map.get(a.employee_id, "—"),
                            color=P("text"), size=13, expand=3),
                    ft.Text(a.period, color=P("muted"),
                            size=12, expand=2),
                    ft.Container(
                        content=ft.Text(f"⭐ {a.score}/10",
                                        color=score_color, size=13,
                                        weight=ft.FontWeight.BOLD),
                        expand=2),
                    ft.Text(a.feedback[:50] + ("..." if len(
                        a.feedback) > 50 else "") if a.feedback else "—",
                            color=P("muted"), size=12, expand=4),
                ], spacing=8),
                bgcolor=P("card"), border=ft.Border.all(1, P("border")),
                border_radius=10,
                padding=ft.Padding.symmetric(horizontal=14, vertical=10)))

        content.controls += [
            panel(
                ft.Column([
                    ft.Text("Add Appraisal", color=P("text"), size=13,
                            weight=ft.FontWeight.W_600),
                    ft.Row([emp_dd, f_period, f_score], spacing=10),
                    f_fb,
                    ft.Row([btn_primary("Submit Appraisal",
                                         icon=ft.Icons.STAR_OUTLINE,
                                         on_click=add_appraisal,
                                         color=AMBER),
                            err_t, ok_t], spacing=10),
                ], spacing=10),
                padding=14, radius=12),
            divider(), list_col,
        ]

    # ── Expense Claims ────────────────────────────────────────────────────────
    def show_claims():
        content.controls.clear()
        emps = svc.get_employees()
        emp_opts = [ft.DropdownOption(key=str(e.id), text=e.full_name)
                    for e in emps]
        emp_dd  = themed_dropdown(label="Employee", options=emp_opts,
                               color=P("text"), bgcolor=P("accent"),
                               border_color=P("border"),
                               focused_border_color=PRIMARY,
                               border_radius=10, expand=True)
        f_title = field("Title", "e.g. Client lunch")
        f_amt   = field("Amount", "0.00",
                         keyboard=ft.KeyboardType.NUMBER,
                         expand=False, width=130)
        f_date  = date_field(page, "Date", str(date.today()),
                             expand=False, width=150)
        cat_dd  = themed_dropdown(
            label="Category",
            options=[ft.DropdownOption(c) for c in
                     ["Transport","Meals","Accommodation","Supplies","Other"]],
            color=P("text"), bgcolor=P("accent"),
            border_color=P("border"), focused_border_color=PRIMARY,
            border_radius=10, expand=False, width=160,
        )
        f_note  = field("Receipt Note", "e.g. Receipt #001")

        def submit_claim(_):
            err_t.value = ok_t.value = ""
            if not emp_dd.value:
                err_t.value = "Select employee."; page.update(); return
            title = f_title.value or ""
            cat   = cat_dd.value or "Other"
            if not title:
                err_t.value = "Title required."; page.update(); return
            try:
                amt = float(f_amt.value or 0)
                d   = date.fromisoformat(f_date.value)
            except ValueError:
                err_t.value = "Invalid amount or date."; page.update(); return
            svc.submit_claim(int(emp_dd.value), title, amt, cat, d,
                              f_note.value or "")
            ok_t.value = "✓ Claim submitted."
            show_claims(); page.update()

        claims  = svc.get_claims()
        emp_map = {e.id: e.full_name for e in emps}
        list_col = ft.Column(spacing=5)

        for c in claims:
            def appr_fn(cid):
                def fn(_):
                    svc.approve_claim(cid, current_user_id)
                    show_claims(); page.update()
                return fn

            def rej_fn(cid):
                def fn(_):
                    svc.reject_claim(cid)
                    show_claims(); page.update()
                return fn

            list_col.controls.append(ft.Container(
                content=ft.Row([
                    ft.Text(emp_map.get(c.employee_id, "—"),
                            color=P("text"), size=13, expand=2),
                    ft.Text(c.title, color=P("text"),
                            size=13, expand=3),
                    ft.Text(c.category, color=AMBER,
                            size=11, expand=2),
                    ft.Text(f"{currency}{c.amount:,.2f}",
                            color=RED, size=13,
                            weight=ft.FontWeight.W_500, expand=2),
                    ft.Text(str(c.date), color=P("muted"),
                            size=11, expand=2),
                    ft.Container(content=status_badge(c.status), expand=1),
                    ft.Row([
                            ft.IconButton(ft.Icons.CHECK_CIRCLE_OUTLINE,
                                       icon_color=GREEN, icon_size=16,
                                       on_click=appr_fn(c.id),
                                       visible=c.status=="draft" and can_approve_claims),
                            ft.IconButton(ft.Icons.CANCEL_OUTLINED,
                                       icon_color=RED, icon_size=16,
                                       on_click=rej_fn(c.id),
                                       visible=c.status=="draft" and can_approve_claims),
                        ], spacing=0, expand=1),
                ], spacing=6),
                bgcolor=P("card"), border=ft.Border.all(1, P("border")),
                border_radius=8,
                padding=ft.Padding.symmetric(horizontal=14, vertical=8)))

        content.controls += [
            panel(
                ft.Column([
                    ft.Text("Submit Expense Claim", color=P("text"),
                            size=13, weight=ft.FontWeight.W_600),
                    ft.Row([emp_dd, f_title, f_amt, cat_dd], spacing=10),
                    ft.Row([f_date, f_note], spacing=10),
                    ft.Row([btn_primary("Submit Claim",
                                         icon=ft.Icons.RECEIPT_OUTLINED,
                                         on_click=submit_claim, color=AMBER),
                            err_t, ok_t], spacing=10),
                ], spacing=10),
                padding=14, radius=12),
            divider(),
            ft.Text(
                "Only managers, accountants, and administrators can approve or reject claims."
                if not can_approve_claims else
                "Pending claims below can be reviewed and approved here.",
                color=P("muted"), size=12),
            list_col,
        ]

    # ── Router ────────────────────────────────────────────────────────────────
    def load_content():
        t = active_tab[0]
        if t == "employees":    show_employees()
        elif t == "contracts":  show_contracts()
        elif t == "departments": show_departments()
        elif t == "attendance":  show_attendance()
        elif t == "leave":       show_leave()
        elif t == "payroll":     show_payroll()
        elif t == "recruitment": show_recruitment()
        elif t == "appraisals":  show_appraisals()
        elif t == "claims":      show_claims()

    build_tabs(); load_content()

    return ft.Column([
        section_title("Human Resources"),
        divider(),
        panel(tabs_row, padding=0, radius=10),
        content,
    ], spacing=14, tight=True, expand=False)
