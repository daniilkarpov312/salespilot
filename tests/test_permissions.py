from types import SimpleNamespace

from app.services.permissions import has_permission


def test_role_defaults_and_explicit_overrides():
    manager = SimpleNamespace(role="manager", permissions={})
    observer = SimpleNamespace(role="observer", permissions={})
    owner = SimpleNamespace(role="owner", permissions={})
    admin = SimpleNamespace(role="admin", permissions={})
    assert has_permission(manager, "clients.create") is True
    assert has_permission(manager, "clients.view_own") is True
    assert has_permission(manager, "tasks.edit_own") is True
    assert has_permission(observer, "tasks.edit_own") is False
    assert has_permission(SimpleNamespace(role="admin", permissions={}), "tasks.edit_all") is True
    assert has_permission(manager, "clients.view_all") is False
    assert has_permission(manager, "clients.edit_own") is True
    assert has_permission(observer, "clients.view_own") is True
    assert has_permission(observer, "clients.create") is False
    assert has_permission(owner, "anything.at.all") is True
    assert has_permission(admin, "clients.edit_own") is True
    assert has_permission(admin, "targets.view_own") is True
    assert has_permission(admin, "targets.set_own") is True


def test_explicit_permission_override_wins():
    manager = SimpleNamespace(role="manager", permissions={"clients.view_all": True, "clients.create": False})
    assert has_permission(manager, "clients.view_all") is True
    assert has_permission(manager, "clients.create") is False
