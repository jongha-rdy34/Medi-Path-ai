"""Test settings: in-memory SQLite so pytest needs no PostgreSQL."""

from config.settings import *

DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}
TRIAGE_CLIENTS = "stub"
# Off by default so other tests can send many messages; tests/test_rate_limit.py turns it on.
RATE_LIMIT_SESSION_PER_MIN = RATE_LIMIT_IP_PER_MIN = RATE_LIMIT_GLOBAL_PER_MIN = (
    0  # deterministic stubs; HTTP clients are tested against a local server
)
