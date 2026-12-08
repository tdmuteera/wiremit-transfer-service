"""Application settings loaded from environment variables with safe local defaults."""

from __future__ import annotations  # allow forward references in type hints without quotes

import os  # read configuration from process environment
from dataclasses import dataclass, field  # frozen settings object with repr control


@dataclass(frozen=True)
class Settings:
    """Immutable snapshot of process settings used by the app and tests."""

    db_host: str  # hostname of PostgreSQL as seen from the process
    db_port: int  # TCP port of PostgreSQL as seen from the process
    db_name: str  # logical database name for normal app traffic
    db_user: str  # database role name
    db_password: str = field(repr=False)  # secret kept out of repr/logs
    test_db_name: str  # separate database reserved for pytest
    log_level: str  # logging verbosity (INFO by default)
    db_connect_timeout_seconds: int  # short connect timeout so health fails fast
    db_pool_min_size: int  # minimum pooled connections kept warm
    db_pool_max_size: int  # maximum concurrent pooled connections

    @classmethod
    def from_env(cls) -> Settings:
        """Build Settings from environment variables, falling back to .env.example defaults.

        Settings reads real environment variables only and does not parse .env files.
        Docker Compose injects container env; local runs use process env or these defaults.
        """

        return cls(
            db_host=os.environ.get("DB_HOST", "localhost"),  # host apps talk to published port 5433
            db_port=int(os.environ.get("DB_PORT", "5433")),  # published compose port, not container 5432
            db_name=os.environ.get("DB_NAME", "wiremit"),  # main database name
            db_user=os.environ.get("DB_USER", "wiremit"),  # main role
            db_password=os.environ.get(
                "DB_PASSWORD",
                "local_dev_only_change_me",  # noqa: S105  # local placeholder only, never a real secret
            ),
            test_db_name=os.environ.get("TEST_DB_NAME", "wiremit_test"),  # must end with _test
            log_level=os.environ.get("LOG_LEVEL", "INFO"),  # default informational logs
            db_connect_timeout_seconds=int(os.environ.get("DB_CONNECT_TIMEOUT_SECONDS", "2")),
            db_pool_min_size=int(os.environ.get("DB_POOL_MIN_SIZE", "1")),
            db_pool_max_size=int(os.environ.get("DB_POOL_MAX_SIZE", "5")),
        )

    def conninfo(self, dbname: str | None = None) -> str:
        """Return a psycopg connection string; never log the result (it contains the password)."""

        name = dbname if dbname is not None else self.db_name  # allow pointing at the test database
        return (
            f"host={self.db_host} "
            f"port={self.db_port} "
            f"dbname={name} "
            f"user={self.db_user} "
            f"password={self.db_password} "
            f"connect_timeout={self.db_connect_timeout_seconds}"
        )
