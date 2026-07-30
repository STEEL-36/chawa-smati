import flet as ft
from services.services import AuthService
from ui.theme import field, themed_dropdown, P, btn_primary, card as theme_card
from ui.brand_mark import brand_logo as brand_logo_widget
from ui.responsive import responsive_card_width
from models.models import TIMEZONES
from utils.app_branding import APP_NAME, merge_branding


def _centered(content) -> ft.Container:
    """Wrap content in a full-page centered container."""
    return ft.Container(
        content=content,
        expand=True,
        alignment=ft.Alignment(0, 0),
        bgcolor=P("bg"),
    )


def _card(content, width=380, page=None) -> ft.Container:
    """Styled card container — clean light SaaS (radius 16, soft dual shadow)."""
    if page is not None:
        width = responsive_card_width(page, max_width=width)
    shell = theme_card(content, padding=28)
    shell.width = width
    return shell


# ── LOGIN ─────────────────────────────────────────────────────────────────────

def build_login(auth: AuthService, on_success,
                on_register, on_landing, page,
                allow_register=True, branding: dict | None = None) -> ft.Container:
    b = merge_branding(branding)
    brand_name = (b.get("brand_name") or APP_NAME).strip()
    brand_logo_url = (b.get("logo_url") or "").strip()

    f_email = field("Email Address", "you@example.com",
                    keyboard=ft.KeyboardType.EMAIL,
                    icon=ft.Icons.EMAIL_OUTLINED,
                    expand=False)
    f_pass  = field("Password",
                    password=True,
                    icon=ft.Icons.LOCK_OUTLINED,
                    expand=False)
    f_mfa   = field("Authenticator code",
                    "6-digit code (if enabled)",
                    keyboard=ft.KeyboardType.NUMBER,
                    icon=ft.Icons.VERIFIED_USER_OUTLINED,
                    expand=False,
                    visible=False)

    err     = ft.Text("", color=P("red"), size=13,
                       text_align=ft.TextAlign.CENTER)
    loading = ft.ProgressRing(width=18, height=18,
                               stroke_width=2, color=P("primary"),
                               visible=False)

    def submit(_):
        err.value       = ""
        loading.visible = True
        page.update()
        try:
            user = auth.login(
                f_email.value or "",
                f_pass.value or "",
                mfa_code=f_mfa.value or "",
            )
            loading.visible = False
            on_success(user)
        except ValueError as e:
            msg = str(e)
            err.value       = msg
            loading.visible = False
            if "mfa code required" in msg.lower():
                f_mfa.visible = True
            page.update()

    f_pass.on_submit = submit

    return _centered(
        _card(
            ft.Column([
                ft.TextButton(
                    "← Back to landing",
                    on_click=lambda _: on_landing(),
                    style=ft.ButtonStyle(color=P("muted")),
                ),
                ft.Column([
                    brand_logo_widget(src=brand_logo_url, width=128, height=36, system=True),
                    ft.Text("Welcome back",
                            color=P("text"), size=22,
                            weight=ft.FontWeight.W_600,
                            text_align=ft.TextAlign.CENTER),
                    ft.Text(f"Sign in to your {brand_name} workspace",
                            color=P("muted"), size=13,
                            text_align=ft.TextAlign.CENTER),
                ], horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                   spacing=4),
                ft.Divider(color=P("border")),
                f_email,
                f_pass,
                f_mfa,
                err,
                ft.Row([loading],
                       alignment=ft.MainAxisAlignment.CENTER),
                ft.Row(
                    [
                        btn_primary(
                            "Sign In",
                            icon=ft.Icons.LOGIN_OUTLINED,
                            on_click=submit,
                        ),
                    ],
                    alignment=ft.MainAxisAlignment.CENTER,
                ),
                ft.Row([
                    ft.Text("No account yet?" if allow_register
                            else "No account yet? Ask your administrator to provision access.",
                            color=P("muted"), size=13),
                    ft.TextButton(
                        "Start Free Trial",
                        on_click=lambda _: on_register(),
                        style=ft.ButtonStyle(color=P("primary")),
                        visible=allow_register,
                    ),
                ], alignment=ft.MainAxisAlignment.CENTER, spacing=4),
            ], spacing=12,
               horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
               tight=True),
            page=page,
        )
    )


# ── REGISTER ──────────────────────────────────────────────────────────────────

def build_register(auth: AuthService, on_success,
                   on_login, on_landing, page, branding: dict | None = None) -> ft.Container:
    b = merge_branding(branding)
    brand_name = (b.get("brand_name") or APP_NAME).strip()
    brand_logo_url = (b.get("logo_url") or "").strip()

    f_name    = field("Full Name", "Jane Doe",
                       icon=ft.Icons.PERSON_OUTLINE,
                       expand=False)
    f_email   = field("Email Address", "you@example.com",
                       keyboard=ft.KeyboardType.EMAIL,
                       icon=ft.Icons.EMAIL_OUTLINED,
                       expand=False)
    f_pass    = field("Password", "8+ chars, upper/lower, number, symbol",
                       password=True, icon=ft.Icons.LOCK_OUTLINED,
                       expand=False)
    f_confirm = field("Confirm Password", "Repeat your password",
                       password=True, icon=ft.Icons.LOCK_OUTLINED,
                       expand=False)

    err     = ft.Text("", color=P("red"), size=13,
                       text_align=ft.TextAlign.CENTER)
    loading = ft.ProgressRing(width=18, height=18,
                               stroke_width=2, color=P("primary"),
                               visible=False)

    def submit(_):
        err.value       = ""
        loading.visible = True
        page.update()
        try:
            user = auth.register(
                full_name=f_name.value or "",
                email=f_email.value or "",
                password=f_pass.value or "",
                confirm=f_confirm.value or "",
            )
            loading.visible = False
            on_success(user)
        except ValueError as e:
            err.value       = str(e)
            loading.visible = False
            page.update()

    f_confirm.on_submit = submit

    return _centered(
        ft.Container(
            content=ft.Column(
                controls=[
                    ft.TextButton(
                        "← Back to landing",
                        on_click=lambda _: on_landing(),
                        style=ft.ButtonStyle(color=P("muted")),
                    ),
                    ft.Column([
                        brand_logo_widget(src=brand_logo_url, width=128, height=36, system=True),
                        ft.Text("Create your workspace account",
                                color=P("text"), size=20,
                                weight=ft.FontWeight.W_600,
                                text_align=ft.TextAlign.CENTER),
                        ft.Text(f"Set up secure access to {brand_name}",
                                color=P("muted"), size=12,
                                text_align=ft.TextAlign.CENTER),
                    ], horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                       spacing=4),
                    ft.Divider(color=P("border")),
                    f_name,
                    f_email,
                    f_pass,
                    f_confirm,
                    ft.Text(
                        "Password rules: 8+ chars, uppercase, lowercase, number, special character.",
                        color=P("muted"),
                        size=11,
                    ),
                    err,
                    ft.Row([loading],
                           alignment=ft.MainAxisAlignment.CENTER),
                    btn_primary(
                        "Start Free Trial",
                        icon=ft.Icons.PERSON_ADD_OUTLINED,
                        on_click=submit,
                        expand=True,
                    ),
                    ft.Row([
                        ft.Text("Already have access?",
                                color=P("muted"), size=13),
                        ft.TextButton(
                            "Sign In",
                            on_click=lambda _: on_login(),
                            style=ft.ButtonStyle(color=P("primary")),
                        ),
                    ], alignment=ft.MainAxisAlignment.CENTER,
                       spacing=4),
                ],
                spacing=10,
                tight=True,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                scroll=ft.ScrollMode.AUTO,
            ),
            bgcolor=P("surface"),
            border=ft.Border.all(1, P("border")),
            border_radius=16,
            padding=ft.Padding.all(24),
            width=responsive_card_width(page, max_width=400),
        )
    )


# ── ONBOARDING ────────────────────────────────────────────────────────────────

def build_onboarding(auth: AuthService,
                     on_complete, page, branding: dict | None = None) -> ft.Container:
    b = merge_branding(branding)
    brand_name = (b.get("brand_name") or "your workspace").strip()
    brand_logo_url = (b.get("logo_url") or "").strip()

    f_name = field("Workspace Name", "e.g. Amina Retail Shop",
                   icon=ft.Icons.STORE_OUTLINED)

    f_vat = ft.TextField(
        label="Default VAT %",
        hint_text="e.g. 16",
        value="16",
        keyboard_type=ft.KeyboardType.NUMBER,
        prefix_icon=ft.Icons.PERCENT_OUTLINED,
        color=P("text"),
        bgcolor=P("accent"),
        border_color=P("border"),
        focused_border_color=P("green"),
        border_radius=10,
        height=54,
        width=160,
    )

    biz_dd = themed_dropdown(
        label="Workspace Type",
        options=[
            ft.DropdownOption("Retail"),
            ft.DropdownOption("Wholesale"),
            ft.DropdownOption("Restaurant / Food"),
            ft.DropdownOption("Services"),
            ft.DropdownOption("Manufacturing"),
            ft.DropdownOption("Freelance"),
            ft.DropdownOption("Other"),
        ],
        color=P("text"),
        bgcolor=P("accent"),
        border_color=P("border"),
        focused_border_color=P("green"),
        border_radius=10,
        expand=True,
    )

    cur_dd = themed_dropdown(
        label="Currency",
        options=[
            ft.DropdownOption("USD"),
            ft.DropdownOption("TZS"),
            ft.DropdownOption("KES"),
            ft.DropdownOption("UGX"),
            ft.DropdownOption("ZAR"),
            ft.DropdownOption("NGN"),
            ft.DropdownOption("GHS"),
            ft.DropdownOption("EUR"),
            ft.DropdownOption("GBP"),
            ft.DropdownOption("INR"),
        ],
        color=P("text"),
        bgcolor=P("accent"),
        border_color=P("border"),
        focused_border_color=P("green"),
        border_radius=10,
        expand=True,
    )
    tz_dd = themed_dropdown(
        label="Timezone",
        value="UTC",
        options=[ft.DropdownOption(tz) for tz in TIMEZONES],
        color=P("text"),
        bgcolor=P("accent"),
        border_color=P("border"),
        focused_border_color=P("green"),
        border_radius=10,
        expand=True,
    )

    err     = ft.Text("", color=P("red"), size=13,
                       text_align=ft.TextAlign.CENTER)
    loading = ft.ProgressRing(width=18, height=18,
                               stroke_width=2, color=P("primary"),
                               visible=False)

    def _quick_workspace():
        err.value       = ""
        loading.visible = True
        page.update()
        try:
            name = (f_name.value or "").strip() or "My workspace"
            auth.create_workspace(name, "Other", "USD", 16.0, tz_dd.value or "UTC")
            loading.visible = False
            on_complete()
        except Exception as e:
            err.value       = str(e)
            loading.visible = False
            page.update()

    def submit(_):
        err.value       = ""
        loading.visible = True
        page.update()

        name  = (f_name.value or "").strip()
        btype = biz_dd.value
        curr  = cur_dd.value
        tz_name = tz_dd.value
        vat_s = f_vat.value or "16"

        if not name:
            err.value       = "Workspace name is required."
            loading.visible = False
            page.update()
            return

        if not btype:
            err.value       = "Please select a workspace type."
            loading.visible = False
            page.update()
            return

        if not curr:
            err.value       = "Please select a currency."
            loading.visible = False
            page.update()
            return
        if not tz_name:
            err.value       = "Please select a timezone."
            loading.visible = False
            page.update()
            return

        try:
            vat = float(vat_s)
        except ValueError:
            err.value       = "Enter a valid VAT percentage."
            loading.visible = False
            page.update()
            return

        try:
            btype_s = (btype or "").strip()
            ws_mode = None
            industry = None
            if btype_s in ("Retail", "Wholesale"):
                ws_mode = "retail"
            elif btype_s == "Services":
                ws_mode = "service"
                industry = "other"
            # Restaurant / Food and others: omit workspace_mode (legacy parity)
            if auth.organization_id is None:
                auth.create_workspace(
                    name, btype_s, curr, vat, tz_name, 30,
                    workspace_mode=ws_mode,
                    industry=industry,
                )
            else:
                auth.save_profile(name, btype_s, curr, vat, 30, tz_name)
            loading.visible = False
            on_complete()
        except Exception as e:
            err.value       = str(e)
            loading.visible = False
            page.update()

    user = auth.current_user
    first_name = user.full_name.split()[0] if user else "there"

    return _centered(
        ft.Container(
            content=ft.Column(
                controls=[
                    # Step indicator
                    ft.Row([
                        ft.Container(
                            content=ft.Text(
                                "1", color=P("text"), size=11,
                                weight=ft.FontWeight.BOLD),
                            bgcolor=P("accent"),
                            border_radius=50,
                            width=26, height=26,
                            alignment=ft.Alignment(0, 0),
                        ),
                        ft.Text("Account", color=P("muted"), size=12),
                        ft.Container(
                            width=20, height=2, bgcolor=P("accent")),
                        ft.Container(
                            content=ft.Text(
                                "2", color=P("white"), size=11,
                                weight=ft.FontWeight.BOLD),
                            bgcolor=P("primary"),
                            border_radius=50,
                            width=26, height=26,
                            alignment=ft.Alignment(0, 0),
                        ),
                        ft.Text("Workspace", color=P("primary"), size=12,
                                weight=ft.FontWeight.BOLD),
                        ft.Container(
                            width=20, height=2, bgcolor=P("accent")),
                        ft.Container(
                            content=ft.Text(
                                "3", color=P("text"), size=11,
                                weight=ft.FontWeight.BOLD),
                            bgcolor=P("accent"),
                            border_radius=50,
                            width=26, height=26,
                            alignment=ft.Alignment(0, 0),
                        ),
                        ft.Text("Done", color=P("muted"), size=12),
                    ], alignment=ft.MainAxisAlignment.CENTER,
                       spacing=6),

                    ft.Divider(color=P("border")),

                    ft.Column([
                        brand_logo_widget(src=brand_logo_url, width=136, height=38, system=True),
                        ft.Text("Configure your workspace profile",
                                color=P("text"), size=20,
                                weight=ft.FontWeight.W_600,
                                text_align=ft.TextAlign.CENTER),
                        ft.Text(
                            f"Welcome, {first_name}.\n"
                            f"Provide core details for {brand_name} to initialize your workspace.",
                            color=P("muted"), size=13,
                            text_align=ft.TextAlign.CENTER,
                        ),
                    ], horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                       spacing=6),

                    ft.Divider(color=P("border")),

                    f_name,
                    ft.Row([biz_dd, cur_dd], spacing=12),
                    tz_dd,
                    f_vat,
                    err,
                    ft.Row([loading],
                           alignment=ft.MainAxisAlignment.CENTER),

                    btn_primary(
                        "Complete Setup",
                        icon=ft.Icons.CHECK_CIRCLE_OUTLINE,
                        on_click=submit,
                        expand=True,
                    ),
                    ft.TextButton(
                        "Use default workspace configuration",
                        on_click=lambda _: _quick_workspace(),
                        style=ft.ButtonStyle(color=P("muted")),
                    ),
                ],
                spacing=14,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                scroll=ft.ScrollMode.AUTO,
            ),
            bgcolor=P("surface"),
            border=ft.Border.all(1, P("border")),
            border_radius=16,
            padding=ft.Padding.all(34),
            width=responsive_card_width(page, max_width=480),
        )
    )
