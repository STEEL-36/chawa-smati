"""Theme mode state helpers — default: clean light SaaS."""

_theme = {"mode": "light"}


def get_mode():
    return _theme["mode"]


def is_dark():
    return _theme["mode"] == "dark"


def toggle():
    _theme["mode"] = "light" if is_dark() else "dark"


def set_mode(mode: str):
    _theme["mode"] = mode if mode in ("dark", "light") else "light"
