from fastapi.testclient import TestClient

from apps.api.app.core.security import create_access_token
from apps.api.app.main import app
from apps.api.app.services.slack_notifier import SlackAlertFormatter
from packages.schemas.anomaly import AnomalyRuleResult, AnomalySeverity, AnomalyType
from workers.tasks.alerts import dispatch_anomaly_alert

client = TestClient(app)


def test_slack_alert_formatter() -> None:
    anomaly = AnomalyRuleResult(
        rule_id="HW-03",
        anomaly_type=AnomalyType.HW_03,
        triggered=True,
        severity=AnomalySeverity.HIGH,
        summary="State Mismatch",
        description="Jira DONE but PR #88 is open with CI failure.",
        recommended_action="Investigate settings.py",
    )

    card = SlackAlertFormatter.format_anomaly_card(
        organization_id="snapmeet",
        task_key="BILL-204",
        repo_id="snapmeet/billing-service",
        anomaly=anomaly,
    )

    assert "HW-03" in card["text"]
    assert len(card["blocks"]) >= 4
    assert card["blocks"][0]["type"] == "header"


def test_api_alerts_dispatch_endpoint(monkeypatch) -> None:
    from apps.api.app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "SLACK_WEBHOOK_URL", "")
    token = create_access_token({
        "sub": "usr_aman",
        "email": "aman@snapmeet.com",
        "org_id": "snapmeet",
        "allowed_repos": ["snapmeet/billing-service"],
    })

    payload = {
        "organization_id": "snapmeet",
        "task_key": "BILL-204",
        "repo_id": "snapmeet/billing-service",
        "anomaly": {
            "rule_id": "HW-03",
            "anomaly_type": AnomalyType.HW_03.value,
            "triggered": True,
            "severity": AnomalySeverity.HIGH.value,
            "summary": "State Mismatch",
            "description": "Jira marked DONE but PR open",
            "recommended_action": "Fix CI",
        },
    }

    response = client.post(
        "/api/v1/alerts/dispatch",
        json=payload,
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "SUCCESS"
    assert data["dispatched"] is True
    assert "blocks" in data["formatted_payload"]


def test_api_alerts_dispatch_rejects_ssrf_urls() -> None:
    token = create_access_token({
        "sub": "usr_aman",
        "email": "aman@snapmeet.com",
        "org_id": "snapmeet",
        "allowed_repos": ["snapmeet/billing-service"],
    })
    for bad_url in [
        "http://hooks.slack.com/services/T00/B00/X00",
        "https://127.0.0.1/admin",
        "https://169.254.169.254/latest/meta-data/",
        "https://localhost:8000/internal",
    ]:
        payload = {
            "organization_id": "snapmeet",
            "task_key": "BILL-204",
            "repo_id": "snapmeet/billing-service",
            "webhook_url": bad_url,
            "anomaly": {
                "rule_id": "HW-03",
                "anomaly_type": AnomalyType.HW_03.value,
                "triggered": True,
                "severity": AnomalySeverity.HIGH.value,
                "summary": "State Mismatch",
                "description": "Jira marked DONE but PR open",
                "recommended_action": "Fix CI",
            },
        }
        res = client.post("/api/v1/alerts/dispatch", json=payload, headers={"Authorization": f"Bearer {token}"})
        assert res.status_code == 400


def test_celery_alert_task(monkeypatch) -> None:
    from apps.api.app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "SLACK_WEBHOOK_URL", "")
    anomaly_data = {
        "rule_id": "HW-01",
        "anomaly_type": AnomalyType.HW_01.value,
        "triggered": True,
        "severity": AnomalySeverity.MEDIUM.value,
        "summary": "Shadow Work",
        "description": "PR active without ticket",
        "recommended_action": "Create Jira ticket",
    }
    result = dispatch_anomaly_alert("snapmeet", "AUTH-101", "snapmeet/auth-service", anomaly_data)
    assert result["status"] == "DELIVERED"
    assert result["blocks_count"] >= 4


def test_api_alerts_dispatch_with_webhook_url(monkeypatch) -> None:
    import httpx

    token = create_access_token({
        "sub": "usr_aman",
        "email": "aman@snapmeet.com",
        "org_id": "snapmeet",
        "allowed_repos": ["snapmeet/billing-service"],
    })

    class MockResponse:
        status_code = 200

    async def mock_post(*args, **kwargs):
        return MockResponse()

    monkeypatch.setattr(httpx.AsyncClient, "post", mock_post)

    payload = {
        "organization_id": "snapmeet",
        "task_key": "BILL-204",
        "repo_id": "snapmeet/billing-service",
        "webhook_url": "https://hooks.slack.com/services/T00/B00/X00",
        "anomaly": {
            "rule_id": "HW-03",
            "anomaly_type": AnomalyType.HW_03.value,
            "triggered": True,
            "severity": AnomalySeverity.HIGH.value,
            "summary": "State Mismatch",
            "description": "Jira marked DONE but PR open",
            "recommended_action": "Fix CI",
        },
    }

    response = client.post(
        "/api/v1/alerts/dispatch",
        json=payload,
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    assert response.json()["dispatched"] is True


def test_celery_alert_task_with_webhook(monkeypatch) -> None:
    import httpx

    anomaly_data = {
        "rule_id": "HW-01",
        "anomaly_type": AnomalyType.HW_01.value,
        "triggered": True,
        "severity": AnomalySeverity.MEDIUM.value,
        "summary": "Shadow Work",
        "description": "PR active without ticket",
        "recommended_action": "Create Jira ticket",
    }

    class MockResp:
        status_code = 200

    class MockClient:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def post(self, *args, **kwargs):
            return MockResp()

    monkeypatch.setattr(httpx, "Client", lambda **kwargs: MockClient())

    result = dispatch_anomaly_alert(
        "snapmeet", "AUTH-101", "snapmeet/auth-service", anomaly_data, webhook_url="https://hooks.slack.com/test"
    )
    assert result["status"] == "DELIVERED"
    assert result["dispatched"] is True


def test_celery_alert_task_with_webhook_failure(monkeypatch) -> None:
    import httpx

    anomaly_data = {
        "rule_id": "HW-01",
        "anomaly_type": AnomalyType.HW_01.value,
        "triggered": True,
        "severity": AnomalySeverity.MEDIUM.value,
        "summary": "Shadow Work",
        "description": "PR active without ticket",
        "recommended_action": "Create Jira ticket",
    }

    class MockFailClient:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def post(self, *args, **kwargs):
            raise httpx.ConnectError("Connection failed")

    monkeypatch.setattr(httpx, "Client", lambda **kwargs: MockFailClient())

    result = dispatch_anomaly_alert(
        "snapmeet", "AUTH-101", "snapmeet/auth-service", anomaly_data, webhook_url="https://hooks.slack.com/fail"
    )
    assert result["status"] == "FAILED"
    assert result["dispatched"] is False


