import pytest

STAFF_ONLY = [("get", "/moderation/queue"), ("get", "/domains"), ("get", "/moderation/export")]
ADMIN_ONLY = [("get", "/admin/users")]
LOGGED_IN = [("get", "/history"), ("get", "/auth/me")]


@pytest.mark.parametrize("method,path", STAFF_ONLY + ADMIN_ONLY + LOGGED_IN)
def test_guest_gets_401(client, method, path):
    assert getattr(client, method)(path).status_code == 401


@pytest.mark.parametrize("method,path", STAFF_ONLY + ADMIN_ONLY)
def test_registered_user_gets_403(client, make_user, method, path):
    _, h = make_user()
    assert getattr(client, method)(path, headers=h).status_code == 403


@pytest.mark.parametrize("method,path", STAFF_ONLY)
def test_factchecker_has_staff_access(client, make_user, method, path):
    _, h = make_user("fc@example.com", "factchecker")
    assert getattr(client, method)(path, headers=h).status_code == 200


def test_factchecker_cannot_manage_users(client, make_user):
    _, h = make_user("fc@example.com", "factchecker")
    assert client.get("/admin/users", headers=h).status_code == 403


def test_admin_can_change_roles_but_not_demote_self(client, make_user):
    admin_id, admin = make_user("admin@example.com", "admin")
    uid, _ = make_user("someone@example.com")
    r = client.patch(f"/admin/users/{uid}", json={"role": "factchecker"}, headers=admin)
    assert r.status_code == 200 and r.json()["role"] == "factchecker"
    assert client.patch(f"/admin/users/{admin_id}", json={"role": "registered"}, headers=admin).status_code == 400
    assert client.get("/admin/users", headers=admin).status_code == 200


def test_deactivated_user_loses_access(client, make_user):
    _, admin = make_user("admin@example.com", "admin")
    uid, user = make_user("someone@example.com")
    client.patch(f"/admin/users/{uid}", json={"is_active": False}, headers=admin)
    assert client.get("/auth/me", headers=user).status_code == 401
