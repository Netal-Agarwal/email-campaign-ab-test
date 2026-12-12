"""One place to build the PostgreSQL connection from .env.

Every script that needs the database calls get_engine(), so the password
is only ever read from .env and never written into code.
"""

import os

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.engine import URL, Engine

from config import PROJECT_ROOT


def get_engine() -> Engine:
    load_dotenv(PROJECT_ROOT / ".env")

    missing = [k for k in ("DB_NAME", "DB_USER", "DB_PASSWORD") if not os.getenv(k)]
    if missing:
        raise RuntimeError(
            f"Missing {missing} in .env. Copy .env.example to .env and fill it in."
        )

    # URL.create handles special characters in the password safely
    url = URL.create(
        drivername="postgresql+psycopg2",
        username=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        host=os.getenv("DB_HOST", "localhost"),
        port=int(os.getenv("DB_PORT", "5432")),
        database=os.getenv("DB_NAME"),
    )
    return create_engine(url)
