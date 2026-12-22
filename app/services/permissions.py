from app.database.models import Membership


ROLE_DEFAULTS: dict[str, set[str]] = {
    "owner": {"*"},
    "admin": {
        "clients.view_all", "clients.create", "clients.note", "clients.edit_all", "clients.archive",
        "clients.import", "clients.export", "clients.transfer",
        "deals.view_all", "deals.create", "deals.edit_all",
        "tasks.view_all", "tasks.create", "tasks.edit_all", "tasks.complete_all",
        "team.manage", "analytics.view", "templates.manage", "templates.view",
        "targets.manage", "targets.view_all", "pipelines.manage", "pipelines.view", "audit.view",
    },
    "manager": {
        "clients.view_own", "clients.create", "clients.note", "clients.edit_own",
        "deals.view_own", "deals.create", "deals.edit_own",
        "tasks.view_own", "tasks.create", "tasks.edit_own", "tasks.complete_own",
        "analytics.view_own", "templates.view",
        "targets.set_own", "targets.view_own", "pipelines.view",
    },
    "observer": {"clients.view_own", "deals.view_own", "tasks.view_own", "templates.view", "pipelines.view"},
}


def has_permission(membership: Membership, permission: str) -> bool:
    """Resolve an explicit per-member override before the role defaults."""
    if membership.role == "owner":
        return True
    overrides = membership.permissions or {}
    if permission in overrides:
        return bool(overrides[permission])
    defaults = ROLE_DEFAULTS.get(membership.role, set())
    if "*" in defaults or permission in defaults:
        return True
    if permission.endswith(".view_own"):
        return permission.rsplit(".", 1)[0] + ".view_all" in defaults
    if permission.endswith(".edit_own"):
        return permission.rsplit(".", 1)[0] + ".edit_all" in defaults
    if permission.endswith(".complete_own"):
        return permission.rsplit(".", 1)[0] + ".complete_all" in defaults
    if permission.endswith(".set_own"):
        return permission.rsplit(".", 1)[0] + ".manage" in defaults
    return False
