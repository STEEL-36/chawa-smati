import flet as ft
from ui.theme import (P,
    PRIMARY, GREEN, RED, AMBER, BLUE, WHITE,
    field, btn_primary, divider, section_title, table_header,
    status_badge, tab_btn, panel,
    themed_dropdown,
)
from services.services import (
    UserManagementService, ExpenseLimitService, AuthService, SalesService,
)
from models.models import ROLES, ROLE_LABELS, EXPENSE_CATEGORIES

def build_users(user_svc: UserManagementService,
                limit_svc: ExpenseLimitService,
                auth: AuthService,
                sales_svc: SalesService,
                page: ft.Page) -> ft.Column:

    active_tab = ["users"]
    content    = ft.Column(spacing=10, tight=True)
    err_t      = ft.Text("", color=RED,   size=12)
    ok_t       = ft.Text("", color=GREEN, size=12)
    current_user = auth.current_user
    profile = auth.current_profile
    business_type = (getattr(profile, "business_type", "") or "").strip().lower()
    is_restaurant_workspace = business_type in ("restaurant / food", "restaurant", "food", "food service")
    restaurant_roles = {"restaurant_cashier", "restaurant_waiter", "restaurant_kitchen"}
    role_options = [
        r for r in ROLES
        if is_restaurant_workspace or r not in restaurant_roles
    ]
    currency_symbol = (
        {
            "USD": "$", "TZS": "TSh ", "KES": "KSh ",
            "UGX": "USh ", "ZAR": "R ", "NGN": "₦",
            "GHS": "GH₵", "EUR": "€", "GBP": "£", "INR": "₹",
        }.get(profile.currency, f"{profile.currency} ")
        if profile else "$"
    )

    tabs_row = ft.Row(spacing=0)

    def build_tabs():
        tabs_row.controls.clear()
        tabs = []
        if current_user and current_user.role == "admin":
            tabs = [
                ("users", "User Management"),
                ("limits", "Expense Limits"),
                ("discounts", "Discount Requests"),
            ]
        elif current_user and current_user.role == "manager":
            tabs = [("discounts", "Discount Requests")]
        else:
            tabs = [("users", "User Management")]
        for k, lbl in tabs:
            tabs_row.controls.append(
                tab_btn(lbl, active_tab[0] == k,
                        lambda e, key=k: switch(key)))

    def switch(tab):
        active_tab[0] = tab
        build_tabs(); load_content(); page.update()

    # ── User Management ───────────────────────────────────────────────────────
    def show_users():
        content.controls.clear()
        f_name  = field("Full Name", "Jane Doe")
        f_email = field("Email",     "jane@company.com",
                         keyboard=ft.KeyboardType.EMAIL)
        f_pass  = field("Password",  "Min. 8 chars", password=True)
        role_dd = themed_dropdown(
            label="Role",
            options=[ft.DropdownOption(key=r, text=ROLE_LABELS.get(r, r.title()))
                     for r in role_options],
            color=P("text"), bgcolor=P("accent"),
            border_color=P("border"), focused_border_color=PRIMARY,
            border_radius=10, expand=False, width=200,
        )

        def create_user(_):
            err_t.value = ok_t.value = ""
            name  = f_name.value or ""
            email = f_email.value or ""
            pw    = f_pass.value or ""
            role  = role_dd.value
            if not name or not email or not pw or not role:
                err_t.value = "All fields required."; page.update(); return
            try:
                u = user_svc.create_user(name, email, pw, role)
                ok_t.value = (
                    f"✓ Staff account '{u.full_name}' created as {ROLE_LABELS[role]}."
                )
                f_name.value = f_email.value = f_pass.value = ""
                role_dd.value = None
                show_users(); page.update()
            except ValueError as e:
                err_t.value = str(e); page.update()

        users    = user_svc.get_all_users()
        list_col = ft.Column(spacing=5)

        # Header
        list_col.controls.append(table_header([
                ft.Text("Name",     color=P("muted"), size=11,
                        weight=ft.FontWeight.W_600, expand=2),
                ft.Text("Email",    color=P("muted"), size=11,
                        weight=ft.FontWeight.W_600, expand=3),
                ft.Text("Role",     color=P("muted"), size=11,
                        weight=ft.FontWeight.W_600, expand=2),
                ft.Text("Status",   color=P("muted"), size=11,
                        weight=ft.FontWeight.W_600, expand=1),
                ft.Text("Security", color=P("muted"), size=11,
                        weight=ft.FontWeight.W_600, expand=3),
            ]))

        for u in users:
            user_row_roles = role_options if u.role in role_options else [*role_options, u.role]
            
            role_dd_u = themed_dropdown(
                options=[ft.DropdownOption(key=r, text=ROLE_LABELS.get(r, r.title()))
                         for r in user_row_roles],
                value=u.role,
                color=P("text"), bgcolor=P("accent"),
                border_color=P("border"), focused_border_color=PRIMARY,
                border_radius=8, expand=True,
            )

            reset_pw_field = field("New Password", "Min. 8 chars",
                                   password=True, expand=False, width=120)

            def toggle_fn(uid):
                def fn(_):
                    user_svc.toggle_active(uid)
                    show_users(); page.update()
                return fn

            def reset_password_fn(uid, password_field):
                def fn(_):
                    try:
                        user_svc.reset_password(uid, password_field.value or "")
                        password_field.value = ""
                        ok_t.value = "Password reset."
                        err_t.value = ""
                        page.update()
                    except ValueError as e:
                        err_t.value = str(e)
                        ok_t.value = ""
                        page.update()
                return fn

            def update_role_fn(uid, dropdown):
                def fn(_):
                    try:
                        if not dropdown.value:
                            err_t.value = "Select a role."
                            ok_t.value = ""
                            page.update()
                            return
                        user_svc.update_role(uid, dropdown.value)
                        ok_t.value = "User role updated."
                        err_t.value = ""
                        show_users(); page.update()
                    except ValueError as e:
                        err_t.value = str(e)
                        ok_t.value = ""
                        page.update()
                return fn

            list_col.controls.append(ft.Container(
                content=ft.Row([
                    ft.Column([
                        ft.Text(u.full_name, color=P("text"), size=13,
                                weight=ft.FontWeight.W_500),
                        ft.Text(str(u.created_at.date()),
                                color=P("muted"), size=10),
                    ], expand=2, spacing=1),
                    ft.Text(u.email, color=P("muted"),
                            size=12, expand=3),
                    ft.Column([
                        role_dd_u,
                        ft.Button(
                            "Save Role",
                            on_click=update_role_fn(u.id, role_dd_u),
                            style=ft.ButtonStyle(
                                bgcolor=BLUE, color=WHITE,
                                shape=ft.RoundedRectangleBorder(radius=6)),
                            height=36,
                        ),
                    ], expand=2),
                    ft.Container(
                        content=status_badge(
                            "Active" if u.is_active else "Inactive",
                            color=GREEN if u.is_active else RED),
                        expand=1),
                    ft.Column([
                        ft.Row([
                            reset_pw_field,
                            ft.Button(
                                "Reset Password",
                                on_click=reset_password_fn(u.id, reset_pw_field),
                                style=ft.ButtonStyle(
                                    bgcolor=PRIMARY, color=WHITE,
                                    shape=ft.RoundedRectangleBorder(radius=6)),
                                height=36,
                            ),
                        ], spacing=5),
                    ], expand=3),
                ], spacing=8),
                bgcolor=P("card"), border=ft.Border.all(1, P("border")),
                border_radius=10,
                padding=ft.Padding.symmetric(horizontal=14, vertical=10)))

        content.controls += [
                panel(
                    ft.Column([
                    ft.Text("Create Staff Account", color=P("text"), size=13,
                            weight=ft.FontWeight.W_600),
                    ft.Row([f_name, f_email, f_pass, role_dd], spacing=10),
                    ft.Row([btn_primary("Create Staff Account",
                                         icon=ft.Icons.PERSON_ADD_OUTLINED,
                                         on_click=create_user,
                                         color=PRIMARY),
                            err_t, ok_t], spacing=10),
                ], spacing=10),
                padding=14, radius=12),
            divider(),
            ft.Text(f"{len(users)} users", color=P("muted"), size=12),
            list_col,
        ]

    # ── Expense Limits ────────────────────────────────────────────────────────
    def show_limits():
        content.controls.clear()

        scope_dd = themed_dropdown(
            label="Apply To",
            options=[ft.DropdownOption(key="role", text="Role (all users in role)"),
                     ft.DropdownOption(key="all",  text="All Users")],
            color=P("text"), bgcolor=P("accent"),
            border_color=P("border"), focused_border_color=PRIMARY,
            border_radius=10, expand=False, width=250,
            value="role",
        )
        role_dd = themed_dropdown(
            label="Role",
            options=[ft.DropdownOption(key=r, text=ROLE_LABELS.get(r, r.title()))
                     for r in role_options],
            color=P("text"), bgcolor=P("accent"),
            border_color=P("border"), focused_border_color=PRIMARY,
            border_radius=10, expand=False, width=200,
        )
        cat_dd = themed_dropdown(
            label="Category",
            options=[ft.DropdownOption("all")] +
                    [ft.DropdownOption(c) for c in EXPENSE_CATEGORIES],
            color=P("text"), bgcolor=P("accent"),
            border_color=P("border"), focused_border_color=PRIMARY,
            border_radius=10, expand=False, width=180,
            value="all",
        )
        f_daily   = field("Daily Limit",   "0 = unlimited",
                           keyboard=ft.KeyboardType.NUMBER,
                           expand=False, width=150)
        f_monthly = field("Monthly Limit", "0 = unlimited",
                           keyboard=ft.KeyboardType.NUMBER,
                           expand=False, width=150)
        f_yearly  = field("Yearly Limit",  "0 = unlimited",
                           keyboard=ft.KeyboardType.NUMBER,
                           expand=False, width=150)

        def save_limit(_):
            err_t.value = ok_t.value = ""
            cat   = cat_dd.value or "all"
            scope = scope_dd.value or "role"
            role  = role_dd.value if scope == "role" else None
            try:
                daily   = float(f_daily.value   or 0)
                monthly = float(f_monthly.value or 0)
                yearly  = float(f_yearly.value  or 0)
            except ValueError:
                err_t.value = "Enter valid numbers."; page.update(); return
            if scope == "role" and not role:
                err_t.value = "Select a role."
                page.update(); return
            limit_svc.set_limit(cat, daily, monthly, yearly,
                                 role=role)
            target = ROLE_LABELS.get(role, role) if role else "All Users"
            ok_t.value = f"✓ Limit set for {target} — {cat}"
            show_limits(); page.update()

        # Show existing limits
        limits_col = ft.Column(spacing=6)
        all_limits = limit_svc.get_limits()

        if all_limits:
            limits_col.controls.append(table_header([
                    ft.Text("Scope",    color=P("muted"), size=11,
                            weight=ft.FontWeight.W_600, expand=2),
                    ft.Text("Category", color=P("muted"), size=11,
                            weight=ft.FontWeight.W_600, expand=2),
                    ft.Text("Daily",    color=P("muted"), size=11,
                            weight=ft.FontWeight.W_600, expand=2),
                    ft.Text("Monthly",  color=P("muted"), size=11,
                            weight=ft.FontWeight.W_600, expand=2),
                    ft.Text("Yearly",   color=P("muted"), size=11,
                            weight=ft.FontWeight.W_600, expand=2),
                    ft.Text("",         color=P("muted"), size=11, expand=1),
                ]))

            for lim in all_limits:
                scope = (ROLE_LABELS.get(lim.role, lim.role)
                         if lim.role else "All Users")

                def del_fn(lid):
                    def fn(_):
                        limit_svc.delete_limit(lid)
                        show_limits(); page.update()
                    return fn

                limits_col.controls.append(ft.Container(
                    content=ft.Row([
                        ft.Text(scope, color=PRIMARY, size=13, expand=2),
                        ft.Text(lim.category, color=P("text"),
                                size=13, expand=2),
                        ft.Text(
                            f"{currency_symbol}{lim.daily:,.0f}" if lim.daily > 0 else "—",
                            color=P("text"), size=13, expand=2),
                        ft.Text(
                            f"{currency_symbol}{lim.monthly:,.0f}" if lim.monthly > 0 else "—",
                            color=P("text"), size=13, expand=2),
                        ft.Text(
                            f"{currency_symbol}{lim.yearly:,.0f}" if lim.yearly > 0 else "—",
                            color=P("text"), size=13, expand=2),
                        ft.IconButton(ft.Icons.DELETE_OUTLINE,
                                       icon_color=RED, icon_size=16,
                                       on_click=del_fn(lim.id),
                                       expand=1),
                    ], spacing=8),
                    bgcolor=P("card"), border=ft.Border.all(1, P("border")),
                    border_radius=10,
                    padding=ft.Padding.symmetric(horizontal=14, vertical=10)))
        else:
            limits_col.controls.append(
                ft.Text("No limits set. 0 = unlimited for all.",
                        color=P("muted"), size=13))

        content.controls += [
            panel(
                ft.Column([
                    ft.Text("Set Expense Limit", color=P("text"),
                            size=13, weight=ft.FontWeight.W_600),
                    ft.Text(
                        "Set daily/monthly/yearly spending limits per role or category. "
                        "0 means no limit.",
                        color=P("muted"), size=12),
                    ft.Row([scope_dd, role_dd, cat_dd], spacing=10),
                    ft.Row([f_daily, f_monthly, f_yearly], spacing=10),
                    ft.Row([btn_primary("Save Limit",
                                         icon=ft.Icons.LOCK_OUTLINED,
                                         on_click=save_limit,
                                         color=AMBER),
                            err_t, ok_t], spacing=10),
                ], spacing=10),
                padding=14, radius=12),
            divider(),
            ft.Text("Current Limits", color=P("text"), size=13,
                    weight=ft.FontWeight.W_600),
            limits_col,
        ]

    # ── Discount Requests ─────────────────────────────────────────────────────
    def show_discounts():
        content.controls.clear()

        requests = sales_svc.get_discount_requests()
        list_col = ft.Column(spacing=6)

        if requests:
            list_col.controls.append(table_header([
                    ft.Text("Product", color=P("muted"), size=11,
                            weight=ft.FontWeight.W_600, expand=3),
                    ft.Text("Qty", color=P("muted"), size=11,
                            weight=ft.FontWeight.W_600, expand=1),
                    ft.Text("Requested", color=P("muted"), size=11,
                            weight=ft.FontWeight.W_600, expand=2),
                    ft.Text("Discount %", color=P("muted"), size=11,
                            weight=ft.FontWeight.W_600, expand=2),
                    ft.Text("Requested By", color=P("muted"), size=11,
                            weight=ft.FontWeight.W_600, expand=2),
                    ft.Text("Actions", color=P("muted"), size=11,
                            weight=ft.FontWeight.W_600, expand=2),
                ]))

            for req in requests:
                requester = user_svc.get_by_id(req.requested_by)
                requester_name = requester.full_name if requester else "Unknown"

                def approve_fn(rid):
                    def fn(_):
                        try:
                            current_user = auth.current_user
                            if not current_user:
                                err_t.value = "Not logged in."
                                page.update()
                                return
                            sales_svc.approve_discount_request(rid, current_user.id)
                            ok_t.value = "Discount approved and sale recorded."
                            err_t.value = ""
                            show_discounts()
                            page.update()
                        except ValueError as e:
                            err_t.value = str(e)
                            page.update()
                    return fn

                def reject_fn(rid):
                    def fn(_):
                        try:
                            current_user = auth.current_user
                            if not current_user:
                                err_t.value = "Not logged in."
                                page.update()
                                return
                            sales_svc.reject_discount_request(rid, current_user.id, "Rejected by manager")
                            ok_t.value = "Discount request rejected."
                            err_t.value = ""
                            show_discounts()
                            page.update()
                        except ValueError as e:
                            err_t.value = str(e)
                            page.update()
                    return fn

                list_col.controls.append(ft.Container(
                    content=ft.Row([
                        ft.Text(req.product_name, color=P("text"), size=13, expand=3),
                        ft.Text(str(req.quantity), color=P("text"), size=13, expand=1),
                        ft.Text(f"{currency_symbol}{req.requested_price:.2f}",
                                color=AMBER, size=13, expand=2),
                        ft.Text(f"{req.discount_percentage:.1f}%", color=RED, size=13, expand=2),
                        ft.Text(requester_name, color=P("text"), size=13, expand=2),
                        ft.Row([
                            ft.IconButton(ft.Icons.CHECK_CIRCLE_OUTLINE,
                                           icon_color=GREEN, icon_size=16,
                                           on_click=approve_fn(req.id)),
                            ft.IconButton(ft.Icons.CANCEL_OUTLINE,
                                           icon_color=RED, icon_size=16,
                                           on_click=reject_fn(req.id)),
                        ], spacing=5, expand=2),
                    ], spacing=8),
                    bgcolor=P("card"), border=ft.Border.all(1, P("border")),
                    border_radius=10,
                    padding=ft.Padding.symmetric(horizontal=14, vertical=10)))
        else:
            list_col.controls.append(
                ft.Text("No pending discount requests.",
                        color=P("muted"), size=13))

        content.controls += [
            ft.Text("Pending Discount Requests", color=P("text"), size=13,
                    weight=ft.FontWeight.W_600),
            list_col,
            ft.Row([err_t, ok_t], spacing=10),
        ]

    def load_content():
        if active_tab[0] == "users":
            show_users()
        elif active_tab[0] == "limits":
            show_limits()
        else:
            show_discounts()

    if current_user and current_user.role == "manager":
        active_tab[0] = "discounts"
    build_tabs(); load_content()

    return ft.Column([
        section_title("Staff Accounts & Permissions"),
        divider(),
        panel(tabs_row, padding=0, radius=10),
        content,
    ], spacing=14, tight=True, expand=False)
