"""
Regression tests for P0/P1 security, RBAC, tenant-isolation, SSRF, config, and Celery fixes.
"""

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from apps.api.app.core.config import Settings
from apps.api.app.core.database import get_db
from apps.api.app.core.errors import AccessRestrictedError, ResourceNotFoundError
from apps.api.app.core.network import validate_webhook_url
from apps.api.app.core.security import create_access_token, hash_password
from apps.api.app.main import app
from apps.api.app.services.acl import PreRetrievalACL
from apps.api.app.services.gdpr_erasure import GDPRErasureService
from apps.api.app.services.identity_service import IdentityService
from apps.api.app.services.llm_service import LLMService
from packages.schemas.identity import ExternalProvider
from packages.schemas.permissions import UserPermissionProfile
from workers.celery_app import celery_app
from workers.tasks.diagram import process_diagram_document
from workers.tasks.sync import process_historical_sync

client = TestClient(app)


def _clear_identity_mem() -> None:
    IdentityService._mem_users.clear()
    IdentityService._mem_teams.clear()
    IdentityService._mem_team_members.clear()
    IdentityService._mem_invitations.clear()
    IdentityService._mem_devices.clear()
    IdentityService._mem_external_identities.clear()


def _token(
    org_id: str = "org_a",
    user_id: str = "usr_1",
    is_admin: bool = False,
    allowed_repos: list[str] | None = None,
) -> str:
    return create_access_token(
        {
            "sub": user_id,
            "email": f"{user_id}@{org_id}.com",
            "org_id": org_id,
            "is_org_admin": is_admin,
            "allowed_repos": allowed_repos if allowed_repos is not None else [f"{org_id}/service"],
        }
    )


def test_security_headers_and_root_endpoint() -> None:
    res = client.get("/")
    assert res.status_code == 200
    assert res.headers.get("x-content-type-options") == "nosniff"
    assert res.headers.get("x-frame-options") == "DENY"
    assert res.headers.get("referrer-policy") == "strict-origin-when-cross-origin"
    assert "content-security-policy" in res.headers

    head_res = client.head("/api/v1/health")
    assert head_res.status_code == 200


def test_production_rejects_debug_true() -> None:
    with pytest.raises(ValueError, match="DEBUG=True is strictly forbidden in production"):
        Settings(
            _env_file=None,
            APP_ENV="production",
            DEBUG=True,
            SECRET_KEY="a" * 32,
            CORS_ORIGINS=["https://kairo.example.com"],
            SUPABASE_URL="https://prod.supabase.co",
            SUPABASE_SERVICE_ROLE_KEY="prod_supabase_service_role_key",
            NEO4J_URI="neo4j+s://prod.databases.neo4j.io",
            NEO4J_USER="neo4j",
            NEO4J_PASSWORD="super_secure_prod_password",
            REDIS_URL="rediss://prod.redis.io:6379/0",
            GITHUB_WEBHOOK_SECRET="prod_sec_github_987654321",
            JIRA_WEBHOOK_SECRET="prod_sec_jira_987654321",
            LINEAR_WEBHOOK_SECRET="prod_sec_linear_987654321",
            GITLAB_WEBHOOK_SECRET="prod_sec_gitlab_987654321",
        )


def test_offboarded_user_login_blocked(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_identity_mem()
    monkeypatch.setattr("apps.api.app.api.v1.auth.get_db", lambda: None)
    app.dependency_overrides[get_db] = lambda: None
    try:
        IdentityService._mem_users["offboarded@org_a.com"] = {
            "user_id": "usr_off",
            "organization_id": "org_a",
            "email": "offboarded@org_a.com",
            "name": "Offboarded Dev",
            "password_hash": hash_password("SecretPass123!"),
            "is_org_admin": False,
            "allowed_repos": ["org_a/service"],
            "status": "OFFBOARDED",
        }
        res = client.post("/api/v1/auth/login", json={"email": "offboarded@org_a.com", "password": "SecretPass123!"})
        assert res.status_code == 403
        assert "offboarded" in res.json()["detail"].lower()
    finally:
        app.dependency_overrides.clear()


def test_update_member_status_validates_enum_and_revokes_devices() -> None:
    _clear_identity_mem()
    IdentityService._mem_users["dev@org_a.com"] = {
        "user_id": "usr_dev",
        "organization_id": "org_a",
        "email": "dev@org_a.com",
        "status": "ACTIVE",
        "is_org_admin": False,
    }
    IdentityService._mem_devices["org_a"] = [
        {"device_id": "dev_1", "organization_id": "org_a", "user_id": "usr_dev", "status": "ACTIVE"}
    ]
    admin_tok = _token("org_a", "usr_admin", is_admin=True)

    bad_res = client.patch(
        "/api/v1/identity/members/usr_dev/status",
        json={"status": "INVALID_STATE"},
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert bad_res.status_code == 422

    app.dependency_overrides[get_db] = lambda: None
    try:
        ok_res = client.patch(
            "/api/v1/identity/members/usr_dev/status",
            json={"status": "OFFBOARDED"},
            headers={"Authorization": f"Bearer {admin_tok}"},
        )
        assert ok_res.status_code == 200
        assert IdentityService._mem_users["dev@org_a.com"]["status"] == "OFFBOARDED"
        assert IdentityService._mem_devices["org_a"][0]["status"] == "REVOKED"
    finally:
        app.dependency_overrides.clear()


def test_acl_blocks_org_admin_cross_tenant_repo_access() -> None:
    admin_a = UserPermissionProfile(
        user_id="usr_admin_a",
        email="admin@org_a.com",
        organization_id="org_a",
        is_org_admin=True,
        allowed_repo_ids=["org_a/api"],
    )
    assert PreRetrievalACL.filter_authorized_repos("org_a/new-repo", admin_a) is True
    assert PreRetrievalACL.filter_authorized_repos("org_b/secret-repo", admin_a) is False

    with pytest.raises(AccessRestrictedError) as exc:
        PreRetrievalACL.guard_repo_access("org_b/secret-repo", admin_a)
    assert exc.value.status_code == 403


def test_gdpr_erasure_cross_tenant_blocked(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_identity_mem()
    IdentityService._mem_users["victim@org_b.com"] = {
        "user_id": "usr_victim",
        "organization_id": "org_b",
        "email": "victim@org_b.com",
        "status": "ACTIVE",
    }
    IdentityService._mem_teams["org_a"] = [{"id": "tm_a", "organization_id": "org_a", "name": "Core"}]
    IdentityService._mem_team_members["org_a"] = [{"team_id": "tm_a", "user_id": "usr_victim"}]

    monkeypatch.setattr("apps.api.app.services.gdpr_erasure.get_supabase_client", lambda: None)

    with pytest.raises(ResourceNotFoundError):
        GDPRErasureService.erase_user_data(organization_id="org_a", user_id="usr_victim", db=None)


def test_identity_team_and_external_link_tenant_isolation(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_identity_mem()
    monkeypatch.setattr(IdentityService, "_require_db_for_write", classmethod(lambda cls, op: None))
    IdentityService._mem_users["bob@org_b.com"] = {
        "user_id": "usr_bob_b",
        "organization_id": "org_b",
        "email": "bob@org_b.com",
        "status": "ACTIVE",
    }
    team_a = IdentityService.create_team("org_a", "Core")

    with pytest.raises(ResourceNotFoundError):
        IdentityService.add_user_to_team("org_a", team_a.id, "usr_bob_b")

    with pytest.raises(ResourceNotFoundError):
        IdentityService.link_external_identity(
            user_id="usr_bob_b",
            organization_id="org_a",
            provider=ExternalProvider.GITHUB,
            external_user_id="gh-1",
            external_username="bob",
        )

    dev_tok = _token("org_a", "usr_alice", is_admin=False)
    forbid_res = client.post(
        "/api/v1/identity/links",
        json={
            "user_id": "usr_other",
            "provider": "github",
            "external_user_id": "gh-2",
            "external_username": "other",
        },
        headers={"Authorization": f"Bearer {dev_tok}"},
    )
    assert forbid_res.status_code == 403


def test_accept_invitation_persists_allowed_repos(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_identity_mem()
    captured_perms: list[dict[str, Any]] = []

    class FakeQuery:
        def __init__(self, table_name: str) -> None:
            self.table_name = table_name

        def upsert(self, data: Any, on_conflict: str | None = None) -> "FakeQuery":
            if self.table_name == "user_repo_permissions":
                captured_perms.extend(data if isinstance(data, list) else [data])
            return self

        def insert(self, data: Any) -> "FakeQuery":
            return self

        def update(self, data: Any) -> "FakeQuery":
            return self

        def select(self, *args: Any) -> "FakeQuery":
            return self

        def eq(self, *args: Any) -> "FakeQuery":
            return self

        def limit(self, *args: Any) -> "FakeQuery":
            return self

        def execute(self) -> Any:
            return type("Res", (), {"data": []})()

    class FakeDB:
        def table(self, name: str) -> FakeQuery:
            return FakeQuery(name)

    monkeypatch.setattr(IdentityService, "_require_db_for_write", classmethod(lambda cls, op: FakeDB()))
    monkeypatch.setattr("apps.api.app.services.identity_service.get_settings", lambda: Settings(APP_ENV="test"))

    inv = IdentityService.create_invitation(
        organization_id="org_a",
        email="newhire@org_a.com",
        allowed_repos=["org_a/payments", "org_a/auth"],
    )
    IdentityService._mem_invitations["org_a"][0]["expires_at"] = (datetime.now(UTC) + timedelta(days=1)).isoformat()

    IdentityService.accept_invitation(
        token=inv.token or "",
        name="New Hire",
        password="StrongPassword123!",
    )
    assert len(captured_perms) == 2
    assert {p["repo_id"] for p in captured_perms} == {"org_a/payments", "org_a/auth"}


def test_team_endpoints_and_integration_crud_rbac() -> None:
    class FakeQuery:
        def select(self, *args: Any) -> "FakeQuery":
            return self

        def eq(self, *args: Any) -> "FakeQuery":
            return self

        def execute(self) -> Any:
            return type("Res", (), {"data": [{"id": "org_a", "name": "Org A", "domain": "org-a.com"}]})()

    class FakeDB:
        def table(self, name: str) -> FakeQuery:
            return FakeQuery()

    app.dependency_overrides[get_db] = lambda: FakeDB()
    try:
        admin_a = _token("org_a", "usr_admin", is_admin=True)
        dev_a = _token("org_a", "usr_dev", is_admin=False)

        assert client.get("/api/v1/team/organizations/org_b", headers={"Authorization": f"Bearer {admin_a}"}).status_code == 403
        assert client.get("/api/v1/team/organizations/org_a", headers={"Authorization": f"Bearer {admin_a}"}).status_code == 200
        assert (
            client.post(
                "/api/v1/team/org_a/repos",
                json={"name": "org_a/repo"},
                headers={"Authorization": f"Bearer {dev_a}"},
            ).status_code
            == 403
        )
        assert (
            client.delete(
                "/api/v1/team/org_a/repos/r1",
                headers={"Authorization": f"Bearer {dev_a}"},
            ).status_code
            == 403
        )
        assert (
            client.post(
                "/api/v1/team/org_a/webhooks/github/test",
                json={"action": "closed"},
                headers={"Authorization": f"Bearer {dev_a}"},
            ).status_code
            == 403
        )
        ok_test = client.post(
            "/api/v1/team/org_a/webhooks/github/test",
            json={"action": "closed"},
            headers={"Authorization": f"Bearer {admin_a}"},
        )
        assert ok_test.status_code == 200
        assert ok_test.json()["status"] == "ACCEPTED"
    finally:
        app.dependency_overrides.clear()


def test_sync_acl_path_confinement_and_webhook_ssrf() -> None:
    dev_tok = _token("org_a", "usr_dev", is_admin=False, allowed_repos=["org_a/allowed"])
    admin_tok = _token("org_a", "usr_admin", is_admin=True, allowed_repos=["org_a/allowed"])

    assert (
        client.post(
            "/api/v1/sync/cloud",
            json={"organization_id": "org_a", "provider": "github", "days": 7},
            headers={"Authorization": f"Bearer {dev_tok}"},
        ).status_code
        == 403
    )

    assert (
        client.post(
            "/api/v1/sync/historical",
            json={"organization_id": "org_a", "repo_path": ".", "repo_name": "org_a/forbidden", "max_commits": 5},
            headers={"Authorization": f"Bearer {dev_tok}"},
        ).status_code
        == 403
    )

    assert (
        client.post(
            "/api/v1/sync/historical",
            json={"organization_id": "org_a", "repo_path": "/etc", "max_commits": 5},
            headers={"Authorization": f"Bearer {admin_tok}"},
        ).status_code
        == 400
    )

    with pytest.raises(HTTPException) as exc:
        validate_webhook_url("https://evil.example.com/hook")
    assert exc.value.status_code == 400
    validate_webhook_url("https://hooks.slack.com/services/T00/B00/X00")


def test_llm_placeholder_keys_and_celery_registration() -> None:
    assert LLMService._is_configured_key("") is False
    assert LLMService._is_configured_key("your_groq_api_key_here") is False
    assert LLMService._is_configured_key("unset") is False
    assert LLMService._is_configured_key("gsk_real_key_123") is True

    assert "workers.tasks.sync" in (celery_app.conf.include or [])
    assert process_diagram_document.name == "workers.tasks.diagram.process_diagram_document"
    assert process_historical_sync.name == "workers.tasks.sync.process_historical_sync"
