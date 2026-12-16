import traceback

import pytest
from sqlalchemy.ext.asyncio import create_async_engine

from app.db import parse_db_url


def test_neon_direct_url_is_accepted():
    # The URL shape docs/deploy.md tells the owner to use; no connection is made.
    url = "postgresql+asyncpg://owner:p%40ss@ep-x.eu-central-1.aws.neon.tech/neondb?ssl=require"
    e = create_async_engine(url)
    _, kw = e.dialect.create_connect_args(e.url)
    assert (kw["host"], kw["database"], kw["user"], kw["password"], kw["ssl"]) == (
        "ep-x.eu-central-1.aws.neon.tech", "neondb", "owner", "p@ss", "require")


@pytest.mark.parametrize("url", [
    # '@' before the host typed as %40: the password lands in the "port" (the 2026-12-16 prod incident)
    "postgresql+asyncpg://owner:S3cretPw%40ep-x.eu-central-1.aws.neon.tech/neondb?ssl=require",
    "S3cretPw is not a url",
])
def test_bad_url_error_hides_password(url):
    with pytest.raises(RuntimeError) as e:
        parse_db_url(url)
    text = str(e.value) + "".join(traceback.format_exception(e.value))
    assert "DATABASE_URL" in text and "S3cretPw" not in text


def test_settings_error_hides_other_secrets(monkeypatch):
    # No DATABASE_URL: pydantic's error would otherwise print input_value, the other settings included.
    from pydantic import ValidationError

    from app.settings import Settings

    monkeypatch.delenv("DATABASE_URL")
    monkeypatch.setenv("PROXY_SECRET", "FakeProxySecret123")
    monkeypatch.setenv("RESEND_API_KEY", "re_FakeResendKey456")
    with pytest.raises(ValidationError) as e:
        Settings(_env_file=None)
    assert "database_url" in str(e.value)
    assert "FakeProxySecret123" not in str(e.value) and "re_FakeResendKey456" not in str(e.value)
