from typing import Any
from unittest.mock import MagicMock

from fastapi.testclient import TestClient

from apps.api.app.core.database import get_db
from apps.api.app.core.security import create_access_token
from apps.api.app.main import app

client = TestClient(app)


def _admin_headers(org_id: str = "snapmeet") -> dict[str, str]:
    token = create_access_token({
        "sub": "usr_snapmeet_admin",
        "org_id": org_id,
        "email": f"admin@{org_id}.com",
        "is_org_admin": True,
        "allowed_repos": [f"{org_id}/billing-service"],
    })
    return {"Authorization": f"Bearer {token}"}


def _dev_headers(org_id: str = "snapmeet") -> dict[str, str]:
    token = create_access_token({
        "sub": "usr_aman",
        "org_id": org_id,
        "email": f"aman@{org_id}.com",
        "is_org_admin": False,
        "allowed_repos": [f"{org_id}/billing-service"],
    })
    return {"Authorization": f"Bearer {token}"}


def test_decision_review_queue_list_approve_reject_and_rbac() -> None:
    rows = [
        {
            "id": "rq_1",
            "organization_id": "snapmeet",
            "decision_id": "dec_low_01",
            "task_key": "BILL-204",
            "title": "Use Redis for webhook dedupe",
            "rationale": "Low confidence slack thread",
            "confidence": 0.62,
            "source": "SLACK_THREAD",
            "status": "PENDING_REVIEW",
        }
    ]

    class MockQuery:
        def __init__(self, tbl: str):
            self.tbl = tbl
            self._org: str | None = None
            self._dec: str | None = None
            self._update_data: dict[str, Any] | None = None

        def select(self, *args): return self
        def eq(self, col: str, val: Any):
            if col == "organization_id":
                self._org = str(val)
            if col == "decision_id":
                self._dec = str(val)
            return self
        def order(self, *args, **kwargs): return self
        def limit(self, *args): return self
        def update(self, data: dict[str, Any]):
            self._update_data = data
            return self
        def execute(self):
            res = MagicMock()
            matched = [
                r for r in rows
                if (self._org is None or r["organization_id"] == self._org)
                and (self._dec is None or r["decision_id"] == self._dec)
            ]
            if self._update_data is not None:
                for r in matched:
                    r.update(self._update_data)
            res.data = matched
            return res

    class MockDB:
        def table(self, name: str):
            return MockQuery(name)

    app.dependency_overrides[get_db] = lambda: MockDB()
    try:
        # 1. List queue
        res_list = client.get("/api/v1/decisions/review-queue", headers=_dev_headers())
        assert res_list.status_code == 200
        assert len(res_list.json()) == 1
        assert res_list.json()[0]["decision_id"] == "dec_low_01"

        # 2. Non-admin cannot approve or reject
        assert client.post("/api/v1/decisions/review-queue/dec_low_01/approve", headers=_dev_headers()).status_code == 403
        assert client.post("/api/v1/decisions/review-queue/dec_low_01/reject", headers=_dev_headers()).status_code == 403

        # 3. Cross-tenant admin gets 404
        assert client.post("/api/v1/decisions/review-queue/dec_low_01/approve", headers=_admin_headers("other_org")).status_code == 404

        # 4. Admin approve
        res_app = client.post("/api/v1/decisions/review-queue/dec_low_01/approve", headers=_admin_headers())
        assert res_app.status_code == 200
        assert res_app.json()["review_status"] == "APPROVED"

        # 5. Admin reject
        res_rej = client.post("/api/v1/decisions/review-queue/dec_low_01/reject", headers=_admin_headers())
        assert res_rej.status_code == 200
        assert res_rej.json()["review_status"] == "REJECTED"
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_gdpr_erasure_rbac_and_execution() -> None:
    class MockQuery:
        def delete(self): return self
        def update(self, *args): return self
        def eq(self, *args): return self
        def execute(self):
            res = MagicMock()
            res.data = [{"id": "usr_aman"}]
            return res

    class MockDB:
        def table(self, name: str):
            return MockQuery()

    app.dependency_overrides[get_db] = lambda: MockDB()
    try:
        # Non-admin forbidden
        assert client.delete("/api/v1/identity/members/usr_aman/erasure", headers=_dev_headers()).status_code == 403

        # Admin succeeds
        res = client.delete("/api/v1/identity/members/usr_aman/erasure", headers=_admin_headers())
        assert res.status_code == 200
        data = res.json()
        assert data["status"] == "ERASED"
        assert "users_anonymized" in data["tables_cleaned"]
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_backfill_live_crawlers_with_mocked_http(monkeypatch: Any) -> None:
    import httpx

    from apps.api.app.core.config import get_settings
    from workers.tasks.backfill_task import (
        _backfill_github_prs,
        _backfill_jira_issues,
        _backfill_slack_threads,
    )

    class MockResp:
        def __init__(self, status_code: int, payload: Any, headers: dict[str, str] | None = None):
            self.status_code = status_code
            self._payload = payload
            self.headers = headers or {}

        def json(self) -> Any:
            return self._payload

    def mock_get(self: Any, url: str, *args: Any, **kwargs: Any) -> MockResp:
        if "api.github.com/orgs/" in url:
            return MockResp(200, [{"full_name": "snapmeet/billing-service"}])
        if "/pulls" in url:
            return MockResp(
                200,
                [{
                    "number": 88,
                    "title": "feat(BILL-204): Razorpay retry",
                    "body": "Fixes BILL-204",
                    "merged_at": "2026-09-01T00:00:00Z",
                    "head": {"ref": "feat/BILL-204"},
                    "base": {"ref": "main"},
                    "user": {"login": "rahul"},
                }],
                headers={"X-RateLimit-Remaining": "4999"},
            )
        if "/rest/api/3/search/jql" in url:
            return MockResp(200, {
                "issues": [{
                    "key": "BILL-204",
                    "fields": {
                        "summary": "Razorpay retry",
                        "description": "Implement retry queue",
                        "status": {"name": "DONE"},
                        "assignee": {"accountId": "acc_1", "displayName": "Rahul", "emailAddress": "rahul@snapmeet.com"},
                    },
                }]
            })
        if "conversations.list" in url:
            return MockResp(200, {"ok": True, "channels": [{"id": "C1"}]})
        if "conversations.history" in url:
            return MockResp(200, {"ok": True, "messages": [{"thread_ts": "171000.1", "reply_count": 3}]})
        if "conversations.replies" in url:
            return MockResp(200, {
                "ok": True,
                "messages": [
                    {"user": "u1", "text": "For BILL-204 we should use Redis for rate limiting cache"},
                    {"user": "u2", "text": "Redis makes sense"},
                    {"user": "u3", "text": "LGTM, let's go with Redis"},
                ],
            })
        return MockResp(404, {})

    monkeypatch.setattr(get_settings(), "GITHUB_TOKEN", "ghp_test")
    monkeypatch.setattr(get_settings(), "JIRA_BASE_URL", "https://snapmeet.atlassian.net")
    monkeypatch.setattr(get_settings(), "JIRA_EMAIL", "bot@snapmeet.com")
    monkeypatch.setattr(get_settings(), "JIRA_API_TOKEN", "jira_test")
    monkeypatch.setattr(get_settings(), "SLACK_BOT_TOKEN", "xoxb-test")
    monkeypatch.setattr(httpx.Client, "get", mock_get)

    gh_count, _ = _backfill_github_prs("snapmeet", days=30, start_page=1, max_pages=1)
    assert gh_count == 1
    jira_count, _ = _backfill_jira_issues("snapmeet", days=30, start_at=0)
    assert jira_count == 1
    slack_count, _ = _backfill_slack_threads("snapmeet", days=30)
    assert slack_count == 1
