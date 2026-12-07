"""Workspace and budget checks for launching v2 on Modal; imports no modal package at load time."""

FIX = "`modal profile activate azq`, then `modal profile list` must show azq-64607 as active"
# The course workspace (cs312-f26 and any other cs312 name) is refused whatever the config says.
FORBIDDEN_PREFIX = "cs312"


class WrongWorkspace(RuntimeError):
    """The active Modal workspace is not the one v2 may run in."""


def _key(name) -> str:
    return str(name or "").strip().lower()


def _forbidden(name: str) -> bool:
    return name.startswith(FORBIDDEN_PREFIX)


def _configured(config: dict) -> tuple[str, set[str]]:
    required = _key(config.get("workspace"))
    forbidden = {_key(name) for name in config.get("forbidden_workspaces") or []}
    if not required:
        raise ValueError("configs/v2/modal.yaml names no workspace")
    if _forbidden(required):
        raise ValueError(f"workspace {required!r} is forbidden for v2 ({FORBIDDEN_PREFIX}*)")
    if required in forbidden:
        raise ValueError(f"workspace {required!r} is also listed in forbidden_workspaces")
    return required, forbidden


def require_workspace(actual: str | None, config: dict) -> str:
    """Return the verified workspace name, or raise WrongWorkspace."""

    required, forbidden = _configured(config)
    name = _key(actual)
    if not name:
        raise WrongWorkspace(
            f"could not determine the active Modal workspace; refusing to launch. Fix: {FIX}"
        )
    if _forbidden(name) or name in forbidden or name != required:
        suffix = " (forbidden for v2)" if _forbidden(name) or name in forbidden else ""
        raise WrongWorkspace(
            f"active Modal workspace is {str(actual).strip()!r}{suffix}; v2 requires {required!r}. "
            f"Fix: {FIX}"
        )
    return str(actual).strip()


def active_workspace() -> str | None:
    """Return the workspace the server reports for the active credentials, or None."""

    try:
        import modal

        workspace = modal.Workspace.from_context()
        workspace.hydrate()
        name = workspace.name
    except Exception:
        return None
    return name.strip() if isinstance(name, str) and name.strip() else None


def require_budget(config: dict) -> float:
    """Return the owner-set GPU budget in USD, or raise while it is null."""

    budget = config.get("gpu_budget_usd")
    if budget is None or float(budget) <= 0:
        raise ValueError(
            "gpu_budget_usd is null in configs/v2/modal.yaml; the owner must set a USD ceiling "
            "before any launch"
        )
    return float(budget)


def check_launch(config: dict) -> str:
    """Refuse unless a budget is set and the server reports the configured workspace."""

    require_budget(config)
    return require_workspace(active_workspace(), config)
