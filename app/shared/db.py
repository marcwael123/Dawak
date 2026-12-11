from contextlib import contextmanager

import psycopg
from flask import current_app, g
from psycopg.rows import dict_row


def get_db():
    """Return the context's PostgreSQL connection with dictionary rows."""
    if "db" not in g:
        config = current_app.config
        required = ("POSTGRES_DB", "POSTGRES_USER", "POSTGRES_PASSWORD")
        if any(not config[name] for name in required):
            raise RuntimeError("Set POSTGRES_DB, POSTGRES_USER, and POSTGRES_PASSWORD.")
        g.db = psycopg.connect(
            host=config["DB_HOST"],
            port=config["DB_PORT"],
            dbname=config["POSTGRES_DB"],
            user=config["POSTGRES_USER"],
            password=config["POSTGRES_PASSWORD"],
            connect_timeout=5,
            autocommit=True,
            row_factory=dict_row,
        )
    return g.db


@contextmanager
def transaction():
    """Yield the connection and commit or roll back the transaction on exit."""
    connection = get_db()
    with connection.transaction():
        yield connection


def close_db(error=None):
    connection = g.pop("db", None)
    if connection is not None:
        connection.close()


def init_app(app):
    app.teardown_appcontext(close_db)
