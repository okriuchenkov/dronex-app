# Call as `clock.now()` via the module (`from app import clock`), never `from app.clock import now`:
# the test fixture patches the module attribute and would not reach a copied name.
from datetime import UTC, date, datetime


def now() -> datetime:
    return datetime.now(UTC)


def today() -> date:
    # ponytail: UTC dates (promo validity); for a local day use now().astimezone(ZoneInfo("America/New_York")).date()
    return now().date()
