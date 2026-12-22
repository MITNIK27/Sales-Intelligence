"""What a role may see inside data that everyone else may read: the credit numbers of a search.

A person without `usage.view` (reps, 2026-12-23) still learns that a credit limit was reached,
never how many credits were used or what the limit is.
"""

from typing import Any

from app.modules.auth.permissions import Action, allowed

# Inside a `context_dev` block: what is kept for everyone.
_KEPT_FOR_EVERYONE = {"budget_exhausted"}
# Flat keys that hold credit numbers (the offerings check reports its own).
_CREDIT_KEYS = {"context_dev_credits"}


def without_credits(data: Any) -> Any:
    """`data` with every credit number taken out, at any depth. A copy; the input is unchanged."""
    if isinstance(data, dict):
        out: dict[Any, Any] = {}
        for key, value in data.items():
            if key in _CREDIT_KEYS:
                continue
            if key == "context_dev" and isinstance(value, dict):
                out[key] = {k: v for k, v in value.items() if k in _KEPT_FOR_EVERYONE}
            else:
                out[key] = without_credits(value)
        return out
    if isinstance(data, list):
        return [without_credits(item) for item in data]
    return data


def credits_for(role: str, data: Any) -> Any:
    """`data` as this role may see it: unchanged with `usage.view`, without credit numbers else."""
    return data if allowed(role, Action.USAGE_VIEW) else without_credits(data)
