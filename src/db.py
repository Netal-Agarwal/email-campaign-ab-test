"""One place to build PostgreSQL connections from .env.

Every script that needs the database calls get_engine(), so the password
is only ever read from .env and never written into code.

get_olist_readonly_engine() connects to the Olist project's database
(name from OLIST_DB_NAME in .env) in READ-ONLY mode: PostgreSQL itself
refuses any INSERT / UPDATE / DELETE / CREATE in that session.
"""

import os

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.engine import URL, Engine

from config import PROJECT_ROOT


def _build_engine(database: str, read_only: bool = False) -> Engine:
    missing = [k for k in ("DB_USER", "DB_PASSWORD") if not os.getenv(k)]
    if missing or not database:
        raise RuntimeError(
            f"Missing {missing or 'database name'} in .env. "
            "Copy .env.example to .env and fill it in."
        )

    # URL.create handles special characters in the password safely
    url = URL.create(
        drivername="postgresql+psycopg2",
        username=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        host=os.getenv("DB_HOST", "localhost"),
        port=int(os.getenv("DB_PORT", "5432")),
        database=database,
    )
    connect_args = {}
    if read_only:
        # Every transaction in this session is read-only, enforced by the server
        connect_args["options"] = "-c default_transaction_read_only=on"
    return create_engine(url, connect_args=connect_args)


def get_engine() -> Engine:
    load_dotenv(PROJECT_ROOT / ".env")
    return _build_engine(os.getenv("DB_NAME"))


def get_olist_readonly_engine() -> Engine:
    load_dotenv(PROJECT_ROOT / ".env")
    return _build_engine(os.getenv("OLIST_DB_NAME"), read_only=True)
