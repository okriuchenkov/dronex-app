from sqlalchemy.ext.asyncio import create_async_engine


def test_neon_direct_url_is_accepted():
    # The URL shape docs/deploy.md tells the owner to use; no connection is made.
    url = "postgresql+asyncpg://owner:p%40ss@ep-x.eu-central-1.aws.neon.tech/neondb?ssl=require"
    e = create_async_engine(url)
    _, kw = e.dialect.create_connect_args(e.url)
    assert (kw["host"], kw["database"], kw["user"], kw["password"], kw["ssl"]) == (
        "ep-x.eu-central-1.aws.neon.tech", "neondb", "owner", "p@ss", "require")
