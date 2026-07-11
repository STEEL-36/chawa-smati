"""Service-layer RBAC decorators and audit helpers."""

from __future__ import annotations

import functools
import inspect
from typing import TypeVar

from utils.audit import audit_log
from utils.security import require_any_module_access, require_module_access

T = TypeVar("T")

_SKIP = frozenset({"__init__", "__class__", "__dict__", "__weakref__"})
# Internal dependency wiring — called at app startup before login.
_UNGUARDED_METHODS = frozenset({"set_finance_service"})


def audit_action(auth, action: str, **kwargs) -> None:
    user = getattr(auth, "_user", None) if auth else None
    if "ip_address" not in kwargs:
        from utils.request_context import get_client_ip

        kwargs["ip_address"] = get_client_ip()
    audit_log(
        action,
        organization_id=getattr(auth, "organization_id", None) if auth else None,
        user_id=getattr(user, "id", None),
        **kwargs,
    )


def _resolve_auth(obj, auth_attr: str):
    cur = obj
    for part in auth_attr.split("."):
        cur = getattr(cur, part)
    return cur


def guarded_service(
    *modules: str,
    auth_attr: str = "_auth",
    unguarded_methods: frozenset[str] | set[str] | None = None,
):
    """
    Require module access on public instance methods.

    Pass multiple modules to allow any of them (Flet cross-module parity).
    Pass unguarded_methods for reads/writes invoked from sibling modules
    while HTTP routes remain module-gated via FastAPI Depends.
    """
    if not modules:
        raise ValueError("guarded_service requires at least one module name")
    extra_unguarded = frozenset(unguarded_methods or ())

    def decorator(cls: type[T]) -> type[T]:
        for name, member in list(vars(cls).items()):
            if name in _SKIP or name in _UNGUARDED_METHODS or name in extra_unguarded:
                continue
            if name.startswith("_"):
                continue
            # staticmethod/classmethod must stay unbound — wrapping them as
            # instance methods breaks callers like CompanyLogoService.stored_path_for_org(org_id).
            if isinstance(member, (staticmethod, classmethod)):
                continue
            if not callable(member):
                continue
            wrapped = _wrap_method(member, modules, auth_attr)
            setattr(cls, name, wrapped)
        return cls

    return decorator


def _wrap_method(method, modules: tuple[str, ...], auth_attr: str):
    if inspect.iscoroutinefunction(method):

        @functools.wraps(method)
        async def async_wrapper(self, *args, **kwargs):
            auth = _resolve_auth(self, auth_attr)
            if len(modules) == 1:
                require_module_access(auth, modules[0])
            else:
                require_any_module_access(auth, *modules)
            return await method(self, *args, **kwargs)

        return async_wrapper

    @functools.wraps(method)
    def wrapper(self, *args, **kwargs):
        auth = _resolve_auth(self, auth_attr)
        if len(modules) == 1:
            require_module_access(auth, modules[0])
        else:
            require_any_module_access(auth, *modules)
        return method(self, *args, **kwargs)

    return wrapper
