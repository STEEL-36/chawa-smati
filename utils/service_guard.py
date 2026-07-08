"""Service-layer RBAC decorators and audit helpers."""

from __future__ import annotations

import functools
import inspect
from typing import TypeVar

from utils.audit import audit_log
from utils.security import require_module_access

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


def guarded_service(module: str, *, auth_attr: str = "_auth"):
    """Require module access on all public instance methods."""

    def decorator(cls: type[T]) -> type[T]:
        for name, member in list(vars(cls).items()):
            if name in _SKIP or name in _UNGUARDED_METHODS or name.startswith("_"):
                continue
            if not callable(member):
                continue
            wrapped = _wrap_method(member, module, auth_attr)
            setattr(cls, name, wrapped)
        return cls

    return decorator


def _wrap_method(method, module: str, auth_attr: str):
    if inspect.iscoroutinefunction(method):

        @functools.wraps(method)
        async def async_wrapper(self, *args, **kwargs):
            require_module_access(_resolve_auth(self, auth_attr), module)
            return await method(self, *args, **kwargs)

        return async_wrapper

    @functools.wraps(method)
    def wrapper(self, *args, **kwargs):
        require_module_access(_resolve_auth(self, auth_attr), module)
        return method(self, *args, **kwargs)

    return wrapper
