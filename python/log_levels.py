"""Per-tenant log levels.

The operator's level comes from ``LOG_LEVEL`` (Helm ``operator.logLevel``).
A ``CloudflareZeroTrustTenant`` can make the operator more verbose for its own
routes with ``spec.logLevel``: while a handler works on that tenant's routes,
the operator's messages are logged at whichever of the two levels is more
verbose. A tenant cannot make the operator quieter than ``LOG_LEVEL``; the CRD
defaults ``spec.logLevel`` to INFO, so an override in that direction would
silence ``LOG_LEVEL=DEBUG`` for every tenant that never set the field.

The level applies to the operator's own loggers (``kopf.objects``, which kopf
hands to the handlers, and the ``cfzt.*`` modules). Library loggers such as
urllib3 stay at ``LOG_LEVEL``. kopf runs each sync handler in a copy of the
context, so a level set in one handler never reaches another.
"""
from __future__ import annotations

import contextvars
import logging
import os

_LEVELS = {
    "DEBUG": logging.DEBUG,
    "INFO": logging.INFO,
    "WARNING": logging.WARNING,
    "ERROR": logging.ERROR,
}

OPERATOR_LOGGERS = (
    "kopf.objects",
    "cfzt.operator",
    "cfzt.reconciler",
    "cfzt.k8s_helpers",
    "cfzt.cloudflare_api",
)

GLOBAL_LEVEL = _LEVELS.get(os.environ.get("LOG_LEVEL", "INFO").upper(), logging.INFO)

_tenant_level: contextvars.ContextVar[int | None] = contextvars.ContextVar(
    "cfzt_tenant_log_level", default=None,
)


def effective_level() -> int:
    tenant = _tenant_level.get()
    return GLOBAL_LEVEL if tenant is None else min(GLOBAL_LEVEL, tenant)


class _LevelFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        return record.levelno >= effective_level()


def install() -> None:
    """Let the filter, not the logger level, decide what the operator logs."""
    level_filter = _LevelFilter()
    for name in OPERATOR_LOGGERS:
        lg = logging.getLogger(name)
        lg.setLevel(logging.DEBUG)
        if not any(isinstance(f, _LevelFilter) for f in lg.filters):
            lg.addFilter(level_filter)


def use_tenant(tenant: dict | None) -> None:
    """Log the rest of this handler at the tenant's ``spec.logLevel``."""
    level = ((tenant or {}).get("spec") or {}).get("logLevel", "")
    _tenant_level.set(_LEVELS.get(str(level).upper()))
