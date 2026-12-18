"""Report emails through Cloudflare's Email Service REST API, with SMTP as the fallback.

The HTTP call is mocked (httpx2.MockTransport); nothing here talks to Cloudflare.
"""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime

import pytest

from app.config import settings
from app.models import IssueReport
from app.services import reports

TOKEN = "cf-test-token-not-real"


@pytest.fixture
def cf(monkeypatch):
    """Cloudflare switched on, SMTP also configured (Cloudflare must win), and a fake API."""
    import httpx2

    monkeypatch.setattr(settings, "CF_EMAIL_TOKEN", TOKEN)
    monkeypatch.setattr(settings, "CF_ACCOUNT_ID", "acct123")
    monkeypatch.setattr(settings, "CF_EMAIL_FROM", "games@markcheli.com")
    monkeypatch.setattr(settings, "REPORT_EMAIL_TO", "owner@example.com")
    monkeypatch.setattr(settings, "SMTP_HOST", "smtp.example.com")
    monkeypatch.setattr(settings, "SMTP_PASSWORD", "x")
    monkeypatch.setattr(settings, "PUBLIC_URL", "https://games.example.com")
    monkeypatch.setattr(
        reports, "send_smtp", lambda msg: pytest.fail("SMTP used while Cloudflare is set")
    )

    state = {"requests": [], "response": (200, _ok())}

    def handler(request):
        state["requests"].append(request)
        status, body = state["response"]
        if isinstance(body, Exception):
            raise body
        return httpx2.Response(status, json=body)

    real_client = httpx2.Client

    def client(**kw):
        return real_client(transport=httpx2.MockTransport(handler), **kw)

    monkeypatch.setattr(httpx2, "Client", client)
    return state


def _ok(message_id="<abc123@markcheli.com>"):
    return {
        "success": True,
        "errors": [],
        "messages": [],
        "result": {
            "message_id": message_id,
            "delivered": ["owner@example.com"],
            "permanent_bounces": [],
            "queued": [],
            "suppressed_recipients": [],
        },
    }


def _err(code, message):
    return {"success": False, "errors": [{"code": code, "message": message}], "messages": []}


def _msg():
    report = IssueReport(
        id=5,
        reporter_email="friend@example.com",
        text="Minecraft won't start.\n<b>bold?</b>",
        token_nonce="n",
        created_at=datetime(2026, 12, 18, 12, 0, tzinfo=UTC),
    )
    return reports.compose_email(report, "Minecraft", "https://games.example.com/investigate?t=1")


def test_provider_choice(monkeypatch):
    monkeypatch.setattr(settings, "REPORT_EMAIL_TO", "owner@example.com")
    monkeypatch.setattr(settings, "CF_EMAIL_TOKEN", "")
    monkeypatch.setattr(settings, "SMTP_HOST", "")
    monkeypatch.setattr(settings, "SMTP_PASSWORD", "")
    assert settings.email_provider is None and not settings.email_configured
    monkeypatch.setattr(settings, "SMTP_HOST", "smtp.example.com")
    monkeypatch.setattr(settings, "SMTP_PASSWORD", "x")
    assert settings.email_provider == "smtp" and settings.email_configured
    monkeypatch.setattr(settings, "CF_EMAIL_TOKEN", TOKEN)
    assert settings.email_provider == "cloudflare"
    monkeypatch.setattr(settings, "REPORT_EMAIL_TO", "")
    assert not settings.email_configured


def test_defaults_point_at_cloudflare_and_markcheli():
    assert settings.CF_API_BASE == "https://api.cloudflare.com/client/v4"
    assert settings.CF_EMAIL_FROM.endswith("@markcheli.com")
    assert settings.CF_ACCOUNT_ID


def test_cloudflare_send_posts_the_documented_shape(cf, caplog):
    caplog.set_level(logging.INFO, logger="games.reports")
    msg = _msg()
    assert msg["From"] == "Games portal <games@markcheli.com>"
    result = reports.send_email(msg)
    assert result == reports.SendResult("cloudflare", 200, "<abc123@markcheli.com>")

    (req,) = cf["requests"]
    assert req.method == "POST"
    assert str(req.url) == (
        "https://api.cloudflare.com/client/v4/accounts/acct123/email/sending/send"
    )
    assert req.headers["Authorization"] == f"Bearer {TOKEN}"
    body = json.loads(req.content)
    assert set(body) == {"to", "from", "subject", "text", "html"}
    assert body["to"] == ["owner@example.com"]
    assert body["from"] == {"address": "games@markcheli.com", "name": "Games portal"}
    assert body["subject"].startswith(reports.SUBJECT_PREFIX + "[Minecraft]")
    assert body["text"].startswith(reports.SENDER_LINE)
    assert "&lt;b&gt;bold?&lt;/b&gt;" in body["html"] and "<b>bold?" not in body["html"]

    assert "message_id <abc123@markcheli.com>" in caplog.text
    assert TOKEN not in caplog.text


@pytest.mark.parametrize(
    ("status", "code", "message", "hint"),
    [
        (403, 10204, "email.sending.error.email.sender_not_configured", "sender's domain"),
        (403, 10208, "email.sending.error.email.recipient_plan_restricted", "verified"),
        (403, 10105, "email.sending.error.authentication.not_entitled", "entitled"),
    ],
)
def test_cloudflare_error_codes_raise_and_log(cf, caplog, status, code, message, hint):
    cf["response"] = (status, _err(code, message))
    with pytest.raises(reports.EmailSendError) as info:
        reports.send_email(_msg())
    assert info.value.status == status and info.value.codes == (code,)
    assert str(code) in str(info.value) and hint in str(info.value)
    assert f"HTTP {status}" in caplog.text and message in caplog.text
    assert TOKEN not in caplog.text and TOKEN not in str(info.value)


def test_cloudflare_error_without_detail(cf):
    cf["response"] = (502, None)
    with pytest.raises(reports.EmailSendError) as info:
        reports.send_email(_msg())
    assert info.value.status == 502 and "no error detail" in str(info.value)


def test_cloudflare_connection_error(cf, caplog):
    import httpx2

    cf["response"] = (0, httpx2.ConnectError("boom"))
    with pytest.raises(reports.EmailSendError, match="couldn't reach Cloudflare"):
        reports.send_email(_msg())
    assert TOKEN not in caplog.text


def test_cloudflare_all_bounced_is_a_failure(cf):
    body = _ok()
    body["result"]["delivered"] = []
    body["result"]["permanent_bounces"] = ["owner@example.com"]
    cf["response"] = (200, body)
    with pytest.raises(reports.EmailSendError, match="bounced"):
        reports.send_email(_msg())


def test_smtp_is_the_fallback_without_a_token(monkeypatch):
    monkeypatch.setattr(settings, "CF_EMAIL_TOKEN", "")
    monkeypatch.setattr(settings, "SMTP_HOST", "smtp.example.com")
    monkeypatch.setattr(settings, "SMTP_PASSWORD", "x")
    monkeypatch.setattr(settings, "SMTP_USERNAME", "portal@example.com")
    monkeypatch.setattr(settings, "SMTP_FROM", "")
    monkeypatch.setattr(settings, "REPORT_EMAIL_TO", "owner@example.com")
    sent = []
    monkeypatch.setattr(reports, "send_smtp", sent.append)
    msg = _msg()
    assert msg["From"] == "Games portal <portal@example.com>"
    assert reports.send_email(msg) == reports.SendResult("smtp")
    assert sent == [msg]
