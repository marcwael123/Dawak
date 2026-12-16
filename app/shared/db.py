from contextlib import contextmanager

import psycopg
from flask import current_app, g
from psycopg.rows import dict_row


APPLICATION_ROLE = "dawak_app"
EXPECTED_TABLES = (
    "users", "pharmacies", "pharmacy_documents", "medications", "inventory_listings", "reservations",
)


class DatabaseConfigurationError(RuntimeError):
    pass


def connect(user, password):
    config = current_app.config
    if not config["POSTGRES_DB"] or not user or not password:
        raise DatabaseConfigurationError("Database name and credentials must be configured.")
    return psycopg.connect(
        host=config["DB_HOST"], port=config["DB_PORT"], dbname=config["POSTGRES_DB"],
        user=user, password=password, connect_timeout=2, autocommit=True,
        options="-c search_path=pg_catalog,public", row_factory=dict_row,
    )


def get_db():
    """Return the request-scoped runtime connection."""
    if "db" not in g:
        user = current_app.config["DB_APP_USER"]
        if not current_app.testing and user != APPLICATION_ROLE:
            raise DatabaseConfigurationError("Set DB_APP_USER to dawak_app.")
        g.db = connect(user, current_app.config["DB_APP_PASSWORD"])
    return g.db


@contextmanager
def transaction():
    """Yield the connection and commit or roll back the transaction on exit."""
    connection = get_db()
    with connection.transaction():
        yield connection


def is_ready():
    try:
        with transaction() as connection:
            connection.execute("SET LOCAL statement_timeout = '1500ms'")
            result = connection.execute("""
                SELECT count(*) = %s AND bool_and(
                    has_table_privilege(c.oid, 'SELECT')
                    AND NOT pg_has_role(c.relowner, 'USAGE')
                ) AS ready
                FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
                WHERE n.nspname = 'public' AND c.relkind = 'r' AND c.relname = ANY(%s)
            """, (len(EXPECTED_TABLES), list(EXPECTED_TABLES))).fetchone()
            return result["ready"] is True
    except (psycopg.Error, DatabaseConfigurationError):
        return False


def close_db(error=None):
    connection = g.pop("db", None)
    if connection is not None:
        connection.close()


def init_app(app):
    app.teardown_appcontext(close_db)
