import json
import logging
import smtplib
import urllib.error

import pytest

from app import mail
from app.settings import settings


class FakeSMTP:
    instances: list = []

    def __init__(self, host, port, **kw):
        self.host, self.port, self.calls, self.msg, self.fail = host, port, [], None, False
        FakeSMTP.instances.append(self)

    def __enter__(self):
        if self.fail:
            raise OSError("down")
        return self

    def __exit__(self, *a):
        return False

    def starttls(self):
        self.calls.append("starttls")

    def login(self, user, password):
        self.calls.append(("login", user, password))

    def send_message(self, msg):
        self.msg = msg


@pytest.fixture
def fake_smtp(monkeypatch):
    FakeSMTP.instances = []
    monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)
    for k, v in dict(smtp_host="mailhost", smtp_port=1025, smtp_user="", smtp_password="", smtp_starttls=False,
                     mail_from="Dronex <a@b.c>").items():
        monkeypatch.setattr(settings, k, v)
    return FakeSMTP


def test_send_builds_plain_text_letter(fake_smtp):
    mail.send("u@example.com", "Hi", "body text")
    (s,) = fake_smtp.instances
    assert (s.host, s.port) == ("mailhost", 1025)
    assert (s.msg["From"], s.msg["To"], s.msg["Subject"]) == ("Dronex <a@b.c>", "u@example.com", "Hi")
    assert s.msg.get_content_type() == "text/plain" and s.msg.get_content().strip() == "body text"
    assert s.calls == []


def test_starttls_and_login_only_when_configured(fake_smtp, monkeypatch):
    monkeypatch.setattr(settings, "smtp_starttls", True)
    monkeypatch.setattr(settings, "smtp_user", "resend")
    monkeypatch.setattr(settings, "smtp_password", "pw")
    mail.send("u@example.com", "Hi", "x")
    assert fake_smtp.instances[0].calls == ["starttls", ("login", "resend", "pw")]


def test_smtp_error_is_logged_not_raised(fake_smtp, monkeypatch, caplog):
    monkeypatch.setattr(settings, "smtp_password", "secret-pw")
    monkeypatch.setattr(FakeSMTP, "__init__", lambda self, *a, **k: (_ for _ in ()).throw(OSError("secret-pw body text")))
    with caplog.at_level(logging.INFO):
        assert mail.send("u@example.com", "Hi", "body text") is None
    assert "mail to example.com failed: OSError" in caplog.text
    assert "body text" not in caplog.text and "secret-pw" not in caplog.text


def test_outbox_fixture_catches_mail(outbox):
    mail.send("u@example.com", "Hi", "x")
    assert outbox == [{"to": "u@example.com", "subject": "Hi", "text": "x"}]


class FakeResp:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def close(self):
        pass


@pytest.fixture
def resend(monkeypatch, fake_smtp):  # after fake_smtp: its mail_from must not win
    monkeypatch.setattr(settings, "resend_api_key", "k-secret")
    monkeypatch.setattr(settings, "mail_from", "Dronex <onboarding@resend.dev>")
    sent = []

    def urlopen(req, timeout=None):
        sent.append((req, timeout))
        return FakeResp()

    monkeypatch.setattr(mail.urllib.request, "urlopen", urlopen)
    return sent


def test_resend_http_request(resend, fake_smtp):
    mail.send("u@example.com", "Hi", "body text")
    ((req, timeout),) = resend
    assert req.get_method() == "POST" and req.full_url == "https://api.resend.com/emails" and timeout == 10
    assert req.get_header("Authorization") == "Bearer k-secret"
    assert req.get_header("Content-type") == "application/json"
    assert req.get_header("User-agent") == "dronex/1.0"  # Cloudflare in front of Resend blocks Python-urllib
    assert json.loads(req.data) == {"from": "Dronex <onboarding@resend.dev>", "to": ["u@example.com"], "subject": "Hi", "text": "body text"}
    assert fake_smtp.instances == []


def test_resend_failure_logs_domain_only(resend, monkeypatch, caplog):
    def boom(req, timeout=None):
        raise urllib.error.HTTPError(req.full_url, 403, "k-secret body text", {}, None)

    monkeypatch.setattr(mail.urllib.request, "urlopen", boom)
    with caplog.at_level(logging.INFO):
        assert mail.send("u@example.com", "Hi", "body text") is None
    assert "mail to example.com failed: HTTPError" in caplog.text
    assert "k-secret" not in caplog.text and "body text" not in caplog.text


def test_smtp_when_no_key(fake_smtp, monkeypatch):
    mail.send("u@example.com", "Hi", "x")
    assert len(fake_smtp.instances) == 1
