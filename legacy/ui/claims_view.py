import flet as ft
from datetime import date
from ui.theme import (
    P,
    PRIMARY, GREEN, RED, AMBER,
    field, date_field, btn_primary, divider, section_title,
    themed_dropdown, panel, status_badge,
)
from services.services import HRService, AuthService


def build_my_claims(hr_svc: HRService, auth: AuthService,
                    page: ft.Page, currency="$") -> ft.Column:
    content = ft.Column(spacing=10, tight=True)
    err_t = ft.Text("", color=RED, size=12)
    ok_t = ft.Text("", color=GREEN, size=12)
    user = auth.current_user
    employee = hr_svc.get_employee_by_user(
        user_id=user.id if user else None,
        email=user.email if user else None,
    ) if user else None
    user_role = (getattr(user, "role", "") or "").strip().lower() if user else ""

    def _first_last_name(full_name: str) -> tuple[str, str]:
        parts = [p for p in (full_name or "").strip().split(" ") if p]
        if not parts:
            return "Admin", "User"
        if len(parts) == 1:
            return parts[0], "User"
        return parts[0], " ".join(parts[1:])

    def _ensure_admin_employee_record():
        nonlocal employee
        if not user or user_role != "admin":
            return employee
        if employee:
            return employee
        fn, ln = _first_last_name(getattr(user, "full_name", "") or "")
        try:
            hr_svc.add_employee(
                first_name=fn,
                last_name=ln,
                email=(user.email or "").strip(),
                phone="",
                department_id=None,
                job_title="Administrator",
                hire_date=date.today(),
                salary=0.0,
            )
        except Exception:
            # If create fails due to an existing record race/constraint,
            # we still attempt to resolve by email/user linkage.
            pass
        employee = hr_svc.get_employee_by_user(
            user_id=user.id if user else None,
            email=user.email if user else None,
        ) if user else None
        return employee

    def render():
        content.controls.clear()
        if not user:
            content.controls.append(
                ft.Text("You must be logged in to submit a claim.",
                        color=RED, size=13))
            return

        if not employee:
            if user_role == "admin":
                _ensure_admin_employee_record()
        if not employee:
            content.controls.append(panel(
                ft.Column([
                    ft.Text("Employee Record Required", color=P("text"), size=13,
                            weight=ft.FontWeight.W_600),
                    ft.Text(
                        "Your user account is not linked to an employee record yet. "
                        "Ask an administrator or HR manager to add your employee profile using the same email address.",
                        color=P("muted"), size=12),
                ], spacing=8),
                padding=14,
            ))
            return

        f_title = field("Title", "e.g. Client transport")
        f_amt = field("Amount", "0.00",
                      keyboard=ft.KeyboardType.NUMBER,
                      expand=False, width=150)
        f_date = date_field(page, "Date", str(date.today()),
                            expand=False, width=150)
        cat_dd = themed_dropdown(
            label="Category",
            options=[ft.DropdownOption(c) for c in
                     ["Transport", "Meals", "Accommodation", "Supplies", "Other"]],
            color=P("text"), bgcolor=P("accent"),
            border_color=P("border"), focused_border_color=PRIMARY,
            border_radius=10, expand=False, width=180,
        )
        f_note = field("Receipt Note", "e.g. Receipt #001")

        def submit_claim(_):
            err_t.value = ok_t.value = ""
            title = f_title.value or ""
            cat = cat_dd.value or "Other"
            if not title.strip():
                err_t.value = "Title required."
                page.update()
                return
            try:
                amt = float(f_amt.value or 0)
                d = date.fromisoformat(f_date.value)
            except ValueError:
                err_t.value = "Invalid amount or date."
                page.update()
                return
            try:
                _ensure_admin_employee_record()
                if not employee:
                    raise ValueError("Unable to resolve employee profile for claim submission.")
                hr_svc.submit_claim(employee.id, title, amt, cat, d, f_note.value or "")
                ok_t.value = "✓ Claim submitted for approval."
                render()
                page.update()
            except ValueError as e:
                err_t.value = str(e)
                page.update()

        claims = hr_svc.get_claims(employee_id=employee.id)
        list_col = ft.Column(spacing=6)

        if not claims:
            list_col.controls.append(
                ft.Text("No claims submitted yet.", color=P("muted"), size=13))
        else:
            list_col.controls.append(panel(
                ft.Row([
                    ft.Text("Title", color=P("muted"), size=11,
                            weight=ft.FontWeight.W_600, expand=3),
                    ft.Text("Category", color=P("muted"), size=11,
                            weight=ft.FontWeight.W_600, expand=2),
                    ft.Text("Amount", color=P("muted"), size=11,
                            weight=ft.FontWeight.W_600, expand=2),
                    ft.Text("Date", color=P("muted"), size=11,
                            weight=ft.FontWeight.W_600, expand=2),
                    ft.Text("Status", color=P("muted"), size=11,
                            weight=ft.FontWeight.W_600, expand=1),
                ], spacing=8),
                padding=8,
            ))
            for claim in claims:
                list_col.controls.append(panel(
                    ft.Row([
                        ft.Text(claim.title, color=P("text"), size=13, expand=3),
                        ft.Text(claim.category, color=AMBER, size=11, expand=2),
                        ft.Text(f"{currency}{claim.amount:,.2f}",
                                color=RED, size=13,
                                weight=ft.FontWeight.W_500, expand=2),
                        ft.Text(str(claim.date), color=P("muted"), size=11, expand=2),
                        ft.Container(content=status_badge(claim.status), expand=1),
                    ], spacing=8),
                    padding=10,
                ))

        content.controls += [
            panel(
                ft.Column([
                    ft.Text("Submit Expense Claim", color=P("text"), size=13,
                            weight=ft.FontWeight.W_600),
                    ft.Text(
                        f"Submitting as {employee.full_name}. Your claim will be reviewed by a manager or the accounts team.",
                        color=P("muted"), size=12),
                    ft.Row([f_title, f_amt, cat_dd], spacing=10),
                    ft.Row([f_date, f_note], spacing=10),
                    ft.Row([
                        btn_primary("Submit Claim",
                                    icon=ft.Icons.RECEIPT_OUTLINED,
                                    on_click=submit_claim,
                                    color=AMBER),
                        err_t, ok_t,
                    ], spacing=10),
                ], spacing=10),
                padding=14,
            ),
            divider(),
            ft.Text("My Claims", color=P("text"), size=13,
                    weight=ft.FontWeight.W_600),
            list_col,
        ]

    render()
    return ft.Column([
        section_title("My Claims"),
        divider(),
        content,
    ], spacing=14, tight=True, expand=False)
